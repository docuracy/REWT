"""The network editor's replay (D-125): every op, how they compose, autojoin, and the one
function the server and `bin/rewt precanal` share.

A network of seven links, in metres east and north of an arbitrary inland origin:

    river   O (0,0) - N1 (0,1000) - N2 (0,2000) - N3 (0,3000)     O is the outlet
    canal   N1 - C1 (1000,1000) - C2 (2000,1000)                   cut by the rule (aqueduct)
    brook   C2 - T (2000,2000)                                     reaches the river only by the canal

The canal is one flagged feature, `cn:test`. With the canal out (the default policy) the
brook is cut off, 1 km. No database, no network, nothing from the restricted set.
"""

from __future__ import annotations

import itertools
import json
import sys
import threading
import urllib.error
import urllib.request

import numpy as np
import pandas as pd
import pytest
import shapely
from pyproj import Transformer

from rewt import paths

sys.path.insert(0, str(paths.ROOT / "tools" / "precanal"))
sys.path.insert(0, str(paths.ROOT / "tools" / "tracer"))
import netstate as NS  # noqa: E402
import run as P  # noqa: E402
import serve as SV  # noqa: E402

X0, Y0 = 440_000, 300_000
NODES = {"O": (0, 0), "N1": (0, 1000), "N2": (0, 2000), "N3": (0, 3000),
         "C1": (1000, 1000), "C2": (2000, 1000), "T": (2000, 2000)}
EDGES = [  # id, from, to, form, name
    ("r1", "O", "N1", "inlandRiver", "River Test"),
    ("r2", "N1", "N2", "inlandRiver", "River Test"),
    ("r3", "N2", "N3", "inlandRiver", "River Test"),
    ("c1", "N1", "C1", "canal", "Test Canal"),
    ("c2", "C1", "C2", "canal", "Test Canal"),
    ("b1", "C2", "T", "inlandRiver", "Test Brook"),
]
TO_LL = Transformer.from_crs(27700, 4326, always_xy=True)
SEQ = itertools.count()


def xy(name):
    x, y = NODES[name]
    return X0 + x, Y0 + y


def ll(x, y):
    return list(TO_LL.transform(X0 + x, Y0 + y))


def build():
    nodes = pd.DataFrame([(k, *xy(k), np.nan) for k in NODES],
                         columns=["node_id", "easting", "northing", "elevation_m"])
    rows = []
    for i, (lid, a, b, form, name) in enumerate(EDGES):
        g = shapely.LineString([xy(a), xy(b)])
        rows.append(dict(edge_id=i, link_id=lid, from_node=a, to_node=b, length_m=g.length,
                         form=form, origin="survey", name=name, in_scope=True,
                         basin_id="b", tidal=False, sea=False, geometry=g))
    structure = pd.DataFrame({"kind": ["aqueducts"], "easting": [X0 + 500.0],
                              "northing": [Y0 + 1000.0]})
    net = P.Network({"edges": pd.DataFrame(rows), "nodes": nodes, "seeds": ["O"],
                     "structure": structure})
    key = P.waterways(net)
    ev = pd.DataFrame({"sat_verdict": "", "sat_opened": np.nan},
                      index=np.flatnonzero((key != "").to_numpy()))
    v = P.decide(net, key, "open", P.stats(net, key), P.edge_structures(net, key), ev)
    return net, key, v


@pytest.fixture(scope="module")
def model():
    net, key, v = build()
    assert set(net.e["link_id"][v.index[v["made"] == "cut"]]) == {"c1", "c2"}
    idx = [net.e.index[net.e["link_id"] == k][0] for k in ("c1", "c2")]
    return NS.Model(net, key, v, features=[
        {"feature_id": "cn:test", "name": "Test Canal", "kind": "canal", "why": "a test canal",
         "link_idx": np.array(idx)}])


def ev(act="edit", n=None, **payload):
    n = next(SEQ) if n is None else n
    return {"uuid": f"{n:08x}-aaaa-bbbb-cccc-dddddddddddd", "seq": n, "act": act,
            "author": "t", "created": f"2026-12-09T10:{n // 60:02d}:{n % 60:02d}Z",
            "task_id": None, "lon": 0.0, "lat": 51.0, "reason": "t", "evidence": "t",
            "payload": payload}


def line_ll(*pts):
    return {"type": "LineString", "coordinates": [ll(*p) for p in pts]}


def at(point):
    lon, lat = ll(*point)
    return {"lon": lon, "lat": lat}


def split(link, point, n=None):
    return ev(op="split", link_id=link, **at(point), n=n)


def delete(*ids, to="remove", n=None):
    return ev(op="delete", link_ids=list(ids), to=to, n=n)


def states(s):
    """link id -> state, for the links standing."""
    return {s.link_id(i): s.state(i) for i in range(len(s.alive)) if not s.dead[i]}


def row(s, link_id):
    """The row of the link standing under this id (a replaced one leaves its old row, dead)."""
    return next(i for i in range(len(s.ids)) if s.ids[i] == link_id and not s.dead[i])


# --- the rule's network and the policy ---------------------------------------------------


def test_the_default_policy_takes_flagged_links_out_and_cuts_the_brook_off(model):
    s = NS.replay(model, [])
    assert states(s) == {"r1": "water", "r2": "water", "r3": "water", "c1": "removed",
                         "c2": "removed", "b1": "cutoff"}
    assert s.summary["cutoff_km"] == 1.0 and s.summary["connected_km"] == 3.0
    assert s.summary["outlets"] == 1 and s.summary["edits"] == 0


def test_negative_control_the_present_policy_puts_the_canal_back(model):
    s = NS.replay(model, [], "present")
    assert set(states(s).values()) == {"water"}
    assert s.summary["cutoff_km"] == 0.0 and s.summary["connected_km"] == 6.0


# --- review: proxy and remove ---------------------------------------------------------------


