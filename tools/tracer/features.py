"""Canal features for the network editor's review list (D-125).

    from features import canal_features
    canal_features(net, key, v)   # v = precanal.run.decide(net, key, mode, ...)

Groups the links the precanal rule marks as made channels (`cut` by default) into
reviewable stretches: `precanal.run.stretches()`, so a stretch is a run of connected edges of
one waterway sharing a verdict and its evidence, and the rules are not touched. The caller
chooses the mode; the editor uses FULL when `evidence.restricted_set_available()`, which makes the
result restricted-set-derived: it stays on this machine (D-117, D-123), never under docs/.

`feature_id` is `canal:<waterway slug>:<n>`. n counts the waterway's stretches in order of
their lowest OS link id, so it does not depend on array positions or on the build, and it
changes only if the evidence moves the stretch boundaries.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "precanal"))
sys.path.insert(0, str(ROOT))


def slug(waterway: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", waterway.lower()).strip("-") or "unnamed"


def canal_features(net, key, v, made=("cut",)) -> list[dict]:
    """One dict per stretch: feature_id, name, link_idx (np.ndarray, indices into
    net.lines / net.e), km, plus waterway, made, decided_by, why, restricted, opened,
    easting, northing (a point on the stretch). Ordered by waterway, then link id."""
    import run as P

    v = v[v["made"].isin(made)]
    if not len(v):
        return []
    s = P.stretches(net, key, v)
    at = {str(l): i for i, l in enumerate(net.e["link_id"])}
    assert len(at) == len(net.e), "link ids are not unique per edge"
    out, count = [], {}
    for r in s.sort_values(["waterway", "stretch"], key=lambda c: c.astype(str)).itertuples():
        sl = slug(r.waterway)
        count[sl] = count.get(sl, 0) + 1
        idx = np.sort(np.array([at[l] for l in r.link_ids.split(";")], dtype=int))
        out.append({
            "feature_id": f"canal:{sl}:{count[sl]}",
            "name": "Unnamed canal" if r.waterway.startswith("unnamed ") else r.waterway,
            "link_idx": idx, "km": float(net.length[idx].sum()) / 1000,
            "waterway": r.waterway, "made": r.made, "decided_by": r.decided_by, "why": r.why,
            "restricted": bool(r.restricted), "opened": None if r.opened != r.opened
            else float(r.opened), "easting": r.easting, "northing": r.northing})
    return out
