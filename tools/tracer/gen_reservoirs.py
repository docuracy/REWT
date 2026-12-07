#!/usr/bin/env python3
"""The tracer's list of drowned valleys (docs/trace/, D-115).

    .venv/bin/python tools/tracer/gen_reservoirs.py

Reservoirs in England and Wales from the EIDC inventory (OGL v3), each put on the water
body it names so the map opens over the water rather than the dam. Those finished before
the first edition survey began are left out: the sheet shows water. A reservoir the
inventory calls non-impounding is kept only where a river line runs through its water:
Rutland Water is pumped and drowned a valley, a bank-sided one on a flood plain did not.

Each place carries the water body's outline and its bounding box, so the tracer can open
on the whole of the water and draw where it lies today: a fixed zoom cannot show Rutland
Water and Bakethin at once. Simplified to a tolerance that grows with the water's size,
because the outline is for seeing the extent and is not traced against.

**The inventory holds the large ones** (90% of UK storage), so small reservoirs are not
here. Needs a built database; fetches the inventory if it is not already held.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

import shapely
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rewt import config, db  # noqa: E402

OUT = ROOT / "docs" / "trace" / "tasks" / "reservoirs.json"
SOURCE = "eidc_uk_reservoir_inventory"
CSV_NAME = "data/HD_Inventory_of_UK_reservoirs_datafile.csv"
FIRST_EDITION_FROM = 1840   # no six-inch survey of England or Wales is much older
NEAR_M = 500                # the inventory's point is often on the dam
MIN_AREA_M2 = 20_000
MIN_LINE_M = 300            # of river line through a pumped reservoir
# The outline. Simplified by sqrt(area) / OUTLINE_TOL_DIV metres, clamped to OUTLINE_TOL_M:
# about two screen pixels when the map is fitted to the water. Measured on these 155, from
# ~20,500 vertices (443 kB) at a 5–25 m tolerance with every island kept, to ~9,000.
OUTLINE_TOL_M = (10, 80)
OUTLINE_TOL_DIV = 40
OUTLINE_KEEP = 0.05         # parts and holes below this share of the largest part go
OUTLINE_DP = 5              # decimal places of a degree: about a metre

_THROUGH = """
SELECT coalesce(sum(ST_Length(ST_Intersection(l.geom, w.geom))), 0)
FROM water_body w JOIN link l ON ST_Intersects(l.geom, w.geom)
WHERE w.publisher_id = $id AND l.form = 'lake'
"""

_NEAREST = """
SELECT publisher_id, area_m2,
       ST_X(ST_PointOnSurface(geom)), ST_Y(ST_PointOnSurface(geom))
FROM water_body
WHERE area_m2 >= $area
  AND ST_Intersects(geom, ST_Buffer(ST_Point($e, $n), $near))