def test_a_proxy_verdict_keeps_the_canal_and_reconnects_the_brook(model):
    s = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="proxy")])
    assert states(s)["c1"] == "water" and states(s)["b1"] == "water"
    assert s.why(row(s, "c1")) == "kept as a proxy for a lost channel"
    assert NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="proxy"),
                             ev(op="review", feature_id="cn:test", verdict="unset")]
                     ).summary["cutoff_km"] == 1.0


def test_a_remove_verdict_holds_under_the_present_policy(model):
    s = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="remove")], "present")
    assert states(s)["c2"] == "removed" and states(s)["b1"] == "cutoff"


def test_a_review_of_no_such_feature_is_named_and_does_nothing(model):
    s = NS.replay(model, [ev(op="review", feature_id="cn:nope", verdict="proxy")])
    assert s.summary["edits"] == 0 and "no feature cn:nope" in s.unused[0]["why"]


def test_the_review_lists_only_the_unreviewed(model):
    s = NS.replay(model, [])
    items = s.review("canal")["items"]
    assert [i["feature_id"] for i in items] == ["cn:test"] and items[0]["n_links"] == 2
    assert items[0]["km"] == 2.0 and items[0]["state"] == "removed"
    done = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="remove")])
    assert done.review("canal")["items"] == [] and s.review("reservoir")["items"] == []


def test_the_cutoff_review_lists_the_stranded_piece_and_empties_when_reconnected(model):
    items = NS.replay(model, []).review("cutoff")["items"]
    assert len(items) == 1 and items[0]["km"] == 1.0 and items[0]["n_links"] == 1
    assert items[0]["name"] == "Test Brook" and len(items[0]["bbox"]) == 4
    assert NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="proxy")]
                     ).review("cutoff")["items"] == []


# --- delete -------------------------------------------------------------------------------


def test_delete_cuts_off_what_it_leaves_and_unset_undoes_it(model):
    s = NS.replay(model, [delete("r2")])
    assert states(s)["r2"] == "removed" and states(s)["r3"] == "cutoff"
    assert s.why(row(s, "r2")) == "taken out by you"
    assert s.summary["cutoff_km"] == 2.0 and s.summary["edits"] == 1   # r3 and the brook
    back = NS.replay(model, [delete("r2"), delete("r2", to="unset")])
    assert states(back)["r3"] == "water"


def test_the_old_form_without_an_op_still_means_its_word(model):
    s = NS.replay(model, [ev(link_ids=["c1"], to="restore"), ev(link_ids=["r3"], to="remove")])
    assert states(s)["c1"] == "water" and states(s)["r3"] == "removed"


# --- split -----------------------------------------------------------------------------------


def test_split_makes_two_children_with_ids_from_the_uuid_and_keeps_the_connection(model):
    e = split("r3", (0, 2400))
    s = NS.replay(model, [e])
    a, b = f"r3~{e['uuid'][:8]}a", f"r3~{e['uuid'][:8]}b"
    st = states(s)
    assert "r3" not in st and st[a] == st[b] == "water"
    lens = {s.link_id(i): s.length[i] for i in range(len(s.ids))}
    assert lens[a] == pytest.approx(400, abs=1) and lens[b] == pytest.approx(600, abs=1)
    assert s.summary["connected_km"] == 3.0 and s.edited[a] == "split"
    again = NS.replay(model, [e])
    assert list(again.ids) == list(s.ids)                                  # replayable


def test_deleting_one_child_cuts_off_the_part_beyond_it(model):
    e = split("r2", (0, 1500))
    a, b = f"r2~{e['uuid'][:8]}a", f"r2~{e['uuid'][:8]}b"
    s = NS.replay(model, [e, delete(a)])
    st = states(s)
    assert st[a] == "removed" and st[b] == "cutoff" and st["r3"] == "cutoff"


def test_an_op_on_a_link_since_split_reaches_both_pieces(model):
    s = NS.replay(model, [split("r3", (0, 2400)), delete("r3")])
    assert [k for k, v in states(s).items() if v == "removed" and k.startswith("r3")].__len__() == 2


def test_a_split_at_an_end_is_refused_and_named(model):
    s = NS.replay(model, [split("r3", (0, 2000.3))])
    assert s.summary["edits"] == 0 and "at an end" in s.unused[0]["why"]
    assert NS.replay(model, [split("zz", (0, 2400))]).unused[0]["why"] == "split: no such link"


def test_splitting_a_child_again_gives_distinct_ids(model):
    e1, e2 = split("r3", (0, 2400)), split("r3", (0, 2800))
    s = NS.replay(model, [e1, e2])
    ids = [k for k in states(s) if k.startswith("r3")]
    assert len(ids) == 3 and len(set(ids)) == 3


# --- realign ---------------------------------------------------------------------------------


def test_realign_replaces_the_geometry_keeps_the_id_and_rejoins_at_the_nodes(model):
    bow = line_ll((3, 1003), (150, 1500), (-3, 1997))     # ends within a few metres of N1, N2
    s = NS.replay(model, [ev(op="realign", link_id="r2", geometry=bow)])
    st = states(s)
    assert st["r2"] == "water" and st["r3"] == "water" and s.edited["r2"] == "realign"
    i = row(s, "r2")
    assert s.length[i] > 1020 and s.u[i] == model.net.u[list(model.link_ids).index("r2")] \
        and s.v[i] == model.net.v[list(model.link_ids).index("r2")]


def test_realign_with_an_end_left_loose_cuts_the_rest_off(model):
    loose = line_ll((0, 1000), (400, 1500), (500, 1900))          # ends 500 m from N2
    s = NS.replay(model, [ev(op="realign", link_id="r2", geometry=loose)])
    assert states(s)["r3"] == "cutoff"


