"""The Crossings queue's items: dated points of the infrastructure layer with no water near them.

    .venv/bin/python tools/tracer/gen_infra.py

Reads `data/interim/precanal/release/rewt-c1550-open-infrastructure.gpkg` (tools/infrastructure/build.py) and keeps
the points dated before 1550 that lie more than 150 m from every line of the network (`no_watercourse`). Written
to `data/interim/precanal/infra-flagged.json` (ignored). The Tracer shows each one so that water can be drawn if
the maps show a channel; an item leaves when a line of the network lies within 150 m of it, or when it is marked
Reviewed (`infra:<id>`).
"""
from __future__ import annotations

import json
import pathlib

import geopandas as gpd

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "interim" / "precanal" / "release" / "rewt-c1550-open-infrastructure.gpkg"
OUT = ROOT / "data" / "interim" / "precanal" / "infra-flagged.json"


def main() -> None:
    g = gpd.read_file(SRC)
    g = g[g.no_watercourse].copy()
    ll = g.geometry.to_crs(4326)
    items = []
    for (_, r), p in zip(g.iterrows(), ll):
        lat, lon, pad = round(p.y, 5), round(p.x, 5), 0.0025
        items.append({
            "feature_id": f"infra:{r['id']}", "name": f"{r['type']}: {r['name'] or 'unnamed'}", "km": 0.0, "lon": lon, "lat": lat,
            "bbox": [lon - pad, lat - pad, lon + pad, lat + pad], "flag": "", "state": "water", "n_links": 0, "link_ids": [],
            "why": f"{r['sources']}: {r['date_basis']}. Stood by {int(r['latest_year'])}, but no water within 150 m "
                   f"(nearest line {r['d_net_m']:.0f} m). Draw the channel it crosses if the maps show one; otherwise Reviewed.",
            "x": round(r.geometry.x, 1), "y": round(r.geometry.y, 1), "infra": True})
    items.sort(key=lambda d: (-1 if "ads" in d["why"][:20] else 0, d["name"]))
    OUT.write_text(json.dumps({"items": items}, indent=1))
    print(len(items), "points ->", OUT)


if __name__ == "__main__":
    main()