ORDER BY ST_Distance(geom, ST_Point($e, $n)) > 0, area_m2 DESC
LIMIT 1
"""

# The water body as it is, simplified in Python below: in the national grid, so metres.
_OUTLINE = """
SELECT publisher_id, ST_AsWKB(geom), area_m2
FROM water_body
WHERE publisher_id IN (SELECT unnest($ids))
"""

# Which country: that of the nearest node whose height was read from a national service.
_COUNTRY = """
SELECT x.country FROM node_elevation x JOIN node n USING (node_id)
WHERE x.country IS NOT NULL AND abs(n.easting - $e) < 3000 AND abs(n.northing - $n) < 3000
ORDER BY (n.easting - $e) ** 2 + (n.northing - $n) ** 2 LIMIT 1
"""


def inventory() -> list[dict]:
    src = config.sources()[SOURCE]
    held = ROOT / src.cache_path / "data.zip"
    if not held.exists():
        held.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(src.raw["download"]["data"], timeout=120) as r:
            held.write_bytes(r.read())
    with zipfile.ZipFile(held) as z:
        text = z.read(CSV_NAME).decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def outline(wkb: bytes, area_m2: float, to_wgs: Transformer) -> tuple[dict, list[float]]:
    """The water's outline in EPSG:4326, and its bounding box.

    For seeing the extent, not for tracing against: simplified in metres, then reprojected
    once, here at the boundary. Parts and holes smaller than OUTLINE_KEEP of the largest
    part are dropped. NOT all holes: Rutland Water's Hambleton peninsula is a hole in OS's
    polygon, and an outline without it draws the village as drowned.
    """
    geom = shapely.from_wkb(wkb)
    parts = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    floor = OUTLINE_KEEP * max(p.area for p in parts)
    tol = max(OUTLINE_TOL_M[0], min(OUTLINE_TOL_M[1], area_m2 ** 0.5 / OUTLINE_TOL_DIV))
    lons, lats, polys = [], [], []

    def ring(coords) -> list:
        out = [[round(c, OUTLINE_DP) for c in to_wgs.transform(e, n)] for e, n in coords]
        lons.extend(c[0] for c in out)
        lats.extend(c[1] for c in out)
        return out

    for p in parts:
        if p.area < floor:
            continue
        kept = Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area >= floor])
        s = kept.simplify(tol, preserve_topology=True)
        for q in (s.geoms if isinstance(s, MultiPolygon) else [s]):
            polys.append([ring(q.exterior.coords)] + [ring(h.coords) for h in q.interiors])
    shape = ({"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1
             else {"type": "MultiPolygon", "coordinates": polys})
    return shape, [min(lons), min(lats), max(lons), max(lats)]


def main() -> None:
    to_wgs = Transformer.from_crs(27700, 4326, always_xy=True)
    found: dict[str, dict] = {}
    early, elsewhere, unplaced = [], 0, []
    rows = inventory()
    banked = []
    with db.session(read_only=True) as con:
        for r in rows:
            at = {"e": float(r["Easting"]), "n": float(r["Northing"])}
            country = con.execute(_COUNTRY, at).fetchone()
            if not country or country[0] not in ("England", "Wales"):
                elsewhere += 1
                continue
            name = r["Reservoir"].strip()
            year = int(r["Completion_date"][:4]) if r["Completion_date"][:4].isdigit() else None
            if year and year < FIRST_EDITION_FROM:
                early.append(name)
                continue
            water = con.execute(_NEAREST, {**at, "near": NEAR_M, "area": MIN_AREA_M2}).fetchone()
            if not water:
                unplaced.append(name)
                continue
            key, area, e, n = water
            if (r["Res_type"] != "Impounding"
                    and con.execute(_THROUGH, {"id": key}).fetchone()[0] < MIN_LINE_M):
                banked.append(name)
                continue
            got = found.setdefault(key, {"names": [], "years": [], "area": area, "e": e, "n": n})
            got["names"].append(name)
            if year:
                got["years"].append(year)
        outlines = {key: (bytes(wkb), area) for key, wkb, area
                    in con.execute(_OUTLINE, {"ids": list(found)}).fetchall()}

    tasks = []
    for key, got in sorted(found.items(), key=lambda kv: (-kv[1]["area"], kv[1]["names"][0])):
        lon, lat = to_wgs.transform(got["e"], got["n"])
        shape, bbox = outline(*outlines[key], to_wgs)
        slug = re.sub(r"[^a-z0-9]+", "-", got["names"][0].lower()).strip("-")
        tasks.append({
            "id": f"rv-{slug}", "cls": "reservoir", "kind": "trace",
            "captions": [
                " / ".join(got["names"]),
                f"completed {max(got['years'])}" if got["years"] else "completion year unknown",
                f"{got['area'] / 10_000:,.0f} ha",
            ],
            "lon": round(lon, 6), "lat": round(lat, 6), "zoom": 15,
            "bbox": bbox, "outline": shape,
        })
    assert len({t["id"] for t in tasks}) == len(tasks), "task ids collide"
    head = json.dumps({
        "_what": "Reservoirs in England and Wales: valleys the six-inch first "
                 "edition may still show dry. Largest first.",
        "_source": config.sources()[SOURCE].attribution
                   + " Open Government Licence v3.0. Positions and outlines from OS Open Map Local, "
                     "contains OS data © Crown copyright and database right.",
        "_outline_attribution": "Water: contains OS data \u00a9 Crown copyright and "
                                "database right (OS Open Map Local, OGL v3)",
        "_crs": "EPSG:4326",
        "tasks": [],
    }, indent=1, ensure_ascii=False)
    # One task to a line: an outline pretty-printed one number per line is most of a
    # megabyte of whitespace.
    body = ",\n".join("  " + json.dumps(t, separators=(",", ":"), ensure_ascii=False)
                       for t in tasks)
    OUT.write_text(head.replace('"tasks": []', '"tasks": [\n' + body + "\n ]") + "\n",
                   encoding="utf-8")
    print(f"{len(tasks)} places from {len(rows)} rows: {elsewhere} outside England and "
          f"Wales, {len(early)} finished before {FIRST_EDITION_FROM}, {len(banked)} "
          f"pumped with no river line through them")
    print(f"no water body within {NEAR_M} m: {unplaced or 'none'}")


if __name__ == "__main__":
    main()
