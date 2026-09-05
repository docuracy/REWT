"""Does the straight line between two cell centres cross land?

ONE definition, imported by `grid2.py`, `edges.py`, `export_edges.py` and
`export_coarse.py`. They used to disagree: grid2 decided what was connected with bare
`grid_disk`, edges then removed the links that cross land, and the 220 cells whose every
link crossed land survived the first and were isolated by the second.

EXACT, VIA SHAPELY. This sampled points along the line against the raster mask instead,
and the sampling rate was a parameter I kept having to raise: 12 points per link stepped
over islands narrower than its own 517 m stride and drew three links through the Uists;
half a pixel along the line still let 78 links graze a land pixel; eight per pixel still
let SIX REAL CROSSINGS through, which I had written up as an asymptotic residual "below
the mask's own fidelity". It was not. Stephen asked why this was not simply a geometric
intersection test, and the answer was that the land definition lives in a raster and I had
stayed in raster space out of habit. That is a reason to polygonise the mask ONCE, not a
reason to sample it a million times.

The mask is still the authority — these polygons ARE `fine_sea` at 232 m, so the link test
agrees with the traces, the node-in-water rule and the sea-connectivity fill, all of which
read the same surface. Substituting a vector coastline from another source would have made
this test disagree with everything else in the pipeline.

TWO COASTLINES, BECAUSE ONE OF THEM IS BETTER WHERE IT EXISTS. The mask is EMODnet at
232 m, which does not resolve the Knapdale peninsulas: Stephen found a link running
straight over the Taynish peninsula that the mask calls open water, and it was the third
land-crossing he had reported. Measured against OS Boundary-Line `high_water` — an OGL
vector coastline at about 1:10,000, already registered and already drawn on /check — **158
of the 28,977 drawn links inside GB cross land the mask calls sea**, 0.55%. So GB is tested
against BOTH, and a link is refused if either says land.

THIS MAKES THE TEST ASYMMETRIC and that has to be said plainly: a link in Argyll is judged
against a 1:10,000 coastline, one in Brittany against a 232 m raster. The network is
therefore slightly more permissive outside GB than inside it. That is a real bias in route
comparison and it is accepted for Stage 1 because the alternative — discarding the better
source where we have it — makes the answer worse everywhere rather than even. No equivalent
open vector coastline is registered for Ireland or the continent.

The node rule does NOT need this: 0 of 143,077 routing nodes fall on OS land, so the mask
and OS already agree about where the cell centres are.

SUBDIVISION IS WHAT MAKES IT FAST. Whole-polygon `intersects` against the European mainland
took 133 s for 47,372 links, because a handful of rings hold most of the 192,120 vertices.
Clipped to a 50 km grid the largest piece has 1,468 vertices and the same query takes
0.14 s — 950x faster, and 14x faster than the sampler it replaces, while being exact.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import rasterio.features
import rasterio.transform
import shapely
from pyproj import Transformer
from shapely import LineString, STRtree
from shapely.geometry import box, shape

TILE_M = 50_000.0        # subdivision grid for the mask; see the note above
GB_NEAR_M = 5_000.0      # a mask piece this close to OS land is GB, and OS is better there
GB_ZONE = "tools/router/cache/gb_zone_5km.npz"
TILE_OS_M = 10_000.0     # OS is far denser: 68k vertices per 50 km tile, 34k per 10 km
SPLIT_ABOVE = 200        # vertices, beyond which a polygon is worth clipping
BOUNDARY_LINE = "data/raw/os_boundary_line/extracted/Data/bdline_gb.gpkg"


def _subdivide(polys, step: float):
    """Clip big polygons to a grid: an STRtree is only selective if its members are."""
    xmin, ymin, xmax, ymax = shapely.total_bounds(polys)
    tiles = [box(x, y, x + step, y + step)
             for x in np.arange(xmin, xmax, step) for y in np.arange(ymin, ymax, step)]
    ttree = STRtree(tiles)
    out = []
    for p in polys:
        if shapely.get_num_coordinates(p) < SPLIT_ABOVE:
            out.append(p)
            continue
        for i in ttree.query(p):
            q = shapely.intersection(p, tiles[i])
            if not q.is_empty:
                out.append(q)
    return out


def os_coastline(crs: str, path: str = BOUNDARY_LINE):
    """OS Boundary-Line high_water AS LINES, GB only. OGL; see the note above.

    **THESE ARE LINESTRINGS, NOT FILLED LAND**, and the name used to say otherwise. For the
    crossing test that is correct and even preferable — a link that enters land must cross
    the coast, so intersecting the LINE catches it, and testing against 13,002 lines is
    cheaper than against filled polygons. But the old name `os_coastline` invited
    exactly one wrong use, and I made it: rasterising these to get a land MASK gives a
    one-pixel coastline, so cutting it out of a water raster draws a line ACROSS every
    narrow channel and severs it. One Plymouth window went from one water component to
    seventeen. For an area, use `os_land_area` below.

    32,850 rows hold 13,002 distinct geometries — the same 2.53x duplication on
    Global_Link_ID recorded for this layer elsewhere in the project, so dedupe first or
    pay for every polygon two and a half times.
    """
    import geopandas as gpd
    hw = gpd.read_file(path, layer="high_water").drop_duplicates("Global_Link_ID")
    return _subdivide(list(hw.to_crs(crs).geometry.values), TILE_OS_M)


def os_land_area(crs: str, path: str = BOUNDARY_LINE):
    """The land ITSELF: the high water lines polygonised into closed rings.

    `rewt/stages/high_water.py` establishes that these lines close, and that polygonised
    they give 5,229 rings enclosing 230,048 km2 with the largest being 218,304 km2 of
    mainland Great Britain — "that polygon IS land above high water". Reproduced here
    independently in EPSG:32630: **5,229 rings, 230,034 km2, largest 218,297** — the
    0.006% difference is the projection the area is measured in.
    """
    import geopandas as gpd
    hw = gpd.read_file(path, layer="high_water").drop_duplicates("Global_Link_ID")
    merged = shapely.line_merge(shapely.union_all(hw.to_crs(crs).geometry.values))
    return list(shapely.get_parts(shapely.polygonize([merged])))


def gb_zone(shape, transform, crs: str, path: str = GB_ZONE):
    """Where OS is the authority: OS land rasterised onto the mask's own grid, grown 5 km.

    IN RASTER SPACE ON PURPOSE. The vector form of this — union 5,229 rings, buffer the
    192k-vertex result — was killed by the OOM killer after five minutes at a gigabyte. The
    question is a per-pixel one and the mask is already a raster; a dilation is 21 passes
    over a boolean array and costs seconds. Cached bit-packed (9 MB) because several
    callers want the same answer.
    """
    import os
    import scipy.ndimage as ndi
    if os.path.exists(path):
        z = np.load(path)
        if tuple(z["shape"]) == tuple(shape):
            return np.unpackbits(z["bits"], count=shape[0] * shape[1]).astype(bool).reshape(shape)
    r = rasterio.features.rasterize(
        ((g, 1) for g in os_land_area(crs)), out_shape=shape, transform=transform,
        dtype="uint8", all_touched=True).astype(bool)
    px = abs(float(transform.a))
    z = ndi.binary_dilation(r, structure=np.ones((3, 3), bool),
                            iterations=int(round(GB_NEAR_M / px)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, bits=np.packbits(z.ravel()), shape=np.array(z.shape))
    return z


def land_polygons(masks_npz: str, withdraw_over_gb: bool = False):
    """The land side of the mask, as polygons clipped small enough to query quickly.

    `withdraw_over_gb` erases the mask's land wherever OS covers, so the coarse source
    stops speaking about ground the fine source describes better. See the note in
    `land_crossing_test`.
    """
    mk = np.load(masks_npz, allow_pickle=True)
    fine, ftr = mk["fine_sea"], mk["fine_transform"]
    tr = rasterio.transform.Affine(*[float(v) for v in ftr[:6]])
    crs = str(mk["crs"][0])
    land = ~fine
    n_all = int(land.sum())
    if withdraw_over_gb:
        land = land & ~gb_zone(land.shape, tr, crs)
    land = land.astype(np.uint8)
    polys = [shape(g) for g, v in
             rasterio.features.shapes(land, mask=land.astype(bool), transform=tr) if v == 1]
    return _subdivide(polys, TILE_M), crs, n_all, int(land.sum())


def land_crossing_test(masks_npz: str, os_authoritative: bool = False):
    """Return `crosses(a, b)` for (lat, lon) pairs. Off the mask counts as land.

    `os_authoritative` withdraws the 232 m mask WHERE OS COVERS, instead of unioning the
    two. IT DEFAULTS OFF, and it is the better test: the default is there because ten
    scripts call this one function, and turning it on for all of them would silently
    change artefacts that have already been inspected and signed off — the mesh among
    them. Callers opt in; `seed_reach.py` does. Whether the rest should is a decision
    about re-running them, not a default to flip quietly. See the note above: unioned, the coarser source vetoes the finer one, and a seed
    up an inlet EMODnet cannot resolve is walled in by land that is not there.

    The test for "where OS covers" is proximity to OS land, NOT a bounding box. GB's bbox
    contains the eastern third of Ireland, so dropping mask pieces inside it would delete
    Ireland from the land test altogether and let sight-lines run straight across it. The
    nearest point of Ireland to GB is about 19 km (Kintyre to Torr Head) and the continent
    is 33 km off, so a 5 km skirt separates them cleanly; both are asserted in `main`.
    """
    pieces, crs, n_all, n_kept = land_polygons(masks_npz, withdraw_over_gb=os_authoritative)
    osl = os_coastline(crs)
    pieces = pieces + osl
    tree = STRtree(pieces)
    print(f"  land test: {len(pieces)-len(osl):,} mask pieces at 232 m + {len(osl):,} OS "
          f"Boundary-Line pieces over GB; {n_all-n_kept:,} of {n_all:,} mask land pixels "
          f"({100*(n_all-n_kept)/n_all:.1f}%) withdrawn where OS covers")
    fwd = Transformer.from_crs(4326, crs, always_xy=True)
    hull = shapely.box(*shapely.total_bounds(pieces))

    # cells repeat about six times each across the adjacency walk, so projecting once per
    # DISTINCT centre rather than once per link is most of the per-call cost removed
    @lru_cache(maxsize=1 << 20)
    def proj(la: float, lo: float):
        return fwd.transform(lo, la)

    def crosses(a, b) -> bool:
        p, q = proj(float(a[0]), float(a[1])), proj(float(b[0]), float(b[1]))
        ln = LineString([p, q])
        if not hull.contains(ln):
            return True                      # off the mask: not known to be water
        return len(tree.query(ln, predicate="intersects")) > 0

    return crosses
