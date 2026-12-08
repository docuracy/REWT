"""Stage: the Terrain 50 mosaic, and the surfaces derived from it.

PLAN.md §5 is precise about why this exists and what it is not for.

**Basins: yes, and this is the real reason to acquire it.** Without a topographic
delineation there is no way to tell a shared estuary from a shared catchment, and the
scope rule has nothing to test (§4.1).

**Direction: a screen, never an authority.** Terrain 50 posts every 50 m with an RMSE
of about 4 m, so a fall inside ±4 m is inside its own error bar. It screens the
uplands, where you least need it, and is silent on the levels, where you most do.

And the circularity that has to be avoided: **burning the network into the DEM is the
standard first step in hydrological conditioning, and it is correct for delineating
catchments — but a burned DEM has the network's own direction stamped into it, so
checking direction against it proves nothing.** Two rasters, distinctly named, are
written here, and `rewt.raster` refuses to sample the wrong one for a direction check.
"""

from __future__ import annotations

import contextlib
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin  # noqa: F401  (grid arithmetic below)

from .. import acquire, config, db, paths, raster
from ..pipeline import PIPELINE, StageError, artefact
from ..report import log

DEM_RAW = artefact("terrain50_unconditioned", "file", str(raster.UNCONDITIONED.relative_to(paths.ROOT)))
DEM_COND = artefact("terrain50_conditioned", "file", str(raster.CONDITIONED.relative_to(paths.ROOT)))
D8 = artefact("terrain50_d8_pointer", "file", str(raster.D8_POINTER.relative_to(paths.ROOT)))
BASIN_RASTER = artefact("terrain50_basins", "file", str(raster.BASINS.relative_to(paths.ROOT)))

# WhiteboxTools fetches its own binary on first use. The version is checked rather than
# assumed, because a hydrology tool that silently changed its breaching algorithm would
# move every basin boundary in the country without anything saying so.
WBT_VERSION = "2.4.0"


def _tile_bounds(path: Path, member: str) -> tuple[float, float, float, float, float]:
    with rasterio.open(f"/vsizip/{path}/{member}") as ds:
        b = ds.bounds
        return b.left, b.bottom, b.right, b.top, ds.transform.a


