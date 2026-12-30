#!/usr/bin/env python3
"""The stretches of river that Oksanen (2019, CC BY 4.0) records as navigable before 1348, drawn on our links.

    .venv/bin/python tools/router/navigable_layer.py [DIR_OF_OKSANEN_SHAPEFILES]

Our own links are drawn, not Oksanen's lines, which are of a different order of accuracy
(docs/evidence.md). A link counts when at least half its length lies within BUFFER_M of an Oksanen course:
`direct` for his direct-evidence courses, `indirect` for his indirect-evidence courses. Neighbouring links of the
same class are merged. Output: docs/viewer/navigable.geojson (WGS84).
"""
from __future__ import annotations

import json
import sys
import zipfile
import tempfile
from pathlib import Path

import geopandas as gpd
import shapely
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
FLOWMODEL = ROOT / "data/interim/precanal/release/rewt-c1550-open-flowmodel.gpkg"
OUT = ROOT / "docs/viewer/navigable.geojson"
DEFAULT = Path.home() / "PycharmProjects/premodern-rivers/data/raw/oksanen"
BUFFER_M = 60.0
SHARE = 0.5


def load(dirpath: Path, name: str) -> gpd.GeoDataFrame:
    z = dirpath / f"{name}.zip"
    z = z if z.exists() else None
    if z is None:
        shp = next(dirpath.glob(f"**/{name}.shp"))
        return gpd.read_file(shp).to_crs(27700)
    tmp = Path(tempfile.mkdtemp())
    zipfile.ZipFile(z).extractall(tmp)
    return gpd.read_file(next(tmp.glob("**/*.shp"))).to_crs(27700)


def main() -> None:
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    links = gpd.read_file(FLOWMODEL, layer="links")
    links = links[~links.get("tidal", False).astype(bool)] if "tidal" in links else links
    cover = {}
    for cls, name in (("direct", "direct_evidence"), ("indirect", "indirect_evidence")):
        g = load(d, name)
        buf = shapely.union_all(g.geometry.buffer(BUFFER_M).values)
        shapely.prepare(buf)
        share = links.geometry.apply(lambda ln: ln.intersection(buf).length / ln.length if ln.length else 0.0)
        cover[cls] = share
    cls = links.assign(
        cls=["direct" if cover["direct"][i] >= SHARE else "indirect" if cover["indirect"][i] >= SHARE else None
             for i in links.index])
    cls = cls[cls.cls.notna()]
    T = Transformer.from_crs(27700, 4326, always_xy=True)
    feats, km = [], {}
    for c, grp in cls.groupby("cls"):
        merged = shapely.line_merge(shapely.union_all(grp.geometry.values))
        parts = list(merged.geoms) if merged.geom_type == "MultiLineString" else [merged]
        km[c] = sum(p.length for p in parts) / 1000
        for p in parts:
            p = shapely.simplify(p, 20.0)
            xs, ys = T.transform(*zip(*p.coords))
            feats.append({"type": "Feature", "properties": {"class": c},
                          "geometry": {"type": "LineString", "coordinates": [[round(x, 5), round(y, 5)] for x, y in zip(xs, ys)]}})
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    print({k: round(v) for k, v in km.items()}, "km;", len(feats), "lines;", round(OUT.stat().st_size / 1000), "kB")


if __name__ == "__main__":
    main()
