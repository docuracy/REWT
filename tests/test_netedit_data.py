"""The network editor's data modules (D-125): OHM channels, reservoirs, canal features.

Each needs raw data or the database, and each skip says which."""

from __future__ import annotations

import importlib.util
import sys

import numpy as np
import pytest

from rewt import paths

TRACER = paths.ROOT / "tools" / "tracer"
sys.path.insert(0, str(TRACER))


def _precanal():
    spec = importlib.util.spec_from_file_location("precanal_run_t",
                                                  paths.ROOT / "tools/precanal/run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def P():
    return _precanal()


@pytest.fixture(scope="module")
def net(P):
    if not paths.DB_PATH.exists():
        pytest.skip(f"the database is not built ({paths.DB_PATH})")
    try:
        return P.Network()
    except Exception as e:  # a lock held by a builder is a skip, not a failure
        pytest.skip(f"the database cannot be read: {e}")


def test_ohm_is_england_and_wales_channels():
    import ohm
    if not ohm.SOURCE.exists():
        pytest.skip(f"the OHM extract is not at {ohm.SOURCE}")
    if not (paths.ROOT / "data/raw/os_boundary_line").exists():
        pytest.skip("Boundary-Line is not under data/raw/")
    g = ohm.load()
    assert g.crs.to_epsg() == 27700
    assert {"ohm_id", "name", "geometry"} <= set(g.columns)
    assert g["ohm_id"].is_unique and len(g) > 10_000
    assert not set(g["waterway"]) - set(ohm.CHANNELS)
    # Presence and absence in one call: Manchester's Medlock is here, Dublin's Liffey not.
    assert g["name"].eq("River Medlock").any()
    assert not g["name"].eq("Liffey").any()
    x0, y0, x1, y1 = g.total_bounds
    assert x0 > 100_000 and x1 < 700_000 and y1 < 700_000


def test_reservoirs_hold_water_and_links(net):
    import reservoirs
    f = reservoirs.features(net)
    assert 100 < len(f) < 300
    ids = [x["feature_id"] for x in f]
    assert len(set(ids)) == len(ids) and all(i.startswith("res:") for i in ids)
    rutland = [x for x in f if x["name"].startswith("Rutland")]
    assert len(rutland) == 1 and len(rutland[0]["link_idx"]) > 0
    for x in f:
        assert x["polygon_27700"].area > 0
        li = x["link_idx"]
        assert li.dtype.kind == "i" and (li >= 0).all() and (li < len(net.e)).all()
        assert set(net.e["form"].iloc[li]) <= {"lake", "inlandRiver"}
    assert sum(len(x["link_idx"]) for x in f) > 500


def test_canal_features_are_the_cut_links_and_stable(P, net):
    ok, why = P.EV.restricted_set_available()
    if not ok:
        pytest.skip(why)
    import features
    key = P.waterways(net)
    v = P.decide(net, key, "full", P.stats(net, key), P.edge_structures(net, key))
    f = features.canal_features(net, key, v)
    assert len(f) > 100
    ids = [x["feature_id"] for x in f]
    assert len(set(ids)) == len(ids) and all(i.startswith("canal:") for i in ids)
    every = np.concatenate([x["link_idx"] for x in f])
    cut = v.index[v["made"] == "cut"].to_numpy()
    # Every cut edge is in exactly one feature, and nothing else is.
    assert sorted(every) == sorted(cut)
    assert abs(sum(x["km"] for x in f) - net.length[cut].sum() / 1000) < 1e-6
    again = features.canal_features(net, key, v)
    assert ids == [x["feature_id"] for x in again]
    assert all((a["link_idx"] == b["link_idx"]).all() for a, b in zip(f, again))