def _mosaic() -> dict:
    """Place 2,858 ten-kilometre tiles into one national grid.

    Placed by their own affine transform rather than merged pairwise: the tiles are on
    an exact grid, so arithmetic is both faster and exactly reproducible where a
    resampling merge is neither.
    """
    zips = acquire.find("os_terrain_50", "*.zip")
    if not zips:
        raise StageError("OS Terrain 50 holds no tile archives; re-acquire it")

    members: list[tuple[Path, str]] = []
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            asc = [n for n in zf.namelist() if n.lower().endswith(".asc")]
        if len(asc) != 1:
            raise StageError(f"{paths.rel(z)} holds {len(asc)} .asc files; expected one")
        members.append((z, asc[0]))

    log.info(f"  mosaicking {len(members):,} Terrain 50 tiles")
    left = bottom = float("inf")
    right = top = float("-inf")
    cell = None
    bounds = []
    for z, m in members:
        l, b, r, t, res = _tile_bounds(z, m)
        bounds.append((z, m, l, b, r, t))
        left, bottom = min(left, l), min(bottom, b)
        right, top = max(right, r), max(top, t)
        if cell is None:
            cell = res
        elif abs(cell - res) > 1e-9:
            raise StageError(f"{paths.rel(z)} has cell size {res}, not {cell}")

    declared = config.param("terrain.resolution_m")
    if abs(cell - declared) > 1e-6:
        raise StageError(
            f"Terrain 50 arrived at {cell} m, not the {declared} m conf/params.yml "
            "declares. A changed posting changes every figure downstream."
        )

    # Clip the north (see conf/params.yml terrain.northing_max_m for why, and for
    # why the basins stage then checks that nothing in scope touches the edge).
    clip_top = float(config.param("terrain.northing_max_m"))
    if clip_top < top:
        log.detail(
            f"    clipping the grid at {clip_top:,.0f} N: everything above drains "
            "only to Scotland, which is out of scope (D-003), and delineating it "
            "would be work with no consumer"
        )
        top = clip_top

    width = int(round((right - left) / cell))
    height = int(round((top - bottom) / cell))
    nodata = float(config.param("terrain.nodata"))
    log.detail(
        f"    national grid {width:,} x {height:,} cells at {cell:g} m, "
        f"{left:,.0f}-{right:,.0f} E, {bottom:,.0f}-{top:,.0f} N"
    )

    grid = np.full((height, width), nodata, dtype=np.float32)
    placed = 0
    for z, m, l, b, r, t in bounds:
        if b >= top:
            continue          # wholly above the clip
        with rasterio.open(f"/vsizip/{z}/{m}") as ds:
            tile = ds.read(1)
            tile_nodata = ds.nodata
        if tile_nodata is not None:
            tile = np.where(np.isclose(tile, tile_nodata), nodata, tile)
        row0 = int(round((top - t) / cell))
        col0 = int(round((l - left) / cell))
        # A tile straddling the clip contributes only its part below it.
        if row0 < 0:
            tile = tile[-row0:, :]
            row0 = 0
        if row0 >= height:
            continue
        tile = tile[: height - row0, :]
        grid[row0 : row0 + tile.shape[0], col0 : col0 + tile.shape[1]] = tile
        placed += 1

    transform = from_origin(left, top, cell, cell)
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 1,
        "dtype": "float32",
        "crs": config.param("crs.working"),
        "transform": transform,
        "nodata": nodata,
        "compress": "deflate",
        # NO PREDICTOR, and this is not a tuning choice. WhiteboxTools reads GeoTIFF
        # with its own decoder rather than GDAL's, and it cannot decode DEFLATE with
        # a horizontal predictor. Handed such a file it does not fail: it returns
        # success and writes an output of NaN and 3.3e38, with one 512-column stripe
        # of plausible values at the left edge. Three builds and two wrong diagnoses
        # went into finding that, because the corruption is deterministic and
        # depends only on how the INPUT was compressed — so it survives changing the
        # streams, the extent and the tool's parameters. `assert_usable` below is the
        # guard that turns the next occurrence of this class into a loud failure.
        "tiled": True,
        "blockxsize": 512,
        "blockysize": 512,
        "BIGTIFF": "YES",
    }
    raster.UNCONDITIONED.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(raster.UNCONDITIONED, "w", **profile) as dst:
        dst.write(grid, 1)

    covered = int((grid != nodata).sum())
    # Most of the sea is masked out of Terrain 50; a node standing on nodata is at tidal
    # water (§6). Not all of it is: about 31,000 km2 of sea carries heights, and
    # `_ground` takes that out for the delineation (D-120).
    log.detail(
        f"    {covered / grid.size:.1%} of the national grid carries an elevation; "
        "the rest is sea, which the product masks out"
    )
    return {
        "tiles": placed,
        "tiles_available": len(members),
        "clipped_at_northing": top,
        "width": width,
        "height": height,
        "cell_m": cell,
        "bounds": [left, bottom, right, top],
        "land_cells": covered,
    }


def _ground() -> np.ndarray:
    """Where the delineation runs: cells that carry a height AND lie above high water.

    **"Has a height" is not "is ground" (D-119, D-120).** Terrain 50 masks most of the
    sea, but not all of it: about 31,000 km2 of sea carries heights, 99.7% of them at or
    below 0 m, through the Solway, the Firths, Morecambe Bay, the Wash and every large
    estuary. Treated as land, that water joined every river entering a firth into one
    sink, and the Nith, the Annan, the Clyde and the Isle of Bute came out as one basin.

    The line is Boundary-Line's `high_water`, polygonised exactly as the `high_water`
    stage does it, and NOT the `country_region` polygons. Those run past high water to
    the low-water limit (3,531 km2 more on this grid), so the Humber, the Severn below
    Gloucester and the inner Solway are inside them, and with that mask the Trent and
    the Ouse came out as one 22,100 km2 basin, the Severn and the Wye as one of
    15,611 km2, and the Eden, the Border Esk and the Annan as one. **A shared estuary is
    not a shared catchment**, and the high water line is where the estuary begins.
    """
    from rasterio.features import rasterize

    from .high_water import land_above_high_water

    with rasterio.open(raster.UNCONDITIONED) as ds:
        heights = ds.read(1)
        nodata = ds.nodata
        transform = ds.transform
    has_height = ~np.isclose(heights, nodata)
    above = rasterize(
        [(land_above_high_water(), 1)],
        out_shape=heights.shape,
        transform=transform,
        fill=0,
        dtype="uint8",
    ).astype(bool)
    ground = has_height & above
    sea_with_heights = has_height & ~above
    km2 = (abs(transform.a) ** 2) / 1e6
    log.detail(
        f"    {int(sea_with_heights.sum()) * km2:,.0f} km2 of Terrain 50 heights lie "
        f"below the high water line ({np.mean(heights[sea_with_heights] <= 0):.1%} of "
        f"them at or below 0 m) and are taken as sea; "
        f"{int(ground.sum()) * km2:,.0f} km2 of ground is delineated"
    )
    return ground


