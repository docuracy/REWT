"""Taking the jitter out of followed-ink runs in a recorded trace (the same method as
docs/trace/js/smooth.js, which smooths new traces as they are drawn; keep the two in step,
tests/test_ink_smooth.py compares them).

A trace records `vertex_origin` per coordinate. A run of 'snapped' vertices between two
others is what the ink-follow placed; it is resampled every 2 m, low-passed with a Gaussian
along the line (ends held), and thinned with Douglas-Peucker. Clicked, centred and shaped
vertices, and the ends, are never moved. A trace whose body says `ink_smoothed_m` was
smoothed when it was drawn and is left alone, so this is idempotent over the log.
"""
from __future__ import annotations

import json
import math

import numpy as np

SIGMA_M, TOL_M, STEP_M = 4.0, 1.5, 2.0


def smooth_run(run, sigma=SIGMA_M, tol=TOL_M) -> list:
    """run: [[lon, lat], ...] including both anchors. Returns the run, anchors untouched."""
    run = [list(map(float, c[:2])) for c in run]
    if not sigma or len(run) < 4:
        return run
    lat0 = (run[0][1] + run[-1][1]) / 2 * math.pi / 180
    kx, ky = 111320 * math.cos(lat0), 110540
    p = np.array([[(x - run[0][0]) * kx, (y - run[0][1]) * ky] for x, y in run])
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    total = s[-1]
    if total < 3 * STEP_M:
        return run
    t = np.r_[np.arange(0, total, STEP_M), total]
    t = t[np.r_[True, np.diff(t) > 0]]
    q = np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])])
    n = len(q)
    k = max(1, int(3 * sigma / STEP_M))
    w = np.exp(-0.5 * (np.arange(-k, k + 1) * STEP_M / sigma) ** 2)
    w /= w.sum()
    o = np.empty_like(q)
    for d in (0, 1):
        idx = np.arange(-k, n + k)
        a = np.where(idx < 0, 2 * q[0, d] - q[np.clip(-idx, 0, n - 1), d],
                     np.where(idx >= n, 2 * q[-1, d] - q[np.clip(2 * (n - 1) - idx, 0, n - 1), d],
                              q[np.clip(idx, 0, n - 1), d]))
        o[:, d] = np.convolve(a, w, "valid")
    o[0], o[-1] = q[0], q[-1]
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i0, i1 = stack.pop()
        if i1 - i0 < 2:
            continue
        d = o[i1] - o[i0]
        ln = math.hypot(*d)
        seg = o[i0 + 1:i1] - o[i0]
        dist = np.abs(d[0] * seg[:, 1] - d[1] * seg[:, 0]) / ln if ln else np.hypot(*seg.T)
        j = int(dist.argmax())
        if dist[j] > tol:
            keep[i0 + 1 + j] = True
            stack += [(i0, i0 + 1 + j), (i0 + 1 + j, i1)]
    out = [[run[0][0] + c[0] / kx, run[0][1] + c[1] / ky] for c, k_ in zip(o, keep) if k_]
    out[0], out[-1] = run[0], run[-1]
    return out


def body_of(e: dict) -> dict | None:
    try:
        for b in e["payload"]["annotation"]["body"]:
            if b.get("format") == "application/json":
                return json.loads(b["value"])
    except (KeyError, TypeError, ValueError):
        pass
    return None


def smooth_trace(e: dict, coords: list) -> list:
    """The trace's line with its followed-ink runs smoothed; the line itself if it carries
    no origins, was smoothed when drawn, or has no ink in it."""
    b = body_of(e)
    if not b or b.get("ink_smoothed_m") is not None:
        return coords
    org = b.get("vertex_origin")
    if not isinstance(org, list) or len(org) != len(coords) or "snapped" not in org:
        return coords
    out, i, n = [], 0, len(coords)
    while i < n:
        if org[i] != "snapped" or i == 0:
            out.append(coords[i]); i += 1; continue
        j = i
        while j < n and org[j] == "snapped":
            j += 1
        if j >= n:                       # an ink run with no anchor after it: leave it
            out.extend(coords[i:]); break
        out.extend(smooth_run(coords[i - 1:j + 1])[1:-1])
        i = j
    return out
