#!/usr/bin/env python3
"""The tracer's list of water severed when the canals come out (docs/trace/, D-114).

    .venv/bin/python tools/tracer/gen_severed.py

Runs the first half of `tools/precanal/run.py` (imported, not copied) in its FULL mode:
each canal edge is marked, the restricted set's waterways included (D-117), those marked `cut` come
out, short level gaps are rejoined. **The file rests on restricted data.** It goes in
`tasks/restricted/`, which is committed only because the repository is private and the
site is off (D-123), and which must come out of the history before either changes. What is then left with
no way to an outlet, AND HAD ONE BEFORE, is water the canal severed. Each such connected
piece is one task: on the first edition, trace the course the watercourse takes from where
the canal cut it to water that still connects, or say why that cannot be done.

Each task carries what a person needs to see to answer, all of it OS Open Rivers (OGL v3)
or the build's own connectors: the severed water, the removed canal near it, the connected
water around it, the short joins the run already made there, and the points where the
canal met the severed water.

**Task ids are stable across runs.** The cut list is still being answered, so the list will
be regenerated and a piece can grow, shrink, split or merge. A task is named for one edge:
the lowest link id among the piece's edges that touch the removed canal (the severance
itself), else the lowest in the piece. Link ids are OS's and survive a rebuild; a piece
number would not. A piece that splits keeps its id on the part holding that edge.

Reads the database once, read-only, inside `Network()`; everything after is in memory.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rewt import config  # noqa: E402

_spec = importlib.util.spec_from_file_location("precanal_run", ROOT / "tools/precanal/run.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

OUT = ROOT / "docs" / "trace" / "tasks" / "restricted" / "severed.json"
# Below this much severed water a piece is not a task: a few hundred metres of ditch cut
# off by a towpath is not worth a person's ten minutes, and the list is largest first.
MIN_KM = 1.0
AROUND_M = 1000      # how far round the severed piece the canal, water and joins are shown
FOCUS_M = 600        # the view a task opens on, round its downstream gap
REACH_M = 2000       # a gap wider than this is not offered where a narrower one exists
SIMPLIFY_M = {"severed": 5, "canal": 10, "water": 10, "joins": 0}
DP = 5               # decimal places of a degree: about a metre


def main() -> None:
    net = P.Network()                      # the only database access: read-only, brief
    key = P.waterways(net)
    v = P.decide(net, key, "full", P.stats(net, key), P.edge_structures(net, key))
    said = P.TR.edits(P.events_from(None)[0])       # what a person has removed or restored
    alive, removed = P.without(net, P.cut_mask(net, v, edits=said))
    cut = set(v.loc[v["made"] == "cut", "waterway"])
    within = float(config.param("precanal.join_within_m"))
    rise = float(config.param("precanal.join_rise_m"))
    joins = P.joined(net, alive, removed, within, rise)
    found = P.severed(net, key, alive, removed, joins)
    connected = net.connected(alive, joins)
    sizes_km = np.array([t["km"] for t in found])

    canal_tree = shapely.STRtree(net.lines[removed])
    canal_idx = np.flatnonzero(removed)
    water_idx = np.flatnonzero(alive & connected)
    water_tree = shapely.STRtree(net.lines[water_idx])
    join_lines = shapely.linestrings([[net.xy[s], net.xy[t]] for s, t, _ in joins]) \
        if joins else np.array([])
    join_tree = shapely.STRtree(join_lines) if len(join_lines) else None
    to_wgs = Transformer.from_crs(27700, 4326, always_xy=True)

    def lonlat(geoms, tol) -> dict | None:
        geoms = [g for g in geoms if g is not None and not g.is_empty]
        if not geoms:
            return None
        merged = shapely.line_merge(shapely.union_all(geoms)) if len(geoms) > 1 else geoms[0]
        if tol:
            merged = merged.simplify(tol, preserve_topology=False)
        parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        lines = []
        for g in parts:
            xs, ys = to_wgs.transform(*np.asarray(g.coords).T)
            line = [[round(float(x), DP), round(float(y), DP)] for x, y in zip(xs, ys)]
            if len(line) >= 2:
                lines.append(line)
        return {"type": "MultiLineString", "coordinates": lines} if lines else None

    small = sizes_km < MIN_KM
    tasks = []
    for t in found:
        km = t["km"]
        if km < MIN_KM:
            continue
        in_piece, at, tid = t["edges"], t["at"], t["id"]

        body = shapely.union_all(net.lines[in_piece])
        x0, y0, x1, y1 = body.bounds
        if len(at):
            x0, y0 = min(x0, net.xy[at, 0].min()), min(y0, net.xy[at, 1].min())
            x1, y1 = max(x1, net.xy[at, 0].max()), max(y1, net.xy[at, 1].max())
        around = shapely.box(x0 - AROUND_M, y0 - AROUND_M, x1 + AROUND_M, y1 + AROUND_M)

        near_canal = canal_idx[canal_tree.query(around, predicate="intersects")]
        # The canals that actually met this water, for the caption and the verdict.
        names = list(dict.fromkeys(
            m if not m.startswith("unnamed ") else "an unnamed canal" for m in t["met"]))
        # A big system meets many; the panel has room for a few.
        if len(names) > 2:
            names = names[:2] + [f"{len(names) - 2} more"]
        # Why the edges that met this water were cut, not the whole waterway's reasons;
        # where one of them carries a structure itself, that is the reason given.
        met = v.loc[v.index.intersection(t["met_edges"])]
        met = met[met["decided_by"] == "structure"] if (met["decided_by"] == "structure").any() \
            else met
        why = "; ".join(sorted(set(met["why"])))
        water = water_idx[water_tree.query(around, predicate="intersects")]
        near_joins = join_tree.query(around, predicate="intersects") if join_tree else []

        clip = lambda gs: [shapely.intersection(g, around) for g in gs]  # noqa: E731
        layers = {
            "severed": lonlat(net.lines[in_piece], SIMPLIFY_M["severed"]),
            "canal": lonlat(clip(net.lines[near_canal]), SIMPLIFY_M["canal"]),
            "water": lonlat(clip(net.lines[water]), SIMPLIFY_M["water"]),
            "joins": lonlat(list(join_lines[near_joins]), 0) if len(near_joins) else None,
        }
        layers = {k: v for k, v in layers.items() if v}
        if len(at):
            xs, ys = to_wgs.transform(net.xy[at, 0], net.xy[at, 1])
            layers["cuts"] = {"type": "MultiPoint", "coordinates": [
                [round(float(x), DP), round(float(y), DP)] for x, y in zip(xs, ys)]}

        # Open the task at its downstream end: the lowest of its nodes that has connected
        # water within reach. A large piece is a whole river system, and its narrowest gap
        # can be a catchwater at the top of it, far from where it was really cut.
        gap = None
        nodes = np.unique(np.concatenate([net.u[in_piece], net.v[in_piece]]))
        if len(water_idx):
            points = shapely.points(net.xy[nodes])
            (pi, wi), dist = water_tree.query_nearest(points, return_distance=True,
                                                      all_matches=False)
            near = np.flatnonzero(dist <= REACH_M)
            near = near if len(near) else np.arange(len(dist))
            height = np.nan_to_num(net.z[nodes[pi[near]]], nan=np.inf)
            k = near[np.lexsort((dist[near], height))[0]]
            here = points[pi[k]]
            there = shapely.get_point(
                shapely.shortest_line(here, net.lines[water_idx[wi[k]]]), -1)
            gap = float(dist[k])
            x0, x1 = sorted((here.x, there.x))
            y0, y1 = sorted((here.y, there.y))
            x0, y0, x1, y1 = x0 - FOCUS_M, y0 - FOCUS_M, x1 + FOCUS_M, y1 + FOCUS_M
        (lon0, lat0), (lon1, lat1) = (to_wgs.transform(x0, y0), to_wgs.transform(x1, y1))
        if gap is None:
            mid = body.interpolate(0.5, normalized=True)
            cx, cy = to_wgs.transform(mid.x, mid.y)
        else:
            cx, cy = to_wgs.transform(here.x, here.y)
        tasks.append({
            "id": tid, "cls": "canal", "kind": "trace",
            "captions": [
                "Cut off by " + (" / ".join(names) or "a removed channel"),
                f"{km:,.1f} km cut off"
                + (f"; gap {gap:,.0f} m" if gap is not None else ""),
                *([f"cut: {why}"] if why else []),
            ],
            "lon": round(cx, 6), "lat": round(cy, 6), "zoom": 15,
            "bbox": [round(lon0, DP), round(lat0, DP), round(lon1, DP), round(lat1, DP)],
            "layers": layers,
        })

    ids = [t["id"] for t in tasks]
    assert len(set(ids)) == len(ids), "task ids collide"
    head = json.dumps({
        "_what": "Water the canals' removal leaves with no way to an outlet, which had one "
                 "before (D-114). One connected piece to a task, largest first.",
        "_restricted": "Which channels are taken out rests on the restricted set's waterways data "
                       "(D-117). Not for publication; remove this folder from the history "
                       "before the repository or any site is made public (D-123).",
        "_made": f"tools/tracer/gen_severed.py over tools/precanal/run.py, full evidence: "
                 f"cuts out, "
                 f"joins within {within:g} m rising no more than {rise:g} m, pieces of "
                 f"{MIN_KM:g} km or more.",
        "_source": "OS Open Rivers, contains OS data © Crown copyright and database "
                   "right, Open Government Licence v3.0; joins and connectors are this "
                   "project's own.",
        "_outline_attribution": "Rivers: contains OS data © Crown copyright and "
                                "database right (OS Open Rivers, OGL v3)",
        "_crs": "EPSG:4326",
        "tasks": [],
    }, indent=1, ensure_ascii=False)
    body = ",\n".join("  " + json.dumps(t, separators=(",", ":"), ensure_ascii=False)
                      for t in tasks)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(head.replace('"tasks": []', '"tasks": [\n' + body + "\n ]") + "\n",
                   encoding="utf-8")
    print(f"{len(tasks)} tasks, {sizes_km.sum():,.0f} km severed in "
          f"{len(found)} pieces; {small.sum()} pieces under {MIN_KM:g} km left out "
          f"({sizes_km[small].sum():,.0f} km); {len(cut)} waterways cut, {len(joins)} joins; "
          f"{OUT.stat().st_size / 1000:,.0f} kB")


if __name__ == "__main__":
    main()