def _stream_cells(shape: tuple[int, int], transform) -> np.ndarray:
    """The cells the survey's channels run through, for the burn.

    Only `terrain.burn_forms` (conf/params.yml says why tidal water and canals are
    left out). A link outside the grid simply rasterises to nothing; it is counted, not
    dropped quietly, because a link with no terrain under it is itself a finding.
    """
    import shapely
    from rasterio.features import rasterize

    forms = config.param("terrain.burn_forms")
    placeholders = ", ".join(f"'{f}'" for f in forms)
    frame = db.df(
        f"SELECT link_id, ST_AsWKB(geom) AS wkb FROM link "
        f"WHERE form IN ({placeholders}) ORDER BY link_id"
    )
    excluded = db.scalar(
        f"SELECT count(*) FROM link WHERE form NOT IN ({placeholders})"
    )
    geoms = [shapely.from_wkb(bytes(w)) for w in frame["wkb"]]
    height, width = shape
    left, top = transform.c, transform.f
    box = shapely.box(left, top + height * transform.e, left + width * transform.a, top)
    outside = int((~shapely.intersects(box, geoms)).sum())
    cells = rasterize(
        ((g, 1) for g in geoms),
        out_shape=shape,
        transform=transform,
        fill=0,
        dtype="uint8",
    ).astype(bool)
    log.detail(
        f"    {len(geoms):,} links burned ({', '.join(forms)}) through "
        f"{int(cells.sum()):,} cells; {excluded:,} excluded by form and {outside:,} more "
        "lie wholly outside the terrain extent"
    )
    return cells


def _burn() -> int:
    """Burn the network into the surface, for delineation only, by a bounded depth.

    A 50 m surface gives no gradient at all across embanked or levelled ground, so
    without this the delineation wanders. Each cell a channel runs through is lowered
    by `terrain.burn_depth_m`, and the breaching that follows carves the rest.

    **Bounded, and not WhiteboxTools' `FillBurn`, which this stage used to call (D-120).**
    `FillBurn` lowers the channels by about 10,000 m and then fills. A trench that deep
    is lower than any watershed, so wherever the survey's channels join across a divide
    -- a feeder, a drain, a bifurcation -- the water follows the trench across it, and
    a river whose trench ends in a pit at its tidal limit drains through its neighbours'.
    Measured with the sea masked at high water: one basin of 24,197 km2 holding the
    Severn, the Trent, the Don and the Mersey, the Tweed with the Clyde, the Tay with
    the Forth. Its output was written and never read, which is why that was not seen.
    A burn no deeper than a few metres cannot carry water over a divide that the
    terrain can resolve, and Terrain 50's RMSE is about 4 m.

    The result is named `burned` so that `rewt.raster` will refuse to sample it for a
    direction check (D-007).
    """
    with rasterio.open(raster.UNCONDITIONED) as src:
        profile = src.profile
        dem = src.read(1)
        nodata = src.nodata
        transform = src.transform
    streams = _stream_cells(dem.shape, transform) & ~np.isclose(dem, nodata)
    depth = float(config.param("terrain.burn_depth_m"))
    dem[streams] -= depth
    profile.update(BIGTIFF="YES")
    with rasterio.open(raster.BURNED, "w", **profile) as dst:
        dst.write(dem, 1)
    # A burned surface is the terrain minus the burn depth. Britain's highest ground is
    # 1,345 m.
    raster.assert_usable(raster.BURNED, "the burn", (-500.0, 1400.0))
    log.detail(f"    {int(streams.sum()):,} cells lowered by {depth:g} m")
    return int(streams.sum())


