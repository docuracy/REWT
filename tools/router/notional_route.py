#!/usr/bin/env python3
"""A notional sailing route round Britain, and a curve from every river outlet out to it.

    .venv/bin/python tools/router/notional_route.py

No hull, no season, no date: geometry, depth and what can be seen from where, as docs/routing.md says.

THE SURFACE (500 m cells, British National Grid)
  land      Boundary-Line's country polygons (to the high water line), plus anything above 0 m more than 5 km
            from them (Ireland, the Isle of Man, France)
  deep      the sea is at least `sea.clearance_m` deep (EMODnet, conf/params.yml): a margin against the grid
  sighted   some land can be seen from the cell. Land of height h is seen to 12 km + 3.7945 sqrt(h) km: the
            observer's term is a 10 m masthead and the land's term is the horizon constant of docs/routing.md
  The route may use only cells that are deep and sighted.

THE ROUTE is the cheapest closed loop that winds once round Britain, found as a shortest path from a start
cell to the same cell on a second layer, the layers being swapped each time the path crosses a cut ray out to
sea. A cell costs 1, plus a penalty near land (`NEAR_LAND`), times a penalty for shallow water as in params.yml.

THE CONNECTORS run from each outlet to the route over every cell that is not land. They are priced to keep
away from land, so they take the middle of an estuary and leave it by the widest water.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
import shapely
import yaml
from rasterio import features
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from skimage.graph import MCP_Geometric

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
TIF = ROOT / "data/interim/route/emodnet_bng500.tif"
OUT = ROOT / "docs/viewer/route.geojson"
CELL = 500.0
X0, Y1 = -60000.0, 1170000.0
OBSERVER_TERM_KM = 12.0                 # docs/_data/routing.yml: a 10 m masthead
HORIZON_KM_PER_SQRT_M = 3.7945
NEAR_LAND = 6.0                         # a cell right against land costs 1 + this
NEAR_SCALE_KM = 3.0
FAR_KM = 12.0                           # beyond this the cost of being out to sea grows with the square of the distance
CUT_N = 340000.0                        # the cut ray runs east from E_CUT along this northing
E_CUT = 520000.0                        # inland in Norfolk: the ray must start on land, or a loop can go round its end
GRID = Path(ROOT / "data/raw/os_boundary_line/extracted/Data/bdline_gb.gpkg")


def cell(e, n):
    return int((Y1 - n) // CELL), int((e - X0) // CELL)


def centre(r, c):
    return X0 + (c + 0.5) * CELL, Y1 - (r + 0.5) * CELL


def surface():
    import geopandas as gpd
    with rasterio.open(TIF) as src:
        z = src.read(1).astype("float32"); H, W = z.shape; tr = src.transform
    nodata = z == -9999
    bl = gpd.read_file(GRID, layer="country_region")
    land_bl = features.rasterize(((g, 1) for g in bl.geometry), out_shape=(H, W), transform=tr, dtype="uint8").astype(bool)
    far = ndi.distance_transform_edt(~land_bl) * CELL > 5000
    land = land_bl | ((z > 0) & far & ~nodata)
    clearance = yaml.safe_load((ROOT / "conf/params.yml").read_text())["sea"]["clearance_m"]
    deep_ref = yaml.safe_load((ROOT / "conf/params.yml").read_text())["sea"]["deep_reference_m"]
    d_km = ndi.distance_transform_edt(~land) * CELL / 1000.0           # distance to land, km
    d_gb = ndi.distance_transform_edt(~land_bl) * CELL / 1000.0        # distance to Britain, km
    h = np.where(land_bl, np.maximum(z, 0), 0)                          # Britain's land only: the route keeps Britain in view
    sighted = np.zeros((H, W), bool)
    for lo in (0.5, 5, 20, 50, 100, 200, 400, 800, 1400):
        mask = land_bl & (h >= lo)
        if mask.any():
            sighted |= ndi.distance_transform_edt(~mask) * CELL / 1000.0 <= OBSERVER_TERM_KM + HORIZON_KM_PER_SQRT_M * np.sqrt(lo)
    deep = (~land) & (~nodata) & (z <= -clearance)
    return dict(z=z, nodata=nodata, land=land, d_km=d_km, d_gb=d_gb, sighted=sighted, deep=deep, clearance=clearance,
                deep_ref=deep_ref, H=H, W=W)


def loop(S):
    H, W = S["H"], S["W"]
    ok = S["deep"] & S["sighted"]
    depth = np.maximum(-S["z"], S["clearance"])
    cost = (1.0 + NEAR_LAND * np.exp(-S["d_km"] / NEAR_SCALE_KM) + (S["d_gb"] / FAR_KM) ** 2) * np.clip(S["deep_ref"] / depth, 1.0, 10.0)
    cost = np.where(ok, cost, np.inf)
    idx = -np.ones((H, W), int); idx[ok] = np.arange(ok.sum()); n = int(ok.sum())
    r_cut, c_cut = cell(E_CUT, CUT_N)
    rows, cols, w = [], [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = ok[max(0, -dr):H - max(0, dr), max(0, -dc):W - max(0, dc)]
        sl_a = (slice(max(0, -dr), H - max(0, dr)), slice(max(0, -dc), W - max(0, dc)))
        sl_b = (slice(max(0, dr), H - max(0, -dr) if dr < 0 else H), slice(max(0, dc), W - max(0, -dc) if dc < 0 else W))
        # simpler and explicit: pairs (r, c) -> (r+dr, c+dc)
        r = np.arange(H)[:, None] * np.ones((1, W), int); c = np.ones((H, 1), int) * np.arange(W)[None, :]
        r2, c2 = r + dr, c + dc
        v = (r2 >= 0) & (r2 < H) & (c2 >= 0) & (c2 < W)
        r, c, r2, c2 = r[v], c[v], r2[v], c2[v]
        both = ok[r, c] & ok[r2, c2]
        r, c, r2, c2 = r[both], c[both], r2[both], c2[both]
        step = np.hypot(dr, dc) * (cost[r, c] + cost[r2, c2]) / 2.0
        cross = (c >= c_cut) & (c2 >= c_cut) & (np.minimum(r, r2) == r_cut) & (np.maximum(r, r2) == r_cut + 1)
        rows.append(idx[r, c]); cols.append(idx[r2, c2]); w.append((step, cross))
    # two layers; crossing the cut swaps layer
    I, J, Wt, X = [], [], [], []
    for (ri, ci), (step, cross) in zip(zip(rows, cols), w):
        for lay in (0, 1):
            tgt = np.where(cross, 1 - lay, lay)
            I.append(ri + lay * n); J.append(ci + tgt * n); Wt.append(step)
            I.append(ci + tgt * n); J.append(ri + lay * n); Wt.append(step)
    g = coo_matrix((np.concatenate(Wt), (np.concatenate(I), np.concatenate(J))), shape=(2 * n, 2 * n)).tocsr()
    row = idx[r_cut + 1, c_cut:]
    start = int(row[row >= 0][0])                          # the first sea cell on the south side of the cut
    assert start >= 0, "the start cell is not on the surface"
    dist, pred = dijkstra(g, directed=True, indices=start, return_predecessors=True)
    end = start + n
    assert np.isfinite(dist[end]), "no loop winds once round Britain on this surface"
    path = [end]
    while path[-1] != start:
        path.append(pred[path[-1]])
    cells = np.argwhere(ok)
    pts = [centre(*cells[p % n]) for p in path[::-1]]
    return pts, float(dist[end])


def chaikin(pts, k=2):
    p = np.asarray(pts, float)
    for _ in range(k):
        q = 0.75 * p[:-1] + 0.25 * p[1:]; r = 0.25 * p[:-1] + 0.75 * p[1:]
        p = np.vstack([p[:1], np.column_stack([q.ravel(), r.ravel()]).reshape(-1, 2) if False else np.stack([q, r], 1).reshape(-1, 2), p[-1:]])
    return p


def connectors(S, route_pts, outlets):
    H, W = S["H"], S["W"]
    land = S["land"]
    cost = np.where(land | S["nodata"], np.inf, 1.0 + 30.0 * np.exp(-S["d_km"] / 1.5))
    mcp = MCP_Geometric(cost, fully_connected=True)
    starts = sorted({cell(*p) for p in route_pts})
    mcp.find_costs(starts)
    nearest = ndi.distance_transform_edt(~np.isfinite(cost), return_indices=True)[1]   # nearest passable cell
    out = []
    for name, e, n in outlets:
        r, c = cell(e, n)
        if not (0 <= r < H and 0 <= c < W):
            continue
        if not np.isfinite(cost[r, c]):
            r, c = int(nearest[0][r, c]), int(nearest[1][r, c])
        try:
            tb = mcp.traceback((r, c))
        except Exception:
            continue
        pts = [centre(*p) for p in tb]
        pts = [(e, n)] + pts
        out.append((name, pts))
    return out


def main():
    S = surface()
    print("sea cells:", int((~S["land"] & ~S["nodata"]).sum()), "deep and sighted:", int((S["deep"] & S["sighted"]).sum()))
    pts, c = loop(S)
    print("route: %d cells, cost %.0f" % (len(pts), c))
    from pyproj import Transformer
    T = Transformer.from_crs(27700, 4326, always_xy=True)
    sm = chaikin(pts, 2)
    line = shapely.simplify(shapely.LineString(sm), 150.0)
    import geopandas as gpd
    N = gpd.read_file(ROOT / "data/interim/precanal/release/rewt-c1550-open-flowmodel.gpkg", layer="nodes")
    N = N[N.outlet.astype(bool)]
    outl = [(str(r.node_id), r.geometry.x, r.geometry.y) for r in N.itertuples()]
    cons = connectors(S, pts, outl)
    feats = [{"type": "Feature", "properties": {"kind": "route", "km": round(line.length / 1000)},
              "geometry": {"type": "LineString", "coordinates": [[round(x, 5), round(y, 5)] for x, y in zip(*T.transform(*zip(*line.coords)))]}}]
    L = []
    for name, p in cons:
        ln = shapely.simplify(shapely.LineString(chaikin(p, 1) if len(p) > 2 else p), 150.0)
        L.append(ln.length / 1000)
        feats.append({"type": "Feature", "properties": {"kind": "connector", "km": round(ln.length / 1000, 1)},
                      "geometry": {"type": "LineString", "coordinates": [[round(x, 5), round(y, 5)] for x, y in zip(*T.transform(*zip(*ln.coords)))]}})
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    print("connectors: %d of %d outlets, median %.1f km, max %.1f km; route %.0f km; file %.0f kB"
          % (len(cons), len(outl), np.median(L), max(L), line.length / 1000, OUT.stat().st_size / 1000))


if __name__ == "__main__":
    main()
