"""The flow-ready orientation (D-127): fewest flips, every rooted link drains, cycles broken, and the
checks can fail."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools" / "tracer")]
import flow as F  # noqa: E402


def _chain(u, v, fixed, outlets, n):
    u, v = np.array(u), np.array(v)
    flip, root, tree, dist = F.orient(n, u, v, np.array(fixed, bool), np.array(outlets))
    fu, fv = np.where(flip, v, u), np.where(flip, u, v)
    return flip, root, fu, fv


def test_a_fixed_link_pointing_away_is_flipped_and_everything_drains():
    # 0 -> 1 -> 2 (outlet) but the middle link is stored 2 side first: 1 <- ... stored 1->0 wrong
    flip, root, fu, fv = _chain([1, 1, 2], [0, 2, 3], [True, True, True], [3], 4)
    ck = F.check(4, fu, fv, np.array([3]))
    assert not ck["no_drain"].any() and not ck["sinks"].any() and not ck["cycle"].any()
    assert flip[0] and not flip[1]          # only the link that had to be flipped was
    assert (root == 3).all()


def test_the_fewest_fixed_links_are_flipped():
    # a ring 0-1-2-3-0 with outlet 0: either way round drains; no fixed link need flip twice
    flip, root, fu, fv = _chain([0, 1, 2, 3], [1, 2, 3, 0], [True] * 4, [0], 4)
    ck = F.check(4, fu, fv, np.array([0]))
    assert not ck["no_drain"].any() and not ck["cycle"].any()
    assert flip.sum() <= 2


def test_free_links_take_the_direction_that_drains():
    flip, root, fu, fv = _chain([0, 1], [1, 2], [False, False], [2], 3)
    assert not F.check(3, fu, fv, np.array([2]))["no_drain"].any()


def test_checks_can_fail():
    # one link reversed, so the node 1 has inflow and no outflow
    ck = F.check(3, np.array([0, 2]), np.array([1, 1]), np.array([2]))
    assert ck["sinks"].any() and ck["no_drain"].any()
    cyc = F.check(3, np.array([0, 1, 2]), np.array([1, 2, 0]), np.array([2]))
    assert cyc["cycle"].all()


def test_water_with_no_outlet_is_left_unrooted_not_invented():
    flip, root, fu, fv = _chain([0, 3], [1, 4], [True, True], [4], 5)
    assert root[0] == -1 and root[1] == 4


def test_a_bifurcation_that_closes_no_loop_keeps_its_direction():
    # 0 -> 1, then 1 -> 2 and 1 -> 3 (a split), both on to outlets 2 and 3: nothing is flipped
    u, v = np.array([0, 1, 1]), np.array([1, 2, 3])
    flip, root, tree, dist = F.orient(4, u, v, np.array([True] * 3), np.array([2, 3]))
    assert not flip.any()
    fu, fv = np.where(flip, v, u), np.where(flip, u, v)
    assert not F.check(4, fu, fv, np.array([2, 3]))["no_drain"].any()


def test_a_loop_of_fixed_links_is_broken_at_a_link_that_runs_uphill_and_the_reason_is_recorded():
    # outlet 0; 0<-1<-2 is the way down; 2 -> 3 -> 1 is a side path that rejoins above and closes a loop
    # 1 -> 2 is fixed AGAINST the way down, so it must turn; the loop 2->3->1->2 is then broken too
    u, v = np.array([1, 2, 2, 3, 1]), np.array([0, 1, 3, 1, 2])
    why = np.empty(5, object)
    flip, root, tree, dist = F.orient(4, u, v, np.array([True] * 5), np.array([0]), why=why)
    fu, fv = np.where(flip, v, u), np.where(flip, u, v)
    ck = F.check(4, fu, fv, np.array([0]))
    assert not ck["cycle"].any() and not ck["no_drain"].any()
    assert (why[flip] != "").all() and set(why[flip]) <= {"topology", "cycle"}

