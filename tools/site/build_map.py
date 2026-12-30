"""Tiles for the site's map: the c.1550 network, each link carrying its mean annual flow.

    .venv/bin/python tools/site/build_map.py [OUT.pmtiles]

Reads `data/interim/precanal/release/rewt-c1550-open-flowmodel.gpkg` (the flow model's output) and writes a
PMTiles archive with GDAL (no tippecanoe needed). The links go into three layers by flow so that the small
streams only appear when the map is zoomed in, and the big rivers are always there. Nothing is dropped at
any zoom beyond that: a stream that is not drawn yet is in a later layer, not lost.

What the tiles carry: name, q (mean annual flow, m3/s, 3 significant figures), area (catchment, km2),
kind (how the line got into the network: os, traced, join, adopted), tidal, scotland (the flow is only
part of the story: the basin drains through Scotland, so the value is a lower bound).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "interim" / "precanal" / "release" / "rewt-c1550-open-flowmodel.gpkg"
OUT = ROOT / "data" / "site" / "rewt-c1550-flow.pmtiles"

# layer, lowest flow in it (m3/s), first zoom at which it is drawn
LAYERS = [("major", 5.0, 3), ("middle", 0.5, 5), ("small", 0.0, 9)]
MAXZOOM = 12
KIND = {"OS Open Rivers": "os", "OS Open Rivers (split)": "os", "traced": "traced",
        "join (stands for a gap of the survey)": "join"}


def sig3(x: float) -> float:
    return float(f"{x:.3g}")


def main(out: Path = OUT) -> None:
    g = gpd.read_file(SRC, layer="links")
    kind = g["origin"].map(KIND).fillna("adopted")
    t = gpd.GeoDataFrame({
        "name": g["name"].fillna("").astype(str),
        "q": [sig3(v) for v in g["q_mean_m3s"].fillna(0).to_numpy()],
        "area": [sig3(v) for v in g["area_km2"].fillna(0).to_numpy()],
        "kind": kind,
        "tidal": g["tidal"].fillna(False).astype(int),
        "scotland": (g["flow_scope"] == "via_scotland").astype(int),
    }, geometry=g.geometry, crs=g.crs)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    conf = {}
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "layers.gpkg"
        hi = np.inf
        for name, lo, z in LAYERS:
            sub = t[(t["q"] >= lo) & (t["q"] < hi)] if lo > 0 else t[t["q"] < hi]
            sub.to_file(tmp, layer=name, driver="GPKG")
            conf[name] = {"target_name": name, "minzoom": z, "maxzoom": MAXZOOM}
            print(f"{name}: {len(sub):,} links, {g.length_m[sub.index].sum() / 1000:,.0f} km, from zoom {z}")
            hi = lo
        subprocess.run(["ogr2ogr", "-f", "PMTiles", str(out), str(tmp), "-dsco", "MINZOOM=3",
                        "-dsco", f"MAXZOOM={MAXZOOM}", "-dsco", f"CONF={json.dumps(conf)}",
                        "-dsco", "SIMPLIFICATION=2", "-dsco", "NAME=REWT c.1550 network",
                        "-dsco", "DESCRIPTION=Mean annual flow on every link of the c.1550 river network"],
                       check=True)
    print(f"{out}: {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