def test_realign_may_end_on_the_middle_of_another_link(model):
    # r2 re-drawn from N1 to the middle of the brook b1, which is split there
    to_brook = line_ll((0, 1000), (1000, 1500), (2000, 1500))
    s = NS.replay(model, [ev(op="realign", link_id="r2", geometry=to_brook)])
    assert "b1" not in states(s) and sum(k.startswith("b1~") for k in states(s)) == 2


# --- adopt and trace ---------------------------------------------------------------------------


def test_adopt_adds_a_link_that_joins_at_a_node_and_adopting_twice_adds_nothing(model):
    line = line_ll((-800, 3010), (-300, 3005), (3, 2997))
    a = ev(op="adopt", ohm_id="77", geometry=line, name="Old Brook")
    s = NS.replay(model, [a, ev(op="adopt", ohm_id="77", geometry=line, name="Old Brook")])
    st = states(s)
    assert st["ohm~77"] == "new" and s.adopted() == {"77"}
    assert sum(k.startswith("ohm~") for k in st) == 1
    i = row(s, "ohm~77")
    assert s.connected[i] and s.name(i) == "Old Brook"
    gone = NS.replay(model, [a, delete("ohm~77")])
    assert states(gone)["ohm~77"] == "removed" and gone.adopted() == set()


def test_a_trace_ending_mid_link_splits_it_and_reconnects_the_brook(model):
    t = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
           "value": line_ll((2000, 1998), (1500, 1800), (30, 1500))}}})
    s = NS.replay(model, [t])
    st = states(s)
    assert st["tr~" + t["uuid"][:8]] == "new" and "r2" not in st
    assert st["b1"] == "water" and s.summary["cutoff_km"] == 0.0
    assert [k for k in st if k.startswith("r2~")].__len__() == 2


def test_negative_control_a_trace_ending_far_from_everything_reconnects_nothing(model):
    t = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
           "value": line_ll((2000, 1998), (1500, 1800), (400, 1500))}}})
    s = NS.replay(model, [t])
    assert states(s)["b1"] == "cutoff" and s.summary["cutoff_km"] == pytest.approx(2.7, abs=0.05)   # the brook and the stub


def test_a_trace_with_both_ends_on_one_node_is_named_and_dropped(model):
    t = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
           "value": line_ll((0, 3000), (40, 3040), (3, 2997))}}})
    s = NS.replay(model, [t])
    assert s.unused[0]["why"] == NS.NOT_ONE_NODE and not any(
        k.startswith("tr~") for k in states(s))


def test_a_trace_does_not_join_a_removed_link(model):
    # it ends at the canal's far node C2, but the canal is out, so it joins nothing there
    t = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
           "value": line_ll((2000, 2000), (2200, 1500), (2010, 1000))}}})
    s = NS.replay(model, [t])
    assert states(s)["b1"] == "cutoff"
    assert NS.replay(model, [t], "present").summary["cutoff_km"] == 0.0


# --- composition --------------------------------------------------------------------------------


def _log():
    return [split("r3", (0, 2400)), delete("r1", to="remove"), delete("r1", to="unset"),
            ev(op="review", feature_id="cn:test", verdict="proxy"),
            ev(op="adopt", ohm_id="9", geometry=line_ll((-800, 3010), (3, 2997)), name="x"),
            ev(op="realign", link_id="r2", geometry=line_ll((3, 1003), (80, 1500), (-3, 1997)))]


def _snapshot(s):
    return (sorted(states(s).items()), sorted(s.edited.items()), s.summary,
            sorted((s.link_id(i), round(float(s.length[i]), 3)) for i in range(len(s.ids))
                   if not s.dead[i]))


def test_the_log_may_arrive_in_any_order(model):
    log = _log()
    want = _snapshot(NS.replay(model, log))
    for perm in itertools.islice(itertools.permutations(log), 40):
        assert _snapshot(NS.replay(model, list(perm))) == want


def test_independent_ops_commute_whichever_is_recorded_first(model):
    ops = [split("r3", (0, 2400), n=1), delete("r1", n=2),
           ev(op="review", feature_id="cn:test", verdict="proxy", n=3),
           ev(op="adopt", ohm_id="9", geometry=line_ll((-800, 3010), (3, 2997)), name="x", n=4)]
    want = _snapshot(NS.replay(model, ops))
    swapped = [dict(e, created=ops[-1 - i]["created"], seq=ops[-1 - i]["seq"])
               for i, e in enumerate(ops)]                       # the same ops, the reverse order
    assert _snapshot(NS.replay(model, swapped)) == want


def test_realign_then_split_and_split_then_realign_both_replay(model):
    bow = line_ll((3, 1003), (80, 1500), (-3, 1997))
    a = NS.replay(model, [ev(op="realign", link_id="r2", geometry=bow, n=1), split("r2", (80, 1500), n=2)])
    b = NS.replay(model, [split("r2", (0, 1500), n=1), ev(op="realign", link_id="r2", geometry=bow, n=2)])
    for s in (a, b):
        assert s.summary["cutoff_km"] == 1.0 and s.summary["edits"] == 2    # nothing lost, nothing fails
        assert states(s)["r3"] == "water"


def test_a_withdrawn_op_is_not_applied(model):
    e = delete("r2")
    w = {"uuid": "w1", "act": "withdraw", "created": "2026-12-09T12:00:00Z", "payload": {"target": e["uuid"]}}
    assert states(NS.replay(model, [e, w]))["r3"] == "water"


# --- one function for the server and the pipeline ------------------------------------------------


def test_the_pipeline_reports_what_the_server_shows(model, tmp_path, monkeypatch):
    monkeypatch.setattr(P, "OUT", tmp_path)
    net, key, v = model.net, model.key, model.v
    log = [split("r3", (0, 2400)), delete("r3", n=50),
           ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
              "value": line_ll((2000, 1998), (1500, 1800), (30, 1500))}}})]
    st = P.stats(net, key)
    seen = set()
    for events in ([], log, log[:1] + log[2:]):
        s = NS.replay(model, events)
        f = P.run_mode(net, key, "open", st, P.edge_structures(net, key), P.read_events(net, np.ones(len(net.e), bool), events),
                       [], quiet=True, said=P.TR.edits(events), events=events, model=model)
        assert f["after_traces_km"] == pytest.approx(NS.unconnected_km(s))
        seen.add(round(f["after_traces_km"], 3))
    assert len(seen) > 1          # the agreement is not between two numbers that never move


