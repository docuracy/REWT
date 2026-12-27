"""After the flow export: split links where tidal water begins, then give every link its permanent id.

    .venv/bin/python -m tools.flowmodel.postprocess [--write-ledger LABEL]

SPLIT. A link that crosses the edge of OpenMap Local's `tidal_water` (OGL; 30 m tolerance, the same
test the flow model uses) exactly once, with at least 30 m on each side, is cut there. The new node
takes its height by interpolation along the line (`interpolated`, sigma 6 m); each half keeps the
link's attributes and is named `<link_id>~s1` (first along the flow) and `~s2`, with `split_from`
the original id. The flow model's `tidal_extent` then falls on the right half. A link that crosses
the edge more than once is left whole (its midpoint decides).

IDS. `rewt_id` from `tools/flowmodel/ledger.py`. The ledger file (conf/link_ids.csv) is written only
with `--write-ledger LABEL`, at a release: an interim build must not retire ids.

Re-running is safe: links already split (`split_from` set) are not cut again.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.ops import substring

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from rewt import ids  # noqa: E402
from tools.flowmodel import ledger  # noqa: E402

REL = ROOT / "data/interim/precanal/release"
FLOW = REL / "rewt-c1550-open-flow.gpkg"
OPMPLC = ROOT / "data/raw/os_open_map_local/extracted/Data/opmplc_gb.gpkg"
MIN_SIDE = 30.0
STEP = 10.0


class Zone:
    """OpenMap Local tidal water, each polygon buffered 30 m, in an STRtree: a prepared union of
    thousands of parts is minutes slow, the tree is seconds."""

    def __init__(self) -> None:
        tw = gpd.read_file(OPMPLC, layer="tidal_water")
        self.polys = shapely.buffer(tw.geometry.values, 30.0)
        shapely.prepare(self.polys)
        self.tree = shapely.STRtree(self.polys)

    def inside(self, pts) -> np.ndarray:
        hit = self.tree.query(pts, predicate="intersects")
        out = np.zeros(len(pts), bool)
        out[hit[0]] = True
        return out

    def touching(self, lines) -> np.ndarray:
        hit = self.tree.query(lines, predicate="intersects")
        return np.unique(hit[0])


def tidal_zone():
    return Zone()


def split(links: gpd.GeoDataFrame, nodes: gpd.GeoDataFrame, zone) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, dict]:
    if "split_from" not in links:
        links["split_from"] = ""
    g = links.geometry.values
    ok = ((links.split_from.fillna("") == "") & (links.form != "join")).to_numpy()
    cand = np.array([i for i in zone.touching(g) if ok[i]], int)
    zi = {n: i for i, n in enumerate(nodes.node_id)}
    z = nodes.z_m.to_numpy(float)
    new_nodes, new_rows, drop, many = [], [], [], 0
    for i in cand:
        ln = g[i]
        L = ln.length
        d = np.linspace(0, L, max(3, int(L // STEP) + 1))
        inside = zone.inside(shapely.line_interpolate_point(ln, d))
        t = np.flatnonzero(inside[1:] != inside[:-1])
        if len(t) != 1:
            many += len(t) > 1
            continue
        k = int(t[0])
        lo, hi = d[k], d[k + 1]                         # bisect the crossing to about 1 m
        for _ in range(4):
            mid = (lo + hi) / 2
            if bool(zone.inside(np.array([shapely.line_interpolate_point(ln, mid)]))[0]) == bool(inside[k]):
                lo = mid
            else:
                hi = mid
        cut = (lo + hi) / 2
        if cut < MIN_SIDE or L - cut < MIN_SIDE:
            continue
        a, b = substring(ln, 0, cut), substring(ln, cut, L)
        r = links.iloc[i]
        p = shapely.line_interpolate_point(ln, cut)
        nid = ids.point(p.x, p.y)
        fz, tz = z[zi[r.from_node]], z[zi[r.to_node]]
        zn = float(fz + (tz - fz) * cut / L) if np.isfinite(fz) and np.isfinite(tz) else np.nan
        new_nodes.append({"node_id": nid, "outlet": False, "z_m": round(zn, 2) if np.isfinite(zn) else np.nan,
                          "z_source": "interpolated" if np.isfinite(zn) else "", "z_sigma_m": 6.0 if np.isfinite(zn) else np.nan,
                          "geometry": p})
        for n, (part, fr, to) in enumerate(((a, r.from_node, nid), (b, nid, r.to_node)), 1):
            row = r.copy()
            row["link_id"] = f"{r.link_id}~s{n}"
            row["split_from"] = r.link_id
            row["from_node"], row["to_node"] = fr, to
            row["geometry"] = part
            row["length_m"] = round(part.length, 1)
            if "uphill_m" in row and np.isfinite(row["uphill_m"]):
                row["uphill_m"] = round(float(row["uphill_m"]) * part.length / L, 2)
            new_rows.append(row)
        drop.append(i)
    if new_rows:
        keep = links.drop(index=links.index[drop])
        links = pd.concat([keep, gpd.GeoDataFrame(new_rows, crs=links.crs)], ignore_index=True)
        nodes = pd.concat([nodes, gpd.GeoDataFrame(new_nodes, crs=nodes.crs)], ignore_index=True)
    return links, nodes, {"split_links": len(drop), "new_nodes": len(new_nodes), "crossing_more_than_once_left_whole": int(many)}


def main() -> dict:
    label = None
    if "--write-ledger" in sys.argv:
        label = sys.argv[sys.argv.index("--write-ledger") + 1]
    links = gpd.read_file(FLOW, layer="links")
    nodes = gpd.read_file(FLOW, layer="nodes")
    links, nodes, stats = split(links, nodes, tidal_zone())
    if label:
        links = ledger.assign(links, release=label, write_ledger=True)
    else:
        links["rewt_id"] = ""          # ids exist only once a release has written the ledger
    stats.update({"links": len(links), "ledger_written": bool(label)})
    FLOW.unlink()
    links.to_file(FLOW, layer="links", driver="GPKG")
    nodes.to_file(FLOW, layer="nodes", driver="GPKG")
    fj = REL / "flow.json"
    f = json.loads(fj.read_text())
    f["tidal_split"] = stats
    f["links"] = len(links)
    fj.write_text(json.dumps(f, indent=1))
    print(json.dumps(stats))
    return stats


if __name__ == "__main__":
    main()
