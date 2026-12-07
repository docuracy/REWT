#!/usr/bin/env python3
"""The tracer's list of drowned valleys (docs/trace/, D-115).

    .venv/bin/python tools/tracer/gen_reservoirs.py

Reservoirs in England and Wales from the EIDC inventory (OGL v3), each put on the water
body it names so the map opens over the water rather than the dam. Those finished before
the first edition survey began are left out: the sheet shows water. A reservoir the
inventory calls non-impounding is kept only where a river line runs through its water:
Rutland Water is pumped and drowned a valley, a bank-sided one on a flood plain did not.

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

from pyproj import Transformer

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

    tasks = []
    for got in sorted(found.values(), key=lambda g: (-g["area"], g["names"][0])):
        lon, lat = to_wgs.transform(got["e"], got["n"])
        slug = re.sub(r"[^a-z0-9]+", "-", got["names"][0].lower()).strip("-")
        tasks.append({
            "id": f"rv-{slug}", "cls": "reservoir", "kind": "trace",
            "captions": [
                " / ".join(got["names"]),
                f"completed {max(got['years'])}" if got["years"] else "completion year unknown",
                f"{got['area'] / 10_000:,.0f} ha",
            ],
            "lon": round(lon, 6), "lat": round(lat, 6), "zoom": 15,
        })
    assert len({t["id"] for t in tasks}) == len(tasks), "task ids collide"
    OUT.write_text(json.dumps({
        "_what": "Reservoirs in England and Wales: valleys the six-inch first "
                 "edition may still show dry. Largest first.",
        "_source": config.sources()[SOURCE].attribution
                   + " Open Government Licence v3.0. Positions from OS Open Map Local, "
                     "contains OS data © Crown copyright and database right.",
        "_crs": "EPSG:4326",
        "tasks": tasks,
    }, indent=1) + "\n", encoding="utf-8")
    print(f"{len(tasks)} places from {len(rows)} rows: {elsewhere} outside England and "
          f"Wales, {len(early)} finished before {FIRST_EDITION_FROM}, {len(banked)} "
          f"pumped with no river line through them")
    print(f"no water body within {NEAR_M} m: {unplaced or 'none'}")


if __name__ == "__main__":
    main()
