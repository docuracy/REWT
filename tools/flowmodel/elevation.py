"""Heights for every node of the flow network, with a source and an uncertainty (D-130).

The survey sweep gave 1 m LiDAR heights to most nodes. The rest (nodes made by edits, nodes outside
LiDAR cover, tidal water) were left at -9999. They are filled here, in order:

  lidar-1m        what the sweep returned                       sigma 1 m
  terrain50       OS Terrain 50 (UNCONDITIONED: never the burned surface, D-007)   sigma 4 m
  sea-assumed     every outlet, and tidal nodes with no LiDAR height: 0 m (the model assumes permanent
                  low water at every outlet; applied FIRST, since Terrain 50 has values over some
                  tidal water that are not its level)           sigma 2 m
  interpolated    the mean of the neighbours' heights, repeated  sigma 6 m

`z_m` is null, never -9999, where nothing could be given.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[2]
T50 = ROOT / "data/interim/terrain50_unconditioned.tif"
SIGMA = {"lidar-1m": 1.0, "terrain50": 4.0, "sea-assumed": 2.0, "interpolated": 6.0}


def fill(xy: np.ndarray, z0: np.ndarray, tidal: np.ndarray, u: np.ndarray, v: np.ndarray,
         outlet: np.ndarray | None = None):
    """xy (n,2) EPSG:27700; z0 (n,) with NaN or <= -9000 where missing; tidal (n,) bool; u, v the links.
    Returns z (n,), source (n,) of str, sigma (n,)."""
    n = len(xy)
    z = np.where(np.isfinite(z0) & (z0 > -9000), z0, np.nan).astype(float)
    src = np.where(np.isnan(z), "", "lidar-1m").astype(object)
    # permanent low water at every outlet, and on tidal water that has no LiDAR height: Terrain 50 has
    # values over some tidal water, which are not the water's level
    sea = tidal & np.isnan(z)
    if outlet is not None:
        sea |= outlet
    z[sea] = 0.0; src[sea] = "sea-assumed"
    miss = np.isnan(z)
    if miss.any():
        with rasterio.open(T50) as ds:
            nd = ds.nodata
            t = np.array([x[0] for x in ds.sample(map(tuple, xy[miss]))], float)
        t[(t == nd) | (t < -100)] = np.nan
        idx = np.flatnonzero(miss)
        ok = np.isfinite(t)
        z[idx[ok]] = t[ok]; src[idx[ok]] = "terrain50"
        miss = np.isnan(z)
    for _ in range(200):
        miss = np.isnan(z)
        if not miss.any():
            break
        known = ~miss
        s = np.zeros(n); c = np.zeros(n)
        for a, b in ((u, v), (v, u)):
            m = known[b] & miss[a]
            np.add.at(s, a[m], z[b[m]]); np.add.at(c, a[m], 1)
        new = miss & (c > 0)
        if not new.any():
            break
        z[new] = s[new] / c[new]; src[new] = "interpolated"
    sig = np.array([SIGMA.get(k, np.nan) for k in src], float)
    return z, src, sig
