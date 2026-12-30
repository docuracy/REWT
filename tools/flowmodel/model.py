#!/usr/bin/env python3
"""The flow model: mean annual flow at every link, from basin area and rainfall (D-130).

    .venv/bin/python tools/tracer/flow.py              # directions, heights
    .venv/bin/python tools/flowmodel/condition.py      # burned surface, D8
    .venv/bin/python tools/flowmodel/catchments.py     # local area and runoff per link
    .venv/bin/python tools/flowmodel/model.py          # this: scope flags, accumulation, checks

Water is accumulated down the directed network in topological order. A link's flow is its own local
runoff plus its share of what reaches its upstream node; at a node that divides, the flow splits EVENLY
between the links leaving it (except a ruled weight, and a hand-drawn side link beside a surveyed exit: FREE_SHARE) (a placeholder: braid and distributary shares are not surveyed, so every
link below a split is flagged `split_above` and is low confidence).

SCOPE. `flow_scope = via_scotland` where any downstream path enters Scotland: those links have no inflow
from over the border in the network, and are left out of the figures (their flow is null). Water that
comes from Scottish ground INTO England and Wales is counted by area (`area_scotland_km2`).
TIDAL. The model assumes permanent low water at every outlet. Tidal links pass freshwater flow through
and are flagged `tidal`; nothing tidal (prism, backwater) is computed, and the columns are left for it.
MANAGED LAND. `managed` marks links inside an Internal Drainage District (England; ADA, OGL v3) or the
Gwent Levels (a box, Wales), and `stand_in` those that stand for channels that can no longer be traced
(joins, traced lines, canal proxies). Both are `confidence = low`: totals are conserved, per-link values
are not trustworthy there.
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import breadth_first_order

ROOT = Path(__file__).resolve().parents[2]
REL = ROOT / "data/interim/precanal/release"
FLOW = REL / "rewt-c1550-open-flow.gpkg"
OUT = ROOT / "data/interim/flow"
BDL = ROOT / "data/raw/os_boundary_line/extracted/Data/bdline_gb.gpkg"
IDD = next((ROOT / "data/raw/ada_idd").glob("*.gpkg"), None)
YEAR = 365.25 * 86400
FREE_SHARE = 0.1                    # a hand-drawn side link beside a surveyed exit takes this weight against 1 at a divide
STUB_M = 100.0                      # a branch this short from its outlet carries no share of a split
DRAINS = r"Hundred Foot|Bedford River|Sixteen Foot|Forty Foot|Middle Level|Counter Drain|Hobhole|Welland Outfall|Sutton Gault|Vermuyden|Sixteen-Foot|Forty-Foot|New Cut|Nene Washes|Ouse Washes"
GWENT = shapely.box(300000, 170000, 350000, 200000)          # the Gwent Levels, E and N (m)


def accumulate(n, fu, fv, local, share=None):
    """Order nodes by the directed graph and pass `local` (per link) down: returns (flow per link,
    split_above per link, nodes ordered). `fu`, `fv` index nodes. Links in cycles (none expected) are not
    reached. At a node that divides, the flow goes to the links leaving it in proportion to `share`."""
    m = len(fu)
    out = np.bincount(fu, minlength=n)
    # each link's share of what reaches its upstream node: even unless `share` (weights per link) says
    w = np.ones(m) if share is None else np.asarray(share, float)
    wsum = np.bincount(fu, weights=w, minlength=n)
    indeg = np.bincount(fv, minlength=n).astype(int)
    order_l = np.argsort(fu, kind="stable")
    start = np.searchsorted(fu[order_l], np.arange(n + 1))
    inflow = np.zeros(n); splitin = np.zeros(n, bool)
    q = np.zeros(m); split = np.zeros(m, bool)
    from collections import deque
    dq = deque(np.flatnonzero(indeg == 0).tolist())
    done = 0
    while dq:
        a = dq.popleft(); done += 1
        ks = order_l[start[a]:start[a + 1]]
        for k in ks:
            q[k] = local[k] + inflow[a] * w[k] / wsum[a]
            split[k] = splitin[a] or out[a] > 1
            b = fv[k]
            inflow[b] += q[k]; splitin[b] |= split[k]
            indeg[b] -= 1
            if indeg[b] == 0:
                dq.append(b)
    return q, split, done


def main() -> dict:
    L = gpd.read_file(FLOW, layer="links")
    N = gpd.read_file(FLOW, layer="nodes")
    loc = pd.read_parquet(OUT / "local.parquet")
    assert (loc.link_id.values == L.link_id.values).all()
    idx = {k: i for i, k in enumerate(N.node_id)}
    n = len(N)
    fu = L.from_node.map(idx).to_numpy(); fv = L.to_node.map(idx).to_numpy()
    mid = shapely.line_interpolate_point(L.geometry.values, 0.5, normalized=True)

    # ---- scope: any downstream path enters Scotland ----
    cr = gpd.read_file(BDL, layer="country_region")
    scot = shapely.union_all(cr[cr["Name"].str.contains("Scotland")].geometry.values)
    # a river "drains through Scotland" when its water goes on, by an inland link outside England and Wales
    # (a `context` link: the network is clipped there), through ground that is Scotland's. Tidal water (the
    # Solway, the Tweed estuary) and links that merely lie along the border do not count.
    scot = shapely.simplify(scot, 50.0)
    shapely.prepare(scot)
    in_scot = shapely.contains(scot, mid) & (L.form != "tidalRiver").to_numpy() & L.context.to_numpy()
    g = coo_matrix((np.ones(len(L)), (fv, fu)), shape=(n + 1, n + 1)).tocsr()      # reversed: to -> from
    seeds = np.unique(fu[in_scot])
    sup = coo_matrix((np.ones(len(seeds)), (np.full(len(seeds), n), seeds)), shape=(n + 1, n + 1))
    order = breadth_first_order((g + sup).tocsr(), n, directed=True, return_predecessors=False)
    leads = np.zeros(n + 1, bool); leads[order] = True                              # nodes whose water reaches Scotland
    via = in_scot | leads[fv]
    # ---- managed land and stand-ins ----
    managed = np.zeros(len(L), bool)
    # D-134: lying inside an Internal Drainage District no longer marks a link as managed. Most of what the
    # districts held that was modern drainage has been taken out by hand, and what is left is old river.
    zf = N.z_m.to_numpy()[fu]
    managed |= shapely.contains(GWENT, mid) & (zf < 8)
    # connectors the survey made to join stranded water (form None), joins, traced and adopted lines, canal proxies
    stand_in = (L.form.isin(["join"]) | L.form.isna() | (L.form == "None") | (L.origin.isin(["traced"]) | L.origin.str.startswith("adopted")) | (L.form == "canal")).to_numpy()
    # the big drained-fen cuts are 17th-century or later, in land the districts do not cover
    managed |= L.name.fillna("").str.contains(DRAINS, case=False, regex=True).to_numpy()
    managed |= L.name.fillna("").str.contains(r"drain|sewer|\bdyke\b|\bdike\b", case=False, regex=True).to_numpy()
    # ---- the split rule: no water down a stub ----
    # An outlet can stand a few metres down a side branch (a tidal stub at Richmond on the Thames). A branch
    # that reaches an outlet within STUB_M and has a sibling that goes further gets no share (as premodern
    # rivers had it: "no water into a branch that does not drain"); the sibling takes it all.
    from scipy.sparse.csgraph import dijkstra
    lens = L.length_m.to_numpy()
    rev = coo_matrix((lens + 1e-6, (fv, fu)), shape=(n, n)).tocsr()
    to_out = dijkstra(rev, directed=True, indices=np.flatnonzero(outl_all := N.outlet.to_numpy()), min_only=True)
    reach = lens + to_out[fv]                                    # from the link's start to the nearest outlet
    outdeg = np.bincount(fu, minlength=n)
    stub = (reach < STUB_M) & (outdeg[fu] > 1)
    longest = np.zeros(n); np.maximum.at(longest, fu, np.where(stub, 0.0, reach))
    stub &= longest[fu] >= STUB_M                                # a node whose every branch is short keeps them all
    # A divide gives each exit an equal share, with two exceptions. A documented ruling may state a weight
    # (`share_weight`). And a hand-drawn side link (direction assigned, not surveyed) beside a surveyed or
    # ruled exit takes FREE_SHARE of an equal share: it is a gap-filler, and nothing says it carries half.
    free = (L.direction_source == "assigned").to_numpy()
    n_fixed_out = np.bincount(fu[~free & ~stub], minlength=n)
    weight = np.where(free & (n_fixed_out[fu] > 0), FREE_SHARE, 1.0)
    if "share_weight" in L:
        sw = L.share_weight.to_numpy(float)
        weight = np.where(np.isfinite(sw), sw, weight)
    share = np.where(stub, 0.0, weight)
    # ---- accumulate ----
    local_m3s = loc.local_runoff_m3yr.to_numpy() / YEAR
    local_area = loc.local_area_km2.to_numpy()
    local_scot = loc.local_area_scotland_km2.to_numpy()
    q, split, done = accumulate(n, fu, fv, local_m3s, share)
    A, _, _ = accumulate(n, fu, fv, local_area, share)
    S, _, _ = accumulate(n, fu, fv, local_scot, share)
    tidal = (L.form == "tidalRiver").to_numpy()
    # the tidal extent as OS draws it elsewhere: OpenMap Local `tidal_water` (OGL), 30 m tolerance. OS Open
    # Rivers calls some of this water inland (865 links, 135 km, mostly the top of estuaries and tidal creeks)
    tw = gpd.read_file(ROOT / "data/raw/os_open_map_local/extracted/Data/opmplc_gb.gpkg", layer="tidal_water")
    twb = shapely.buffer(shapely.union_all(tw.geometry.values), 30.0)
    shapely.prepare(twb)
    tidal_mapped = shapely.contains(twb, mid)
    out = L.copy()
    ok = np.ones(len(L), bool)          # values are kept for every link; `flow_scope` / `confidence` say which to ignore
    out["flow_scope"] = np.where(via, "via_scotland", "england_wales")
    out["area_km2"] = np.where(ok, np.round(A, 3), np.nan)
    out["area_scotland_km2"] = np.where(ok, np.round(S, 3), np.nan)
    out["q_mean_m3s"] = np.where(ok, np.round(q, 4), np.nan)
    out["local_area_km2"] = np.round(local_area, 4)
    out["local_q_m3s"] = np.round(local_m3s, 5)
    out["runoff_mm"] = np.where(ok & (A > 0), np.round(q * YEAR / np.maximum(A * 1e6, 1) * 1000, 0), np.nan)
    out["tidal"] = tidal                             # OS Open Rivers' own label
    out["tidal_extent"] = tidal | tidal_mapped       # OS's label or inside OpenMap Local's tidal water
    out["stub_branch"] = stub
    out["share"] = share
    out["split_above"] = split
    out["managed"] = managed
    out["stand_in"] = stand_in
    low = managed | stand_in | split
    out["confidence"] = np.where(via, "excluded", np.where(low, "low", np.where(out.dem_flag, "medium", "high")))
    # ---- checks ----
    outl = N.outlet.to_numpy()
    into_out = outl[fv]                                  # the last links, whose flow leaves the network
    # conservation over the WHOLE network (the Scottish-draining links too: their water leaves by Scotland)
    tot_runoff = float(local_m3s.sum()); at_out = float(q[into_out].sum())
    area_all = float(local_area.sum()); area_out = float(A[into_out].sum())
    # an independent route to the same flows: solve (I - P^T) x = local on the link graph (P = even split)
    from scipy.sparse import identity
    from scipy.sparse.linalg import spsolve
    wsum_nodes = np.bincount(fu, weights=share, minlength=n)
    starts = {}
    for k in range(len(L)):
        starts.setdefault(int(fu[k]), []).append(k)
    rows, cols, vals = [], [], []
    by_from = np.argsort(fu, kind="stable")
    for k in range(len(L)):                 # link k feeds every link leaving its to-node, 1/outdeg each
        b = int(fv[k])
        for j in starts.get(b, ()):
            rows.append(j); cols.append(k); vals.append(share[j] / wsum_nodes[b])
    M = identity(len(L), format="csc") - coo_matrix((vals, (rows, cols)), shape=(len(L), len(L))).tocsc()
    q2 = spsolve(M, local_m3s)
    solver_gap = float(np.max(np.abs(q2 - q) / np.maximum(np.abs(q), 1e-9)))
    cm = json.loads((OUT / "catchments.json").read_text())
    big = out[into_out & ok].sort_values("q_mean_m3s", ascending=False).head(25)
    man = {
        "links": len(L), "links_in_scope": int(ok.sum()), "links_via_scotland": int(via.sum()),
        "km_via_scotland": round(float(L.length_m[via].sum()) / 1000, 1),
        "nodes_not_ordered": int(n - done),
        "sum_local_runoff_m3s": round(tot_runoff, 2), "arriving_at_outlets_m3s": round(at_out, 2),
        "sum_local_area_km2": round(area_all, 1), "area_at_outlets_km2": round(area_out, 1),
        "conservation_error_pct": round(100 * (at_out - tot_runoff) / tot_runoff, 9),
        "area_conservation_error_pct": round(100 * (area_out - area_all) / area_all, 9),
        "second_solver_max_relative_gap": solver_gap,
        "england_wales_ground_km2": round(cm["ew_ground_km2"], 1),
        "england_wales_unrouted_km2": round(cm["ew_unrouted_km2"], 1),
        "stub_branches": int(stub.sum()),
        "tidal_links_os": int(tidal.sum()), "tidal_extent_links": int((tidal | tidal_mapped).sum()),
        "tidal_extent_added_by_openmap_km": round(float(L.length_m[tidal_mapped & ~tidal].sum()) / 1000, 1),
        "unrouted_share_pct": round(100 * cm["ew_unrouted_km2"] / cm["ew_ground_km2"], 2),
        "links_with_no_channel_cell": cm["links_with_no_cell"],
        "links_flow_below_own_local": int((q[ok] < local_m3s[ok] - 1e-9).sum()),
        "managed_links": int(managed.sum()), "stand_in_links": int(stand_in.sum()),
        "confidence": {k: int(v) for k, v in out.confidence.value_counts().items()},
        "largest_mouths": [{"name": r.name or "", "area_km2": float(r.area_km2), "q_mean_m3s": float(r.q_mean_m3s),
                            "scotland_km2": float(r.area_scotland_km2)} for r in big.itertuples()],
    }
    # optional layers, built by landcover.py and tidal.py from this model's output; they sit beside
    # q_mean_m3s and never replace it. Absent files are skipped, so the model runs without them.
    for name in ("landcover", "tidal"):
        f = OUT / f"{name}.parquet"
        if f.exists():
            extra = pd.read_parquet(f).drop_duplicates("link_id")
            out = out.merge(extra, on="link_id", how="left", suffixes=("", f"_{name}"))
    OUT.mkdir(parents=True, exist_ok=True)
    path = REL / "rewt-c1550-open-flowmodel.gpkg"
    path.unlink(missing_ok=True)
    out.to_file(path, layer="links", driver="GPKG")
    N.to_file(path, layer="nodes", driver="GPKG")
    (REL / "flowmodel.json").write_text(json.dumps(man, indent=2))
    print(json.dumps(man, indent=1))
    return man


if __name__ == "__main__":
    main()
