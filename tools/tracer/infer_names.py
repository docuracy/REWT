"""Name hand-traced channels that have no name, where the evidence is plain (a pipeline step).

    .venv/bin/python tools/tracer/infer_names.py

Writes `data/interim/precanal/traces/rewt-inferred-names-auto.jsonl` (the first, hand-run batch of 99
is frozen beside it as `rewt-inferred-names-v1.jsonl` and is applied first): one `rename` event per run of
unnamed traced links. It is a pure function of the hand traces (this file's own events are left
out when it reads them), so re-running gives the same file, and a name you give by hand is never
touched (only links still unnamed are candidates). Runs are chains between
confluences (`State.unnamed_chains`). A chain is named when

  * it continues a named river: an end meets a named link at a node where only those two meet
    (and the ends do not disagree), so a name carries on as far as the next confluence; or
  * at least half of it lies within 30 m of a removed, named course (the line it replaced), and
    that name is also carried by a live link touching the run; or
  * its free ends all touch links of one and the same name.

Anything else stays unnamed. Run it after folding an export and before `release.py export`.
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys
import uuid

import numpy as np
import shapely

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tracer"))
import netstate as NS  # noqa: E402
import release as R  # noqa: E402

OUT = ROOT / "data" / "interim" / "precanal" / "traces" / "rewt-inferred-names-auto.jsonl"
AUTHOR = "infer-names-step"   # the frozen first batch (rewt-inferred-names-v1.jsonl) has another author and is kept
NEAR = 30.0          # metres: "lies along the replaced course"
SHARE = 0.5
STAMP = "2026-12-28T07:54:58"   # fixed and early, so any later hand rename wins


def main() -> None:
    model, events = R.build()
    events = [e for e in events if e.get("author") != AUTHOR]
    s = NS.replay(model, events, "removed")
    N, M = s.N, len(s.ids)
    c = s.unnamed_chains()
    names, at, chains = c["names"], c["touch"], c["chains"]
    lines = s.m.net.lines
    line = lambda q: s.x_lines[q - N]  # noqa: E731
    cand = [q for qs in chains for q in qs]
    runs = dict(enumerate(chains))
    removed_named = s.removed & (names != "") & (np.arange(M) < N)
    picked = []
    for k, qs in runs.items():
        km = sum(s.length[q] for q in qs) / 1000
        total = sum(s.length[q] for q in qs)
        if k in c["continues"]:
            picked.append((qs, c["continues"][k], "continues a named river (a plain join, or the one name both its ends share)", km))
            continue
        ov = collections.Counter()
        for q in qs:
            ln = line(q)
            near = ln.buffer(NEAR)
            for i in s.m.tree.query(near, predicate="intersects"):
                if removed_named[i]:
                    ov[names[i]] += ln.intersection(shapely.buffer(lines[i], NEAR)).length
        deg = collections.Counter(int(n) for q in qs for n in (s.u[q], s.v[q]))
        nodes = set(deg)
        bn = set().union(*[set(at.get(n, [])) for n in nodes]) if nodes else set()
        ends = [n for n, d in deg.items() if d == 1]
        both = None
        if len(ends) >= 2:
            common = set.intersection(*[set(at.get(n, [])) for n in ends])
            if len(common) == 1:
                both = next(iter(common))
        best, o = (ov.most_common(1)[0] if ov else (None, 0.0))
        if best and o / total >= SHARE and best in bn:
            picked.append((qs, best, "overlap with the replaced course and its neighbours", km))
        elif both:
            picked.append((qs, both, "both ends join links of that name", km))

    picked.sort(key=lambda p: min(s.link_id(q) for q in p[0]))
    lonlat = NS._TO_LL if hasattr(NS, "_TO_LL") else None
    out, seq = [], 3395
    for qs, name, why, km in picked:
        mid = line(qs[0]).interpolate(0.5, normalized=True)
        lon, lat = NS._TO_BNG.transform(mid.x, mid.y, direction="INVERSE")
        ids = sorted(s.link_id(q) for q in qs)
        out.append({
            "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, "rewt-inferred-name|" + "|".join(ids) + "|" + name)),
            "seq": seq, "act": "edit", "task_id": None, "author": AUTHOR, "dated": "2026-12-28",
            "created": f"{STAMP}.{seq - 3395:03d}Z",
            "reason": f"named by inference: {name} ({why})",
            "evidence": "neighbouring named links and the removed course this line replaced",
            "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
            "lon": round(lon, 6), "lat": round(lat, 6), "generator": AUTHOR,
            "payload": {"op": "rename", "link_ids": ids, "new_name": name},
        })
        seq += 1
    OUT.write_text("".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n" for e in out))
    print(f"{len(out)} runs named, {sum(p[3] for p in picked):.1f} km of "
          f"{len(runs)} unnamed runs ({sum(s.length[q] for q in cand) / 1000:.1f} km)")


if __name__ == "__main__":
    main()