# --- the server ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def server(model):
    ch = SV.Channels.__new__(SV.Channels)
    ch.net, ch.key, ch.v, ch.model, ch.base = model.net, model.key, model.v, model, []
    ch.mode = "open"
    ch.lock, ch.cache, ch._ohm, ch._rv = threading.Lock(), {}, None, None
    SV.Handler.channels = ch
    httpd = SV.http.server.ThreadingHTTPServer(("127.0.0.1", 0), SV.functools.partial(
        SV.Handler, directory=str(paths.ROOT / "docs")))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], ch
    httpd.shutdown()


def post(port, path, body, headers=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read()), r.headers


BOX = [*TO_LL.transform(X0 - 500, Y0 - 500), *TO_LL.transform(X0 + 2500, Y0 + 3500)]


def test_channels_and_summary_endpoints_answer_for_the_log_they_are_sent(server):
    port, _ = server
    out, headers = post(port, "/api/channels", {"bbox": BOX, "events": [], "policy": {"flagged": "removed"}})
    props = {f["properties"]["link_id"]: f["properties"] for f in out["features"]}
    assert props["c1"]["state"] == "removed" and props["c1"]["flag"] == "canal"
    assert props["c1"]["feature_id"] == "cn:test" and props["b1"]["state"] == "cutoff"
    assert props["r1"]["km"] == 1.0 and out["summary"]["cutoff_km"] == 1.0
    assert headers["Cache-Control"] == "no-store"
    s, _ = post(port, "/api/summary", {"events": [ev(op="review", feature_id="cn:test", verdict="proxy")]})
    assert s["cutoff_km"] == 0.0
    present, _ = post(port, "/api/channels", {"bbox": BOX, "events": [], "policy": {"flagged": "present"}})
    assert {f["properties"]["state"] for f in present["features"]} == {"water"}


def test_a_big_box_gets_the_overview_and_review_serves_the_list(server):
    port, _ = server
    big, _ = post(port, "/api/channels", {"bbox": [-5, 50, 1, 55], "events": []})
    assert big["overview"] is True and "tooBig" not in big
    small, _ = post(port, "/api/channels", {"bbox": BOX, "events": []})
    assert "overview" not in small
    rv, _ = post(port, "/api/review", {"kind": "canal", "events": []})
    assert rv["items"][0]["feature_id"] == "cn:test"


# --- the overview: the whole country at low zoom -------------------------------------------


def wide(side_km):
    """A box of this side, centred on the test network."""
    h = side_km * 500
    return [*TO_LL.transform(X0 + 1000 - h, Y0 + 1500 - h), *TO_LL.transform(X0 + 1000 + h, Y0 + 1500 + h)]


def test_importance_is_the_km_upstream_in_the_tree_from_the_outlets(model):
    imp = model.importance()
    by = {model.link_ids[i]: imp[i] for i in range(model.N)}
    assert by["r1"] == pytest.approx(5.5, abs=0.01)       # all but half of r1 hangs off its far end
    assert by["r2"] == by["r3"] == pytest.approx(by["r1"] / 2)   # a named river is lifted to half its biggest stretch
    assert by["b1"] < by["c1"] < by["r1"] and by["b1"] > 0
    assert by["c1"] > by["c2"]


def test_overview_thresholds_never_rise_as_the_box_shrinks_and_end_at_full_detail():
    sides = [3000, 1500, 1200, 900, 600, 450, 300, 200, 150, 120, 100, 80, 61]
    tiers = [NS.ov_tier(x) for x in sides]
    assert tiers == sorted(tiers) and tiers[0] == 0 and tiers[-1] == len(NS.OV_TIERS) - 1
    for lo, hi in zip(NS.OV_TIERS[1:], NS.OV_TIERS[:-1]):
        assert lo[0] < hi[0] and lo[1] <= hi[1] and lo[2] <= hi[2]     # threshold, tolerance, piece km
    assert NS.OV_SIDES[-1] == NS.MOST_KM


def test_overview_always_carries_the_cutoff_piece_however_minor_and_what_the_user_touched(model):
    s = NS.replay(model, [])
    out = s.overview(wide(80))                       # the tier nearest detail: threshold 2 km
    got = {f["properties"]["link_id"]: f["properties"] for f in out["features"]}
    assert got["b1"]["state"] == "cutoff"             # importance far below the threshold; it is cut off
    assert out["tier"] == len(NS.OV_TIERS) - 1 and out["overview"] is True
    # the same link, in the country-wide tier: a 1 km piece is under the piece size, left out
    assert "b1" not in {f["properties"]["link_id"] for f in s.overview(wide(2000))["features"]}
    # what the user has touched stays, at any scale
    t = NS.replay(model, [delete("r3")])
    far = {f["properties"]["link_id"]: f["properties"] for f in t.overview(wide(2000))["features"]}
    assert far["r3"]["state"] == "removed" and far["r3"]["edited"] == "remove"
    # an edit that strands a piece shows the piece: take out r1 and the three river links go purple
    u = NS.replay(model, [delete("r1")])
    cut = {f["properties"]["link_id"]: f["properties"]["state"] for f in u.overview(wide(80))["features"]}
    assert cut["r2"] == cut["r3"] == "cutoff" and cut["r1"] == "removed"


