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


def orient(n, u, v, fixed, outlets, flip_cost=None, why=None):
    """For links (u→v) with `fixed` direction flags, the flow direction that drains to `outlets`.
    Returns (flip, root, tree): flip[i] True when link i should run v→u; root[i] the outlet node its
    water leaves by (-1 if none reachable); tree[i] True when the link is on the outlet tree.
    `flip_cost` (per link, default FLIP_COST) is what flipping a fixed link costs: lower where a height
    series contradicts it, higher where it agrees. The DEM only ever tilts the choice between routes
    (D-007): a link is not turned on height alone. `why`, if given, is filled in as a str array:
    'topology' for a fixed link flipped to drain, 'cycle' for one flipped to break a loop."""
    m = len(u)
    # Arcs of the search, from the node nearer the outlet to the one further: a link traversed WITH
    # its flow costs 1, against it FLIP_COST (a free link: 1 either way).
    a = np.concatenate([v, u]); b = np.concatenate([u, v])
    fc = np.full(m, FLIP_COST) if flip_cost is None else np.asarray(flip_cost, float)
    w = np.concatenate([np.ones(m), np.where(fixed, fc, 1.0)])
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
    if why is not None:
        why[:] = ""
        why[tree & fixed & flip] = "topology"
    # A braid can close a loop. Water runs down `dist` (its cost to an outlet, which falls strictly along
    # every tree link), so a cycle must contain a link that runs UP it. Turn the off-tree links that do,
    # inside the cycles only, and repeat: this ends, each pass removing the uphill links of the loops, and
    # it leaves every bifurcation that does not close a loop as the survey drew it.
    for _ in range(m + 1):
        fu, fv = np.where(flip, v, u), np.where(flip, u, v)
        cyc = check(n, fu, fv, src)["cycle"] & ~tree
        if not cyc.any():
            break
        up = (dist[fu] < dist[fv]) | ((dist[fu] == dist[fv]) & (fu < fv))
        turn = cyc & up
        if not turn.any():                       # every link of the loop is level: break the lowest-numbered
            turn = np.zeros(m, bool); turn[np.flatnonzero(cyc)[0]] = True
        if why is not None:
            why[turn & fixed] = "cycle"
        flip = flip ^ turn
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


def chains(n, u, v):
    """Chains of links joined at nodes where exactly two links meet: (chain id, sign) per link, sign +1
    when the link is stored in the direction of walking from the chain's first end, and the two end
    nodes of each chain. A closed ring has no end and is left at -1."""
    m = len(u)
    deg = np.bincount(np.concatenate([u, v]), minlength=n)
    at = [[] for _ in range(n)]
    for i in range(m):
        at[int(u[i])].append(i); at[int(v[i])].append(i)
    cid = np.full(m, -1); sign = np.zeros(m, int); ends = []
    for start in np.flatnonzero(deg != 2).tolist():
        for i0 in at[start]:
            if cid[i0] >= 0:
                continue
            c = len(ends); node = start; i = i0
            while True:
                cid[i] = c
                fwd = int(u[i]) == node
                sign[i] = 1 if fwd else -1
                nxt = int(v[i]) if fwd else int(u[i])
                if deg[nxt] != 2 or u[i] == v[i]:
                    ends.append((start, nxt)); break
                node = nxt
                i = next(j for j in at[node] if j != i)
                if cid[i] >= 0:
                    ends.append((start, nxt)); break
    return cid, sign, ends


