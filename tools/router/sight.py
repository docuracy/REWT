"""The zone from which land can be seen, computed exactly.

A point at sea sees land of height h metres (above sea level) when it lies within

    observer_term + C * sqrt(h)        kilometres

of that land, where C = sqrt(2 R k) = 3.7945 for the Earth's radius R and the refraction coefficient k = 1.13
(docs/_data/routing.yml), and the observer's own term is C * sqrt(eye height). The zone is the union of one such
disc round every land cell, each disc sized by its own cell's height. Nothing else enters: no terrain blocking
(a nearer feature that hides a farther one is itself in sight) and no weather.

EXACT MEANS NO BANDING OF HEIGHTS. The quick way to draw the union is to group land into height bands and dilate
each band by its lowest member's range, which understates the range of everything above the bottom of its band
(by up to a factor of two in the land's term when the bands are 5, 20, 50 m). Here each band is dilated twice, by
the range of its lowest and of its highest member. The inner dilation is certainly in the zone and the outer is
certainly the most it can be, so the only cells in doubt lie in the thin ring between them, and for those each
land cell of the band is tested against its own range. The result equals the brute-force union of discs to the
cell centre (tests/test_sight.py checks that on a random surface).
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

C_KM = 3.7945                                     # sqrt(2 R k) in km per sqrt(metre)


def sighted(height, cell_m, observer_m=10.0, band_ratio=1.3, min_height=0.5):
    """Boolean array: True where land is in sight, and on the land itself.

    `height` holds the land's height in metres where there is land (above `min_height`) and anything at or
    below it elsewhere (sea, missing data).
    """
    h = np.asarray(height, dtype="float64")
    land = h > min_height
    o_km = C_KM * np.sqrt(observer_m)
    zone = land.copy()
    if not land.any():
        return zone
    cell_km = cell_m / 1000.0
    edges = [min_height]
    while edges[-1] < h[land].max():
        edges.append(edges[-1] * band_ratio)
    edges[-1] = np.nextafter(h[land].max(), np.inf)
    rows, cols = np.nonzero(land)
    for lo, hi in zip(edges[:-1], edges[1:]):
        band = land & (h >= lo) & (h < hi)
        if not band.any():
            continue
        d_km = ndi.distance_transform_edt(~band) * cell_km
        r_lo = o_km + C_KM * np.sqrt(lo)
        r_hi = o_km + C_KM * np.sqrt(hi)
        zone |= d_km <= r_lo
        doubt = (d_km <= r_hi) & ~zone
        if not doubt.any():
            continue
        br, bc = np.nonzero(band)
        tree = cKDTree(np.column_stack([br, bc]) * cell_km)
        reach = o_km + C_KM * np.sqrt(h[br, bc])
        dr, dc = np.nonzero(doubt)
        hits = tree.query_ball_point(np.column_stack([dr, dc]) * cell_km, r=r_hi)
        for i, idx in enumerate(hits):
            if idx:
                d = np.hypot(br[idx] - dr[i], bc[idx] - dc[i]) * cell_km
                if (d <= reach[idx]).any():
                    zone[dr[i], dc[i]] = True
    return zone
