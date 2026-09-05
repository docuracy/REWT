"""Can a seed node see open water? Three targets, in Stephen's order of preference.

THE QUESTION. A `seed_node` is the concept that already answered "which river nodes meet the
sea" — a node with no outflow standing at tidal water, from `rewt/stages/crawl.py`. Nothing
better has been found, and the foreshore-network metadata did not help. So: for each seed,
can it be joined by a straight line that does not cross land to

  1  a SEA NETWORK node        the open-water mesh, res 7, 1 km offshore
  2  a WATER SKELETON node     a chain END: a medial-axis terminus or junction
  3  a WATER SKELETON edge     the foot of the perpendicular ON a chain, between its ends

taking the first that works.

TIER 2 WAS NOT A TIER. It offered EVERY SHAPE POINT of every chain, so "skeleton node"
meant any of 3.9 M vertices spaced 58 m apart — the polyline's geometry, not the graph's
nodes. Stephen caught it on os:node/CEE5E0B3-7559-4549-8C24-CAAEB07C1565, whose target is
vertex 51 of an 80-vertex chain; 752 of the 882 tier-2 hits were mid-chain like that, only
130 on a real end. It also explains why tier 3 scored a clean zero and I let that pass: at
58 m spacing a vertex is always nearer than the foot of a perpendicular, so tier 2 consumed
every case tier 3 existed for. The tiers were one tier with two labels. A node here is now
a chain END — a terminus or a junction, which is what the medial axis's graph actually has.

THE LAND TEST TRIM, AND WHY IT WAS THE WRONG FIX. A seed sits at the high water mark, so an
untrimmed line starts on the coast and is refused before it goes anywhere; the answer was to
ignore the first 250 m, sized to one 232 m EMODnet pixel. Stephen caught what that misses on
os:node/BB1D954C-FEE9-4325-BF2A-84BEBACDF9B1: OS reads its 4.98 km sight-line as entirely
water, while EMODnet calls the FIRST 1.35 KM land, because the seed is up an inlet a 232 m
grid does not resolve at all. The blocked distance is not one pixel and no fixed trim is
right — it is however far up an unresolved inlet the seed happens to sit. The trim stays,
small, for the coastline the seed stands on; the real fix is in `landtest`, which no longer
lets the coarse source veto the fine one where the fine one covers.

WHY SEEDS AND NOT `sea_entry_node`. Because that column is unsound: of its 12,105 distinct
entry nodes only 2,204 are seeds, and 576 are `terminus = inland` — an inland head marked as
a sea entry. Reported separately; `is_seed` is the flag this uses.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely import STRtree, distance, points
from shapely.geometry import LineString, Point

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generation import generation           # noqa: E402
from landtest import land_crossing_test     # noqa: E402

CONFIG = {
    "network": "published/rewt_stage1_network.gpkg",
    "mesh": "tools/router/cache/mesh.npz",
    "skeleton": "docs/router/check/water_skeleton_gb.geojson",
    "masks": "tools/router/cache/sightline_masks.npz",
    "out": "docs/router/check/seed_reach.geojson",
    "summary": "docs/router/check/seed_reach_summary.json",
    "cap_km": 8.0,
    "trim_m": 250.0,
    "k": 400,
    "coord_dp": 6,
}


def main(cfg: dict = CONFIG) -> None:
    crosses = land_crossing_test(cfg["masks"], os_authoritative=True)
    to93 = Transformer.from_crs(27700, 32630, always_xy=True)
    to43 = Transformer.from_crs(32630, 4326, always_xy=True)
    fwd = Transformer.from_crs(4326, 32630, always_xy=True)
    TRIM = cfg["trim_m"]

    nd = gpd.read_file(cfg["network"], layer="node")
    seeds = nd[nd.is_seed.astype(bool)]
    SX, SY = to93.transform(seeds.easting.values, seeds.northing.values)
    insc = seeds.in_scope.astype(bool).values
    print(f"{len(seeds):,} seed nodes, {int(insc.sum()):,} in scope")

    g = np.load(cfg["mesh"], allow_pickle=True)
    MX, MY = fwd.transform(g["lon"], g["lat"])
    mesh = np.column_stack([MX, MY])
    mtree = cKDTree(mesh)

    # A NODE IS A CHAIN END, an EDGE is what runs between two of them. Offering interior
    # shape points as "nodes" is what made tier 2 swallow tier 3; see the note above.
    sk = json.loads(Path(cfg["skeleton"]).read_text())["features"]
    ends, chains = set(), []
    for f in sk:
        cs = [fwd.transform(lo, la) for lo, la in f["geometry"]["coordinates"]]
        if len(cs) < 2:
            continue
        chains.append(LineString(cs))
        ends.add((round(cs[0][0], 3), round(cs[0][1], 3)))
        ends.add((round(cs[-1][0], 3), round(cs[-1][1], 3)))
    sv = np.array(sorted(ends))
    stree = cKDTree(sv)
    etree = STRtree(chains)
    print(f"  mesh {len(mesh):,} nodes; skeleton {len(chains):,} chains with "
          f"{len(sv):,} distinct ends (termini and junctions)")

    def clear(a_xy, b_xy):
        v = np.asarray(b_xy) - np.asarray(a_xy)
        L = float(np.hypot(*v))
        if L <= TRIM:
            return True
        st = np.asarray(a_xy) + v * (TRIM / L)
        return not crosses(to43.transform(*st)[::-1], to43.transform(*b_xy)[::-1])

    def try_tree(src, pts, tree, cap):
        dd, ii = tree.query(src, k=cfg["k"], distance_upper_bound=cap)
        for t in range(cfg["k"]):
            j = int(ii[t])
            if j >= len(pts):
                break
            if clear(src, pts[j]):
                return pts[j], float(dd[t])
        return None, None

    cap = cfg["cap_km"] * 1000.0
    out, tally = [], {"mesh": 0, "skeleton node": 0, "skeleton edge": 0, "none": 0}
    ins_ok = 0
    D = cfg["coord_dp"]
    for i in range(len(seeds)):
        src = np.array([SX[i], SY[i]])
        tgt, dist, how = None, None, None
        t1, d1 = try_tree(src, mesh, mtree, cap)
        if t1 is not None:
            tgt, dist, how = t1, d1, "mesh"
        else:
            t2, d2 = try_tree(src, sv, stree, cap)
            if t2 is not None:
                tgt, dist, how = t2, d2, "skeleton node"
            else:
                # NEAREST CLEAR, not clearance of the nearest: the closest chain is often
                # the one behind the headland. Take every chain within the cap, foot the
                # perpendicular on each, and walk them in order of distance.
                p = Point(*src)
                cands = []
                for k_ in etree.query(p.buffer(cap), predicate="intersects"):
                    ln = etree.geometries[k_]
                    q = ln.interpolate(ln.project(p))
                    cands.append((p.distance(q), q.x, q.y))
                for dq, qx, qy in sorted(cands):
                    if clear(src, (qx, qy)):
                        tgt, dist, how = np.array([qx, qy]), dq, "skeleton edge"
                        break
        tally[how or "none"] += 1
        ins_ok += bool(insc[i]) and how is not None
        r = seeds.iloc[i]
        a = to43.transform(*src)
        f = {"type": "Feature",
             "properties": {"node_id": r.node_id, "reached": how or "none",
                            "m": None if dist is None else round(dist),
                            "in_scope": bool(r.in_scope)}}
        if tgt is None:
            f["geometry"] = {"type": "Point", "coordinates": [round(a[0], D), round(a[1], D)]}
        else:
            b = to43.transform(*tgt)
            f["geometry"] = {"type": "LineString", "coordinates": [
                [round(a[0], D), round(a[1], D)], [round(b[0], D), round(b[1], D)]]}
        # EVERY SEED GETS A POINT, not only the failures. Drawing just the sight-line
        # left the seed itself invisible — Stephen could see lines leaving something he
        # could not see. 2,246 seeds is roughly one per river mouth, four in the whole
        # Medway and Swale, so a line with no origin marker is hard to read at any zoom.
        out.append(f)
        if tgt is not None:
            out.append({"type": "Feature",
                        "geometry": {"type": "Point",
                                     "coordinates": [round(a[0], D), round(a[1], D)]},
                        "properties": {**f["properties"], "marker": "seed"}})
        else:
            f["properties"]["marker"] = "seed"
        if i % 250 == 0:
            print(f"    {i:,}/{len(seeds):,}", end="\r")
    print()
    n = len(seeds)
    for k_, v in tally.items():
        print(f"  {k_:>15}: {v:>6,}  ({100*v/n:5.1f}%)")
    ok = n - tally["none"]
    print(f"  REACHED SOMETHING: {ok:,} of {n:,} ({100*ok/n:.1f}%)")
    # COUNT SEEDS, NOT FEATURES. A seed that reaches something writes two features (the
    # sight-line and its own dot) and one that fails writes one, so tallying `out` scores
    # every success twice: it read 918 of 933 (98.4%) where the truth is 459 of 474
    # (96.8%). The overall figure above was always right because `tally` is per seed.
    n_ins = int(insc.sum())
    print(f"  in scope: {ins_ok:,} of {n_ins:,} ({100*ins_ok/max(n_ins,1):.1f}%)")

    props = {
        "generation": generation(),
        "what": "For each seed node, the first of three targets it can reach by a straight "
                "line that does not cross land: a sea-network node, then a skeleton "
                "chain end, then the foot of a perpendicular on a skeleton edge.",
        "why_seeds": "sea_entry_node is unsound — of 12,105 distinct entry nodes only 2,204 "
                     "are seeds and 576 are terminus=inland. is_seed is the flag used here.",
        "land_test": "exact Shapely; OS Boundary-Line alone over GB, the 232 m EMODnet mask "
                     "beyond it, first 250 m ignored because a seed sits at high water",
        "skeleton_node": "a chain END - a medial-axis terminus or junction, not a shape "
                         "point on a polyline",
        "cap_km": cfg["cap_km"], "seeds": n, "by_target": tally,
        "reached": ok, "reached_pct": round(100 * ok / n, 1),
        "in_scope": n_ins, "in_scope_reached": ins_ok,
        "in_scope_pct": round(100 * ins_ok / max(n_ins, 1), 1),
        "use_constraint": "DO NOT USE FOR NAVIGATION",
    }
    Path(cfg["out"]).write_text(json.dumps(
        {"type": "FeatureCollection", "properties": props, "features": out},
        separators=(",", ":")))
    Path(cfg["summary"]).write_text(json.dumps(props, indent=1))
    print(f"wrote {cfg['out']}")


if __name__ == "__main__":
    main()