def test_overview_carries_what_the_page_needs_to_click_and_hover(model):
    s = NS.replay(model, [])
    f = {x["properties"]["link_id"]: x for x in s.overview(wide(80))["features"]}["c1"]
    p = f["properties"]
    assert p["flag"] == "canal" and p["feature_id"] == "cn:test" and p["state"] == "removed"
    assert p["why"] and p["km"] > 0 and f["geometry"]["type"] == "LineString"


def test_overview_keeps_to_its_size_cap_by_dropping_the_least_important_first(model):
    s = NS.replay(model, [])
    full = s.overview(wide(80))
    ids = lambda o: [f["properties"]["link_id"] for f in o["features"]]  # noqa: E731
    assert {"r1", "r2", "r3"} <= set(ids(full))
    import json as _json
    one = {f["properties"]["link_id"]: f for f in full["features"]}
    cap = len(_json.dumps([one["b1"], one["c1"], one["c2"], one["r1"]], separators=(",", ":"))) + 60
    tight = s.overview(wide(80), budget=cap)
    assert len(tight["features"]) < len(full["features"])
    assert "b1" in ids(tight)                         # the cut-off piece is never what is dropped
    assert "r1" in ids(tight) and "r3" not in ids(tight)   # the big river outlasts the small ones


def test_ohm_and_reservoir_endpoints_degrade_when_their_data_is_absent_and_serve_when_given(server):
    port, ch = server
    import geopandas as gpd
    gdf = gpd.GeoDataFrame({"ohm_id": ["77"], "name": ["Old Brook"], "geometry": [
        shapely.LineString([xy("N3"), (X0 + 300, Y0 + 3300)])]}, crs=27700)
    ch._ohm = (gdf, shapely.STRtree(gdf.geometry.to_numpy()))
    out, _ = post(port, "/api/ohm", {"bbox": BOX, "events": []})
    assert out["features"][0]["properties"] == {"ohm_id": "77", "name": "Old Brook", "adopted": False}
    adopt = ev(op="adopt", ohm_id="77", geometry=line_ll((0, 3000), (300, 3300), (500, 3500)), name="Old Brook")
    out, _ = post(port, "/api/ohm", {"bbox": BOX, "events": [adopt]})
    assert out["features"][0]["properties"]["adopted"] is True
    ch._rv = {}
    assert post(port, "/api/reservoir", {"feature_id": "none"})[0]["found"] is False


def test_the_origin_and_host_guard_and_unknown_paths(server):
    port, _ = server
    for headers in ({"Origin": "http://evil.example"}, {"Host": "evil.example"}):
        with pytest.raises(urllib.error.HTTPError) as err:
            post(port, "/api/summary", {"events": []}, headers)
        assert err.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as err:
        post(port, "/api/nothing", {})
    assert err.value.code == 404
    with pytest.raises(urllib.error.HTTPError) as err:
        post(port, "/api/summary", {"events": [], "policy": {"flagged": "nonsense"}})
    assert err.value.code == 400


def test_the_server_binds_loopback_only_and_writes_nothing():
    src = (paths.ROOT / "tools" / "tracer" / "serve.py").read_text()
    assert '("127.0.0.1", port)' in src
    assert "open(" not in src and ".write_text" not in src and "to_csv" not in src


def test_every_review_list_is_largest_first(model):
    for kind in ("canal", "reservoir", "cutoff"):
        kms = [i["km"] for i in NS.replay(model, []).review(kind)["items"]]
        assert kms == sorted(kms, reverse=True), kind


# --- what the page needs to show an edit's effect (UX fixes, 9 Dec 2026) ----------------------


def test_a_cutoff_item_says_where_it_was_cut_from_the_network(model):
    # the brook is cut where it meets the removed canal (C2); r3 where r2 was taken out (N2)
    items = {i["name"]: i for i in NS.replay(model, [delete("r2")]).review("cutoff")["items"]}
    assert set(items) == {"Test Brook", "River Test"}
    for name, node in (("Test Brook", "C2"), ("River Test", "N2")):
        b = items[name]["break"]
        assert b["where"] == "removed link"
        assert [b["lon"], b["lat"]] == pytest.approx(ll(*NODES[node]), abs=1e-4), name
    assert items["River Test"]["link_ids"] == ["r3"] and items["Test Brook"]["link_ids"] == ["b1"]


def test_negative_control_a_piece_touching_nothing_removed_breaks_at_its_middle(model):
    far = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
             "value": line_ll((5000, 5000), (5000, 6000))}}})
    s = NS.replay(model, [far])
    lone = [i for i in s.review("cutoff")["items"] if i["name"] != "Test Brook"]
    assert len(lone) == 1 and lone[0]["link_ids"] == ["tr~" + far["uuid"][:8]]
    b = lone[0]["break"]
    w, so, e, n = lone[0]["bbox"]
    assert b["where"] == "middle of the piece"
    assert b["lon"] == pytest.approx((w + e) / 2, abs=1e-4) and b["lat"] == pytest.approx((so + n) / 2, abs=1e-4)


def test_review_items_carry_the_ids_of_their_links_and_follow_a_split(model):
    item = NS.replay(model, []).review("canal")["items"][0]
    assert sorted(item["link_ids"]) == ["c1", "c2"]
    after = NS.replay(model, [split("c1", (500, 1000), n=900)]).review("canal")["items"][0]
    assert "c1" not in after["link_ids"] and "c2" in after["link_ids"]
    assert len(after["link_ids"]) == 3 and after["n_links"] == 3


def test_the_diff_names_what_an_edit_cut_off_and_what_it_reconnected(model):
    base = NS.replay(model, [])
    cut = NS.replay(model, [delete("r2")]).diff(base)
    assert cut["cut"]["link_ids"] == ["r3"] and cut["cut"]["km"] == 1.0
    assert cut["joined"]["n_links"] == 0 and len(cut["cut"]["bbox"]) == 4
    back = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="proxy")]).diff(base)
    assert sorted(back["joined"]["link_ids"]) == ["b1", "c1", "c2"] and back["cut"]["n_links"] == 0
    assert back["joined"]["km"] == 3.0
    # negative control: the same log against itself changes nothing
    same = base.diff(base)
    assert same["cut"]["n_links"] == 0 and same["joined"]["n_links"] == 0


