"""The network editor's data modules (D-125): OHM channels, reservoirs, canal features.

Each needs raw data or the database, and each skip says which."""

from __future__ import annotations

import importlib.util
import sys

import re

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
    f = features.canal_features(net, key, v, made=("cut",))
    assert len(f) > 100
    ids = [x["feature_id"] for x in f]
    assert len(set(ids)) == len(ids) and all(i.startswith("canal:") for i in ids)
    every = np.concatenate([x["link_idx"] for x in f])
    cut = v.index[v["made"] == "cut"].to_numpy()
    # Every cut edge is in exactly one feature, and nothing else is.
    assert sorted(every) == sorted(cut)
    assert abs(sum(x["km"] for x in f) - net.length[cut].sum() / 1000) < 1e-6
    again = features.canal_features(net, key, v, made=("cut",))
    assert ids == [x["feature_id"] for x in again]
    assert all((a["link_idx"] == b["link_idx"]).all() for a, b in zip(f, again))


def test_the_open_release_defaults_use_only_open_evidence_and_keep_the_rest_listed(P, net):
    import features
    key = P.waterways(net)
    st, oe = P.stats(net, key), P.edge_structures(net, key)
    v0 = P.decide(net, key, "open", st, oe)
    v = features.open_verdicts(net, key, st, oe)
    assert not v["restricted"].any()
    moved = v.index[(v0["made"] == "undetermined") & (v["made"] == "cut")]
    assert len(moved) > 100 and (v.loc[moved, "decided_by"] == "open-default").all()
    forms = net.e["form"].astype(str).to_numpy()
    assert (forms[moved.to_numpy()] == "canal").all()          # only what OS draws as canal
    left = v[v["made"] == "undetermined"]
    assert len(left) > 0
    f = features.canal_features(net, key, v)
    keep = [x for x in f if x["keep"]]
    assert keep and all(re.fullmatch(r"[0-9a-f]{8}", x["feature_id"].rsplit(":", 1)[1]) for x in f)
    assert (v.loc[v["decided_by"] == "together", "made"] == "undetermined").all()   # the safeguard holds
    assert [x["feature_id"] for x in f] == [x["feature_id"] for x in features.canal_features(net, key, v)]
    ids = [x["feature_id"] for x in f]
    assert len(set(ids)) == len(ids)
    assert sorted(np.concatenate([x["link_idx"] for x in keep])) == sorted(left.index.to_numpy())


def test_the_open_release_export_is_the_open_network_and_says_so(P, net, tmp_path):
    import geopandas as gpd
    import json
    import release as RL
    man = RL.export(tmp_path)
    assert man["mode"] == "open" and man["restricted_evidence_used"] is False
    g = gpd.read_file(tmp_path / "rewt-c1550-open.gpkg", layer="links")
    assert len(g) == man["links"] and g.crs.to_epsg() == 27700
    assert abs(g.loc[g["connected"], "length_m"].sum() / 1000 + man["adopted_left_out"]["connected_km"] - man["connected_km"]) < 0.5
    # OHM lines (CC BY-SA) are left out; Oksanen's (CC BY 4.0), adopted one at a time, are kept and say so
    assert not g["origin"].str.contains("OpenHistoricalMap", case=False).any()
    assert not (g["origin"] == "adopted").any()
    assert g["origin"].str.startswith("adopted").sum() == g["origin"].str.contains("Oksanen").sum()
    assert g["link_id"].is_unique
    assert json.loads((tmp_path / "manifest.json").read_text())["cutoff_pieces"] == man["cutoff_pieces"]
    assert man["cutoff_km"] < 1500        # a stand-in suggestion file, when present, has done its work


def test_naming_chains_stop_at_confluences_and_a_continued_name_leaves_the_queue():
    import netstate as NS
    import release as R
    try:
        model, events = R.build()
    except Exception as e:  # no built network here
        pytest.skip(str(e))
    s = NS.replay(model, events, "removed")
    c = s.unnamed_chains()
    live = s.alive & ~s.removed
    deg = np.bincount(np.concatenate([s.u[live], s.v[live]]), minlength=s.n)
    for qs in c["chains"]:
        nodes = [int(n) for q in qs for n in (s.u[q], s.v[q])]
        for n in set(nodes):
            if nodes.count(n) == 2:                      # a node inside the chain joins two of its links only
                assert deg[n] == 2, "a chain runs through a confluence"
    r = s.review("names")
    queue = {i["feature_id"] for i in r["items"]}
    assert len(r["continued"]) == len(c["continues"])
    for k in c["gap"]:                                  # a join across a gap between unnamed OS lines is never queued
        assert "names:" + s.link_id(c["chains"][k][0]) not in queue
    for k in c["continues"]:
        assert "names:" + s.link_id(c["chains"][k][0]) not in queue


def test_names_queue_puts_the_stretches_either_side_of_an_unnamed_one_before_it():
    import netstate as NS
    import release as R
    try:
        model, events = R.build()
    except Exception as e:
        pytest.skip(str(e))
    s = NS.replay(model, events, "removed")
    c = s.unnamed_chains()
    base = [k for k in range(len(c["chains"])) if k not in c["continues"] and k not in c["gap"]
            and "names:" + s.link_id(c["chains"][k][0]) not in s.lost_done]
    order = s._pair_order(c, base)
    assert sorted(order) == sorted(base)
    pos = {k: i for i, k in enumerate(order)}
    ends = {}
    for k in base:
        cnt = {}
        for q in c["chains"][k]:
            for n in (int(s.u[q]), int(s.v[q])):
                cnt[n] = cnt.get(n, 0) + 1
        ends[k] = [n for n, d in cnt.items() if d == 1]
    def sides(m):
        return [[x for x in base if x != m and n in ends[x]] for n in ends[m]]
    mids = {m for m in base if len(ends[m]) == 2 and all(sides(m))}
    checked = 0
    for m in mids:
        near = sides(m)[0] + sides(m)[1]
        if all(x in mids for x in near):       # a run of middles has no outer stretch to come first
            continue
        checked += 1
        assert any(pos[x] < pos[m] for x in near), "a middle stretch came before all its neighbours"
    if not checked:                            # naming has used the pattern up: nothing left to test on this data
        pytest.skip("no stretch between two others left in the names queue")


def test_resuming_from_the_base_log_gives_the_same_network_as_replaying_it_all():
    import netstate as NS
    import release as R
    sys.path.insert(0, str(paths.ROOT / "tools" / "precanal"))
    import traces as TR
    try:
        model, events = R.build()
    except Exception as e:
        pytest.skip(str(e))
    folded = TR.fold(events)[0]
    base = folded[:-25]
    bw = NS.base_work(model, base, "removed")
    a = NS.replay(model, events, "removed")
    b = NS.replay(model, events, "removed", resume=bw)
    c = NS.replay(model, base, "removed", resume=bw)         # the resume must leave the base untouched
    d = NS.replay(model, base, "removed")
    for x, y in ((a, b), (c, d)):
        assert list(x.ids) == list(y.ids)
        for k in ("u", "v", "alive", "removed", "connected"):
            assert np.array_equal(getattr(x, k), getattr(y, k)), k
        assert np.allclose(x.length, y.length)