def _sea_as_outlet(ground: np.ndarray) -> None:
    """Give the sea an elevation, so that water can leave the land.

    **The burned surface, and this is not a detail (D-120).** This read the
    unconditioned raster, so the burn written just before it reached nothing.

    A masked cell is a **wall**: WhiteboxTools will not route flow into nodata. Left
    that way, water cannot leave England and Wales at all, and the conditioning pools
    the entire country into whatever its lowest land cell happens to be. Measured: 72
    million cells — 88% of the land — draining to one node at -3.2 m in the Somerset
    Levels behind Bridgwater Bay, which is genuinely the lowest ground in the country
    and therefore a completely plausible-looking answer.

    So the sea — everything that is not `ground`, which includes the sea Terrain 50
    gives heights to — is written in below every land cell. It is not terrain and is
    never sampled as terrain: this raster exists only to delineate, it is named for what
    it is, and `rewt.raster` refuses it for any question about elevation.
    """
    with rasterio.open(raster.BURNED) as src:
        profile = src.profile
        dem = src.read(1)
        nodata = src.nodata

    from scipy import ndimage

    sea = ~ground
    land_min = float(dem[ground].min())
    sea_level = land_min - float(config.param("terrain.sea_depth_below_land_m"))

    # Only a MARGIN of sea is written in, not the whole of it. The sea has to be an
    # outlet at the coast and nowhere else, and giving all of it a value more than
    # doubles the conditioning's work for no gain. Beyond the margin the raster is
    # nodata, so the margin's outer rim is the edge of the data, which is what an
    # outlet is.
    margin_cells = int(config.param("terrain.sea_margin_cells"))
    near_land = ndimage.binary_dilation(ground, iterations=margin_cells)
    margin = sea & near_land
    dem[sea] = nodata
    dem[margin] = sea_level
    profile.update(BIGTIFF="YES")
    with rasterio.open(raster.HYDRO, "w", **profile) as dst:
        dst.write(dem, 1)
    log.detail(
        f"    a {margin_cells * 50:,.0f} m sea margin -- {int(margin.sum()):,} cells "
        f"-- set to {sea_level:,.1f} m, below the lowest ground at {land_min:,.1f} m, "
        "so that coastal water has somewhere to go"
    )


# WhiteboxTools' D8 pointer: 64 128 1 / 32 . 2 / 16 8 4, and 0 for no flow.
_D8_STEP = {1: (-1, 1), 2: (0, 1), 4: (1, 1), 8: (1, 0), 16: (1, -1), 32: (0, -1),
            64: (-1, -1), 128: (-1, 0)}


