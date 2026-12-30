#!/usr/bin/env python3
"""An optional land-cover layer for the flow model: less urban cover, a different woodland (D-130 extension).

    .venv/bin/python tools/flowmodel/landcover.py            # all four stages
    .venv/bin/python tools/flowmodel/landcover.py surface    # 1: the GB1900 place-name rank surface
    .venv/bin/python tools/flowmodel/landcover.py cover      # 2: woodland and buildings today, from OpenMap Local
    .venv/bin/python tools/flowmodel/landcover.py ancient    # 3: ancient woodland (wooded since 1600), the two inventories
    .venv/bin/python tools/flowmodel/landcover.py scenario   # 4: the c.1550 scenario, accumulated down the network

OFF BY DEFAULT, AND NEVER AN EDIT. `q_mean_m3s` is the climate-only flow and this module leaves it alone.
It writes `data/interim/flow/landcover.parquet`, keyed by `link_id`, with columns of its own; nothing reads
it unless the flow export is told to merge it.

WHAT IT ASSUMES. Turc's runoff (rainfall less evapotranspiration) is taken to describe TODAY's mix of
cover, because that is the only baseline held. The scenario changes it by two terms, in mm a year:

    woodland   - k_w * (woodland_1550 - woodland_today)       more wood, more evaporation, less runoff
    urban      - k_u * E * impervious_today                   (impervious in 1550 taken as 0)

where E is the cell's own Turc evapotranspiration and impervious_today = 2.5 x the building-footprint
fraction (a stated rule of thumb: roads, yards and pavements add to the footprints; capped at 1).
Defaults: k_w = 50 mm per unit of woodland fraction (range 0 to 150), k_u = 0.7. They are assumptions,
chosen to be plausible and not fitted to anything; the low and high columns show the range of k_w.

TODAY'S COVER: OpenMap Local `woodland` and `building` polygons (OGL v3), burnt in at 10 m and averaged to
the 50 m grid of the catchments. Roads, rail and glasshouses are not counted as impervious.

c.1550 WOODLAND: HOW MUCH. Not measured by anybody. The scenario takes a national share as a stated
PARAMETER: 8% of the ground of England and Wales, with 6% and 10% as a low and a high case. The reasoning:
  - Forestry Statistics (Forest Research, table 1.2) gives England about 15% in 1086 (Domesday), about 10%
    c.1350, about 8% in the 17th century, and 5.2% at the first census in 1905 (Wales 4.2%).
  - Rackham (1998, 'Trees and woodland in a cultural landscape', abstract) reads the same Domesday 15% but puts
    c.1350 at about 6%, with the woods that were left kept and managed until the 20th century.
  - Gregory King's estimate for 1688 is 3 million acres of woods and coppices in 39 million of England and
    Wales, 7.7%, with a further 3 million of forests and parks that were only partly wooded.
  - So the two estimates before c.1550 disagree (about 6% and about 10%), and the two after it agree
    (about 8%). The central case is 8%; the low and high cases are the two readings of c.1350.
  - An earlier version used 9%. It is inside the range, but it rested on the higher reading of c.1350 alone.
  - None of these is a figure for Wales before 1905, and the English ones are estimates, not surveys.

c.1550 WOODLAND: WHERE. Three steps, from the firmest to the weakest:
  1. ANCIENT WOODLAND IS A FLOOR. The Ancient Woodland Inventory (Natural England) and the Ancient Woodland
     Inventory 2021 (Natural Resources Wales), both OGL, map ground believed wooded continuously since 1600.
     Ground wooded since 1600 was, almost all of it, wooded in 1550. Every cell keeps its ancient fraction a.
  2. THE REST IS WOODLAND SINCE LOST, and where it stood is not known. It is placed on the ground that is
     not ancient woodland in proportion to min(1, lam * b^2), where b is half the place-name rank and half
     an ancient-woodland-neighbourhood rank (the inventories' share of the ground, smoothed by the same 6 km
     Gaussian and ranked 0 to 1): lost woods are assumed to have stood in the same countrysides as the woods
     that survived and where the names speak of wood. lam is solved so that the total is the stated one:
         woodland_1550 = a + (1 - a) * min(1, lam * b^2)
  3. TODAY'S OTHER WOODLAND IS NOT EVIDENCE. Woodland of today that is not in an inventory arose after 1600,
     or cannot be shown not to have; the largest blocks are 20th-century plantations on moor and heath. An
     earlier version gave it half the weight of the prior, which put 1550 woodland on Kielder and Thetford.
     It now has none. (The English inventory omits most woods under 2 ha, so some old small woods are lost
     to the floor; the neighbourhood rank is what stands in for them.)
In Scotland no inventory is held, so the woodland there is left as it is today (no woodland term); the
urban term still applies. This touches only the border catchments.

The place-name rank is Rackham's method on the GB1900 gazetteer (CC0): the ratio of woodland-indicative
names to all names, each smoothed by a 6 km Gaussian on 500 m cells, ranked 0 to 1 over the land. It can
ORDER places by woodedness. It cannot set a total, and the labels are of c.1900 (the names are older; the
map is not).

THE RANK AGAINST THE INVENTORIES. `landcover.json` reports the rank correlation (Spearman) between the
place-name rank and the ancient-woodland share, on 500 m cells and on 10 km blocks, and the share of ancient
woodland on the higher-ranked half of the land. It is a description, not a pass mark, and it is partly
circular: the six-inch maps label the woods themselves ("Hazel Wood"), so a wood standing in 1900 raises
the rank where it stands.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/interim/flow"
RAW = ROOT / "data/interim/terrain50_unconditioned.tif"
GB1900 = ROOT / "data/raw/gb1900/GB1900_final_raw_dump_july_2018.zip"
MEMBER = "GB1900_final_raw_dump_july_2018/gb1900_locations.csv"
OPMPLC = ROOT / "data/raw/os_open_map_local/extracted/Data/opmplc_gb.gpkg"
AWI_ENGLAND = ROOT / "data/raw/ancient_woodland_england/extracted/Ancient_Woodland_England.gpkg"
AWI_WALES = ROOT / "data/raw/ancient_woodland_wales/NRW_ANCIENT_WOODLAND_INVENTORY_2021.geojson"
REL = ROOT / "data/interim/precanal/release"
FLOW, FLOWMODEL = REL / "rewt-c1550-open-flow.gpkg", REL / "rewt-c1550-open-flowmodel.gpkg"
YEAR = 365.25 * 86400
CELL = 50.0

PARAMS = {
    "k_w_mm": 50.0, "k_w_low_mm": 0.0, "k_w_high_mm": 150.0,      # mm of runoff per unit of woodland fraction
    "k_u": 0.7,                                                    # share of E lost to runoff on impervious ground
    "impervious_per_building": 2.5, "impervious_1550": 0.0,
    "woodland_1550_national": 0.08,                                # of the ground of England and Wales
    "woodland_1550_low": 0.06, "woodland_1550_high": 0.10,         # the low and high cases (see the docstring)
    "prior": {"names": 0.5, "ancient_neighbourhood": 0.5},         # what places the woodland since lost
    "bandwidth_m": 6000.0, "surface_cell_m": 500.0,
    "weights": {"wood": 1.0, "clearing": 0.5, "pasture": 0.5, "species": 0.25},
}

# Elements of woodland-indicative names (after Rackham; written here, not taken from any other project).
# Old English and Norse, and Welsh: a list without Welsh reports a different country, not less wood.
ELEMENTS = {
    "wood": {
        "wood": r"\b\w*woods?\b|\bwood[- ]", "holt": r"\b\w{2,}holts?\b|\bholts?\b", "grove": r"\b\w*groves?\b|\b\w{2,}greaves?\b",
        "shaw": r"\b\w{2,}shaws?\b|\bshaws?\b", "hurst": r"\b\w{2,}(hurst|hirst)s?\b", "frith": r"\b\w*frith\b",
        "weald": r"\bweald\b|\b\w{2,}weald\b", "lund": r"\b\w{2,}(lound|lund)s?\b", "bear": r"\b\w{2,}beare?\b",
        "coed": r"\b(n?g?h?coed|goed)\w*\b", "llwyn": r"\bl?lwyn\w*\b", "gelli": r"\b[gc]elli\w*\b",
        "gwern": r"\bgwern\w*\b", "prysg": r"\bprysg\w*\b", "fforest": r"\bfforest\w*\b",
    },
    # a clearing in woodland: context, not trees on the spot
    "clearing": {
        "leah": r"\b\w{2,}(ley|leigh)\b", "thwaite": r"\b\w{2,}thwaites?\b", "royd": r"\b\w{2,}(royd|rode)s?\b",
        "ridding": r"\b\w*ridd?ings?\b", "stocking": r"\b\w*stocking\b|\b\w*stubbings?\b", "sart": r"\b\w{2,}sarts?\b",
    },
    "pasture": {"den": r"\b\w{2,}dens?\b", "hay": r"\b\w{2,}(hay|hey)s?\b"},
    "species": {
        "species": r"\b(oak|ash|birch|birk|alder|aller|lime|lind|thorn|withy|sallow|maple|hazel|elder|beech|yew|willow|elm)\w*\b",
        "welsh_species": r"\b(derw|bedw|helyg|collen|cyll|onnen|ynn|ffawydd|masarn)\w*\b",
    },
}
# `wold` is open upland in the Midlands, `barrow` is a mound, `allt` a hillside: none is matched.
_COMPILED = {g: [re.compile(p, re.I) for p in d.values()] for g, d in ELEMENTS.items()}


def classify(labels, weights=None) -> np.ndarray:
    """The weight of woodland evidence in each label: the largest weight of any group it matches, 0 if none."""
    w = (weights or PARAMS["weights"])
    out = np.zeros(len(labels))
    for i, t in enumerate(labels):
        t = t or ""
        best = 0.0
        for g, pats in _COMPILED.items():
            if w[g] > best and any(p.search(t) for p in pats):
                best = w[g]
        out[i] = best
    return out


def kernel_rank(xe, yn, weight, shape, cell, sigma_m, land, floor_q=5.0):
    """Rackham's ratio on a grid: Gaussian-smoothed woodland evidence over Gaussian-smoothed labels, then
    the rank (0 to 1) of each land cell among the land cells. Returns (rank, ratio, n_unranked): where the
    smoothed label count is below the `floor_q` percentile of land cells the ratio means nothing, and the
    rank is 0.5 (neither wooded nor open)."""
    from scipy.ndimage import gaussian_filter
    H, W = shape
    r = np.clip((yn / cell).astype(int), 0, H - 1)       # row from the south; flipped by the caller
    c = np.clip((xe / cell).astype(int), 0, W - 1)
    num = np.zeros(shape); den = np.zeros(shape)
    np.add.at(num, (r, c), weight); np.add.at(den, (r, c), 1.0)
    s = sigma_m / cell
    num = gaussian_filter(num, s, mode="constant"); den = gaussian_filter(den, s, mode="constant")
    ratio = np.divide(num, den, out=np.zeros(shape), where=den > 0)
    ok = land & (den >= np.percentile(den[land], floor_q))
    rank = np.full(shape, 0.5)
    rank[ok] = _rank(ratio[ok])
    rank[~land] = 0.0
    return np.clip(rank, 0, 1), ratio, int((land & ~ok).sum())


def _rank(v):
    """Each value's rank among the values, 0 to 1; ties take the lowest rank, so a run of zeros is 0."""
    vals = np.sort(v)
    return np.searchsorted(vals, v, side="left") / max(len(vals) - 1, 1)


