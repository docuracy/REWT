"""The land-cover layer: name evidence, the 1550 allocation, and the scenario's arithmetic (flow model extension)."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools" / "flowmodel"), str(ROOT)]
import landcover as LC  # noqa: E402
import model as M  # noqa: E402


def test_woodland_names_are_found_and_open_ground_names_are_not():
    w = LC.classify(["Hazelwood Farm", "Kingsholt", "Coed-y-brenin", "Oakley", "Brockhay Pasture", "Market Place", "Marsh Lane", "Wold Top"])
    assert w[0] == 1.0 and w[1] == 1.0 and w[2] == 1.0          # wood, holt, coed
    assert w[3] == 0.5                                            # -ley: a clearing, context only
    assert w[4] == 0.5                                            # hay: wood pasture
    assert w[5] == 0 and w[6] == 0 and w[7] == 0                  # `wold` is open upland, not matched


def test_the_rank_surface_orders_a_wooded_district_above_an_open_one_and_cannot_set_a_total():
    H = W = 60
    land = np.ones((H, W), bool)
    rng = np.random.default_rng(1)
    # everywhere the same density of labels; the west half's labels mostly speak of woods
    x = rng.uniform(0, W * 500, 6000); y = rng.uniform(0, H * 500, 6000)
    wt = np.where(x < W * 250, (rng.random(6000) < 0.3) * 1.0, (rng.random(6000) < 0.02) * 1.0)
    rank, ratio, unranked = LC.kernel_rank(x, y, wt, (H, W), 500.0, 3000.0, land)
    assert rank[:, :20].mean() > 0.7 > 0.3 > rank[:, 40:].mean()
    assert unranked <= int(0.06 * H * W)
    assert rank.min() >= 0 and rank.max() <= 1


def test_the_allocation_reaches_the_stated_national_total_whatever_the_surface():
    rng = np.random.default_rng(2)
    b = rng.random((50, 50)).astype("float32")
    ew = np.ones((50, 50), bool); ew[:, :10] = False
    for target in (0.02, 0.09, 0.3):
        lam = LC.allocate_1550(b, ew, target)
        assert abs(np.minimum(1, lam * b ** 2)[ew].mean() - target) < 1e-3
    with pytest.raises(ValueError):
        LC.allocate_1550(b, ew, 1.2)


def _chain():
    # links 0 -> 1 -> 2 (outlet at node 3); every link has local cover
    fu, fv = np.array([0, 1, 2]), np.array([1, 2, 3])
    acc = {k: np.array([1.0, 1.0, 1.0]) * v for k, v in {
        "area_m2": 1e6, "wood_today_m2": 1e5, "wood_1550_m2": 2e5, "build_m2": 5e4, "rank_m2": 5e5,
        "dwood_m3yr_per_mm": 1e5 * 0.1 * 1e3 / 1e3, "urban_m3yr_per_k": 2000.0}.items()}
    return fu, fv, acc


def test_more_woodland_and_no_town_both_lower_the_flow_and_the_climate_flow_is_untouched():
    fu, fv, acc = _chain()
    q = np.array([0.3, 0.6, 0.9])
    keep = q.copy()
    r = LC.scenario(acc, fu, fv, 4, q)
    assert (q == keep).all()                                      # never altered
    assert (r["q_mean_landcover_m3s"] < q).all() and (r["landcover_factor"] < 1).all()
    # the sensitivity columns are ordered: k_w 0 changes least, 150 most
    assert (r["q_mean_landcover_kw_low_m3s"] >= r["q_mean_landcover_m3s"]).all()
    assert (r["q_mean_landcover_m3s"] >= r["q_mean_landcover_kw_high_m3s"]).all()
    assert r["building_today_frac"][2] == pytest.approx(0.05)
    assert r["wood_today_frac"][2] == pytest.approx(0.1) and r["wood_1550_frac"][2] == pytest.approx(0.2)


def test_the_accumulated_change_is_the_sum_of_the_local_changes_at_the_outlet():
    fu, fv, acc = _chain()
    p = dict(LC.PARAMS)
    q = np.array([1e3, 1e3, 1e3])
    r = LC.scenario(acc, fu, fv, 4, q, p)
    dq = (p["k_w_mm"] * acc["dwood_m3yr_per_mm"].sum() + p["k_u"] * acc["urban_m3yr_per_k"].sum()) / LC.YEAR
    # the last link carries its own and everything above: the change there is the whole network's
    assert 1e3 - r["q_mean_landcover_m3s"][2] == pytest.approx(dq)


def test_ancient_woodland_is_a_floor_and_the_total_is_still_the_stated_one():
    rng = np.random.default_rng(3)
    b = rng.random((60, 60)).astype("float32")
    a = np.zeros((60, 60), "float32"); a[:6, :] = 1.0; a[6:12, :] = 0.5         # 15% of the ground is ancient
    ew = np.ones((60, 60), bool); ew[:, :5] = False
    for target in (0.16, 0.25, 0.5):
        lam = LC.allocate_1550(b, ew, target, floor=a)
        w = LC.woodland_1550(a, b, lam)
        assert abs(w[ew].mean() - target) < 1e-3
        assert (w >= a - 1e-6).all() and w.max() <= 1 + 1e-6                     # nothing ancient is unwooded
    # a target below the floor is refused, and not met by felling ancient woodland
    with pytest.raises(ValueError, match="floor"):
        LC.allocate_1550(b, ew, 0.10, floor=a)
    # with no floor the allocation is the old one
    assert LC.allocate_1550(b, ew, 0.25) == pytest.approx(LC.allocate_1550(b, ew, 0.25, floor=np.zeros_like(a)))


def test_woodland_of_today_that_is_not_ancient_carries_no_weight():
    # a plantation: wooded today, not in an inventory, in country whose names and old woods say nothing
    assert LC.woodland_1550(np.float32(0.0), np.float32(0.0), 50.0) == 0.0
    # and an ancient wood stays whatever the prior says of the country round it
    assert LC.woodland_1550(np.float32(1.0), np.float32(0.0), 0.0) == 1.0


def test_the_neighbourhood_rank_follows_surviving_woods_and_stops_at_the_coast():
    H = W = 60
    land = np.ones((H, W), bool); land[:, 50:] = False
    share = np.zeros((H, W)); share[10:20, 5:15] = 0.4                           # one wooded district
    r = LC.neighbourhood_rank(share, land, 500.0, 2000.0)
    assert r[15, 10] > 0.9 and r[22, 10] > r[40, 40]                             # in it, beside it, far from it
    assert (r[~land] == 0).all() and r.min() >= 0 and r.max() <= 1


def test_the_agreement_figure_is_high_when_the_rank_follows_the_woods_and_near_zero_when_it_does_not():
    rng = np.random.default_rng(4)
    land = np.ones((80, 80), bool)
    share = rng.random((80, 80)) ** 3
    good = LC.rank_agreement(share + 0.05 * rng.random((80, 80)), share, land)
    none = LC.rank_agreement(rng.random((80, 80)), share, land)
    assert good["spearman_cells"] > 0.8 and good["ancient_on_higher_ranked_half_of_land"] > 0.8
    assert abs(none["spearman_cells"]) < 0.1 and 0.4 < none["ancient_on_higher_ranked_half_of_land"] < 0.6
    assert good["blocks"] == 16


def test_the_low_and_high_national_shares_bracket_the_central_flow():
    fu, fv, acc = _chain()
    acc["ancient_m2"] = np.full(3, 4e4)
    acc["dwood_low_m3yr_per_mm"] = acc["dwood_m3yr_per_mm"] * 0.2               # less woodland than the central case
    acc["dwood_high_m3yr_per_mm"] = acc["dwood_m3yr_per_mm"] * 1.6
    q = np.array([0.3, 0.6, 0.9])
    r = LC.scenario(acc, fu, fv, 4, q)
    assert (r["q_mean_landcover_wood_low_m3s"] > r["q_mean_landcover_m3s"]).all()
    assert (r["q_mean_landcover_m3s"] > r["q_mean_landcover_wood_high_m3s"]).all()
    assert r["ancient_today_frac"][2] == pytest.approx(0.04)
    # without the optional sums the old columns are all there is
    fu, fv, acc = _chain()
    assert "q_mean_landcover_wood_low_m3s" not in LC.scenario(acc, fu, fv, 4, q)