def _pour_points(ground: np.ndarray, transform) -> tuple[Path, int]:
    """River mouths: the last cell of ground on the way to the sea, for every node.

    A basin has one outlet, which is what makes "what share of this basin can reach its
    own sea?" a complete question (PLAN.md §6). Delineating to the edge of the data
    cannot give that, because a connected sea is one edge and would return one basin
    for the country.

    **Traced, not snapped (D-120).** These were the survey's tidal termini snapped to
    the largest flow accumulation within 500 m. With the sea masked at high water most
    termini stand in it, and a snap on a flat sea finds nothing. So the flow is followed
    instead: from every node of the survey that stands on ground, down the D8 pointer to
    the last cell of ground before the sea. That cell is where that node's water meets
    the sea, every node is upstream of its own mouth by construction, and a mouth
    reached by any node is a pour point if at least `basins.flow_accumulation_cells`
    drain to it. Smaller ones are a reporting granularity, not a catchment.

    Nodes are taken from anywhere, including Scotland, because the Border Esk's mouth
    is in Dumfriesshire and a basin seeded only inside England and Wales would strand it.
    """
    import geopandas as gpd

    nodes = db.df("SELECT node_id, easting, northing FROM node ORDER BY node_id")
    if nodes.empty:
        raise StageError("node is empty; there is nothing to delineate to")
    height, width = ground.shape
    with rasterio.open(raster.D8_POINTER) as ds:
        pointer = ds.read(1)
        rows, cols = raster.grid_indices(
            ds, nodes["easting"].to_numpy(), nodes["northing"].to_numpy()
        )
    inside = (rows >= 0) & (rows < height) & (cols >= 0) & (cols < width)
    start = np.flatnonzero(inside)
    start = start[ground[rows[start], cols[start]]]
    r, c = rows[start].copy(), cols[start].copy()

    dr = np.zeros(256, dtype=np.int64)
    dc = np.zeros(256, dtype=np.int64)
    for code, (y, x) in _D8_STEP.items():
        dr[code], dc[code] = y, x
    active = np.ones(len(r), dtype=bool)
    pit = np.zeros(len(r), dtype=bool)
    for _ in range(height * width):
        idx = np.flatnonzero(active)
        if not len(idx):
            break
        code = pointer[r[idx], c[idx]].astype(np.int64)
        valid = np.isin(code, list(_D8_STEP))
        pit[idx[~valid]] = True
        nr = r[idx] + dr[np.where(valid, code, 0)]
        nc = c[idx] + dc[np.where(valid, code, 0)]
        off = (nr < 0) | (nr >= height) | (nc < 0) | (nc >= width)
        to_sea = off | ~ground[np.clip(nr, 0, height - 1), np.clip(nc, 0, width - 1)]
        stop = ~valid | to_sea
        active[idx[stop]] = False
        go = idx[~stop]
        r[go], c[go] = nr[~stop], nc[~stop]
    if active.any():  # pragma: no cover - a D8 pointer from a breached surface has no cycle
        raise StageError(f"{int(active.sum())} flow paths never reached the sea")

    del pointer
    mouths = pd.DataFrame({"row": r[~pit], "col": c[~pit]}).drop_duplicates()
    with rasterio.open(raster.FLOW_ACC) as ds:
        mx = transform.c + (mouths["col"].to_numpy() + 0.5) * transform.a
        my = transform.f + (mouths["row"].to_numpy() + 0.5) * transform.e
        mouths["cells"] = [v[0] for v in ds.sample(zip(mx, my))]
    minimum = float(config.param("basins.flow_accumulation_cells"))
    kept = mouths[mouths["cells"] >= minimum].sort_values(["row", "col"])
    if kept.empty:
        raise StageError("no node's water reaches the sea; there is nothing to delineate to")
    kept = kept.assign(pid=np.arange(1, len(kept) + 1))
    x = transform.c + (kept["col"].to_numpy() + 0.5) * transform.a
    y = transform.f + (kept["row"].to_numpy() + 0.5) * transform.e
    gdf = gpd.GeoDataFrame(
        {"pid": kept["pid"].to_numpy()},
        geometry=gpd.points_from_xy(x, y),
        crs=config.param("crs.working"),
    )
    out = paths.INTERIM / "pour_points.shp"
    for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        out.with_suffix(suffix).unlink(missing_ok=True)
    gdf.to_file(out)
    log.detail(
        f"    {len(start):,} of {len(nodes):,} survey nodes stand on ground; their water "
        f"meets the sea at {len(mouths):,} mouths, {len(kept):,} of them draining at "
        f"least {minimum:,.0f} cells; {int(pit.sum()):,} reach a cell with no outflow"
    )
    return out, len(kept)


