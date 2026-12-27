"""The Lost waterways queue's items (restricted, D-117; local only, never committed).

    .venv/bin/python tools/tracer/gen_lost.py

the restricted set's lines dated 1600 or earlier (or undated) that lie, for more than half their length, more
than 150 m from every OS Open Rivers line and every line of this network. They are where a lost
channel MAY have been; the owner retraces what the maps show, from the maps. Written to
`data/interim/precanal/lost-waterways.json`, which the tracer reads only in `--mode full`. Each item
says how much of it Oksanen's (CC BY 4.0) courses also cover, and the vertex spacing of the
source line, because a retrace is worth doing partly for finer resolution (a hand trace is about
25 m between vertices, OS 71 m, the restricted set 88 m, Oksanen 80-112 m).

The items hold restricted-set-derived geometry only as 27700 sample points for the coverage test and a
bounding box; the file stays under `data/interim/`, which is ignored.
"""
from __future__ import annotations

import glob
import json
import pathlib
import sys
import tempfile
import zipfile

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.precanal import evidence as EV  # noqa: E402

OUT = ROOT / "data" / "interim" / "precanal" / "lost-waterways.json"
OKSANEN = ROOT.parent / "premodern-rivers" / "data" / "raw" / "oksanen"      # read in place, never copied in
TO_WGS = Transformer.from_crs(27700, 4326, always_xy=True)
NEAR = 150.0


def _share(g, tree) -> float:
    L = g.length
    pts = shapely.line_interpolate_point(g, np.linspace(0, L, max(2, int(L // 100) + 1)))
    idx, d = tree.query_nearest(pts, return_distance=True, all_matches=False)
    dist = np.full(len(pts), np.inf)
    dist[idx[0]] = d
    return float((dist <= NEAR).mean())


def main() -> None:
    s = EV.restricted_set_lines()
    s["k"] = (s.geometry.length / 1000).round(1)
    s = s.drop_duplicates(["NAME", "k"])
    s["op"] = pd.to_numeric(s.opened, errors="coerce")
    os_ = gpd.read_file(ROOT / "data/raw/os_open_rivers/extracted/Data/oprvrs_gb.gpkg", layer="watercourse_link")
    ours = gpd.read_file(ROOT / "data/interim/precanal/release/rewt-c1550-open-flow.gpkg", layer="links")
    net = shapely.STRtree(np.concatenate([os_.geometry.values, ours.geometry.values]))
    ok = []
    with tempfile.TemporaryDirectory() as t:
        for f in ("direct_evidence", "indirect_evidence"):
            z = OKSANEN / f"{f}.zip"
            if z.exists():
                zipfile.ZipFile(z).extractall(f"{t}/{f}")
                g = gpd.read_file(glob.glob(f"{t}/{f}/**/*.shp", recursive=True)[0])
                ok.append(g.set_crs(27700, allow_override=True))
    oktree = shapely.STRtree(np.concatenate([g.geometry.values for g in ok])) if ok else None
    items = []
    for _, r in s.iterrows():
        g = r.geometry
        if g is None or g.length == 0:
            continue
        if 1 - _share(g, net) <= 0.5 or not (pd.isna(r.op) or r.op <= 1564 or r.op == 1600):
            continue
        n = shapely.get_num_coordinates(g)
        L = g.length
        pts = shapely.get_coordinates(shapely.line_interpolate_point(g, np.linspace(0, L, max(2, int(L // 100) + 1))))
        w, so, e, no = g.bounds
        (lw, ls), (le, ln) = TO_WGS.transform(w, so), TO_WGS.transform(e, no)
        sx, sy = shapely.get_coordinates(g)[0]
        lon, lat = TO_WGS.transform(sx, sy)
        inok = _share(g, oktree) if oktree is not None else None
        when = ("undated in the restricted set" if pd.isna(r.op) else
                "in the restricted set's earliest slice (1600), so navigable by then: 1600 is not an opening date"
                if r.op == 1600 else f"opened {int(r.op)} in the restricted set")
        ok_txt = ("" if inok is None else
                  f" Oksanen's courses (navigable before 1348) coincide with {round(100 * inok)}% of it"
                  + ("; where they do, it was probably navigable long before 1600." if inok > 0.5 else "."))
        why = (f"{r.cls.capitalize()} {when}{', closed ' + str(r.CLOSED) if r.CLOSED else ''}. "
               f"No line of the network lies within 150 m.{ok_txt} "
               f"Its vertices are about {round(L / max(n - 1, 1))} m apart, so a retrace from the maps would be finer. "
               "the restricted set and Oksanen can be shown as guides (buttons, top left); draw only what the maps show.")
        items.append({"feature_id": "lost:" + str(_), "name": str(r.NAME or ""), "km": round(L / 1000, 2),
                      "lon": round((lw + le) / 2, 5), "lat": round((ls + ln) / 2, 5),
                      "bbox": [round(min(lw, le) - .002, 5), round(min(ls, ln) - .002, 5),
                               round(max(lw, le) + .002, 5), round(max(ls, ln) + .002, 5)],
                      "why": why, "flag": "", "state": "water", "n_links": 0, "link_ids": [],
                      "break": {"lon": round(lon, 5), "lat": round(lat, 5), "where": "one end of the line"},
                      "pts": [[round(float(x), 1), round(float(y), 1)] for x, y in pts]})
    items.sort(key=lambda d: -d["km"])
    OUT.write_text(json.dumps({"made": "tools/tracer/gen_lost.py", "restricted": "restricted-set-derived (D-117): never commit",
                               "items": items}))
    print(len(items), "items,", round(sum(i["km"] for i in items)), "km ->", OUT)


if __name__ == "__main__":
    main()
