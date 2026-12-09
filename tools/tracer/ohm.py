"""OpenHistoricalMap's waterway lines for England and Wales, for the network editor (D-125).

    from ohm import load
    gdf = load()        # EPSG:27700: ohm_id, name, waterway, lic, start_date, end_date, geometry

Read from the extract the precanal evidence already holds
(`data/interim/precanal/evidence/ohm_ways.gpkg`, `tools/precanal/evidence.py`), cut to England
and Wales and cached beside it as `ohm_ew.gpkg`. **Nothing here is committed or published**:
80% of this is the undated 2013 OSM seed, CC BY-SA 2.0 (see `lic`), and `data/interim/` is
gitignored. The editor shows it as an unlinked layer for a person to adopt from; it never
feeds connectedness.

Limits. The extract is a whole-OHM pull that includes Ireland, Scotland and the Continent;
this keeps ways with a point inside England or Wales (Boundary-Line country polygons, whose
edge runs to the low-water limit, plus CLIP_M). Only line waterways are kept: area outlines
(riverbank, bank), weirs, dams and boatyards are not channels. Whole ways are kept, not
clipped, so a way crossing the border runs on into Scotland.
"""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import shapely

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SOURCE = ROOT / "data" / "interim" / "precanal" / "evidence" / "ohm_ways.gpkg"
CACHE = ROOT / "data" / "interim" / "precanal" / "evidence" / "ohm_ew.gpkg"
CHANNELS = ("river", "stream", "canal", "ditch", "drain", "dock")
CLIP_M = 2000          # the margin round the country polygons, as in the source appraisal
COLUMNS = ["ohm_id", "name", "waterway", "lic", "start_date", "end_date", "geometry"]


def load(refresh: bool = False) -> gpd.GeoDataFrame:
    """England and Wales channels from OHM, EPSG:27700. Raises FileNotFoundError, saying
    what is missing, where the extract is not on disk."""
    if CACHE.exists() and not refresh and CACHE.stat().st_mtime >= SOURCE.stat().st_mtime:
        return gpd.read_file(CACHE)
    if not SOURCE.exists():
        raise FileNotFoundError(f"the OHM extract is not at {SOURCE}")
    from rewt import basins

    g = gpd.read_file(SOURCE)
    g = g[g["waterway"].isin(CHANNELS)]
    area = shapely.buffer(basins.country_polygon(["England", "Wales"]), CLIP_M)
    shapely.prepare(area)
    g = g[shapely.intersects(area, g.geometry.to_numpy())]
    g = g.assign(name=g["name"].fillna(""), start_date=g["start_date"].fillna(""),
                 end_date=g["end_date"].fillna(""))
    g = g[COLUMNS].sort_values("ohm_id").reset_index(drop=True)
    g.to_file(CACHE, driver="GPKG")
    return g
