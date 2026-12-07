#!/usr/bin/env python3
"""The tracer's list of water severed when the canals come out (docs/trace/, D-114).

    .venv/bin/python tools/tracer/gen_severed.py

Runs the first half of `tools/precanal/run.py` (imported, not copied): the rule marks each
canal, those marked `cut` come out, short level gaps are rejoined. What is then left with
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

import hashlib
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

OUT = ROOT / "docs" / "trace" / "tasks" / "severed.json"
# Below this much severed water a piece is not a task: a few hundred metres of ditch cut
# off by a towpath is not worth a person's ten minutes, and the list is largest first.
MIN_KM = 1.0
AROUND_M = 1000      # how far round the severed piece the canal, water and joins are shown
SIMPLIFY_M = {"severed": 5, "canal": 10, "water": 10, "joins": 0}
DP = 5               # decimal places of a degree: about a metre


def main() -> None:
    net = P.Network()                      # the only database access: read-only, brief
    key = P.waterways(net)
    table = P.classify(net, key)
    P.together(net, key, table)
    verdict = table.set_index("waterway")[["made", "why"]].to_dict("index")
    cut = set(table.loc[table["made"] == "cut", "waterway"])
    alive, removed = P.without(net, key, cut)
    within = float(config.param("precanal.join_within_m"))
    rise = float(config.param("precanal.join_rise_m"))
    joins = P.rejoin(net, alive, removed, within, rise)

    everything = np.ones(len(net.e), bool)
    other = (key == "").to_numpy() & (net.e["origin"] != "connector").to_numpy()
    connected = net.connected(alive, joins)
    # In scope only: the survey, and so the run, covers all of Great Britain.
    lost = other & alive & ~connected & net.connected(everything) & net.counted
    piece = net.pieces(alive, joins)
    edge_piece = piece[net.u]

    was_cut = np.zeros(net.n, bool)
    was_cut[net.u[removed]] = was_cut[net.v[removed]] = True
    live_node = np.zeros(net.n, bool)
    live_node[net.u[alive]] = live_node[net.v[alive]] = True
    severs = was_cut & live_node                       # where a removed channel met live water

    link_ids = net.e["link_id"].astype(str).to_numpy()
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

    sizes = np.bincount(edge_piece[lost], weights=net.length[lost], minlength=piece.max() + 1)
    pieces = np.flatnonzero(sizes > 0)
    small = pieces[sizes[pieces] / 1000 < MIN_KM]
    tasks = []
    for p in pieces[np.argsort(-sizes[pieces], kind="stable")]:
        km = sizes[p] / 1000
        if km < MIN_KM:
            continue
        in_piece = np.flatnonzero(alive & (edge_piece == p))
        at = np.flatnonzero(severs & (piece == p))
        touching = in_piece[np.isin(net.u[in_piece], at) | np.isin(net.v[in_piece], at)]
        anchor = min(link_ids[touching]) if len(touching) else min(link_ids[in_piece])
        tid = "cn-" + hashlib.sha1(anchor.encode()).hexdigest()[:10]

        body = shapely.union_all(net.lines[in_piece])
        x0, y0, x1, y1 = body.bounds
        if len(at):
            x0, y0 = min(x0, net.xy[at, 0].min()), min(y0, net.xy[at, 1].min())
            x1, y1 = max(x1, net.xy[at, 0].max()), max(y1, net.xy[at, 1].max())
        around = shapely.box(x0 - AROUND_M, y0 - AROUND_M, x1 + AROUND_M, y1 + AROUND_M)

        near_canal = canal_idx[canal_tree.query(around, predicate="intersects")]
        # The canals that actually met this water, for the caption and the verdict.
        at_set = set(at.tolist())
        met = sorted({key.iat[i] for i in near_canal
                      if net.u[i] in at_set or net.v[i] in at_set} - {""})
        names = [m if not m.startswith("unnamed ") else "an unnamed canal" for m in met]
        why = "; ".join(sorted({verdict[m]["why"] for m in met if m in verdict}))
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

        (lon0, lat0), (lon1, lat1) = (to_wgs.transform(x0, y0), to_wgs.transform(x1, y1))
        cx, cy = to_wgs.transform(*np.asarray(body.interpolate(0.5, normalized=True).coords[0]))
        tasks.append({
            "id": tid, "cls": "canal", "kind": "trace",
            "captions": [
                "Cut off by " + (" / ".join(dict.fromkeys(names)) or "a removed channel"),
                f"{km:,.1f} km with no way out",
                *([f"the rule marked it cut: {why}"] if why else []),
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
        "_made": f"tools/tracer/gen_severed.py over tools/precanal/run.py: rule cuts out, "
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
    OUT.write_text(head.replace('"tasks": []', '"tasks": [\n' + body + "\n ]") + "\n",
                   encoding="utf-8")
    print(f"{len(tasks)} tasks, {sum(sizes[pieces]) / 1000:,.0f} km severed in "
          f"{len(pieces)} pieces; {len(small)} pieces under {MIN_KM:g} km left out "
          f"({sizes[small].sum() / 1000:,.0f} km); {len(cut)} waterways cut, {len(joins)} joins; "
          f"{OUT.stat().st_size / 1000:,.0f} kB")


if __name__ == "__main__":
    main()
