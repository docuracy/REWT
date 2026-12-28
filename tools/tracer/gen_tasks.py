"""The Tasks queue's items: jobs for the owner that follow a rebuild (local; `data/interim/`, ignored).

    .venv/bin/python tools/tracer/gen_tasks.py

Water still cut off or loose in the network as it stands, plus any extra jobs named in
`tools/tracer/tasks-extra.json` (a list of {"name", "why", "link_ids", "until"}). `until` is
"settled" (the item goes when none of its links is left alive and cut off) or "connected" (when
every one is alive and connected to an outlet). Reviewed (verdict `done`, id `task:<n>`) also
takes an item off.
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tracer"))
import netstate as NS  # noqa: E402
import release as R  # noqa: E402

OUT = ROOT / "data" / "interim" / "precanal" / "tasks.json"
EXTRA = ROOT / "tools" / "tracer" / "tasks-extra.json"


def main() -> None:
    model, events = R.build()
    s = NS.replay(model, events, "removed")
    items, seen = [], set()
    for kind in ("cutoff", "loose"):
        for it in s.review(kind, 100000)["items"]:
            key = it["feature_id"].split(":", 1)[1]
            if key in seen or (kind == "loose" and it["km"] < 0.02):
                continue
            seen.add(key)
            items.append({**it, "why": it["why"] + " (" + ("cut off" if kind == "cutoff" else "loose") + ")", "until": "settled"})
    ids = np.array([s.link_id(i) for i in range(len(s.ids))], object)
    pos = {str(v): i for i, v in enumerate(ids)}
    if EXTRA.exists():
        for ex in json.loads(EXTRA.read_text()):
            rows = [pos[i] for i in ex["link_ids"] if i in pos]
            ll = [NS._TO_WGS.transform(*s.xy[k]) for r in rows for k in (s.u[r], s.v[r])]
            w, e = min(a for a, _ in ll), max(a for a, _ in ll)
            so, no = min(b for _, b in ll), max(b for _, b in ll)
            items.append({"feature_id": "x:" + ex["name"], "name": ex["name"], "km": round(float(s.length[rows].sum()) / 1000, 2),
                          "lon": round((w + e) / 2, 5), "lat": round((so + no) / 2, 5),
                          "bbox": [round(w - 0.002, 5), round(so - 0.002, 5), round(e + 0.002, 5), round(no + 0.002, 5)],
                          "why": ex["why"], "flag": "", "state": "water", "n_links": len(rows),
                          "link_ids": ex["link_ids"], "until": ex.get("until", "settled")})
    taken = {i for ex in items if ex["feature_id"].startswith("x:") for i in ex["link_ids"]}
    items = [it for it in items if it["feature_id"].startswith("x:") or not taken & set(it.get("link_ids", []))]
    for n, it in enumerate(sorted(items, key=lambda d: (-d["km"], d["name"])), 1):
        it["feature_id"] = f"task:{n}"
    OUT.write_text(json.dumps({"items": items}, indent=1))
    print(len(items), "tasks ->", OUT)


if __name__ == "__main__":
    main()