def _whitebox():
    import whitebox

    wbt = whitebox.WhiteboxTools()
    wbt.set_verbose_mode(False)
    wbt.set_working_dir(str(paths.INTERIM.resolve()))
    # ONE PROCESS, AND THIS IS A CORRECTNESS SETTING RATHER THAN A TUNING ONE.
    # `breach_depressions_least_cost` is not deterministic when it threads: measured on
    # the burned national surface, two runs over a byte-identical input produced
    # different rasters (sha 3b40f5b3… and 7b54eef1…), and a third, single-threaded,
    # produced a third. Two single-threaded runs then agreed exactly (12bec237…).
    #
    # The cost is nothing. 452 s single-threaded against 451 s threaded — the tool was
    # buying non-determinism for no speed whatever.
    #
    # It matters because the conditioning decides the delineation. One threaded run
    # merged the Midlands and the Scottish border into a single 18,148 km² "basin",
    # caught only because §1's northern-edge invariant refused it. And PLAN.md §9 asks
    # for the same output from the same inputs twice, which nothing in a threaded run
    # can promise.
    wbt.set_max_procs(1)
    version = wbt.version().splitlines()[0]
    if WBT_VERSION not in version:
        raise StageError(
            f"WhiteboxTools reports {version!r}, not {WBT_VERSION}. A hydrology tool "
            "that changes its breaching algorithm moves every basin boundary in the "
            "country; pin the version or record the change in DECISIONS.md."
        )
    return wbt


def _inputs_digest() -> dict:
    """What this stage actually reads: the acquired tiles and Boundary-Line, and the
    survey's links and nodes. **Add a column or a table here when the stage starts
    reading one** — what is missing from this digest is invisible to the cache (D-107)."""
    out = {}
    for source in ("os_terrain_50", "os_boundary_line"):
        acq = acquire.acquisition(source)
        out[source] = [acq.issue, acq.sha256] if acq else None
    if not paths.DB_PATH.exists():
        return out
    con = db.current()
    context = db.session(read_only=True) if con is None else contextlib.nullcontext(con)
    with context as con:
        have = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables").fetchall()}
        for table, columns in (
            ("link", "link_id, form, from_node, to_node, ST_AsWKB(geom)"),
            ("node", "node_id, terminus, easting, northing"),
        ):
            if table in have:
                out[table] = [str(v) for v in con.execute(
                    f"SELECT count(*), bit_xor(hash({columns})) FROM {table}").fetchone()]
    return out


