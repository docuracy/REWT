"""Smoothing the ink-followed runs of a trace: tools/tracer/inksmooth.py (replay) and
docs/trace/js/smooth.js (drawing) must agree, and neither may move a clicked point."""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "tracer"))
import inksmooth as S  # noqa: E402


def wobbly(n=60, amp=3.0, seed=1):
    """A 360 m line due east with +-amp m of lateral jitter, as [lon, lat]."""
    rng = np.random.default_rng(seed)
    lat0 = 53.0
    kx = 111320 * math.cos(math.radians(lat0))
    xs = np.linspace(0, 360, n)
    ys = rng.uniform(-amp, amp, n)
    ys[0] = ys[-1] = 0
    return [[-3.0 + x / kx, lat0 + y / 110540] for x, y in zip(xs, ys)], ys


def lateral_rms(run):
    lat0 = run[0][1]
    y = np.array([(c[1] - lat0) * 110540 for c in run])
    return float(np.sqrt((y ** 2).mean()))


def test_a_run_is_smoothed_and_thinned_and_its_anchors_stay():
    run, _ = wobbly()
    out = S.smooth_run(run)
    assert out[0] == run[0] and out[-1] == run[-1]
    assert len(out) < len(run) / 2
    # a zigzag of +-2 m every 6 m, the jitter this is for, is flattened to well under a metre
    kx = 111320 * math.cos(math.radians(53.0))
    zig = [[-3.0 + 6 * i / kx, 53.0 + (0 if i in (0, 40) else 2.0 * (-1) ** i) / 110540] for i in range(41)]
    flat = S.smooth_run(zig)
    assert max(abs(c[1] - 53.0) * 110540 for c in flat) < 1.0
    # and a gentle real bend (10 m sagitta over 240 m) is kept within 1 m
    bend = [[-3.0 + 6 * i / kx, 53.0 + 10 * math.sin(math.pi * i / 40) / 110540] for i in range(41)]
    out_b = S.smooth_run(bend)
    assert max(abs(c[1] - 53.0) * 110540 for c in out_b) > 8.5
    # no original vertex strays far from the result
    kx = 111320 * math.cos(math.radians(53.0))
    o = np.array([[(c[0] + 3.0) * kx, (c[1] - 53.0) * 110540] for c in out])
    for c in run:
        p = np.array([(c[0] + 3.0) * kx, (c[1] - 53.0) * 110540])
        # distance to the polyline
        d = min(np.hypot(*(p - (a + np.clip(np.dot(p - a, b - a) / max(np.dot(b - a, b - a), 1e-9), 0, 1) * (b - a))))
                for a, b in zip(o[:-1], o[1:]))
        assert d < 4.0


def trace(coords, origin, smoothed=None):
    body = {"vertex_origin": origin}
    if smoothed is not None:
        body["ink_smoothed_m"] = smoothed
    return {"payload": {"annotation": {"body": [{"format": "application/json", "value": json.dumps(body)}]}}}


def test_only_snapped_runs_move_and_clicked_vertices_are_untouched():
    run, _ = wobbly(40)
    origin = ["clicked"] + ["snapped"] * 38 + ["clicked"]
    e = trace(run, origin)
    out = S.smooth_trace(e, run)
    assert out[0] == run[0] and out[-1] == run[-1] and len(out) < len(run)
    mixed = ["clicked"] * 10 + ["snapped"] * 20 + ["clicked"] * 10
    out = S.smooth_trace(trace(run, mixed), run)
    assert out[:10] == run[:10] and out[-10:] == run[-10:] and len(out) < len(run)


def test_a_trace_already_smoothed_or_with_no_ink_is_left_alone():
    run, _ = wobbly(40)
    ink = ["clicked"] + ["snapped"] * 38 + ["clicked"]
    assert S.smooth_trace(trace(run, ink, smoothed=4), run) == run
    assert S.smooth_trace(trace(run, ink, smoothed=0), run) == run       # asked not to
    assert S.smooth_trace(trace(run, ["clicked"] * 40), run) == run
    assert S.smooth_trace({"payload": {}}, run) == run


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_drawing_and_replay_versions_agree():
    run, _ = wobbly(80, seed=7)
    js = ("import { smoothRun } from %s; const run = JSON.parse(process.argv[1]);"
          "console.log(JSON.stringify(smoothRun(run)));" % json.dumps((ROOT / "docs/trace/js/smooth.js").as_uri()))
    r = subprocess.run(["node", "--input-type=module", "-e", js, json.dumps(run)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got, want = json.loads(r.stdout), S.smooth_run(run)
    assert len(got) == len(want)
    assert np.abs(np.array(got) - np.array(want)).max() < 1e-9