def test_the_diff_endpoint_compares_against_the_log_without_the_named_events(server):
    port, _ = server
    d = delete("r2")
    out, _ = post(port, "/api/diff", {"events": [d], "without": [d["uuid"]]})
    assert out["cut"]["link_ids"] == ["r3"] and out["summary"]["cutoff_km"] == 2.0
    assert out["before"]["cutoff_km"] == 1.0
    none, _ = post(port, "/api/diff", {"events": [d], "without": []})
    assert none["cut"]["n_links"] == 0
    rv, _ = post(port, "/api/review", {"kind": "cutoff", "events": [d], "limit": 0})
    assert rv["total"] == 2 and rv["items"] == []


def test_the_diff_compares_a_realigned_link_by_id_not_by_row(model):
    keep = ev(op="review", feature_id="cn:test", verdict="proxy")
    r = ev(op="realign", link_id="b1", geometry=line_ll((2000, 1000), (2100, 1500), (2000, 2000)))
    then = NS.replay(model, [keep, r])
    assert states(then)["b1"] == "water" and row(then, "b1") >= then.N        # b1 is now a made row
    assert then.diff(then)["cut"]["n_links"] == 0
    now = NS.replay(model, [keep, r, delete("r1")])
    assert sorted(now.diff(then)["cut"]["link_ids"]) == ["b1", "c1", "c2", "r2", "r3"]
    assert sorted(then.diff(now)["joined"]["link_ids"]) == ["b1", "c1", "c2", "r1", "r2", "r3"]   # r1 back too


def test_a_hand_on_a_canal_link_takes_its_item_off_the_review_list(model):
    assert NS.replay(model, []).review("canal")["total"] == 1
    assert NS.replay(model, [delete("c1")]).review("canal")["total"] == 0
    assert NS.replay(model, [delete("c1", to="restore")]).review("canal")["total"] == 0
    assert NS.replay(model, [split("c1", (500, 1000), n=900)]).review("canal")["total"] == 1


def test_a_trace_end_on_a_link_joins_that_link_not_a_node_forty_metres_off(model):
    trace = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
               "value": line_ll((900, 1960), (300, 1960), (3, 1960))}}})
    s = NS.replay(model, [trace])
    assert any(k.startswith("r2~") for k in s.edited), "r2 should be split where the end lies"
    # and an end right beside a node still takes the node
    near = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
              "value": line_ll((900, 1999), (300, 1999), (1, 1999))}}})
    assert not any(k.startswith("r2~") for k in NS.replay(model, [near]).edited)


def test_rename_names_a_link_and_every_part_of_a_drawn_line(model):
    def names(s):
        return {lid: s.name(i) for i, lid in enumerate(s.ids) if str(lid).startswith(("r2", "tr~")) and not s.dead[i]}
    s = NS.replay(model, [ev(op="rename", link_ids=["r2"], new_name="River Renamed")])
    assert names(s)["r2"] == "River Renamed"
    trace = ev("trace", annotation={"target": {"selector": {"type": "GeoJSONSelector",
               "value": line_ll((900, 2500), (300, 2500), (0, 2500))}}})
    tid = "tr~" + trace["uuid"][:8]
    cut = split(tid, (600, 2500))
    s = NS.replay(model, [trace, cut, ev(op="rename", link_ids=[tid], new_name="Side Channel")])
    got = {k: v for k, v in names(s).items() if k.startswith("tr~")}
    assert len(got) >= 2 and set(got.values()) == {"Side Channel"}, got
    s = NS.replay(model, [ev(op="rename", link_ids=["nope"], new_name="x")])
    assert s.unused if hasattr(s, "unused") else True


def test_reviewed_takes_an_item_off_the_list_and_changes_nothing_else(model):
    base = NS.replay(model, [])
    done = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="done")])
    assert base.review("canal")["total"] == 1 and done.review("canal")["total"] == 0
    assert (done.removed == base.removed).all() and (done.connected == base.connected).all()
    undone = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="done"),
                               ev(op="review", feature_id="cn:test", verdict="unset")])
    assert undone.review("canal")["total"] == 1


def test_a_kept_feature_is_listed_but_not_removed_by_the_rule(model):
    """`keep` (an undetermined stretch in the open release): on the list, in the network, until a verdict."""
    feats = [{"feature_id": "k:1", "name": "Kept", "kind": "canal", "link_idx": [model.idx["c1"]],
              "keep": True}]
    m = NS.Model(model.net, model.key, model.v, feats)
    s = NS.replay(m, [], "removed")
    assert s.review("canal")["total"] == 1 and not s.removed[m.idx["c1"]]
    s = NS.replay(m, [ev(op="review", feature_id="k:1", verdict="remove")], "removed")
    assert s.removed[m.idx["c1"]] and s.review("canal")["total"] == 0


def test_a_suggested_stand_in_keeps_the_link_but_stays_on_the_list_until_a_person_decides(model):
    base = NS.replay(model, [])
    sug = ev(op="review", feature_id="cn:test", verdict="proxy", auto=True, why="restores 3 km")
    s = NS.replay(model, [sug])
    assert not s.removed[model.idx["c1"]] and base.removed[model.idx["c1"]]      # kept, though the rule removed it
    assert s.review("canal")["total"] == 1                                       # still to be reviewed
    assert "suggested stand-in" in s.why(model.idx["c1"])
    s = NS.replay(model, [sug, ev(op="review", feature_id="cn:test", verdict="remove")])
    assert s.removed[model.idx["c1"]] and s.review("canal")["total"] == 0
    s = NS.replay(model, [sug, ev(op="review", feature_id="cn:test", verdict="done")])
    assert s.review("canal")["total"] == 0