def neighbourhood_rank(share, land, cell, sigma_m):
    """The ancient-woodland share of each cell, smoothed by a Gaussian and ranked 0 to 1 over `land`: how
    wooded, by the woods that survive, the country round about is. 0 off the land and where there is none."""
    from scipy.ndimage import gaussian_filter
    sm = gaussian_filter(np.where(land, share, 0.0).astype("float64"), sigma_m / cell, mode="constant")
    out = np.zeros(share.shape)
    out[land] = _rank(sm[land])
    return out


def rank_agreement(rank, share, land, block=20):
    """How the place-name rank agrees with the ancient-woodland share: Spearman's rho on the cells and on
    blocks of `block` x `block` cells, and the share of ancient woodland on the higher-ranked half of the
    land. A description. It is partly circular (the maps name the woods), and it sets no pass mark."""
    from scipy.stats import spearmanr
    r, a = rank[land], share[land]
    H, W = (rank.shape[0] // block) * block, (rank.shape[1] // block) * block
    n = land[:H, :W].reshape(H // block, block, W // block, block).sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        rb = np.where(land, rank, 0.0)[:H, :W].reshape(H // block, block, W // block, block).sum(axis=(1, 3)) / n
        ab = np.where(land, share, 0.0)[:H, :W].reshape(H // block, block, W // block, block).sum(axis=(1, 3)) / n
    okb = n >= block * block // 2
    return {
        "cells": int(land.sum()), "spearman_cells": float(spearmanr(r, a)[0]),
        "blocks": int(okb.sum()), "spearman_blocks": float(spearmanr(rb[okb], ab[okb])[0]),
        "ancient_on_higher_ranked_half_of_land": float(a[r >= np.median(r)].sum() / a.sum()) if a.sum() > 0 else None,
    }


def allocate_1550(b, ew, target, tol=1e-6, floor=None):
    """The multiplier lam with mean over `ew` of floor + (1 - floor) * min(1, lam * b^2) = target, by
    bisection; b and floor are in 0 to 1, and the floor (the ancient woodland) is 0 if not given. A target
    below the floor cannot be met and is an error: the floor is the firmer of the two."""
    sel = b[ew].astype("float32") ** 2
    fl = np.zeros(1, "float32") if floor is None else np.clip(floor[ew], 0, 1).astype("float32")
    base, room = float(fl.mean(dtype="float64")), 1.0 - fl
    if not (0 <= target < 1) or sel.max() <= 0:
        raise ValueError("the target must be in [0, 1) and some cell must carry weight")
    if target < base:
        raise ValueError(f"the target {target} is below the ancient-woodland floor {base:.4f}")

    def total(lam):
        return base + float((room * np.minimum(1.0, lam * sel)).mean(dtype="float64"))
    lo, hi = 0.0, 1.0
    while total(hi) < target:
        hi *= 2
        if hi > 1e12:
            raise ValueError("cannot reach the target")
    for _ in range(60):
        mid = (lo + hi) / 2
        if total(mid) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol * hi:
            break
    return (lo + hi) / 2


def woodland_1550(a, b, lam):
    """The c.1550 woodland fraction of a cell: its ancient woodland, and a share of the rest by the prior."""
    return a + (1.0 - a) * np.minimum(1.0, lam * b ** 2)


def turc_E(P, z):
    """Turc's evapotranspiration (mm), with the air temperature lapsed from the height (as catchments.py)."""
    T = 10.3 - 0.0065 * np.clip(z, 0, None)
    L = 300 + 25 * T + 0.05 * T ** 3
    with np.errstate(invalid="ignore", divide="ignore"):
        return P / np.sqrt(0.9 + (P / L) ** 2)


def scenario(acc, fu, fv, n, q_mean, p=None, share=None):
    """Accumulate the land-cover terms down the network and apply them to `q_mean` (m3/s), without altering it.

    `area_m2`, `wood_today_m2`, `wood_1550_m2`, `build_m2`, `rank_m2` (rank x area) and `urban_m3yr_per_k`
    (the sum of E x impervious x area, per k_u, in m3 a year) are per-link LOCAL sums in `acc`. Optional:
    `ancient_m2`, and `dwood_low_m3yr_per_mm` / `dwood_high_m3yr_per_mm` for the low and high national
    shares of woodland. Returns a dict of per-link arrays."""
    import model as M
    p = p or PARAMS
    A, _, _ = M.accumulate(n, fu, fv, acc["area_m2"], share)
    out = {}
    for k in ("wood_today_m2", "wood_1550_m2", "build_m2", "rank_m2", "ancient_m2"):
        if k in acc:
            out[k] = M.accumulate(n, fu, fv, acc[k], share)[0]
    dW = M.accumulate(n, fu, fv, acc["dwood_m3yr_per_mm"], share)[0]         # sum of (w1550 - w_today) x area / 1000
    U = M.accumulate(n, fu, fv, acc["urban_m3yr_per_k"], share)[0]           # sum of E x impervious x area / 1000
    with np.errstate(invalid="ignore", divide="ignore"):
        res = {"wood_today_frac": out["wood_today_m2"] / A, "wood_1550_frac": out["wood_1550_m2"] / A,
               "building_today_frac": out["build_m2"] / A, "wood_rank": out["rank_m2"] / A}
    for tag, kw in (("", p["k_w_mm"]), ("_kw_low", p["k_w_low_mm"]), ("_kw_high", p["k_w_high_mm"])):
        q = np.asarray(q_mean, float) - (kw * dW + p["k_u"] * U) / YEAR
        res["q_mean_landcover" + tag + "_m3s"] = np.clip(q, 0, None)
    if "ancient_m2" in out:
        with np.errstate(invalid="ignore", divide="ignore"):
            res["ancient_today_frac"] = out["ancient_m2"] / A
    # the low and high national shares of woodland, at the central k_w
    for tag in ("low", "high"):
        if f"dwood_{tag}_m3yr_per_mm" in acc:
            d = M.accumulate(n, fu, fv, acc[f"dwood_{tag}_m3yr_per_mm"], share)[0]
            q = np.asarray(q_mean, float) - (p["k_w_mm"] * d + p["k_u"] * U) / YEAR
            res[f"q_mean_landcover_wood_{tag}_m3s"] = np.clip(q, 0, None)
    with np.errstate(invalid="ignore", divide="ignore"):
        res["landcover_factor"] = np.where(np.asarray(q_mean) > 0, res["q_mean_landcover_m3s"] / q_mean, np.nan)
    return res


# ---------------------------------------------------------------- stage 1: the place-name surface
def _grid():
    import rasterio
    with rasterio.open(RAW) as s:
        return s.transform, s.shape


def surface() -> None:
    from pyproj import Transformer
    tr, (H, W) = _grid()
    x0, y0 = tr.c, tr.f
    labels, lon, lat = [], [], []
    import csv, io
    with zipfile.ZipFile(GB1900) as z, z.open(MEMBER) as raw:                    # UTF-16 with a byte-order mark
        for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-16", newline="")):
            t = (row.get("first_transcription") or "").strip()
            h = row.get("g_point_wgs") or ""
            if not t or len(h) < 50:
                continue
            labels.append(t)
            lon.append(np.frombuffer(bytes.fromhex(h)[9:25], "<f8"))
    pts = np.array(lon).reshape(-1, 2)
    lon, lat = [pts[:, 0]], [pts[:, 1]]
    lon = np.concatenate(lon); lat = np.concatenate(lat)
    e, nn = Transformer.from_crs(4326, 27700, always_xy=True).transform(lon, lat)
    print(len(labels), "labels", flush=True)
    wgt = classify(labels)
    print("woodland evidence on", int((wgt > 0).sum()), "labels", flush=True)
    cell = PARAMS["surface_cell_m"]; f = int(cell / CELL)
    ground = np.unpackbits(np.load(OUT / "ground.npy"))[: H * W].reshape(H, W).astype(bool)
    land = ground.reshape(H // f, f, W // f, f).mean(axis=(1, 3)) >= 0.5                  # row 0 is the north
    sh = land.shape
    inside = (e >= x0) & (e < x0 + W * CELL) & (nn <= y0) & (nn > y0 - H * CELL)
    # work in a grid with row 0 at the south, then flip back to the raster's order
    rank, ratio, unranked = kernel_rank(e[inside] - x0, (nn[inside] - (y0 - H * CELL)), wgt[inside], sh, cell,
                                        PARAMS["bandwidth_m"], land[::-1])
    rank = rank[::-1]
    np.save(OUT / "wood_rank.npy", rank.astype("float32"))
    print("rank surface", sh, "cells without enough labels:", unranked, flush=True)


# ---------------------------------------------------------------- stage 2: today's woodland and buildings
def _tile(args):
    import geopandas as gpd
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    r0, r1, c0, c1, x0, y0 = args
    xa, xb = x0 + c0 * CELL, x0 + c1 * CELL
    yb, ya = y0 - r1 * CELL, y0 - r0 * CELL
    res = {}
    f = int(CELL / 10)
    for layer in ("woodland", "building"):
        g = gpd.read_file(OPMPLC, layer=layer, bbox=(xa, yb, xb, ya), columns=[])
        if len(g) == 0:
            res[layer] = None
            continue
        a = rasterize(((s, 1) for s in g.geometry if s is not None), out_shape=((r1 - r0) * f, (c1 - c0) * f),
                      transform=Affine(10, 0, xa, 0, -10, ya), fill=0, dtype="uint8")
        res[layer] = np.rint(a.reshape(r1 - r0, f, c1 - c0, f).mean(axis=(1, 3)) * 100).astype("uint8")
    return r0, c0, res


def cover(workers: int = 8) -> None:
    from concurrent.futures import ProcessPoolExecutor
    tr, (H, W) = _grid()
    ground = np.unpackbits(np.load(OUT / "ground.npy"))[: H * W].reshape(H, W).astype(bool)
    T = 400
    jobs = []
    for r0 in range(0, H, T):
        for c0 in range(0, W, T):
            r1, c1 = min(r0 + T, H), min(c0 + T, W)
            if ground[r0:r1, c0:c1].any():
                jobs.append((r0, r1, c0, c1, tr.c, tr.f))
    del ground
    print(len(jobs), "tiles", flush=True)
    wood = np.lib.format.open_memmap(OUT / "wood_today.npy", "w+", "uint8", (H, W))
    bld = np.lib.format.open_memmap(OUT / "building_today.npy", "w+", "uint8", (H, W))
    wood[:] = 0; bld[:] = 0
    done = 0
    with ProcessPoolExecutor(workers) as ex:
        for r0, c0, res in ex.map(_tile, jobs, chunksize=2):
            for name, arr in (("woodland", wood), ("building", bld)):
                a = res[name]
                if a is not None:
                    arr[r0:r0 + a.shape[0], c0:c0 + a.shape[1]] = a
            done += 1
            if done % 100 == 0:
                print(done, "tiles", flush=True)
    wood.flush(); bld.flush()


# ---------------------------------------------------------------- stage 3: ancient woodland
def ancient() -> None:
    """Burn the two ancient-woodland inventories in at 10 m and average to the 50 m grid (percent, uint8).
    Every category is kept (semi-natural, replanted, wood-pasture, restored, unknown): each is ground the
    inventory holds to have been wooded since 1600, whatever grows there now."""
    import pyogrio
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    tr, (H, W) = _grid()
    geoms = np.concatenate([pyogrio.read_dataframe(f, columns=[]).geometry.values for f in (AWI_ENGLAND, AWI_WALES)])
    geoms = geoms[~shapely.is_missing(geoms)]
    print(len(geoms), "ancient-woodland polygons", flush=True)
    tree = shapely.STRtree(geoms)
    out = np.lib.format.open_memmap(OUT / "ancient_today.npy", "w+", "uint8", (H, W))
    out[:] = 0
    T, f = 400, int(CELL / 10)
    for r0 in range(0, H, T):
        for c0 in range(0, W, T):
            r1, c1 = min(r0 + T, H), min(c0 + T, W)
            xa, ya = tr.c + c0 * CELL, tr.f - r0 * CELL
            hit = tree.query(shapely.box(xa, tr.f - r1 * CELL, tr.c + c1 * CELL, ya))
            if len(hit) == 0:
                continue
            a = rasterize(((g, 1) for g in geoms[hit]), out_shape=((r1 - r0) * f, (c1 - c0) * f),
                          transform=Affine(10, 0, xa, 0, -10, ya), fill=0, dtype="uint8")
            out[r0:r1, c0:c1] = np.rint(a.reshape(r1 - r0, f, c1 - c0, f).mean(axis=(1, 3)) * 100).astype("uint8")
    out.flush()


# ---------------------------------------------------------------- stage 4: the scenario
def run() -> dict:
    import geopandas as gpd
    import pandas as pd
    import rasterio
    from rasterio.features import rasterize
    sys.path[:0] = [str(ROOT / "tools" / "flowmodel")]
    import catchments as C
    p = dict(PARAMS)
    tr, (H, W) = _grid()
    lab = np.load(OUT / "label.npy", mmap_mode="r")
    wood = np.load(OUT / "wood_today.npy", mmap_mode="r")
    bld = np.load(OUT / "building_today.npy", mmap_mode="r")
    rank = np.load(OUT / "wood_rank.npy")
    f = int(p["surface_cell_m"] / CELL)
    ground = np.unpackbits(np.load(OUT / "ground.npy"))[: H * W].reshape(H, W).astype(bool)
    cr = gpd.read_file(C.BDL, layer="country_region")
    sc = cr[cr["Name"].str.contains("Scotland")]
    scot = rasterize(((g, 1) for g in sc.geometry), out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
    ew = ground & ~scot
    anc = np.load(OUT / "ancient_today.npy", mmap_mode="r")
    # the 500 m frame of the rank surface: England and Wales land, and the ancient share of each cell
    ew5 = ew.reshape(H // f, f, W // f, f).mean(axis=(1, 3)) >= 0.5
    anc5 = np.zeros(ew5.shape)
    for r0 in range(0, H, 500):
        r1 = min(r0 + 500, H)
        anc5[r0 // f:r1 // f] = (np.asarray(anc[r0:r1], "float32") / 100.0).reshape((r1 - r0) // f, f, W // f, f).mean(axis=(1, 3))
    near = neighbourhood_rank(anc5, ew5, p["surface_cell_m"], p["bandwidth_m"])
    agreement = rank_agreement(rank, anc5, ew5)
    print("place-name rank against the inventories", agreement, flush=True)
    # b, the prior for woodland since lost: the place-name rank and the ancient-woodland neighbourhood rank
    b5 = (p["prior"]["names"] * rank + p["prior"]["ancient_neighbourhood"] * near).astype("float32")
    b = np.repeat(np.repeat(b5, f, 0), f, 1)[:H, :W]
    a50 = np.empty((H, W), "float32")
    for r0 in range(0, H, 500):
        r1 = min(r0 + 500, H)
        a50[r0:r1] = np.asarray(anc[r0:r1], "float32") / 100.0
    cases = {"": p["woodland_1550_national"], "low": p["woodland_1550_low"], "high": p["woodland_1550_high"]}
    lams = {k: allocate_1550(b, ew, t, floor=a50) for k, t in cases.items()}
    lam = lams[""]
    print("lam", lams, flush=True)
    P1, rain = C.rainfall_mm()
    dem = rasterio.open(RAW).read(1)
    nodata = rasterio.open(RAW).nodata
    py = np.minimum(((tr.f - (np.arange(H) + 0.5) * CELL + 200000.0) // 1000).astype(int), P1.shape[0] - 1)
    px = np.minimum(((tr.c + (np.arange(W) + 0.5) * CELL + 200000.0) // 1000).astype(int), P1.shape[1] - 1)
    links = gpd.read_file(FLOWMODEL, layer="links", ignore_geometry=True)
    m = len(links)
    keys = ["area_m2", "wood_today_m2", "wood_1550_m2", "build_m2", "rank_m2", "ancient_m2", "dwood_m3yr_per_mm",
            "dwood_low_m3yr_per_mm", "dwood_high_m3yr_per_mm", "urban_m3yr_per_k"]
    acc = {k: np.zeros(m + 1) for k in keys}
    tot = dict(ew_ground=0.0, ew_wood_today=0.0, ew_wood_1550=0.0, ew_build=0.0, ew_ancient=0.0,
               ew_wood_1550_low=0.0, ew_wood_1550_high=0.0, ew_wood_both=0.0)
    A = CELL * CELL
    for r0 in range(0, H, 500):
        r1 = min(r0 + 500, H)
        g = ground[r0:r1]
        if not g.any():
            continue
        wt = wood[r0:r1].astype("float32") / 100.0
        bt = bld[r0:r1].astype("float32") / 100.0
        e_ = ew[r0:r1]
        at = a50[r0:r1]
        # outside England and Wales no inventory is held: the woodland is left as it is today
        w15, wlo, whi = (np.where(e_, woodland_1550(at, b[r0:r1], lams[k]), wt) for k in ("", "low", "high"))
        rk = np.repeat(np.repeat(rank[r0 // f:(r1 + f - 1) // f], f, 0), f, 1)[: r1 - r0, :W]
        z = np.where(dem[r0:r1] == nodata, 0.0, dem[r0:r1])
        E = np.nan_to_num(turc_E(P1[py[r0:r1]][:, px], z))
        imp = np.minimum(1.0, p["impervious_per_building"] * bt)
        k = np.asarray(lab[r0:r1])[g]
        tot["ew_ground"] += e_.sum() * A; tot["ew_wood_today"] += (wt * e_).sum() * A
        tot["ew_wood_1550"] += (w15 * e_).sum() * A; tot["ew_build"] += (bt * e_).sum() * A
        tot["ew_ancient"] += (at * e_).sum() * A; tot["ew_wood_both"] += (np.minimum(wt, w15) * e_).sum() * A
        tot["ew_wood_1550_low"] += (wlo * e_).sum() * A; tot["ew_wood_1550_high"] += (whi * e_).sum() * A
        for name, v in (("area_m2", np.full(g.shape, A)), ("wood_today_m2", wt * A), ("wood_1550_m2", w15 * A),
                        ("build_m2", bt * A), ("rank_m2", rk * A), ("ancient_m2", at * A),
                        ("dwood_m3yr_per_mm", (w15 - wt) * A / 1000.0),
                        ("dwood_low_m3yr_per_mm", (wlo - wt) * A / 1000.0),
                        ("dwood_high_m3yr_per_mm", (whi - wt) * A / 1000.0),
                        ("urban_m3yr_per_k", (E * (imp - p["impervious_1550"]) * A / 1000.0))):
            acc[name] += np.bincount(k, weights=v[g], minlength=m + 1)
    # the network, as the model built it
    L = gpd.read_file(FLOW, layer="links", ignore_geometry=True)
    N = gpd.read_file(FLOW, layer="nodes", ignore_geometry=True)
    assert (L.link_id.values == links.link_id.values).all()
    idx = {k: i for i, k in enumerate(N.node_id)}
    fu = L.from_node.map(idx).to_numpy(); fv = L.to_node.map(idx).to_numpy()
    share = links.share.to_numpy(float) if "share" in links else np.where(links.stub_branch.to_numpy(), 0.0, 1.0)
    local = {k: v[1:] for k, v in acc.items()}
    res = scenario(local, fu, fv, len(N), links.q_mean_m3s.to_numpy(), p, share)
    df = pd.DataFrame({"link_id": links.link_id.values, **res})
    df.to_parquet(OUT / "landcover.parquet", index=False)
    summary = {
        "parameters": p, "lam": lam, "lam_low": lams["low"], "lam_high": lams["high"], "rainfall": rain,
        "ew_ancient_woodland_pct": 100 * tot["ew_ancient"] / tot["ew_ground"],
        "ew_woodland_1550_low_pct": 100 * tot["ew_wood_1550_low"] / tot["ew_ground"],
        "ew_woodland_1550_high_pct": 100 * tot["ew_wood_1550_high"] / tot["ew_ground"],
        "ew_woodland_in_both_pct": 100 * tot["ew_wood_both"] / tot["ew_ground"],
        "place_name_rank_against_ancient_woodland": agreement,
        "ew_ground_km2": tot["ew_ground"] / 1e6,
        "ew_woodland_today_pct": 100 * tot["ew_wood_today"] / tot["ew_ground"],
        "ew_woodland_1550_pct": 100 * tot["ew_wood_1550"] / tot["ew_ground"],
        "ew_building_today_pct": 100 * tot["ew_build"] / tot["ew_ground"],
        "q_mean_changed": False,
    }
    (OUT / "landcover.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("all", "surface"):
        surface()
    if what in ("all", "cover"):
        cover()
    if what in ("all", "ancient"):
        ancient()
    if what in ("all", "scenario"):
        run()
