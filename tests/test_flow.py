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



# ---- orient_hydro: the hydrological replacement for the link-count tree ----------------------------------
import orient_hydro as OH                                                                  # noqa: E402


def _hydro(u, v, fixed, length, outlets, tidal=None, ruled=None, n=None):
    n = n or (max(max(u), max(v)) + 1)
    m = len(u)
    z = np.full(n, np.nan); sig = np.full(n, 4.0); zsrc = np.full(n, "interpolated", object)
    R = OH.orient_hydro(n, np.array(u), np.array(v), np.array(fixed, bool), np.array(length, float),
                        np.zeros(m, bool) if tidal is None else np.array(tidal, bool), z, sig, zsrc,
                        np.array(outlets), np.zeros(m, bool), ruled=None if ruled is None else np.array(ruled, bool))
    return R


def _forks(split_tidal):
    """A river head 0 -> junction 1; from 1 a short way to the sea through a tidal reach (cut into `split_tidal`
    pieces) and a long way on a traced link; a free link leaves the head's neighbour... the classic Stainforth fork."""
    # nodes: 0 head (surveyed, flows to 1); 1 junction; 2 a surveyed stub head; 3 sea (outlet A); 4 sea (outlet B)
    # surveyed 0->1; free 1-2 (the north branch, 2 is the head of a surveyed river 2->T...->3)
    u = [0, 1]; v = [1, 2]; fixed = [True, False]; length = [1000.0, 8000.0]; tidal = [False, False]
    nxt = 5
    prev = 2
    for k in range(split_tidal):                       # surveyed tidal reach from the head 2 to outlet 3
        end = 3 if k == split_tidal - 1 else nxt
        u.append(prev); v.append(end); fixed.append(True); length.append(5000.0 / split_tidal); tidal.append(True)
        prev = end; nxt += 1
    u.append(1); v.append(4); fixed.append(False); length.append(45000.0); tidal.append(False)   # the long way
    return u, v, fixed, length, tidal, [3, 4], 1


def test_the_short_way_is_chosen_by_length_not_by_the_number_of_links():
    for pieces in (1, 3, 12):
        u, v, fixed, length, tidal, outlets, free_link = _forks(pieces)
        R = _hydro(u, v, fixed, length, outlets, tidal=tidal)
        # the free link 1-2 runs 1 -> 2 (into the surveyed head, which then drains) however finely the reach is cut
        assert not R["flip"][free_link], f"turned with {pieces} tidal pieces"


def test_a_free_link_feeds_a_river_head_and_does_not_leave_it():
    # head 2 (surveyed 2->3 to the sea), the Don 0->1 surveyed, a free link between 1 and 2; and a second
    # exit for 1 that is nearer the sea by link count (1 -> 4 -> 5)
    u = [0, 2, 1, 4]; v = [1, 3, 2, 5]; fixed = [True, True, False, True]
    R = _hydro(u, v, fixed, [1000, 1000, 1000, 1000], [3, 5])
    assert not R["flip"][2]


def test_a_documented_direction_stands_against_the_cheaper_reading():
    # 0 -> 1 surveyed; 1 -> 4 (the sea) surveyed and short; 2 -> 3 (the sea) surveyed and long; a link between 1 and 2
    # stored 1 -> 2. Unruled, water would take the short way: 2 -> 1 is wrong only because 2 is a head, so use a
    # link where heads do not settle it: give 2 an inflow from 5 so it is no head.
    u = [0, 1, 1, 2, 5]; v = [1, 4, 2, 3, 2]; fixed = [True, True, False, True, True]
    length = [1000, 1000, 1000, 50000, 1000]
    free = _hydro(u, v, fixed, length, [3, 4])
    ruled = _hydro(u, v, [True, True, True, True, True], length, [3, 4], ruled=[False, False, True, False, False])
    assert not ruled["flip"][2]                       # runs 1 -> 2 as ruled
    assert free["flip"][2]                           # unruled, the short way wins and water runs 2 -> 1: the ruling changed it


def test_every_link_still_drains_with_no_cycle_after_the_new_orientation():
    u, v, fixed, length, tidal, outlets, _ = _forks(4)
    R = _hydro(u, v, fixed, length, outlets, tidal=tidal)
    fu = np.where(R["flip"], v, u); fv = np.where(R["flip"], u, v)
    ck = F.check(max(max(u), max(v)) + 1, fu, fv, np.array(outlets))
    assert not ck["no_drain"].any() and not ck["cycle"].any()