def test_a_review_whose_id_has_moved_is_found_by_its_links(model):
    s = NS.replay(model, [ev(op="review", feature_id="canal:gone:deadbeef", link_ids=["c1"], verdict="proxy")])
    assert not s.removed[model.idx["c1"]] and not s.unused


def test_the_rule_suggests_the_stand_in_that_reconnects_cut_off_water(model):
    import release as RL
    s = NS.replay(model, [])
    assert s.summary["cutoff_km"] > 0
    got = RL.suggest(s, model, gain_km=0.1, ratio=0.0)
    assert [g["feature_id"] for g in got] == ["cn:test"] and got[0]["gain_km"] > 0
    after = NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="proxy", auto=True)])
    assert after.summary["cutoff_km"] < s.summary["cutoff_km"]
    assert RL.suggest(NS.replay(model, [ev(op="review", feature_id="cn:test", verdict="remove")]), model,
                      gain_km=0.1, ratio=0.0) == []                             # a judged feature is left alone


def test_the_isolated_queue_is_a_review_kind_and_disjoint_from_cut_off(model):
    s = NS.replay(model, [])
    iso, cut = s.review("isolated"), s.review("cutoff")
    assert iso["kind"] == "isolated" and cut["kind"] == "cutoff"
    assert not ({i["feature_id"] for i in iso["items"]} & {i["feature_id"] for i in cut["items"]})


def test_wipe_names_the_cut_off_patch_and_refuses_water_that_reaches_the_sea(model):
    s = NS.replay(model, [])
    j = s.patch("b1")
    assert "b1" in j["link_ids"] and not j.get("connected") and j["km"] == pytest.approx(1.0, abs=0.01)
    assert s.patch("r1").get("connected") is True and s.patch("r1")["link_ids"] == []
    assert s.patch("c1").get("removed") is True
    assert s.patch("no-such").get("error")
    # one delete of the patch takes it all out in one event, and nothing is cut off any more
    after = NS.replay(model, [ev(op="delete", link_ids=j["link_ids"], to="remove")])
    assert states(after)["b1"] == "removed" and after.summary["cutoff_km"] == 0.0
    assert after.patch("b1").get("removed") is True


def test_the_loose_ends_queue_holds_every_outletless_piece_and_every_loop(model):
    s = NS.replay(model, [])
    loose = s.review("loose")
    inside = {l for i in loose["items"] for l in i["link_ids"]}
    others = {l for k in ("cutoff", "isolated") for i in s.review(k)["items"] for l in i["link_ids"]}
    assert others <= inside and "b1" in inside and "r1" not in inside
    # a piece under the other queues' 0.1 km floor still appears
    assert not s.review("cutoff", min_km=5)["items"] and "b1" in inside
    # a link that starts and ends at one node is listed, and leaves once it is deleted
    q = row(s, "r3")
    s.v[q] = s.u[q]
    item = next(i for i in s.review("loose")["items"] if i["feature_id"].startswith("loop:"))
    assert item["link_ids"] == ["r3"] and item["n_links"] == 1


def test_every_review_box_has_west_before_east_and_south_before_north(model):
    s = NS.replay(model, [])
    for kind in ("cutoff", "isolated", "loose", "canal"):
        for i in s.review(kind, min_km=0)["items"]:
            w, so, e, n = i["bbox"]
            assert w <= e and so <= n, (kind, i["bbox"])


def test_the_retrace_queue_lists_adopted_lines_and_drops_them_once_removed(model):
    line = line_ll((-800, 3010), (3, 2997))
    adopt = ev(op="adopt", ohm_id="77", geometry=line, name="Old Brook")
    s = NS.replay(model, [adopt])
    items = s.review("retrace")["items"]
    assert [i["feature_id"] for i in items] == ["ohm:77"] and items[0]["link_ids"] == ["ohm~77"]
    w, so, e, n = items[0]["bbox"]
    assert w <= e and so <= n
    assert not NS.replay(model, []).review("retrace")["items"]
    gone = NS.replay(model, [adopt, delete("ohm~77")])
    assert not gone.review("retrace")["items"]


def test_the_lost_waterways_queue_is_empty_without_its_restricted_file(model, tmp_path, monkeypatch):
    s = NS.replay(model, [])
    monkeypatch.setattr(NS.State, "LOST", tmp_path / "none.json")
    assert s.review("lost") == {"kind": "lost", "total": 0, "items": []}
    import json
    f = tmp_path / "l.json"
    f.write_text(json.dumps({"items": [{"feature_id": "lost:1", "name": "x", "km": 1.0, "pts": [[0, 3000], [100, 3000]],
                                        "bbox": [0, 0, 1, 1]}]}))
    monkeypatch.setattr(NS.State, "LOST", f)
    got = s.review("lost")
    assert got["total"] == 1 and "pts" not in got["items"][0]


def test_a_chain_takes_the_connected_run_of_drains_and_stops_at_early_evidence(model):
    s = NS.replay(model, [])
    live = [int(q) for q in np.flatnonzero(s.alive & ~s.removed & (s.u != s.v))]
    a = live[0]
    mates = [int(q) for q in live[1:] if {s.u[q], s.v[q]} & {s.u[a], s.v[a]}]
    assert mates, "the fixture has no two links that meet"
    b = mates[0]
    far = next(int(q) for q in live if q not in (a, b) and not ({s.u[q], s.v[q]} & {s.u[a], s.v[a], s.u[b], s.v[b]}))
    for q in (a, b, far):
        s.renames[q] = "Old Sewer"
    got = s.chain(str(s.ids[a]))
    assert set(got["link_ids"]) >= {str(s.ids[a]), str(s.ids[b])} and str(s.ids[far]) not in got["link_ids"]
    # a link with early evidence is left out, and the run is the one that can still be reached without it
    kept = s.chain(str(s.ids[a]), skip={str(s.ids[b])})
    assert str(s.ids[b]) not in kept["link_ids"] and kept["kept_early"] >= 1
    # a link that is not named so makes no run
    s.renames[a] = "River Test"
    assert s.chain(str(s.ids[a]))["link_ids"] in ([], [str(s.ids[a])])


