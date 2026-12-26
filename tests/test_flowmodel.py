"""The flow model's accumulation conserves water, splits it evenly, and the checks can fail (D-130)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools" / "flowmodel"), str(ROOT)]
import model as M  # noqa: E402
from tools.flowmodel import elevation as EL  # noqa: E402


def test_everything_that_falls_reaches_the_outlets_and_a_split_is_even():
    # 0 -> 1 -> (2, 3): the flow at 1 divides in two; outlets 2 and 3
    fu, fv = np.array([0, 1, 1]), np.array([1, 2, 3])
    local = np.array([4.0, 2.0, 0.0])
    q, split, done = M.accumulate(4, fu, fv, local)
    assert done == 4
    assert q.tolist() == [4.0, 2.0 + 2.0, 0.0 + 2.0] and split.tolist() == [False, True, True]
    assert q[[1, 2]].sum() == local.sum()          # the outlets together carry all of it


def test_a_cycle_leaves_water_unaccounted_so_the_check_can_fail():
    fu, fv = np.array([0, 1, 2]), np.array([1, 2, 1])      # 1 <-> 2 is a loop
    q, split, done = M.accumulate(3, fu, fv, np.ones(3))
    assert done < 3


def test_heights_are_filled_in_order_and_never_minus_9999():
    xy = np.array([[400000.0, 300000.0], [400100.0, 300000.0], [400200.0, 300000.0]])
    z0 = np.array([50.0, -9999.0, -9999.0])
    z, src, sig = EL.fill(xy, z0, np.array([False, False, False]), np.array([0, 1]), np.array([1, 2]))
    assert src[0] == "lidar-1m" and (z > -9000).all() and np.isfinite(sig).all()
    zz, ss, _ = EL.fill(xy[:2] + [0, -1e6], np.array([np.nan, np.nan]), np.array([True, False]), np.array([0]), np.array([1]))
    assert ss[0] == "sea-assumed" and zz[0] == 0.0 and ss[1] == "interpolated"