@PIPELINE.stage(
    "terrain",
    "Terrain 50 mosaic, and the conditioned surface basins are delineated on",
    reads=["raw_os_terrain_50", "raw_os_boundary_line", "link", "node"],
    writes=[
        "terrain50_unconditioned",
        "terrain50_conditioned",
        "terrain50_d8_pointer",
        "terrain50_basins",
    ],
    params=["terrain", "crs", "basins"],
    sources=["os_terrain_50", "os_boundary_line"],
    content=lambda: _inputs_digest(),
    plumbing=("rewt", "rewt.acquire", "rewt.config", "rewt.db", "rewt.paths",
              "rewt.pipeline", "rewt.report"),
)
def run() -> dict:
    detail = _mosaic()

    log.info("  where the ground ends: Terrain 50 above the high water line (D-120)")
    ground = _ground()
    detail["ground_cells"] = int(ground.sum())

    log.info("  burning the network for delineation (never for a direction check)")
    detail["burned_cells"] = _burn()

    _sea_as_outlet(ground)

    wbt = _whitebox()
    log.info("  breaching depressions — breach, do not fill (PLAN.md §5)")
    max_dist = int(config.param("terrain.breach_max_dist_cells"))
    rc = wbt.breach_depressions_least_cost(
        dem=raster.HYDRO.name,
        output=raster.CONDITIONED.name,
        dist=max_dist,
        fill=True,
    )
    if rc != 0:
        raise StageError(f"WhiteboxTools breach_depressions_least_cost returned {rc}")
    raster.assert_usable(
        raster.CONDITIONED,
        "WhiteboxTools breach_depressions_least_cost",
        (-600.0, 1400.0),
    )

    # Check the conditioning rather than assume it. A cell with no downslope neighbour
    # is a place the water cannot leave; a surface still full of them will delineate
    # basins that are an artefact of the conditioning rather than of the terrain.
    log.info("  checking the conditioned surface for cells water cannot leave")
    no_flow = paths.INTERIM / "terrain50_no_flow_cells.tif"
    rc = wbt.find_no_flow_cells(dem=raster.CONDITIONED.name, output=no_flow.name)
    if rc != 0:
        raise StageError(f"WhiteboxTools find_no_flow_cells returned {rc}")
    with rasterio.open(no_flow) as ds:
        flags = ds.read(1)
    stuck = int(np.count_nonzero(np.isfinite(flags) & (flags > 0) & ground))
    log.detail(
        f"    {stuck:,} cells of ground have no downslope neighbour after breaching "
        f"({stuck / detail['ground_cells']:.4%} of ground)"
    )
    detail["no_flow_cells"] = stuck

    log.info("  D8 flow pointer and flow accumulation")
    for fn, kwargs in (
        (wbt.d8_pointer, {"dem": raster.CONDITIONED.name, "output": raster.D8_POINTER.name}),
        (
            wbt.d8_flow_accumulation,
            {
                "i": raster.CONDITIONED.name,
                "output": raster.FLOW_ACC.name,
                "out_type": "cells",
            },
        ),
    ):
        rc = fn(**kwargs)
        if rc != 0:
            raise StageError(f"WhiteboxTools {fn.__name__} returned {rc}")

    # Delineate to river mouths, not to the edge of the data. `Basins` delineates
    # everything draining to the data edge, and with the sea written in as an outlet
    # that edge is one connected surface — so it returns the country as a single basin.
    # A catchment per river mouth is both what §4.1 needs and what makes
    # `basin.outlet_node` mean something.
    log.info("  delineating a catchment for each river mouth")
    with rasterio.open(raster.UNCONDITIONED) as ds:
        transform = ds.transform
    pour, detail["pour_points"] = _pour_points(ground, transform)
    rc = wbt.watershed(
        d8_pntr=raster.D8_POINTER.name,
        pour_pts=pour.name,
        output=raster.BASINS.name,
    )
    if rc != 0:
        raise StageError(f"WhiteboxTools watershed returned {rc}")
    raster.assert_usable(raster.BASINS, "WhiteboxTools watershed", (1.0, 5e6))

    # The sea is in the conditioned surface as an outlet; it is not land and is not in
    # any basin. Mask it back out, so a basin's area is an area of ground.
    with rasterio.open(raster.BASINS) as ds:
        band = ds.read(1)
        profile = ds.profile
        bnd = ds.nodata if ds.nodata is not None else -32768.0
    band = np.where(ground, band, bnd)
    # A basin is numbered by its pour point, and nothing downstream may assume that
    # without it being checked: each pour point must stand in the basin of its own id.
    import geopandas as gpd

    points = gpd.read_file(pour)
    pr, pc = rasterio.transform.rowcol(
        transform, points.geometry.x.to_numpy(), points.geometry.y.to_numpy(), op=np.floor
    )
    pr, pc = np.asarray(pr, dtype=np.int64), np.asarray(pc, dtype=np.int64)
    wrong = int((band[pr, pc] != points["pid"].to_numpy()).sum())
    if wrong:
        raise StageError(
            f"{wrong:,} of {len(points):,} pour points do not stand in the basin "
            "numbered for them; WhiteboxTools' watershed has changed how it numbers"
        )
    profile.update(BIGTIFF="YES")
    with rasterio.open(raster.BASINS, "w", **profile) as dst:
        dst.write(band, 1)

    ids, counts = np.unique(band[band != bnd], return_counts=True)
    km2 = counts * (detail["cell_m"] ** 2) / 1e6
    log.done(f"{len(ids):,} basins delineated to river mouths")
    if len(ids):
        # Report the shape, not the count. A plausible number of basins with one of
        # them holding most of the country is the failure this stage has already had
        # twice, and it is invisible in any total.
        log.detail(
            f"    largest {km2.max():,.0f} km2 ({km2.max() / km2.sum():.1%} of the "
            f"delineated area), median {np.median(km2):,.1f} km2, "
            f"{int((km2 >= 100).sum()):,} over 100 km2"
        )
        detail["largest_basin_km2"] = round(float(km2.max()), 1)
        detail["largest_basin_share"] = round(float(km2.max() / km2.sum()), 4)

    detail["basins_delineated"] = int(len(ids))
    detail["whitebox"] = WBT_VERSION
    return detail
