"""The pre-canal run reads traced courses, and decides canals per stretch (D-121).

Only eight old test events are on the `traces` branch, none of them on a canal or a
reservoir task, so nothing real exercises the fold. These tests build a network of a
dozen edges and hand-written tracer events, and check what each kind of event does —
including that a trace which does not reach the network does NOTHING, without which a
passing test would not show the snap is a test at all.

The network, in metres east and north of an arbitrary inland origin:

    stream S0 (500, 2500) ── flows south ──▶ K (500, 1500)      ends at the canal
    canal  M (0, 1500) ─ K (500, 1500) ─ K2 (560, 1500) ─ Q (1000, 1500)
    brook  K2 (560, 1500) ──▶ R1 (0, 1000)                      leaves the canal
    river  R2 (0, 2000) ─▶ M ─▶ R1 ─▶ O (0, 0), the outlet

An aqueduct stands on M–K. Taking the canal out leaves the stream (1 km) with no way
out. Heights are missing everywhere, so the rule's own short joins refuse, and anything
that reconnects the stream is the tracer's doing.

No database, no network access, and nothing read from the restricted set's data.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
import shapely
from pyproj import Transformer

from rewt import paths

sys.path.insert(0, str(paths.ROOT / "tools" / "precanal"))
import run as P  # noqa: E402
import traces as TR  # noqa: E402

X0, Y0 = 440_000, 300_000
NODES = {"S0": (500, 2500), "K": (500, 1500), "M": (0, 1500), "K2": (560, 1500),
         "Q": (1000, 1500), "R2": (0, 2000), "R1": (0, 1000), "O": (0, 0)}
EDGES = [  # link id, from, to, form, name
    ("L-stream", "S0", "K", "inlandRiver", "Test Brook"),
    ("L-canal-1", "M", "K", "canal", "Test Canal"),
    ("L-canal-2", "K", "K2", "canal", "Test Canal"),
    ("L-canal-3", "K2", "Q", "canal", "Test Canal"),
    ("L-brook", "K2", "R1", "inlandRiver", "Test Rill"),
    ("L-river-1", "R2", "M", "inlandRiver", "River Test"),
    ("L-river-2", "M", "R1", "inlandRiver", "River Test"),
    ("L-river-3", "R1", "O", "inlandRiver", "River Test"),
]
TO_LONLAT = Transformer.from_crs(27700, 4326, always_xy=True)
SNAP_M = 50.0
UNDER_M = 100.0


def _xy(name):
    x, y = NODES[name]
    return X0 + x, Y0 + y


@pytest.fixture()
def net():
    nodes = pd.DataFrame([(k, *_xy(k), np.nan) for k in NODES],
                         columns=["node_id", "easting", "northing", "elevation_m"])
    rows = []
    for i, (lid, a, b, form, name) in enumerate(EDGES):
        g = shapely.LineString([_xy(a), _xy(b)])
        rows.append(dict(edge_id=i, link_id=lid, from_node=a, to_node=b, length_m=g.length,
                         form=form, origin="survey", name=name, in_scope=True,
                         basin_id="b", tidal=False, sea=False, geometry=g))
    structure = pd.DataFrame({"kind": ["aqueducts"], "easting": [X0 + 250.0],
                              "northing": [Y0 + 1500.0]})
    return P.Network({"edges": pd.DataFrame(rows), "nodes": nodes, "seeds": ["O"],
                      "structure": structure})


def _decide(net, mode="open", ev=None):
    key = P.waterways(net)
    st, on = P.stats(net, key), P.edge_structures(net, key)
    if ev is None:
        ev = pd.DataFrame({"sat_verdict": "", "sat_opened": np.nan},
                          index=np.flatnonzero((key != "").to_numpy()))
    return key, P.decide(net, key, mode, st, on, ev)


def _cut_open(net):
    key, v = _decide(net)
    alive, removed = P.without(net, P.cut_mask(net, v))
    joins = P.rejoin(net, alive, removed, 200, 0.5)
    tasks = P.severed(net, key, alive, removed, joins)
    return key, v, alive, removed, joins, tasks


def _event(act, task, reason, coords=None, n=0, **extra):
    lon, lat = TO_LONLAT.transform(*(coords[0] if coords else _xy("K")))
    e = {"uuid": f"u-{act}-{n}", "seq": n, "act": act, "task_id": task, "author": "fixture",
         "dated": "2026-12-08", "created": f"2026-12-08T10:00:{n:02d}Z", "reason": reason,
         "evidence": "a test fixture, not a sheet", "lon": lon, "lat": lat, "payload": None}
    if coords:
        ll = [list(TO_LONLAT.transform(X0 + x, Y0 + y)) for x, y in coords]
        e["payload"] = {"annotation": {"target": {"selector": {
            "type": "GeoJSONSelector", "value": {"type": "LineString", "coordinates": ll}}}}}
    e.update(extra)
    return e


def _apply(net, events):
    key, v, alive, removed, joins, tasks = _cut_open(net)
    live = np.zeros(net.n, bool)
    live[net.u[alive]] = live[net.v[alive]] = True
    read = TR.read(events, net.xy, live, SNAP_M)
    traced, rows = P.traced_joins(net, key, alive, removed, joins, read, tasks, UNDER_M)
    other = net.other(key)
    return (net.km(other & alive & ~net.connected(alive, joins)),
            net.km(other & alive & ~net.connected(alive, joins + traced)), rows, v)


def _task_id():
    return "cn-" + hashlib.sha1(b"L-stream").hexdigest()[:10]


# ---------------------------------------------------------------------------------


def test_the_fixture_severs_the_stream_and_names_the_task(net):
    """The premise of every test below: one task, the stream, cut where the canal was."""
    key, v, alive, removed, joins, tasks = _cut_open(net)
    assert set(v.loc[v["waterway"] == "Test Canal", "made"]) == {"cut"}
    assert joins == []                                   # no heights: the rule joins nothing
    assert [t["id"] for t in tasks] == [_task_id()]
    assert net.node_id[tasks[0]["at"]].tolist() == ["K"]


def test_a_trace_reaching_the_network_reconnects_the_water(net):
    course = [(505, 1505), (300, 1300), (5, 1005)]       # K to R1, ends 7 m from each
    before, after, rows, _ = _apply(net, [_event("trace", _task_id(), "course", course)])
    assert before == pytest.approx(1.0)
    assert after == 0.0
    link = rows[rows["kind"] == "trace"].iloc[0]
    assert (net.node_id[int(link["from_node"])], net.node_id[int(link["to_node"])]) == ("K", "R1")


def test_negative_control_a_trace_that_stops_short_does_nothing(net):
    """Ends 300 m from any node: named, and not made into a link."""
    course = [(505, 1505), (300, 700)]
    before, after, rows, _ = _apply(net, [_event("trace", _task_id(), "course", course)])
    assert before == after == pytest.approx(1.0)
    assert not (rows["kind"] == "trace").any()
    assert rows.loc[rows["kind"] == "unused", "why"].str.contains("not within 50 m").any()


def test_traces_on_other_tasks_and_without_a_line_are_not_used(net):
    course = [(505, 1505), (5, 1005)]
    events = [_event("trace", None, "no task", course, 1),
              _event("trace", "as00191", "an assertion task", course, 2),
              _event("trace", _task_id(), "no line", None, 3)]
    _, after, rows, _ = _apply(net, events)
    assert after == pytest.approx(1.0)
    assert len(rows) == 3 and set(rows["kind"]) == {"unused"}


def test_passes_under_joins_the_cut_points(net):
    before, after, rows, _ = _apply(net, [_event("skip", _task_id(), TR.PASSES_UNDER)])
    assert before == pytest.approx(1.0) and after == 0.0
    j = rows[rows["kind"] == "passes under"].iloc[0]
    assert (net.node_id[int(j["from_node"])], net.node_id[int(j["to_node"])]) == ("K", "K2")
    assert j["length_m"] == pytest.approx(60.0)


def test_passes_under_on_a_task_that_no_longer_exists_is_named(net):
    _, after, rows, _ = _apply(net, [_event("skip", "cn-0000000000", TR.PASSES_UNDER)])
    assert after == pytest.approx(1.0)
    assert rows.iloc[0]["applied"] is False or not rows.iloc[0]["applied"]
    assert "no such task" in rows.iloc[0]["why"]


def test_the_canal_was_the_channel_is_a_suggestion_and_changes_nothing(net):
    before, after, rows, v = _apply(net, [_event("skip", _task_id(), TR.WAS_CHANNEL + " here")])
    assert before == after == pytest.approx(1.0)
    s = rows[rows["kind"] == "suggests adapted"].iloc[0]
    assert s["waterways"] == "Test Canal" and not s["applied"]
    assert set(v.loc[v["waterway"] == "Test Canal", "made"]) == {"cut"}


def test_the_fold_dedupes_orders_and_honours_only_a_named_withdrawal(net):
    a = _event("trace", _task_id(), "course", [(505, 1505), (5, 1005)], 1)
    w_good = _event("withdraw", _task_id(), "mistake", None, 2, payload={"target": a["uuid"]})
    w_bad = _event("withdraw", _task_id(), "mistake", None, 3)
    kept, notes = TR.fold([a, dict(a), w_bad])
    assert [e["uuid"] for e in kept] == [a["uuid"]] and len(notes) == 1
    kept, _ = TR.fold([w_good, a])
    assert kept == []
    _, after, _, _ = _apply(net, [a, w_good])
    assert after == pytest.approx(1.0)


def test_the_skip_reasons_are_the_tracers_own(net):
    """The tracer's buttons write these exact words; a reworded button must fail here
    rather than quietly stop being read."""
    js = (paths.ROOT / "docs" / "trace" / "js" / "queue.js").read_text(encoding="utf-8")
    for s in (TR.PASSES_UNDER, TR.WAS_CHANNEL):
        assert f"'{s.replace(chr(39), chr(92) + chr(39))}'" in js, s


def test_events_load_from_a_git_ref_and_a_directory(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True,  # noqa: E731
                                    capture_output=True)
    git("init", "-q")
    git("checkout", "-q", "--orphan", "traces")
    (repo / "traces" / "someone").mkdir(parents=True)
    lines = [json.dumps(_event("skip", _task_id(), TR.PASSES_UNDER, n=i)) for i in range(2)]
    (repo / "traces" / "someone" / "b.jsonl").write_text("\n".join(lines) + "\nnot json\n")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "t")
    events, where = TR.load("traces", repo=repo)
    assert len(events) == 2 and "1 file(s)" in where
    events, where = TR.load("no-such-ref", repo=repo)
    assert events == [] and "no ref" in where
    events, _ = TR.load(repo / "traces")
    assert len(events) == 2


def test_open_mode_never_reads_restricted_evidence_and_full_splits_a_waterway(net):
    """The restricted set is the only restricted source. Hand both modes a frame in which it calls
    the canal a river navigation: the open verdicts must not move, and the full ones must
    split the waterway, keeping the aqueduct stretch as cut."""
    key = P.waterways(net)
    cs = np.flatnonzero((key != "").to_numpy())
    ev = pd.DataFrame({"sat_verdict": "river", "sat_opened": np.nan}, index=cs)
    _, v_open = _decide(net, "open", ev)
    _, v_full = _decide(net, "full", ev)
    canal = v_open["waterway"] == "Test Canal"
    assert set(v_open.loc[canal, "made"]) == {"cut"} and not v_open["restricted"].any()
    by = v_full.loc[canal].assign(link=net.e["link_id"].iloc[v_full.index[canal]].to_numpy())
    assert by.set_index("link")["made"].to_dict() == {
        "L-canal-1": "cut", "L-canal-2": "adapted", "L-canal-3": "adapted"}
    assert set(by["decided_by"]) == {"structure", "restricted_set"} and v_full["restricted"].any()
    s = P.stretches(net, key, v_full)
    assert sorted(s.loc[s["waterway"] == "Test Canal", "made"]) == ["adapted", "cut"]


def test_the_restricted_task_list_stays_where_it_can_be_removed():
    """It rests on the restricted set (D-117), so it lives in one folder that archives leave out and
    that must come out of the history before anything is made public (D-123)."""
    src = (paths.ROOT / "tools" / "tracer" / "gen_severed.py").read_text(encoding="utf-8")
    assert '"tasks" / "restricted" / "severed.json"' in src
    assert not (paths.ROOT / "docs" / "trace" / "tasks" / "severed.json").exists()
    assert "docs/trace/tasks/restricted export-ignore" in (
        paths.ROOT / ".gitattributes").read_text(encoding="utf-8")


@pytest.mark.parametrize("year, made", [(1500.0, "earlier"), (1564.0, "cut"), (1790.0, "cut")])
def test_a_channel_older_than_the_target_date_is_kept(net, year, made):
    key = P.waterways(net)
    cs = np.flatnonzero((key != "").to_numpy())
    ev = pd.DataFrame({"sat_verdict": "canal", "sat_opened": year}, index=cs)
    _, v = _decide(net, "full", ev)
    assert set(v.loc[v["waterway"] == "Test Canal", "made"]) == {made}


# --- D-124: ends along a channel, hand edits, river-form canal names, tunnels ---------


def test_a_trace_may_end_partway_along_a_channel(net):
    """A person traces to the water, not to a junction. 300 m up the river from R2's
    junction at M is no node, and is still the river."""
    key, v, alive, removed, joins, tasks = _cut_open(net)
    live = np.zeros(net.n, bool)
    live[net.u[alive]] = live[net.v[alive]] = True
    trace = _event("trace", _task_id(), "traced", coords=[(500, 1500), (3, 1250)])
    i = np.flatnonzero(alive)
    channels = (net.lines[i], net.u[i], net.v[i])
    assert not TR.read([trace], net.xy, live, SNAP_M).links          # nodes alone: refused
    read = TR.read([trace], net.xy, live, SNAP_M, channels=channels)
    assert len(read.links) == 1
    traced, _ = P.traced_joins(net, key, alive, removed, joins, read, tasks, UNDER_M)
    assert net.connected(alive, joins + traced)[0]                   # the stream drains


def test_a_person_may_take_a_channel_out_or_put_it_back(net):
    key, v = _decide(net)
    link = net.e["link_id"].to_numpy()
    def edit(n, lid, to):
        return _event("edit", None, "by hand", n=n, payload={"link_ids": [lid], "to": to})
    said = TR.edits([edit(0, "L-canal-2", "restore"), edit(1, "L-brook", "remove")])
    out = set(link[P.cut_mask(net, v, edits=said)])
    assert out == {"L-canal-1", "L-canal-3", "L-brook"}
    # The latest word wins, and `unset` hands the link back to the rule.
    said = TR.edits([edit(0, "L-canal-2", "restore"), edit(1, "L-canal-2", "unset")])
    assert said == {} and "L-canal-2" in set(link[P.cut_mask(net, v, edits=said)])


@pytest.mark.parametrize("name, form, made", [
    ("Test Canal", "inlandRiver", "river"),      # canal-named, river-form, no canal either side
    ("Test Canal", "canal", "cut"),
    ("Test Tunnels", "inlandRiver", "cut"),      # a tunnel, whatever OS draws it as
])
def test_form_and_name_of_a_lone_link(net, name, form, made):
    i = net.e.index[net.e["link_id"] == "L-brook"][0]
    net.e.loc[i, ["name", "form"]] = [name, form]
    net.e.loc[net.e["name"] == "Test Canal", "name"] = "Test Canal"
    if name == "Test Canal":
        # take the other canal edges out of the set, so that this one stands alone
        others = net.e["link_id"].isin(["L-canal-1", "L-canal-2", "L-canal-3"])
        net.e.loc[others, ["name", "form"]] = ["River Test", "inlandRiver"]
    ev = pd.DataFrame({"sat_verdict": "canal", "sat_opened": np.nan},
                      index=np.flatnonzero((P.waterways(net) != "").to_numpy()))
    _, v = _decide(net, "full", ev)
    assert v.at[i, "made"] == made


def test_the_standing_joins_find_their_nodes():
    """Each is written as two points; a rebuild that moved a node would strand it."""
    if not paths.DB_PATH.exists():
        pytest.skip("no database")
    assert len(P.standing_joins(P.Network())) >= 1
