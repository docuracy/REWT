#!/usr/bin/env python3
"""The open release: suggested stand-ins, and the export of the c.1550 network (D-126).

    .venv/bin/python tools/tracer/release.py standins   # write the rule's stand-in suggestions
    .venv/bin/python tools/tracer/release.py export     # write the network and its manifest

Both run in `open` mode only: OS Open Rivers, OS form and name, the Trust's structures, the
topology, OpenHistoricalMap CC0/CC BY and the public gazetteers, plus the edits in the tracer
logs. Nothing from the restricted evidence is read (the build asserts it).

STAND-INS. Taking a canal or reservoir out of the network can strand the river that ran into it.
A stand-in keeps those links as the channel the river must have used. `standins` finds, greedily,
the removable features whose restoring reconnects cut-off water (one piece at a time, the best
gain per km of canal restored first, each at least GAIN_KM and RATIO km of water per km kept),
and writes them as `review` events with `auto: true`, so they are the log's, they show as
"suggested stand-in", they stay on the review list until a person says something, and any
verdict replaces them. Run again, the same suggestions come back (ids are derived from the
feature), and features a person has already judged are not suggested.

EXPORT. `data/interim/precanal/release/`: a GeoPackage of the links that are in the network
(England and Wales), and a manifest with the counts and what each origin is. Adopted
OpenHistoricalMap lines are left out unless asked for: their terms are not the others'.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import uuid
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "precanal"), str(ROOT / "tools" / "tracer")]

import netstate as NS  # noqa: E402
import run as P  # noqa: E402

GAIN_KM, RATIO = 1.0, 1.0
TRACES = ROOT / "data" / "interim" / "precanal" / "traces"
SUGGESTIONS = TRACES / "rule-standins.jsonl"
OUT = ROOT / "data" / "interim" / "precanal" / "release"
NAMESPACE = uuid.UUID("5d0c7a0e-8f3b-4a52-9d3e-0a7e5c1b2f10")
AUTHOR = "rule:stand-in-suggestion"


def build(suggestions: bool = True):
    """The open-mode model and the log it replays. Suggestions are derived from the log without
    them, so `standins` builds with `suggestions=False`; the export includes them."""
    import features as FT
    import reservoirs as RV
    net = P.Network()
    key = P.waterways(net)
    v = FT.open_verdicts(net, key, P.stats(net, key), P.edge_structures(net, key))
    assert not v["restricted"].any(), "open mode used restricted evidence"
    feats = [{**f, "kind": "canal"} for f in FT.canal_features(net, key, v)]
    feats += [{**f, "kind": "reservoir"} for f in RV.features(net)]
    model = NS.Model(net, key, v, feats)
    events = [e for e in P.events_from(None)[0] if suggestions or not _is_suggestion(e)]
    return model, events


def _is_suggestion(e: dict) -> bool:
    return bool(isinstance(e.get("payload"), dict) and e["payload"].get("auto"))


def suggest(state, model, gain_km: float = GAIN_KM, ratio: float = RATIO) -> list[dict]:
    """[{feature_id, gain_km, cost_km, name}], greedy. The cheapest chain of removable features
    from the water that reaches an outlet to each cut-off piece is found (Dijkstra, a feature's
    cost its km), so a canal that is two removed stretches in a row counts as one choice. The
    chain with the most cut-off water per km kept is taken, if it has at least `gain_km` and
    `ratio` km of water per km kept; its pieces join the connected water; the next is judged on
    what is left."""
    import heapq
    s, m = state, model
    U, V = s.u, s.v
    piece = s.piece
    npiece = int(piece.max()) + 1
    good = np.zeros(npiece, bool)
    good[piece[m.net.outlets]] = True
    lost = np.zeros(npiece)
    np.add.at(lost, piece[U[s.lost]], s.length[s.lost] / 1000)
    cand = {}
    for j, f in enumerate(m.features):
        if m.keepf[j]:
            continue
        idx = np.flatnonzero((s.feat == j) & s.removed & ~s.dead & (s.dec == 0))
        if len(idx):
            cand[j] = (np.unique(np.concatenate([piece[U[idx]], piece[V[idx]]])),
                       float(s.length[idx].sum()) / 1000)
    par = np.arange(npiece)

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    chosen: list[dict] = []
    while True:
        roots_of = {j: sorted({int(find(p)) for p in ps0}) for j, (ps0, _) in cand.items()}
        at: dict[int, list[int]] = {}
        for j, rs in roots_of.items():
            if len(rs) > 1:
                for r in rs:
                    at.setdefault(r, []).append(j)
        dist: dict[int, float] = {}
        prev: dict[int, tuple[int, int]] = {}
        heap = [(0.0, int(r)) for r in {find(p) for p in np.flatnonzero(good)} if r in at]
        for _, r in heap:
            dist[r] = 0.0
        heapq.heapify(heap)
        while heap:
            d, r = heapq.heappop(heap)
            if d > dist.get(r, np.inf):
                continue
            for j in at.get(r, ()):
                nd = d + max(cand[j][1], 0.05)
                for r2 in roots_of[j]:
                    if nd < dist.get(r2, np.inf) - 1e-12:
                        dist[r2], prev[r2] = nd, (r, j)
                        heapq.heappush(heap, (nd, r2))
        best = None
        for r in sorted(dist):
            if good[r] or lost[r] <= 0:
                continue
            path_f, path_r, x = [], [r], r
            while x in prev:
                x, j = prev[x]
                path_f.append(j)
                path_r.append(x)
            gain = sum(lost[q] for q in set(path_r) if not good[q])
            cost = sum(max(cand[j][1], 0.05) for j in set(path_f))
            rt = gain / cost
            if gain >= gain_km and rt >= ratio and (best is None or (rt, -r) > (best[0], -best[1])):
                best = (rt, r, path_f, path_r, gain)
        if best is None:
            return chosen
        _, r, path_f, path_r, gain = best
        for j in dict.fromkeys(path_f):
            rs = roots_of[j]
            for q in rs[1:]:
                par[find(q)] = find(rs[0])
            chosen.append({"feature_id": m.features[j]["feature_id"], "name": m.features[j]["name"],
                           "kind": m.features[j]["kind"], "cost_km": round(cand[j][1], 1),
                           "gain_km": round(gain / len(set(path_f)), 1)})
            del cand[j]
        root = find(path_r[0])
        good[root], lost[root] = True, 0.0
        for q in path_r:
            good[find(q)] = True
            lost[find(q)] = 0.0


def write_standins(path: Path = SUGGESTIONS) -> list[dict]:
    model, events = build(suggestions=False)
    s = NS.replay(model, events, "removed")
    out = suggest(s, model)
    info = model.info()
    now = dt.datetime.now(dt.timezone.utc)
    lines = []
    for k, c in enumerate(out):
        why = f"restores {c['gain_km']:g} km of cut-off water for {c['cost_km']:g} km kept"
        lines.append(json.dumps({
            "uuid": str(uuid.uuid5(NAMESPACE, c["feature_id"])), "seq": k, "act": "edit",
            "task_id": None, "author": AUTHOR, "dated": now.date().isoformat(),
            "created": now.isoformat().replace("+00:00", "Z"),
            "reason": "suggested stand-in: " + why,
            "evidence": "the network's own connectivity; no outside source",
            "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84", "lon": info[model.feature_no[c["feature_id"]]]["lon"], "lat": info[model.feature_no[c["feature_id"]]]["lat"],
            "generator": "tools/tracer/release.py",
            "payload": {"op": "review", "feature_id": c["feature_id"], "verdict": "proxy",
                        "name": c["name"], "flag": c["kind"], "auto": True, "why": why}},
            ensure_ascii=False))
    path.write_text("".join(x + "\n" for x in lines), encoding="utf-8")
    print(f"{len(out)} suggested stand-in(s), {sum(c['cost_km'] for c in out):,.0f} km kept, "
          f"{sum(c['gain_km'] for c in out):,.0f} km reconnected -> {path}")
    return out


def export(out: Path = OUT, adopted: bool = False) -> dict:
    import geopandas as gpd
    model, events = build()
    s = NS.replay(model, events, "removed")
    N = model.N
    rows, geoms = [], []
    left_out = {"links": 0, "km": 0.0, "connected_km": 0.0}
    for i in np.flatnonzero(s.alive & s.ew):
        i = int(i)
        origin = "OS Open Rivers" if i < N else str(s.origin[i])
        oks = i >= N and str(s.x_ohm[i - N]).startswith("oks:")
        if oks:
            origin = "adopted (Oksanen 2019, CC BY 4.0)"
        if i >= N and str(s.origin[i]) == "adopted" and not oks and not adopted:
            left_out["links"] += 1
            left_out["km"] += float(s.length[i]) / 1000
            left_out["connected_km"] += float(s.length[i]) / 1000 * bool(s.connected[i])
            continue
        lid = s.link_id(i)
        derived = i >= N and str(s.origin[i]) == "survey"
        j = int(s.feat[i])
        standin = ""
        if j >= 0 and s.flag[i] > 0:
            standin = ("suggested" if s.autol[i] else "stand-in") if s.dec[i] == 1 else (
                "undetermined" if model.keepf[j] else ("kept" if s.dec[i] in (3,) else ""))
        rows.append({"link_id": lid, "name": s.name(i), "form": s.form(i),
                     "origin": "OS Open Rivers (split)" if derived else origin,
                     "connected": bool(s.connected[i]), "standin": standin,
                     "length_m": round(float(s.length[i]), 1)})
        geoms.append(model.net.lines[i] if i < N else s.x_lines[i - N])
    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:27700")
    out.mkdir(parents=True, exist_ok=True)
    path = out / "rewt-c1550-open.gpkg"
    if path.exists():
        path.unlink()
    gdf.to_file(path, layer="links", driver="GPKG")
    cut = gdf[~gdf["connected"]]
    man = {
        "mode": "open", "network": "England and Wales, c.1550 (before the canals and reservoirs)",
        "links": len(gdf), "km": round(float(gdf["length_m"].sum()) / 1000, 1),
        "connected_km": s.summary["connected_km"], "cutoff_km": s.summary["cutoff_km"],
        "cutoff_pieces": s.review("cutoff")["total"], "links_cut_off": len(cut),
        "events_replayed": len(events),
        "events_sha256": hashlib.sha256("\n".join(sorted(str(e.get("uuid")) for e in events)).encode()).hexdigest(),
        "origins": {k: int(v) for k, v in gdf["origin"].value_counts().items()},
        "standins": {k: int(v) for k, v in gdf["standin"].value_counts().items() if k},
        "restricted_evidence_used": False,
        "adopted_openhistoricalmap_included": adopted,
        "adopted_left_out": {k: round(v, 1) for k, v in left_out.items()},
        "licence_notes": {
            "OS Open Rivers": "OS Open Rivers, Open Government Licence v3.0, Contains OS data (c) Crown copyright and database right.",
            "traced": "Lines drawn by the project's contributors; the sheets they were drawn over have no established re-use terms (D-037): the licence of these lines is a decision for the project before release.",
        },
    }
    (out / "manifest.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("links", "km", "connected_km", "cutoff_km", "cutoff_pieces", "origins")}))
    return man


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "standins":
        write_standins()
    elif cmd == "export":
        export(adopted="--adopted" in sys.argv)
    else:
        sys.exit(__doc__)
