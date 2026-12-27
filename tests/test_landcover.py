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
