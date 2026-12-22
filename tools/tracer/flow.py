#!/usr/bin/env python3
"""The flow-ready export (D-127): the c.1550 network with a direction on every link, checked.

    .venv/bin/python tools/tracer/flow.py        # writes release/rewt-c1550-open-flow.gpkg + flow.json

"Connected" in the editor is an undirected test. A flow model needs more, and the file has to carry it:

  * every link has `from_node` and `to_node`, and its line RUNS downstream (from → to);
  * the joins the editor makes between near ends are written as explicit `join` links, not left as
    node pairs that only the editor knows;
  * the estuary and cross-border links that the England-and-Wales clip drops, but which the water
    needs to reach an outlet, are written and marked `context`;
  * `water` says whether a link drains, is cut off (on the review list: it was connected in the modern
    network) or is isolated (it never was: lakes and streams OS draws with no outlet; not a defect of
    this work, not on the review list, and the flow model should leave it out);
  * each link names the outlet its water leaves by, and how its direction was decided.

DIRECTION. OS's direction (with the repair stage's reversals) is kept wherever it works. Links with
no direction of their own (hand-traced, adopted, level `both` canals, joins) are free. One Dijkstra from
the outlets, walking upstream, costs a step along a fixed link's flow as 1 and against it as FLIP_COST,
so the tree it leaves is the fewest-flips orientation that drains everything; links off the tree
(braids, distributaries) keep their direction if fixed and point toward the nearer outlet if free.
The DEM is not consulted (D-007). Nothing is flipped without being listed: `direction_source`
says which links were flipped against OS and the manifest gives the km.

CHECKS, on the file as written (`check`): every link reaches an outlet following direction; no node
with inflow and no outflow other than an outlet; no directed cycle. They are reported, not hidden.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "precanal"), str(ROOT / "tools" / "tracer")]

FLIP_COST = 1000.0


def orient(n, u, v, fixed, outlets):
    """For links (u→v) with `fixed` direction flags, the flow direction that drains to `outlets`.
    Returns (flip, root, tree): flip[i] True when link i should run v→u; root[i] the outlet node its
    water leaves by (-1 if none reachable); tree[i] True when the link is on the outlet tree."""
    m = len(u)
    # Arcs of the search, from the node nearer the outlet to the one further: a link traversed WITH
    # its flow costs 1, against it FLIP_COST (a free link: 1 either way).
    a = np.concatenate([v, u]); b = np.concatenate([u, v])
    w = np.concatenate([np.ones(m), np.where(fixed, FLIP_COST, 1.0)])
    lid = np.concatenate([np.arange(m), np.arange(m)])
    df = pd.DataFrame({"a": a, "b": b, "w": w, "l": lid})
    df = df[df.a != df.b].sort_values("w").drop_duplicates(["a", "b"])
    g = coo_matrix((df.w.to_numpy(), (df.a.to_numpy(), df.b.to_numpy())), shape=(n, n)).tocsr()
    src = np.unique(outlets)
    dist, pred, srcs = dijkstra(g, directed=True, indices=src, min_only=True, return_predecessors=True)
    arc = dict(zip(zip(df.a.to_numpy().tolist(), df.b.to_numpy().tolist()), df.l.to_numpy().tolist()))
    flip = np.zeros(m, bool)
    tree = np.zeros(m, bool)
    childs = np.flatnonzero(pred >= 0)
    for c in childs.tolist():           # c is further from the outlet than its parent p; flow runs c → p
        p = int(pred[c]); i = arc[(p, c)]
        tree[i] = True
        flip[i] = int(u[i]) == p and int(v[i]) == c
    # Off the tree: fixed links keep their direction, free ones point to the nearer outlet.
    off = ~tree & ~fixed
    du, dv = dist[u], dist[v]
    flip[off] = (dv[off] > du[off]) & np.isfinite(du[off])
    root = np.where(np.isfinite(dist[u]) & np.isfinite(dist[v]), srcs[u], -1)
    # A braid can close a loop of fixed links. Break each off the tree, toward the nearer outlet.
    for _ in range(8):
        cyc = check(n, np.where(flip, v, u), np.where(flip, u, v), src)["cycle"] & ~tree
        if not cyc.any():
            break
        toward = np.isfinite(dist[u]) & (dist[v] > dist[u])        # stored u→v runs away from an outlet
        flip = np.where(cyc, toward, flip)
    return flip, root, tree, dist


def check(n, u, v, outlets, nlinks=None):
    """The directed checks, on arrays: links with no path to an outlet, sinks, links in cycles."""
    from scipy.sparse.csgraph import breadth_first_order
    m = len(u)
    g = coo_matrix((np.ones(m), (v, u)), shape=(n + 1, n + 1)).tocsr()          # reversed
    sup = coo_matrix((np.ones(len(outlets)), (np.full(len(outlets), n), outlets)), shape=(n + 1, n + 1))
    g = (g + sup).tocsr()
    order = breadth_first_order(g, n, directed=True, return_predecessors=False)
    reach = np.zeros(n + 1, bool); reach[order] = True
    drains = reach[u]
    inn = np.bincount(v, minlength=n); out = np.bincount(u, minlength=n)
    isout = np.zeros(n, bool); isout[outlets] = True
    sinks = (inn > 0) & (out == 0) & ~isout
    h = coo_matrix((np.ones(m), (u, v)), shape=(n, n)).tocsr()
    ncomp, lab = connected_components(h, directed=True, connection="strong")
    size = np.bincount(lab, minlength=ncomp)
    cyc = (size[lab[u]] > 1) | (u == v)
    return {"no_drain": ~drains, "sinks": sinks, "cycle": cyc}


def build(model=None, events=None):
    import netstate as NS
    import release as RL
    from rewt import ids
    import shapely
    if model is None:
        model, events = RL.build()
    s = NS.replay(model, events, "removed")
    N = s.N
    net = model.net
    alive = s.alive
    idx = np.flatnonzero(alive)
    U, V = s.u[idx].copy(), s.v[idx].copy()
    # direction of its own: OS rows (and the split children that keep their parent's order), unless two-way
    mode = np.array(net.e["mode"], object) if "mode" in net.e else np.full(N, "downstream", object)
    fixed = np.zeros(len(idx), bool)
    survey = idx < N
    fixed[survey] = mode[idx[survey]] != "both"
    split = (~survey) & (s.origin[idx] == "survey")
    fixed[split] = True
    src = np.where(survey | split, np.where(fixed, "os", "two-way"), "free")
    # the joins, as links
    J = [(int(a), int(b)) for a, b, *_ in s.joins]
    if J:
        ju = np.array([a for a, b in J]); jv = np.array([b for a, b in J])
        U = np.concatenate([U, ju]); V = np.concatenate([V, jv])
        fixed = np.concatenate([fixed, np.zeros(len(J), bool)])
        src = np.concatenate([src, np.full(len(J), "free")])
    kind = np.concatenate([np.zeros(len(idx), int), np.ones(len(J), int)])
    rowid = np.concatenate([idx, np.full(len(J), -1)])
    flip, root, tree, dist = orient(s.n, U, V, fixed, net.outlets)
    flowU = np.where(flip, V, U); flowV = np.where(flip, U, V)
    # which links are exported: England and Wales, plus the tree path to the outlet of each
    ew = np.concatenate([s.ew[idx], np.zeros(len(J), bool)])
    ew |= (kind == 1)  # joins are decided below
    keep = ew.copy()
    pred_link = {}
    inc = np.flatnonzero(tree)
    for i in inc.tolist():
        pred_link[int(flowU[i])] = i           # a tree link leaves its child node
    cur = np.unique(np.concatenate([flowU[ew], flowV[ew]]))
    seen = set()
    while len(cur):
        nxt = []
        for node in cur.tolist():
            i = pred_link.get(node)
            if i is not None and node not in seen:
                seen.add(node)
                keep[i] = True
                nxt.append(int(flowV[i]))
        cur = np.array(nxt, int)
    # a join is kept only if one of its ends is on a kept link
    nodes_kept = np.zeros(s.n, bool)
    nodes_kept[flowU[keep & (kind == 0)]] = nodes_kept[flowV[keep & (kind == 0)]] = True
    jk = (kind == 1) & (nodes_kept[flowU] | nodes_kept[flowV])
    keep = (keep & (kind == 0)) | jk
    return dict(model=model, s=s, events=events, idx=idx, U=U, V=V, fixed=fixed, src=src, kind=kind,
                rowid=rowid, flip=flip, root=root, tree=tree, flowU=flowU, flowV=flowV, keep=keep,
                ew=ew & (kind == 0))


def export(out: Path | None = None) -> dict:
    import geopandas as gpd
    import shapely
    import netstate as NS
    import release as RL
    from rewt import ids
    out = out or RL.OUT
    B = build()
    s, model = B["s"], B["model"]
    N = s.N
    lostpiece = np.zeros(int(s.piece.max()) + 1, bool)
    lostpiece[s.piece[s.u[s.lost]]] = True      # a piece with any listed link is cut off, not isolated
    keep = np.flatnonzero(B["keep"])
    fu, fv = B["flowU"][keep], B["flowV"][keep]
    # re-index nodes to those used
    used = np.unique(np.concatenate([fu, fv]))
    remap = -np.ones(s.n, int); remap[used] = np.arange(len(used))
    outl = np.zeros(s.n, bool); outl[model.net.outlets] = True
    nid = [ids.point(*s.xy[k]) for k in used]
    rows, geoms = [], []
    fixed, src, kind, flip, rowid = B["fixed"], B["src"], B["kind"], B["flip"], B["rowid"]
    for k, j in enumerate(keep.tolist()):
        i = int(rowid[j])
        if kind[j] == 1:
            line = shapely.LineString([s.xy[int(fu[k])], s.xy[int(fv[k])]])
            r = {"link_id": "join:" + ids.line(list(line.coords), "join"), "name": "", "form": "join",
                 "origin": "join (stands for a gap of the survey)", "connected": True, "water": "drains"}
        else:
            line = model.net.lines[i] if i < N else s.x_lines[i - N]
            if B["flip"][j]:
                line = shapely.reverse(line)
            derived = i >= N and str(s.origin[i]) == "survey"
            r = {"link_id": s.link_id(i), "name": s.name(i), "form": s.form(i),
                 "origin": ("OS Open Rivers (split)" if derived else "OS Open Rivers") if i < N or derived
                           else str(s.origin[i]), "connected": bool(s.connected[i]),
                 "water": "drains" if s.connected[i] else ("cut off" if lostpiece[s.piece[s.u[i]]] else "isolated")}
        sc = "free"
        if kind[j] == 0:
            sc = {"os": "os", "two-way": "two-way", "free": "assigned"}[str(src[j])]
        if flip[j] and fixed[j]:
            sc = "os-flipped"
        elif flip[j] and not fixed[j]:
            sc = "assigned" if sc == "free" else sc
        r.update({"from_node": nid[remap[fu[k]]], "to_node": nid[remap[fv[k]]],
                  "direction_source": sc,
                  "context": bool(not B["ew"][j]) and kind[j] == 0,
                  "outlet_node": (ids.point(*s.xy[int(B["root"][j])]) if B["root"][j] >= 0 else ""),
                  "length_m": round(float(line.length), 1)})
        rows.append(r); geoms.append(line)
    gl = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:27700")
    ng = gpd.GeoDataFrame({"node_id": nid, "outlet": outl[used],
                           "z_m": np.round(np.nan_to_num(np.concatenate([model.net.z, np.full(max(s.n - model.net.n, 0), np.nan)])[used], nan=-9999.0), 1)},
                          geometry=[shapely.Point(*s.xy[k]) for k in used], crs="EPSG:27700")
    oi = remap[model.net.outlets]
    ck = check(len(used), remap[fu], remap[fv], oi[oi >= 0])
    out.mkdir(parents=True, exist_ok=True)
    path = out / "rewt-c1550-open-flow.gpkg"
    if path.exists():
        path.unlink()
    gl.to_file(path, layer="links", driver="GPKG")
    ng.to_file(path, layer="nodes", driver="GPKG")
    rooted = (gl["outlet_node"] != "").to_numpy()
    L = gl["length_m"].to_numpy()
    km = lambda m_: round(float(L[m_].sum()) / 1000, 1)  # noqa: E731
    ew_m = ~gl["context"].to_numpy()
    man = {
        "links": len(gl), "km": km(np.ones(len(gl), bool)), "nodes": len(ng),
        "outlets_in_file": int(ng["outlet"].sum()),
        "context_links": int(gl["context"].sum()), "context_km": km(gl["context"].to_numpy()),
        "joins_materialised": int((gl["form"] == "join").sum()),
        "direction_source": {k: [int(c), km((gl["direction_source"] == k).to_numpy())]
                             for k, c in gl["direction_source"].value_counts().items()},
        "flipped_against_os_km": km((gl["direction_source"] == "os-flipped").to_numpy()),
        "checks": {"links_without_a_path_to_an_outlet": [int(ck["no_drain"].sum()), km(ck["no_drain"])],
                   "of_them_not_connected_in_the_editor": int((ck["no_drain"] & ~gl["connected"].to_numpy()).sum()),
                   "rooted_links_without_a_path": int((ck["no_drain"] & rooted).sum()),
                   "rooted_links_in_directed_cycles": [int((ck["cycle"] & rooted).sum()), km(ck["cycle"] & rooted)],
                   "rooted_sinks_not_outlets": int(np.isin(np.asarray(nid, object)[np.flatnonzero(ck["sinks"])],
                                                          np.concatenate([gl.from_node[rooted], gl.to_node[rooted]])).sum()),
                   "rooted_self_loops": int(((gl["from_node"] == gl["to_node"]).to_numpy() & rooted).sum()),
                   "unrooted_links_in_directed_cycles": int((ck["cycle"] & ~rooted).sum())},
        "isolated": [int((gl["water"] == "isolated").sum()), km((gl["water"] == "isolated").to_numpy())],
        "cut_off_to_review": [int((gl["water"] == "cut off").sum()), km((gl["water"] == "cut off").to_numpy())],
        "events_replayed": len(B["events"]),
    }
    (out / "flow.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    print(json.dumps(man, indent=1))
    return man


if __name__ == "__main__":
    export()
