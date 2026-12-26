#!/usr/bin/env python3
"""Local catchment area and runoff for every link of the c.1550 network (flow model, D-130).

    .venv/bin/python tools/flowmodel/catchments.py     (after condition.py)

Every ground cell of the Terrain 50 grid is labelled with the FIRST channel its D8 flow path reaches
(the pointer comes from the surface burned with this network), by pointer jumping. The channel cells are
the rasterised links. Per link: the area labelled to it, its runoff, and how much of that area lies in
Scotland (water entering from over the border). Cells whose path leaves the land before meeting a channel
are counted as `unrouted` (coastal strips), never dropped quietly.

RAINFALL: HadUK-Grid 1 km annual totals, 1961-1990 mean (Met Office, OGL v3): the only baseline held, not
the climate of c.1550. RUNOFF: rain minus Turc's actual evapotranspiration, E = P / sqrt(0.9 + (P/L)^2),
L = 300 + 25 T + 0.05 T^3, with the air temperature T = 10.3 - 0.0065 z from the cell's height (an
independent formula, not fitted to gauges: the gauges measure a different, regulated network).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import netCDF4 as nc
import numpy as np
import rasterio
from rasterio.features import rasterize

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/interim/flow"
FLOWGPKG = ROOT / "data/interim/precanal/release/rewt-c1550-open-flow.gpkg"
RAW = ROOT / "data/interim/terrain50_unconditioned.tif"
HADUK = sorted((ROOT / "data/raw/haduk_grid").glob("rainfall_hadukgrid_uk_1km_ann_*.nc"))
BDL = ROOT / "data/raw/os_boundary_line/extracted/Data/bdline_gb.gpkg"
STEP = {1: (-1, 1), 2: (0, 1), 4: (1, 1), 8: (1, 0), 16: (1, -1), 32: (0, -1), 64: (-1, -1), 128: (-1, 0)}
T0, LAPSE = 10.3, 0.0065


def rainfall_mm() -> tuple[np.ndarray, dict]:
    """Mean annual rainfall of the held years on the 1 km HadUK grid, x edge -200000 m, y edge -200000 m."""
    acc = None; yrs = 0
    for f in HADUK:
        with nc.Dataset(f) as d:
            r = np.ma.filled(d["rainfall"][0].astype("float32"), np.nan)
        acc = r if acc is None else acc + r
        yrs += 1
    mean = acc / yrs
    # the grid has no value over a few coastal and estuarine cells: take the nearest one that has
    from scipy import ndimage
    hole = ~np.isfinite(mean)
    near = ndimage.distance_transform_edt(hole, return_distances=False, return_indices=True)
    filled = mean[tuple(near)]
    return filled, {"years": yrs, "first": HADUK[0].name[-16:-3], "last": HADUK[-1].name[-16:-3],
                    "cells_filled_from_nearest": int(hole.sum())}


def main() -> None:
    links = gpd.read_file(FLOWGPKG, layer="links")
    m = len(links)
    with rasterio.open(RAW) as s:
        dem = s.read(1); nodata = s.nodata; tr = s.transform; shape = dem.shape
    H, W = shape
    ground = np.unpackbits(np.load(OUT / "ground.npy"))[: H * W].reshape(shape).astype(bool)
    print("ground", int(ground.sum()), flush=True)
    chan = rasterize(((g, i + 1) for i, g in enumerate(links.geometry)), out_shape=shape, transform=tr, fill=0,
                     dtype="int32")
    chan[~ground] = 0                                 # a channel cell in the sea margin carries no land
    isch = chan > 0
    print("channel cells", int(isch.sum()), "links with a cell", len(np.unique(chan[isch])), "of", m, flush=True)
    with rasterio.open(OUT / "d8.tif") as s:
        ptr = s.read(1)
    # the cell each ground cell drains to (flat index), or itself where the water leaves the land / is a pit
    idx = np.arange(H * W, dtype=np.int32).reshape(shape)
    nxt = idx.copy()
    for code, (dr, dc) in STEP.items():
        sel = ground & (ptr == code)
        r, c = np.nonzero(sel)
        nr, nc_ = r + dr, c + dc
        ok = (nr >= 0) & (nr < H) & (nc_ >= 0) & (nc_ < W)
        r, c, nr, nc_ = r[ok], c[ok], nr[ok], nc_[ok]
        land = ground[nr, nc_]
        nxt[r[land], c[land]] = idx[nr[land], nc_[land]]
    del ptr
    nxt[isch] = idx[isch]                              # a channel cell is where a path ends
    jump = nxt.ravel()
    for it in range(64):
        j2 = jump[jump]
        if np.array_equal(j2, jump):
            break
        jump = j2
    print("pointer jumping settled after", it + 1, "passes", flush=True)
    final = jump.reshape(shape)
    lab = np.where(ground, chan.ravel()[final.ravel()].reshape(shape), 0)       # 0: no channel reached
    del final, jump, nxt, idx
    # Land whose water reaches the sea within 250 m of a tidal link drains to that link: the estuaries are
    # not ground, so their channels were dropped above and the cells beside them were left unrouted
    from scipy import ndimage
    tidal = links.form.to_numpy() == "tidalRiver"
    tid = rasterize(((g, i + 1) for i, (g, t) in enumerate(zip(links.geometry, tidal)) if t),
                    out_shape=shape, transform=tr, fill=0, dtype="int32")
    dist, near = ndimage.distance_transform_edt(tid == 0, return_distances=True, return_indices=True)
    take = ground & (lab == 0) & (dist <= 5.0)
    lab[take] = tid[near[0][take], near[1][take]]
    tidal_taken = float(take.sum()) * 2500.0 / 1e6
    del dist, near, tid
    print(f"{tidal_taken:,.0f} km2 beside tidal links given to them", flush=True)
    np.save(OUT / "label.npy", lab.astype(np.int32))
    # rainfall and runoff per cell
    P1, info = rainfall_mm()
    rows, cols = np.mgrid[0:H, 0:W] if False else (None, None)
    py = np.minimum(((tr.f - (np.arange(H) + 0.5) * 50.0 + 200000.0) // 1000).astype(int), P1.shape[0] - 1)
    px = np.minimum(((tr.c + (np.arange(W) + 0.5) * 50.0 + 200000.0) // 1000).astype(int), P1.shape[1] - 1)
    cell_area = 2500.0
    # per row, to hold memory down
    runoff = np.zeros(m + 1); area = np.zeros(m + 1); rain_sum = np.zeros(m + 1)
    scot = np.zeros(m + 1)
    cr = gpd.read_file(BDL, layer="country_region")
    sc = cr[cr["Name"].str.contains("Scotland")] if "Name" in cr else cr[cr.iloc[:, 1].astype(str).str.contains("Scotland")]
    scot_mask = rasterize(((g, 1) for g in sc.geometry), out_shape=shape, transform=tr, fill=0, dtype="uint8").astype(bool)
    unrouted = 0.0; total_runoff = 0.0; ground_area = 0.0; nan_rain = 0
    for r0 in range(0, H, 500):
        r1 = min(r0 + 500, H)
        g = ground[r0:r1]
        P = P1[py[r0:r1]][:, px]                                              # (rows, W)
        z = np.where(dem[r0:r1] == nodata, 0.0, dem[r0:r1])
        T = T0 - LAPSE * np.clip(z, 0, None)
        L = 300 + 25 * T + 0.05 * T ** 3
        with np.errstate(invalid="ignore", divide="ignore"):
            E = P / np.sqrt(0.9 + (P / L) ** 2)
        R = np.clip(P - E, 0, None)                                           # mm per year
        bad = g & ~np.isfinite(R)
        nan_rain += int(bad.sum())
        R = np.where(g & np.isfinite(R), R, 0.0)
        vol = R / 1000.0 * cell_area                                          # m3 per year
        lb = lab[r0:r1]
        k = lb[g].ravel()
        np.add.at(runoff, k, vol[g].ravel()); np.add.at(area, k, cell_area)
        np.add.at(rain_sum, k, np.where(np.isfinite(P[g]), P[g], 0.0))
        ks = lb[g & scot_mask[r0:r1]].ravel()
        np.add.at(scot, ks, cell_area)
        ground_area += float(g.sum()) * cell_area
    unrouted = area[0]; total_runoff = float(runoff.sum())
    ew_unrouted_pits = None
    ew_ground = float((ground & ~scot_mask).sum()) * cell_area
    ew_unrouted = float((ground & ~scot_mask & (lab == 0)).sum()) * cell_area
    out = links[["link_id"]].copy()
    out["local_area_km2"] = area[1:] / 1e6
    out["local_runoff_m3yr"] = runoff[1:]
    out["local_rain_cells_mm_sum"] = rain_sum[1:]
    out["local_area_scotland_km2"] = scot[1:] / 1e6
    out["channel_cells"] = np.bincount(chan[isch], minlength=m + 1)[1:]
    out.to_parquet(OUT / "local.parquet")
    man = {"rain": info, "ground_km2": ground_area / 1e6, "labelled_km2": float(area[1:].sum()) / 1e6,
           "tidal_edge_km2": tidal_taken, "unrouted_km2": unrouted / 1e6, "ew_ground_km2": ew_ground / 1e6, "ew_unrouted_km2": ew_unrouted / 1e6, "nonfinite_rain_cells": nan_rain,
           "links_with_no_cell": int((out.channel_cells == 0).sum()),
           "links_with_area": int((out.local_area_km2 > 0).sum())}
    (OUT / "catchments.json").write_text(json.dumps(man, indent=2))
    print(json.dumps(man, indent=1))


if __name__ == "__main__":
    main()
