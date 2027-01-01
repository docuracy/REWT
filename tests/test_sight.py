"""The sighted zone equals the brute-force union of discs, and a tall hill is seen from farther than a low one."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "router"))
import sight  # noqa: E402


def brute(h, cell_m, observer_m):
    o = sight.C_KM * np.sqrt(observer_m)
    land = np.argwhere(h > 0.5)
    rr, cc = np.indices(h.shape)
    out = h > 0.5
    for r, c in land:
        reach = o + sight.C_KM * np.sqrt(h[r, c])
        out |= np.hypot(rr - r, cc - c) * cell_m / 1000 <= reach
    return out


def test_matches_brute_force_on_a_random_surface():
    rng = np.random.default_rng(3)
    h = np.zeros((70, 90))
    for _ in range(25):
        r, c = rng.integers(0, 70), rng.integers(0, 90)
        h[r, c] = rng.choice([1.0, 4.0, 19.0, 80.0, 250.0])
    for obs in (1.0, 10.0):
        assert (sight.sighted(h, 2000.0, obs) == brute(h, 2000.0, obs)).all()


def test_taller_land_is_seen_from_farther():
    low = np.zeros((1, 60)); low[0, 0] = 5.0
    high = np.zeros((1, 60)); high[0, 0] = 500.0
    a = sight.sighted(low, 1000.0).sum()
    b = sight.sighted(high, 1000.0).sum()
    assert b > a
    # 5 m land with a 10 m observer: 3.7945 * (sqrt(10) + sqrt(5)) = 20.5 km: cells 0..20 in sight, 21 not
    z = sight.sighted(low, 1000.0)[0]
    assert z[20] and not z[21]
