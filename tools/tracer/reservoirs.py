"""Reservoir water bodies for the network editor's review list (D-125).

    from reservoirs import features
    features(net)   # [{feature_id, name, polygon_27700, link_idx, ...}]

The selection is `gen_reservoirs.py`'s, imported rather than copied (EIDC inventory, OGL v3;
England and Wales; those finished before the first edition survey left out; a pumped or
bank-sided reservoir kept only where a river line runs through its water). What this adds is
the links of the network that run through the water.

The database is read once, by `build()`, into a gitignored cache
(`data/interim/precanal/evidence/reservoir_bodies.gpkg`): `features(net)` itself never opens
it, so a server that has already read the network does not need a second connection. The
cache is rebuilt when absent or older than the database or the inventory.

`feature_id` is `res:<OS water-body id>`: it survives a rebuild of the network, where an
array position would not. Two inventory rows on one water body make one feature.

A link "runs through the water" when it is lake-form or inland-river-form and at least THROUGH_SHARE
of its length lies inside the outline. Canal-form links are not offered here: a canal beside
a reservoir is the canal list's business.
"""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

CACHE = ROOT / "data" / "interim" / "precanal" / "evidence" / "reservoir_bodies.gpkg"
THROUGH_SHARE = 0.5
FORMS = ("lake", "inlandRiver")


def build() -> gpd.GeoDataFrame:
    """Select the water bodies (as gen_reservoirs.main does) and cache them. Reads the
    database read-only, briefly."""
    import gen_reservoirs as G
    from rewt import db

    found: dict[str, dict] = {}
    with db.session(read_only=True) as con:
        for r in G.inventory():
            at = {"e": float(r["Easting"]), "n": float(r["Northing"])}
            country = con.execute(G._COUNTRY, at).fetchone()
            if not country or country[0] not in ("England", "Wales"):
                continue
            year = int(r["Completion_date"][:4]) if r["Completion_date"][:4].isdigit() else None
            if year and year < G.FIRST_EDITION_FROM:
                continue
            water = con.execute(G._NEAREST, {**at, "near": G.NEAR_M, "area": G.MIN_AREA_M2}
                                ).fetchone()
            if not water:
                continue
            key, area = water[0], water[1]
            if (r["Res_type"] != "Impounding"
                    and con.execute(G._THROUGH, {"id": key}).fetchone()[0] < G.MIN_LINE_M):
                continue
            got = found.setdefault(key, {"names": [], "years": [], "area": area})
            got["names"].append(r["Reservoir"].strip())
            if year:
                got["years"].append(year)
        shapes = {key: shapely.from_wkb(bytes(wkb)) for key, wkb, _ in
                  con.execute(G._OUTLINE, {"ids": list(found)}).fetchall()}
    rows = [{"feature_id": f"res:{k}", "name": " / ".join(dict.fromkeys(g["names"])),
             "area_m2": float(g["area"]), "completed": max(g["years"]) if g["years"] else 0,
             "geometry": shapes[k]}
            for k, g in sorted(found.items()) if k in shapes]
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:27700")
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    out.to_file(CACHE, driver="GPKG")
    return out


def _bodies() -> gpd.GeoDataFrame:
    from rewt import paths
    dbfile = paths.DB_PATH
    stale = CACHE.exists() and Path(dbfile).exists() \
        and Path(dbfile).stat().st_mtime > CACHE.stat().st_mtime
    return gpd.read_file(CACHE) if CACHE.exists() and not stale else build()


def features(net) -> list[dict]:
    """One dict per reservoir water body: feature_id, name, polygon_27700 (shapely),
    link_idx (np.ndarray of indices into net.lines / net.e), area_m2, completed (0 =
    unknown) and km (of link through the water). Largest water first."""
    bodies = _bodies()
    form = net.e["form"].to_numpy()
    cand = np.flatnonzero(np.isin(form, FORMS))
    tree = shapely.STRtree(net.lines[cand])
    out = []
    for b in bodies.sort_values(["area_m2", "feature_id"], ascending=[False, True]).itertuples():
        poly = b.geometry
        hit = cand[tree.query(poly, predicate="intersects")]
        inside = shapely.length(shapely.intersection(net.lines[hit], poly)) if len(hit) else []
        keep = hit[np.asarray(inside) >= THROUGH_SHARE * net.length[hit]] if len(hit) else hit
        keep = np.sort(keep).astype(int)
        out.append({"feature_id": b.feature_id, "name": b.name, "polygon_27700": poly,
                    "link_idx": keep, "area_m2": b.area_m2, "completed": int(b.completed),
                    "km": float(net.length[keep].sum()) / 1000})
    return out
