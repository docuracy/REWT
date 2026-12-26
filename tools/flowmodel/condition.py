#!/usr/bin/env python3
"""Condition Terrain 50 with the c.1550 network and derive its D8 flow pointer (flow model, D-130).

    .venv/bin/python tools/flowmodel/condition.py

The existing `terrain50_*` rasters were burned with the MODERN network (canal trenches and
reservoir outlines stamped in). This burns the network of the open release instead: every
non-tidal link of rewt-c1550-open-flow.gpkg, `terrain.burn_depth_m` deep, on the same ground and
sea mask as rewt/stages/terrain.py, then breaches (single process: it is non-deterministic when
threaded, see that module) and writes the D8 pointer. Output: data/interim/flow/.
The burned surface is for delineation only and is never sampled for elevation or direction (D-007).
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "interim" / "flow"
FLOWGPKG = ROOT / "data/interim/precanal/release/rewt-c1550-open-flow.gpkg"
RAW = ROOT / "data/interim/terrain50_unconditioned.tif"
HYDRO = ROOT / "data/interim/terrain50_hydro_conditioned_sea.tif"
BURN_M, BREACH_CELLS = 5.0, 10          # conf/params.yml terrain.burn_depth_m, breach_max_dist_cells


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.open(RAW) as s:
        dem, nodata, profile, tr = s.read(1), s.nodata, s.profile, s.transform
    with rasterio.open(HYDRO) as s:
        hyd = s.read(1)
    valid = hyd != nodata
    sea_level = float(hyd[valid].min())
    ground = valid & (hyd > sea_level + 1.0) & (dem != nodata)
    print(f"ground cells {int(ground.sum()):,}; sea level {sea_level:.1f}", flush=True)
    links = gpd.read_file(FLOWGPKG, layer="links")
    links = links[links.form != "tidalRiver"]
    cells = rasterize(((g, 1) for g in links.geometry), out_shape=dem.shape, transform=tr, fill=0,
                      dtype="uint8").astype(bool) & ground
    print(f"{len(links):,} links burned through {int(cells.sum()):,} cells", flush=True)
    dem[cells] -= BURN_M
    sea = ~ground
    margin = sea & valid                       # the margin of sea written into the hydro raster
    dem[sea] = nodata
    dem[margin] = hyd[margin]
    profile.update(BIGTIFF="YES")
    burned = OUT / "burned_sea.tif"
    with rasterio.open(burned, "w", **profile) as d:
        d.write(dem, 1)
    del dem, hyd
    import whitebox
    w = whitebox.WhiteboxTools()
    w.set_verbose_mode(False)
    w.set_working_dir(str(OUT.resolve()))
    w.set_max_procs(1)
    for fn, kw in ((w.breach_depressions_least_cost, dict(dem="burned_sea.tif", output="conditioned.tif",
                                                          dist=BREACH_CELLS, fill=True)),
                   (w.d8_pointer, dict(dem="conditioned.tif", output="d8.tif"))):
        rc = fn(**kw)
        print(fn.__name__, rc, flush=True)
        if rc != 0:
            raise SystemExit(f"{fn.__name__} returned {rc}")
    np.save(OUT / "ground.npy", np.packbits(ground))
    print("done", flush=True)


if __name__ == "__main__":
    main()