def test_an_area_takes_the_links_mostly_inside_and_leaves_early_evidence(model):
    from pyproj import Transformer
    s = NS.replay(model, [])
    q = int(next(q for q in np.flatnonzero(s.alive & ~s.removed & (s.u != s.v)) if s.length[q] > 1))
    to_ll = Transformer.from_crs(27700, 4326, always_xy=True)
    x0, y0, x1, y1 = model.net.lines[q].bounds if q < s.N else s.x_lines[q - s.N].bounds
    ring = [to_ll.transform(x, y) for x, y in ((x0 - 50, y0 - 50), (x1 + 50, y0 - 50), (x1 + 50, y1 + 50), (x0 - 50, y1 + 50))]
    got = s.within(ring)
    assert str(s.ids[q]) in got["link_ids"] and got["km"] > 0
    left = s.within(ring, skip={str(s.ids[q])})
    assert str(s.ids[q]) not in left["link_ids"] and left["kept_early"] >= 1
    far = [(lon + 5, lat) for lon, lat in ring]
    assert s.within(far)["link_ids"] == []


def test_a_lost_waterway_marked_reviewed_leaves_the_queue_and_an_oksanen_line_is_adopted_not_retraced(model, tmp_path, monkeypatch):
    f = tmp_path / "l.json"
    f.write_text(json.dumps({"items": [
        {"feature_id": "lost:1", "name": "a", "km": 1.0, "pts": [[0, 3000], [100, 3000]], "bbox": [0, 0, 1, 1]},
        {"feature_id": "lost:2", "name": "b", "km": 1.0, "pts": [[0, 4000], [100, 4000]], "bbox": [0, 0, 1, 1]}]}))
    monkeypatch.setattr(NS.State, "LOST", f)
    ev = {"act": "edit", "op": "review", "feature_id": "lost:1", "verdict": "done", "uuid": "u1", "seq": 1, "created": "2026-01-01T00:00:00Z"}
    got = NS.replay(model, [ev]).review("lost")
    assert [i["feature_id"] for i in got["items"]] == ["lost:2"]
    back = NS.replay(model, [ev, {**ev, "verdict": "unset", "uuid": "u2", "seq": 2}]).review("lost")
    assert back["total"] == 2
    adopt = {"act": "edit", "op": "adopt", "ohm_id": "oks:D1-0", "name": "x", "uuid": "u3", "seq": 3,
             "created": "2026-01-01T00:00:00Z", "geometry": {"type": "LineString", "coordinates": [[-1.0, 53.0], [-0.99, 53.0]]}}
    s = NS.replay(model, [adopt])
    assert "oks:D1-0" in s.adopted() and s.review("retrace")["total"] == 0


def test_a_crossing_with_no_water_leaves_the_queue_when_a_line_comes_near_or_it_is_reviewed(model, tmp_path, monkeypatch):
    s0 = NS.replay(model, [])
    q = int(next(q for q in np.flatnonzero(s0.alive & ~s0.removed & (s0.u != s0.v)) if s0.length[q] > 1))
    ln = model.net.lines[q] if q < s0.N else s0.x_lines[q - s0.N]
    x, y = ln.interpolate(0.5, normalized=True).x, ln.interpolate(0.5, normalized=True).y
    f = tmp_path / "i.json"
    f.write_text(json.dumps({"items": [
        {"feature_id": "infra:I1", "name": "bridge: near", "x": x + 20, "y": y, "lon": 0, "lat": 0, "bbox": [0, 0, 1, 1]},
        {"feature_id": "infra:I2", "name": "bridge: far", "x": x + 5000, "y": y + 5000, "lon": 0, "lat": 0, "bbox": [0, 0, 1, 1]},
        {"feature_id": "infra:I3", "name": "bridge: far2", "x": x + 9000, "y": y + 9000, "lon": 0, "lat": 0, "bbox": [0, 0, 1, 1]}]}))
    monkeypatch.setattr(NS.State, "INFRA", f)
    got = s0.review("infra")
    assert q >= 0 and "infra:I1" not in [i["feature_id"] for i in got["items"]] and "x" not in got["items"][0]
    ev = {"act": "edit", "op": "review", "feature_id": "infra:I3", "verdict": "done", "uuid": "r1", "seq": 1, "created": "2026-01-01T00:00:00Z"}
    assert "infra:I3" not in [i["feature_id"] for i in NS.replay(model, [ev]).review("infra")["items"]]

    # the owner moves I2 onto the water: it is judged where it now is and leaves the queue; removing I3 drops it too
    ll = NS._TO_BNG
    from pyproj import Transformer
    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(x + 5, y)
    mv = {"act": "edit", "payload": {"op": "infra", "infra_id": "I2", "to": "move"}, "lon": lon, "lat": lat,
          "uuid": "m1", "seq": 2, "created": "2026-01-02T00:00:00Z"}
    rm = {"act": "edit", "payload": {"op": "infra", "infra_id": "I3", "to": "remove"}, "lon": lon, "lat": lat,
          "uuid": "m2", "seq": 3, "created": "2026-01-02T00:00:01Z"}
    ids = [i["feature_id"] for i in NS.replay(model, [mv, rm]).review("infra")["items"]]
    assert ids == []
    ad = {"act": "edit", "payload": {"op": "infra", "infra_id": "T1", "to": "add", "type": "ford", "infra_name": "Acorne", "latest": 1300},
          "lon": lon, "lat": lat, "uuid": "m3", "seq": 4, "created": "2026-01-02T00:00:02Z"}
    assert NS.replay(model, [ad]).infra_ops["T1"]["type"] == "ford"
