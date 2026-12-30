#!/usr/bin/env python3
"""The sea network: the loop round Britain, and one shared tree of channels from the river outlets out to it.

    .venv/bin/python tools/router/sea_network.py            (--rebuild recomputes the cached masks and loop)

Replaces the independent outlet-to-loop curves of notional_route.py, which crossed land because Boundary-Line
counts tidal rivers as land and most outlets sit up them. The loop itself is still notional_route's.

WATER
  land      Boundary-Line's country polygons MINUS OS Open Map Local `tidal_water` ("strict land"). Tidal water
            is cut where a bridge crosses it, so gaps in it up to 40 m across are closed first: a bridge is not land
  coarse    a 100 m cell (the grid of data/interim/sea_depth.tif) that strict land does not touch
  fine      a 10 m cell that strict land does not touch, inside tidal water, in a coarse cell that is not water:
            the tidal rivers and the narrow mouths, and nowhere else
  A cell is all water or it is not a cell, so a step between two cells cannot cross land.

COST of a step is its length times clip(deep_reference_m / depth, 1, 10); water shallower than clearance_m,
drying, or unsurveyed is passable at `SHALLOW` times. Water a route already uses costs `DISCOUNT` times as much.

ATTACHMENT  an outlet on a water cell joined to the loop is ON WATER; within sea.max_coast_m of one it is NEAR;
within sea.snap_radius_km it is SNAPPED and flagged (kind "snap" in the output, and listed); otherwise it is
UNATTACHED and listed. No straight line is drawn silently.

SHARING  outlets are ordered along the loop and routed in rounds, every 32nd first, then every 16th, and so on;
each round sees the water used by the rounds before it at a discount, so later outlets join earlier channels.
One last pass over the finished surface routes every outlet on a single tree, which is what is drawn.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
DEPTH = ROOT / "data/interim/sea_depth.tif"
BDLINE = ROOT / "data/raw/os_boundary_line/extracted/Data/bdline_gb.gpkg"
OML = ROOT / "data/raw/os_open_map_local/extracted/Data/opmplc_gb.gpkg"
NODES = ROOT / "data/interim/precanal/release/rewt-c1550-open-flowmodel.gpkg"
WORK = ROOT / "data/interim/route"
OUT = ROOT / "docs/viewer/route.geojson"
UNATTACHED = WORK / "unattached.json"

K = 10                       # fine cells per coarse cell side: 10 m in a 100 m grid
TILE = 500                   # coarse cells per tile side when the masks are built
BRIDGE_M = 20.0              # Open Map Local cuts tidal water where a bridge crosses it (16 m at Dartford); gaps to 40 m are closed
PIECE_M = 5000.0             # strict land is kept in pieces this size, so a check against it is quick
N_MAX = 720000.0             # no outlet lies north of 652 km; the grid stops here
SHALLOW = 20.0               # cost multiple of water outside the sailing zone
DISCOUNT = 0.5               # cost multiple of water a route already uses
ROUND_BITS = 5               # the first round routes every 2**ROUND_BITS-th outlet along the loop
FAR_LAND_M = 5000.0          # ground above datum further than this from Britain is other land (Man, Ireland)
SIMPLIFY_M = (120.0, 60.0, 25.0)


# ---------------------------------------------------------------------------------------------------------
# The graph. Pure arrays, so tests/test_sea_network.py can drive it with a synthetic raster.
# ---------------------------------------------------------------------------------------------------------

class Net:
    """Water cells as nodes: coarse cells first, then fine ones."""

    def __init__(self, x, y, depth, n_coarse, indptr, indices, length, idx_coarse, fine_keys, geom):
        self.x, self.y, self.depth, self.n_coarse = x, y, depth, n_coarse
        self.n = len(x)
        self.indptr, self.indices, self.length = indptr, indices, length
        self.rows = np.repeat(np.arange(self.n, dtype=np.int32), np.diff(indptr))
        self.idx_coarse, self.fine_keys = idx_coarse, fine_keys
        self.x0, self.y1, self.cell, self.k = geom

    def graph(self, cost):
        """Each step costs its length times the mean cost of its two cells."""
        data = self.length * (cost[self.rows] + cost[self.indices]) * 0.5
        return csr_matrix((data, self.indices, self.indptr), shape=(self.n, self.n))

    def node_at(self, e, n):
        """The node whose cell holds each point, or -1."""
        e, n = np.asarray(e, float), np.asarray(n, float)
        H, W = self.idx_coarse.shape
        f = self.cell / self.k
        fr, fc = np.floor((self.y1 - n) / f).astype(np.int64), np.floor((e - self.x0) / f).astype(np.int64)
        out = -np.ones(len(e), np.int64)
        ok = (fr >= 0) & (fr < H * self.k) & (fc >= 0) & (fc < W * self.k)
        out[ok] = self.idx_coarse[fr[ok] // self.k, fc[ok] // self.k]
        if len(self.fine_keys):
            key = fr * (W * self.k) + fc
            pos = np.clip(np.searchsorted(self.fine_keys, key), 0, len(self.fine_keys) - 1)
            hit = ok & (self.fine_keys[pos] == key)
            out[hit] = self.n_coarse + pos[hit]
        return out


def build_net(coarse_water, depth, x0, y1, cell, fine_rc=None, k=K, knight=True):
    """coarse_water: bool (H, W). depth: metres below datum, positive down, NaN unknown. fine_rc: (rows, cols) of
    fine water cells in the grid k times as fine, none of them inside a coarse water cell."""
    H, W = coarse_water.shape
    idx = -np.ones((H, W), np.int32)
    nC = int(coarse_water.sum())
    idx[coarse_water] = np.arange(nC, dtype=np.int32)
    P = np.pad(idx, 2, constant_values=-1)

    def view(dr, dc):
        return P[2 + dr:2 + dr + H, 2 + dc:2 + dc + W]

    I, J, L = [], [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        b = view(dr, dc)
        m = (idx >= 0) & (b >= 0)
        I.append(idx[m]); J.append(b[m]); L.append(np.full(int(m.sum()), np.hypot(dr, dc) * cell, np.float32))
    if knight:      # a knight's move crosses two other cells, and both must be water
        for (dr, dc), mids in (((1, 2), ((0, 1), (1, 1))), ((2, 1), ((1, 0), (1, 1))),
                               ((1, -2), ((0, -1), (1, -1))), ((2, -1), ((1, 0), (1, -1)))):
            b = view(dr, dc)
            m = (idx >= 0) & (b >= 0) & (view(*mids[0]) >= 0) & (view(*mids[1]) >= 0)
            I.append(idx[m]); J.append(b[m]); L.append(np.full(int(m.sum()), np.hypot(dr, dc) * cell, np.float32))
    rc = np.argwhere(coarse_water)
    x = x0 + (rc[:, 1] + 0.5) * cell
    y = y1 - (rc[:, 0] + 0.5) * cell
    d = depth[coarse_water].astype(np.float32)
    keys = np.zeros(0, np.int64)
    if fine_rc is not None and len(fine_rc[0]):
        f = cell / k
        FW = W * k
        fr, fc = np.asarray(fine_rc[0], np.int64), np.asarray(fine_rc[1], np.int64)
        assert not coarse_water[fr // k, fc // k].any(), "a fine cell lies inside a coarse water cell"
        order = np.argsort(fr * FW + fc)
        fr, fc = fr[order], fc[order]
        keys = fr * FW + fc
        nF = len(keys)
        fid = (nC + np.arange(nF)).astype(np.int32)
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            r2, c2 = fr + dr, fc + dc
            ok = (r2 < H * k) & (c2 >= 0) & (c2 < FW)
            pos = np.clip(np.searchsorted(keys, r2 * FW + c2), 0, nF - 1)
            ok &= keys[pos] == r2 * FW + c2
            I.append(fid[ok]); J.append(fid[pos[ok]]); L.append(np.full(int(ok.sum()), np.hypot(dr, dc) * f, np.float32))
        fx, fy = x0 + (fc + 0.5) * f, y1 - (fr + 0.5) * f
        pa, pb = [], []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                r2, c2 = fr + dr, fc + dc
                ok = (r2 >= 0) & (r2 < H * k) & (c2 >= 0) & (c2 < FW)
                cn = np.where(ok, idx[np.clip(r2, 0, H * k - 1) // k, np.clip(c2, 0, FW - 1) // k], -1)
                ok = cn >= 0
                pa.append(fid[ok]); pb.append(cn[ok])
        pa, pb = np.concatenate(pa).astype(np.int64), np.concatenate(pb).astype(np.int64)
        pair = np.unique(pa * (nC + nF + 1) + pb)
        pa, pb = (pair // (nC + nF + 1)).astype(np.int32), (pair % (nC + nF + 1)).astype(np.int32)
        I.append(pa); J.append(pb)
        L.append(np.hypot(fx[pa - nC] - x[pb], fy[pa - nC] - y[pb]).astype(np.float32))
        x, y = np.concatenate([x, fx]), np.concatenate([y, fy])
        d = np.concatenate([d, depth[fr // k, fc // k].astype(np.float32)])
    n = len(x)
    I, J, L = np.concatenate(I), np.concatenate(J), np.concatenate(L)
    g = coo_matrix((np.concatenate([L, L]), (np.concatenate([I, J]), np.concatenate([J, I]))), shape=(n, n)).tocsr()
    del I, J, L
    return Net(x, y, d, nC, g.indptr, g.indices, g.data.astype(np.float32), idx, keys, (x0, y1, cell, k))


def base_cost(depth, clearance, deep_ref, shallow=SHALLOW):
    """Deep water costs 1, water of exactly `clearance` costs up to 10, anything shallower or unknown `shallow`."""
    with np.errstate(divide="ignore", invalid="ignore"):
        c = np.clip(deep_ref / np.maximum(depth, clearance), 1.0, 10.0)
    return np.where(np.isfinite(depth) & (depth >= clearance), c, shallow).astype(np.float64)


def forest(net, cost, sources):
    """Cheapest way from every cell to any source: (cost, next cell towards the source or negative)."""
    d, pred, _ = dijkstra(net.graph(cost), directed=True, indices=sources, min_only=True, return_predecessors=True)
    return d, pred


def trace(pred, u):
    p = [int(u)]
    while pred[p[-1]] >= 0:
        p.append(int(pred[p[-1]]))
    return p


def path_m(net, p):
    p = np.asarray(p)
    return float(np.hypot(np.diff(net.x[p]), np.diff(net.y[p])).sum())


def attach(net, connected, e, n, max_coast_m, snap_m):
    """Per outlet: (node or -1, class, metres to that node's cell). Classes: water, near, snapped, unattached."""
    e, n = np.asarray(e, float), np.asarray(n, float)
    at = net.node_at(e, n)
    on = (at >= 0) & connected[np.clip(at, 0, None)]
    cand = np.flatnonzero(connected)
    tree = cKDTree(np.column_stack([net.x[cand], net.y[cand]]))
    dist, j = tree.query(np.column_stack([e, n]))
    node = np.where(on, at, cand[j])
    metres = np.where(on, 0.0, dist)
    klass = np.where(on, "water", np.where(dist <= max_coast_m, "near", np.where(dist <= snap_m, "snapped", "unattached")))
    node = np.where(klass == "unattached", -1, node)
    return node, klass, metres


def shared_forest(net, cost, sources, entries, order_key, discount=DISCOUNT, bits=ROUND_BITS, say=None):
    """Route the entry cells in rounds, each seeing earlier rounds' water at `discount`; then once more together.

    Returns (pred of the final tree, mouths through each node, used mask). `entries` may repeat a node: two
    outlets entering at one cell count twice."""
    entries = np.asarray(entries)
    uniq = np.unique(entries)
    key = {int(u): order_key[int(u)] for u in uniq}
    ranked = sorted((int(u) for u in uniq), key=lambda u: (key[u], u))
    rounds = [[] for _ in range(bits + 1)]
    for i, u in enumerate(ranked):
        tz = bits if i == 0 else min(bits, (i & -i).bit_length() - 1)
        rounds[bits - tz].append(u)
    used = np.zeros(net.n, bool)
    for k, batch in enumerate(rounds):
        if not batch:
            continue
        _, pred = forest(net, np.where(used, cost * discount, cost), sources)
        for u in batch:
            used[trace(pred, u)] = True
        if say:
            say("round %d: %d entries routed, %d cells in use" % (k, len(batch), int(used.sum())))
    _, pred = forest(net, np.where(used, cost * discount, cost), sources)
    mouths = np.zeros(net.n, np.int32)
    for u in entries:
        mouths[trace(pred, u)] += 1
    return pred, mouths, used


def union_m(net, pred, mouths):
    u = np.flatnonzero((mouths > 0) & (pred >= 0))
    return float(np.hypot(net.x[u] - net.x[pred[u]], net.y[u] - net.y[pred[u]]).sum())


def chains(pred, mouths, entries):
    """The tree cut at its junctions, its entry cells and the loop: [(nodes from the outlet side out, mouths)]."""
    live = np.flatnonzero((mouths > 0) & (pred >= 0))
    kids = np.zeros(len(mouths), np.int32)
    np.add.at(kids, pred[live], 1)
    brk = kids >= 2
    brk[np.asarray(entries)] = True
    out = []
    for u in np.flatnonzero(brk & (mouths > 0) & (pred >= 0)):
        p = [int(u)]
        v = int(pred[u])
        while True:
            p.append(v)
            if brk[v] or pred[v] < 0:
                break
            v = int(pred[v])
        out.append((p, int(mouths[u])))
    return out


def tidy(line, over_land_m, tolerances=SIMPLIFY_M):
    """The most simplified version of a line that is no more over land than the line itself. No smoothing."""
    base = over_land_m(line)
    for tol in tolerances:
        s = shapely.simplify(line, tol)
        if over_land_m(s) <= base + 1e-6:
            return s
    return line


# ---------------------------------------------------------------------------------------------------------
# The data: masks from Boundary-Line and Open Map Local, built in tiles and cached.
# ---------------------------------------------------------------------------------------------------------

_G = {}


def _polys(geoms):
    g = shapely.get_parts(shapely.make_valid(np.asarray(geoms, dtype=object)))
    g = shapely.get_parts(g)
    return g[(shapely.get_type_id(g) == 3) & ~shapely.is_empty(g)]


def _tile(job):
    from rasterio import features
    from rasterio.transform import from_origin
    r0, c0, h, w = job
    x0, y1, cell = _G["x0"], _G["y1"], _G["cell"]
    bx = (x0 + c0 * cell, y1 - (r0 + h) * cell, x0 + (c0 + w) * cell, y1 - r0 * cell)
    box = shapely.box(*bx)
    land = _polys(shapely.clip_by_rect(_G["bl"][_G["bl_tree"].query(box)], *bx))
    if not len(land):
        return job, None, None, []
    tw = _polys(shapely.clip_by_rect(_G["tw"][_G["tw_tree"].query(box)], *bx))
    land_u = shapely.union_all(land)
    tw_u = None
    if len(tw):         # grown and shrunk again: closes the gaps cut for bridges, up to twice BRIDGE_M across
        tw_u = shapely.union_all(tw)
        tw_u = shapely.union(tw_u, shapely.buffer(shapely.buffer(tw_u, BRIDGE_M, quad_segs=2), -BRIDGE_M, quad_segs=2))
    strict = shapely.difference(land_u, tw_u) if tw_u is not None else land_u
    strict = _polys([strict])
    if not len(strict):
        return job, None, None, []
    f = cell / K
    tr = from_origin(bx[0], bx[3], f, f)
    st = features.rasterize(((g, 1) for g in strict), out_shape=(h * K, w * K), transform=tr, dtype="uint8",
                            all_touched=True).astype(bool)
    water = ~st.reshape(h, K, w, K).any(axis=(1, 3))
    fine = None
    if tw_u is not None:
        twr = features.rasterize([(tw_u, 1)], out_shape=(h * K, w * K), transform=tr, dtype="uint8",
                                 all_touched=True).astype(bool)
        ok = twr & ~st & ~np.repeat(np.repeat(water, K, 0), K, 1)
        fr, fc = np.nonzero(ok)
        fine = ((fr + r0 * K).astype(np.int32), (fc + c0 * K).astype(np.int32))
    pieces = []
    su = shapely.union_all(strict)
    for px in np.arange(bx[0], bx[2], PIECE_M):
        for py in np.arange(bx[1], bx[3], PIECE_M):
            pieces.extend(_polys([shapely.clip_by_rect(su, px, py, px + PIECE_M, py + PIECE_M)]))
    return job, water, fine, [shapely.to_wkb(p) for p in pieces]


def masks(x0, y1, cell, H, W, rebuild=False):
    """(coarse water, fine rows, fine cols, strict land pieces), from the cache when it is there."""
    import multiprocessing as mp
    import pyogrio
    cache, cache_p = WORK / "sea_network_masks.npz", WORK / "sea_network_land.npy"
    if cache.exists() and cache_p.exists() and not rebuild:
        z = np.load(cache)
        if tuple(z["grid"]) == (x0, y1, cell, H, W, K, BRIDGE_M):
            return z["water"], z["fr"], z["fc"], shapely.from_wkb(np.load(cache_p, allow_pickle=True))
    bbox = (x0, y1 - H * cell, x0 + W * cell, y1)
    bl = pyogrio.read_dataframe(BDLINE, layer="country_region", bbox=bbox)
    tw = pyogrio.read_dataframe(OML, layer="tidal_water", bbox=bbox)
    _G.update(x0=x0, y1=y1, cell=cell, bl=shapely.get_parts(bl.geometry.values), tw=shapely.get_parts(tw.geometry.values))
    _G["bl_tree"], _G["tw_tree"] = shapely.STRtree(_G["bl"]), shapely.STRtree(_G["tw"])
    jobs = [(r, c, min(TILE, H - r), min(TILE, W - c)) for r in range(0, H, TILE) for c in range(0, W, TILE)]
    water = np.ones((H, W), bool)
    FR, FC, pieces = [], [], []
    with mp.get_context("fork").Pool(8) as pool:
        for (r0, c0, h, w), wt, fine, pcs in pool.imap_unordered(_tile, jobs):
            if wt is not None:
                water[r0:r0 + h, c0:c0 + w] = wt
            if fine is not None:
                FR.append(fine[0]); FC.append(fine[1])
            pieces.extend(pcs)
    fr = np.concatenate(FR) if FR else np.zeros(0, np.int32)
    fc = np.concatenate(FC) if FC else np.zeros(0, np.int32)
    np.savez_compressed(cache, water=water, fr=fr, fc=fc, grid=np.array([x0, y1, cell, H, W, K, BRIDGE_M], float))
    np.save(cache_p, np.array(pieces, dtype=object), allow_pickle=True)
    return water, fr, fc, shapely.from_wkb(np.array(pieces, dtype=object))


def the_loop(rebuild=False):
    """notional_route's loop, as cell centres in order (cached: it takes a few minutes)."""
    cache = WORK / "sea_network_loop.npy"
    if cache.exists() and not rebuild:
        return np.load(cache)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import notional_route as nr
    pts, _ = nr.loop(nr.surface())
    pts = np.asarray(pts, float)
    np.save(cache, pts)
    return pts


def main():
    import geopandas as gpd
    import rasterio
    import yaml
    from pyproj import Transformer
    from rasterio import features
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import notional_route as nr

    rebuild = "--rebuild" in sys.argv
    t0 = time.time()

    def say(msg):
        print("[%4.0fs] %s" % (time.time() - t0, msg), flush=True)

    sea = yaml.safe_load((ROOT / "conf/params.yml").read_text())["sea"]
    clearance, deep_ref = float(sea["clearance_m"]), float(sea["deep_reference_m"])
    max_coast, snap_m, trunk_share = float(sea["max_coast_m"]), float(sea["snap_radius_km"]) * 1000.0, float(sea["trunk_share"])

    with rasterio.open(DEPTH) as ds:
        cell = float(ds.transform.a)
        x0, top = float(ds.transform.c), float(ds.transform.f)
        skip = int(round((top - N_MAX) / cell))
        elev = ds.read(1, window=rasterio.windows.Window(0, skip, ds.width, ds.height - skip))
    y1 = top - skip * cell
    H, W = elev.shape
    tr = rasterio.transform.from_origin(x0, y1, cell, cell)
    say("grid %d x %d at %.0f m, fine cells %.0f m" % (H, W, cell, cell / K))

    water, fr, fc, pieces = masks(x0, y1, cell, H, W, rebuild)
    say("masks: %d coarse water cells, %d fine cells, %d pieces of strict land" % (water.sum(), len(fr), len(pieces)))
    land_tree = shapely.STRtree(pieces)

    def over_land_m(line):
        hit = land_tree.query(line, predicate="intersects")
        return float(shapely.length(shapely.intersection(line, pieces[hit])).sum()) if len(hit) else 0.0

    pts = the_loop(rebuild)
    ring = shapely.Polygon(pts)
    inside = features.rasterize([(ring, 1)], out_shape=(H, W), transform=tr, dtype="uint8", all_touched=True).astype(bool)
    # ground above datum far from Britain is somebody else's land, as in notional_route
    other = (elev > 0) & (ndi.distance_transform_edt(water) * cell > FAR_LAND_M)
    water &= inside & ~other
    keep = inside[fr // K, fc // K]
    fr, fc = fr[keep], fc[keep]
    net = build_net(water, -elev, x0, y1, cell, (fr, fc), K)
    del elev, inside, other
    say("graph: %d nodes (%d fine), %d steps" % (net.n, net.n - net.n_coarse, len(net.indices) // 2))

    loop_line = shapely.LineString(pts)
    step = shapely.line_interpolate_point(loop_line, np.arange(0, loop_line.length, cell / 2))
    src = net.node_at(shapely.get_x(step), shapely.get_y(step))
    src = src[src >= 0]
    _, first = np.unique(src, return_index=True)
    sources = src[np.sort(first)]                      # in order along the loop
    cost = base_cost(net.depth, clearance, deep_ref)
    d0, pred0, src0 = dijkstra(net.graph(cost), directed=True, indices=sources, min_only=True, return_predecessors=True)
    connected = np.isfinite(d0)
    say("loop: %d source cells; %d of %d nodes joined to it" % (len(sources), connected.sum(), net.n))

    N = gpd.read_file(NODES, layer="nodes")
    N = N[N.outlet.astype(bool)]
    ids = N.node_id.astype(str).to_numpy()
    e, n = N.geometry.x.to_numpy(), N.geometry.y.to_numpy()
    node, klass, metres = attach(net, connected, e, n, max_coast, snap_m)
    got = node >= 0
    counts = {k: int((klass == k).sum()) for k in ("water", "near", "snapped", "unattached")}
    say("outlets %d: on water %d, within %.0f m %d, snapped %d, unattached %d"
        % (len(ids), counts["water"], max_coast, counts["near"], counts["snapped"], counts["unattached"]))

    independent = sum(path_m(net, trace(pred0, u)) for u in node[got])
    m0 = np.zeros(net.n, np.int32)
    for u in node[got]:
        m0[trace(pred0, u)] += 1
    free_union = union_m(net, pred0, m0)
    rank = np.full(net.n + 1, -1, np.int64)
    rank[sources] = np.arange(len(sources))
    order_key = rank[src0]
    pred, mouths, _ = shared_forest(net, cost, sources, node[got], order_key, say=say)
    union = union_m(net, pred, mouths)
    say("length: independent %.0f km; one undiscounted tree %.0f km; shared tree %.0f km"
        % (independent / 1e3, free_union / 1e3, union / 1e3))

    # the loop as notional_route draws it
    route = shapely.simplify(shapely.LineString(nr.chaikin(pts, 2)), 150.0)
    trunk_at = max(2, int(np.ceil(trunk_share * int(got.sum()))))
    lines = []
    raw_over = 0.0
    for p, m in chains(pred, mouths, node[got]):
        xy = np.column_stack([net.x[p], net.y[p]])
        if pred[p[-1]] < 0:                            # ends on the loop: close the gap to the drawn line
            q = shapely.line_interpolate_point(route, shapely.line_locate_point(route, shapely.Point(xy[-1])))
            xy = np.vstack([xy, [q.x, q.y]])
        raw = shapely.LineString(xy)
        raw_over += over_land_m(raw)
        lines.append((tidy(raw, over_land_m), m))
    over = sum(over_land_m(g) for g, _ in lines)
    total = sum(g.length for g, _ in lines)
    live = np.flatnonzero((mouths > 0) & (pred >= 0))
    seg = np.hypot(net.x[live] - net.x[pred[live]], net.y[live] - net.y[pred[live]])
    in_zone = float(seg[net.depth[live] >= clearance].sum() / seg.sum())
    say("GATE channels: %d lines, %.1f km; over strict land %.1f m as cells, %.1f m as drawn; trunks carry >= %d mouths"
        % (len(lines), total / 1e3, raw_over, over, trunk_at))
    say("share of channel length in water at least %.0f m deep: %.3f" % (clearance, in_zone))

    T = Transformer.from_crs(27700, 4326, always_xy=True)

    def coords(g):
        lon, lat = T.transform(*np.asarray(g.coords).T)
        return [[round(a, 5), round(b, 5)] for a, b in zip(lon, lat)]

    feats = [{"type": "Feature", "properties": {"kind": "route", "km": round(route.length / 1000)},
              "geometry": {"type": "LineString", "coordinates": coords(route)}}]
    for g, m in sorted(lines, key=lambda t: -t[1]):
        feats.append({"type": "Feature", "properties": {"kind": "channel", "km": round(g.length / 1000, 2), "mouths": m,
                                                         "trunk": bool(m >= trunk_at)},
                      "geometry": {"type": "LineString", "coordinates": coords(g)}})
    snapped, snap_over = [], 0.0
    for i in np.flatnonzero(klass == "snapped"):
        g = shapely.LineString([(e[i], n[i]), (net.x[node[i]], net.y[node[i]])])
        snap_over += over_land_m(g)
        snapped.append({"node_id": ids[i], "easting": round(float(e[i]), 1), "northing": round(float(n[i]), 1),
                        "metres": round(float(metres[i]))})
        feats.append({"type": "Feature", "properties": {"kind": "snap", "m": round(float(metres[i])), "flagged": True},
                      "geometry": {"type": "LineString", "coordinates": coords(g)}})
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    UNATTACHED.write_text(json.dumps({
        "note": "Outlets the sea network could not reach (unattached), and those joined by a flagged straight "
                "line because no water joined to the loop lay within sea.max_coast_m (snapped).",
        "counts": counts,
        "unattached": [{"node_id": ids[i], "easting": round(float(e[i]), 1), "northing": round(float(n[i]), 1),
                        "nearest_joined_water_m": round(float(metres[i]))} for i in np.flatnonzero(klass == "unattached")],
        "snapped": snapped}, indent=1))
    say("snap lines: %d, %.1f km, of which %.1f km over strict land (flagged, not channels)"
        % (len(snapped), sum(s["metres"] for s in snapped) / 1e3, snap_over / 1e3))
    say("wrote %s (%.0f kB) and %s" % (OUT.relative_to(ROOT), OUT.stat().st_size / 1e3, UNATTACHED.relative_to(ROOT)))


if __name__ == "__main__":
    main()