def height_evidence(n, u, v, z, sigma, usable):
    """Per link, the fall a chain's heights give along the link's STORED direction (u -> v), in metres, and
    the chain's sigma: positive means the heights agree with the stored direction. NaN where the link is not
    on a chain, or not `usable` (lakes, tidal water, canals, joins carry no height evidence)."""
    cid, sign, ends = chains(n, u, v)
    fall = np.full(len(u), np.nan); sig = np.full(len(u), np.nan)
    for c, (a, b) in enumerate(ends):
        rows = np.flatnonzero(cid == c)
        if not len(rows) or not usable[rows].all() or not np.isfinite(z[a]) or not np.isfinite(z[b]):
            continue
        d = z[a] - z[b]; sg = float(np.hypot(sigma[a], sigma[b]))
        fall[rows] = d * sign[rows]; sig[rows] = sg
    return fall, sig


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
    # heights: LiDAR where the sweep has them, then Terrain 50, the sea at 0 m, then the neighbours
    from tools.flowmodel import elevation as EL
    z0 = np.concatenate([net.z, np.full(max(s.n - net.n, 0), np.nan)])
    form = np.array([s.form(int(i)) if k == 0 else "join" for i, k in zip(rowid, kind)], object)
    tid = np.zeros(s.n, bool)
    tid[U[form == "tidalRiver"]] = tid[V[form == "tidalRiver"]] = True
    tid[s.outlets] = True
    isout = np.zeros(s.n, bool); isout[s.outlets] = True
    z, zsrc, zsig = EL.fill(s.xy, z0, tid, U, V, isout)
    usable = np.isin(form, ["inlandRiver"]) & fixed
    fall, fsig = height_evidence(s.n, U, V, z, zsig, usable)      # reported per link (dem_flag, uphill_m)
    # documented directions (conf/directions.csv) stand: the link is fixed in the stated direction
    ruled = np.zeros(len(U), bool); rshare = np.full(len(U), np.nan)
    RD = ROOT / "conf" / "directions.csv"
    if RD.exists():
        for r in pd.read_csv(RD).itertuples():
            a, b = np.array([r.from_x, r.from_y]), np.array([r.to_x, r.to_y])
            da = np.hypot(*(s.xy[U] - a).T) < 2.0; db = np.hypot(*(s.xy[V] - b).T) < 2.0
            ra = np.hypot(*(s.xy[U] - b).T) < 2.0; rb = np.hypot(*(s.xy[V] - a).T) < 2.0
            hit = np.flatnonzero(((da & db) | (ra & rb)) & (kind == 0))
            if len(hit) != 1:
                raise SystemExit(f"directions.csv: {len(hit)} links join ({r.from_x},{r.from_y}) and ({r.to_x},{r.to_y}); expected 1")
            j = int(hit[0])
            if ra[j] and rb[j]:
                U[j], V[j] = V[j], U[j]
            ruled[j] = True; fixed[j] = True; src[j] = "ruled"
            if pd.notna(r.share):
                rshare[j] = float(r.share)
    # length of every link, and which are tidal or lakes
    import shapely as _sh
    L = np.zeros(len(U))
    for k, (j, kd) in enumerate(zip(rowid.tolist(), kind.tolist())):
        if kd == 1:
            L[k] = float(np.hypot(*(s.xy[U[k]] - s.xy[V[k]])))
        else:
            L[k] = float((model.net.lines[j] if j < N else s.x_lines[j - N]).length)
    from orient_hydro import orient_hydro
    R = orient_hydro(s.n, U, V, fixed, L, form == "tidalRiver", z, zsig, zsrc, s.outlets,
                     form == "lake", ruled=ruled)
    flip, tree, dist, why = R["flip"], R["tree"], R["dist"], R["why"]
    assert not (flip & ruled).any(), "a documented direction was turned"
    root = np.where(np.isfinite(dist[U]) & np.isfinite(dist[V]), R["srcs"][U], -1)
    flowU = np.where(flip, V, U); flowV = np.where(flip, U, V)
    # which links are exported: England and Wales, plus the tree path to the outlet of each
    ew = np.concatenate([s.ew[idx], np.zeros(len(J), bool)])
    ew |= (kind == 1)  # joins are decided below
    keep = ew.copy()
    pred_link = {}
    for i in np.argsort(-dist[flowV], kind="stable").tolist():   # the exit nearest base level wins
        pred_link[int(flowU[i])] = i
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
    # NOTE: the 3 adopted OpenHistoricalMap lines (5.6 km, CC BY-SA 2.0) are KEPT: leaving them out strands 34
    # links (18 km). They carry origin "adopted"; the owner must credit and licence them or retrace them.
    return dict(model=model, s=s, events=events, idx=idx, U=U, V=V, fixed=fixed, src=src, kind=kind,
                rowid=rowid, rshare=rshare, flip=flip, root=root, tree=tree, flowU=flowU, flowV=flowV, keep=keep,
                z=z, zsrc=zsrc, zsig=zsig, fall=fall, fsig=fsig, why=why, form=form,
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
    outl = np.zeros(s.n, bool); outl[s.outlets] = True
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
            # the line RUNS from `from_node` to `to_node`: some survey lines are drawn against their own
            # node order (the repair stage swapped the nodes and kept the line), so check the ends
            a0 = np.hypot(*(np.array(line.coords[0]) - s.xy[int(fu[k])]))
            a1 = np.hypot(*(np.array(line.coords[-1]) - s.xy[int(fu[k])]))
            if a1 < a0:
                line = shapely.reverse(line)
            derived = i >= N and str(s.origin[i]) == "survey"
            r = {"link_id": s.link_id(i), "name": s.name(i), "form": s.form(i),
                 "origin": ("OS Open Rivers (split)" if derived else "OS Open Rivers") if i < N or derived
                           else ("adopted (Oksanen 2019, CC BY 4.0)" if str(s.origin[i]) == "adopted"
                                 and str(s.x_ohm[i - N]).startswith("oks:") else str(s.origin[i])), "connected": bool(s.connected[i]),
                 "water": "drains" if s.connected[i] else ("cut off" if lostpiece[s.piece[s.u[i]]] else "isolated")}
        sc = "free"
        if kind[j] == 0:
            sc = {"os": "os", "two-way": "two-way", "free": "assigned", "ruled": "ruled"}[str(src[j])]
        if flip[j] and fixed[j]:
            sc = "os-flipped"
        elif flip[j] and not fixed[j]:
            sc = "assigned" if sc == "free" else sc
        stored = float(B["fall"][j]) if np.isfinite(B["fall"][j]) else np.nan
        along = -stored if flip[j] else stored                       # the chain's fall along the FINAL direction
        zf, zt = B["z"][fu[k]], B["z"][fv[k]]
        r.update({"from_node": nid[remap[fu[k]]], "to_node": nid[remap[fv[k]]],
                  "direction_source": sc,
                  "reversed": bool(flip[j] and fixed[j]),
                  "reversal_reason": str(B["why"][j] or "") if (flip[j] and fixed[j]) else "",
                  "uphill_m": round(float(max(0.0, zt - zf)), 1) if np.isfinite(zf) and np.isfinite(zt) else None,
                  "dem_flag": bool(np.isfinite(along) and along < -3 * B["fsig"][j]),
                  "direction_confidence": ("medium" if sc == "ruled" else "low" if (flip[j] and fixed[j]) or sc in ("free", "assigned")
                                           else "medium" if (np.isfinite(along) and along < -3 * B["fsig"][j]) else "high"),
                  "context": bool(not B["ew"][j]) and kind[j] == 0,
                  "outlet_node": (ids.point(*s.xy[int(B["root"][j])]) if B["root"][j] >= 0 else ""),
                  "share_weight": (float(B["rshare"][j]) if np.isfinite(B["rshare"][j]) else np.nan),
                  "length_m": round(float(line.length), 1)})
        rows.append(r); geoms.append(line)
    gl = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:27700")
    ng = gpd.GeoDataFrame({"node_id": nid, "outlet": outl[used],
                           "z_m": np.round(B["z"][used], 1), "z_source": B["zsrc"][used], "z_sigma_m": B["zsig"][used]},
                          geometry=[shapely.Point(*s.xy[k]) for k in used], crs="EPSG:27700")
    oi = remap[s.outlets]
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
