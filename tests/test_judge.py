"""The judging page's writing side: what a person decides must reach data/curated/
intact, and nothing without a reason may. No build database is opened."""

from __future__ import annotations

import json
import shutil

import pytest

from rewt import curated, judge, paths


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    copy = tmp_path / "curated"
    shutil.copytree(paths.CURATED, copy)
    monkeypatch.setattr(paths, "CURATED", copy)
    monkeypatch.setattr(judge, "PENDING", tmp_path / "pending")
    # The two checks that need a built database; tested against one below.
    monkeypatch.setattr(judge, "_check", lambda directory: curated.read_all(directory))
    monkeypatch.setattr(judge, "_compare", lambda directory: None)
    monkeypatch.setattr(curated, "unknown_nodes", lambda judgements: [])
    return copy


def _connector(**over):
    return {"kind": "connector", "name": "Trial", "reason": "seen", "evidence": "a map",
            "author": "a", "lonlat": [[-2.52, 53.25], [-2.521, 53.251]], **over}


@pytest.mark.parametrize("missing", ["reason", "evidence", "author"])
def test_nothing_is_recorded_without_who_what_and_why(sandbox, missing):
    with pytest.raises(judge.JudgeError):
        judge.save(_connector(**{missing: "  "}))
    assert not judge.PENDING.exists()


def test_saving_does_not_touch_curated_and_applying_only_adds(sandbox):
    before = {p.name: p.read_bytes() for p in sandbox.iterdir()}
    judge.save(_connector())
    judge.save({"kind": "reversal", "publisher_id": "X", "reason": "seen",
                "evidence": "a map", "author": "a"})
    assert {p.name: p.read_bytes() for p in sandbox.iterdir()} == before

    assert judge.apply() == {"connectors.geojson": 1, "reversals.csv": 1}
    # A CSV gains lines and loses none; the GeoJSON gains one feature and its
    # existing text is untouched, so the diff a person reviews is the decision.
    assert (sandbox / "reversals.csv").read_bytes().startswith(before["reversals.csv"])
    old, new = before["connectors.geojson"], (sandbox / "connectors.geojson").read_bytes()
    head = old[: old.rindex(b"\n ]")]
    assert new.startswith(head)
    assert len(json.loads(new)["features"]) == len(json.loads(old)["features"]) + 1
    added = [j for j in curated.read_all() if j.subject.startswith("Trial at ")]
    assert len(added) == 1 and 300_000 < added[0].geometry.coords[0][0] < 400_000
    assert not judge.PENDING.exists()


def test_a_dead_end_left_with_a_reason_counts_as_explained(sandbox):
    from rewt.stages import inland

    judge.save({"kind": "dead_end", "node_id": "os:node/abc", "reason": "sinks",
                "evidence": "a map", "author": "a"})
    judge.apply()
    assert inland.explained() == {"os:node/abc"}


def test_a_failed_apply_changes_nothing_and_can_be_retried(sandbox, monkeypatch):
    before = {p.name: p.read_bytes() for p in sandbox.iterdir()}
    judge.save(_connector())
    judge.save({"kind": "reversal", "publisher_id": "X", "reason": "seen",
                "evidence": "a map", "author": "a"})
    real = judge._append

    def fails_on_the_second(directory, name, item):
        if name == "reversals.csv":
            raise OSError("disk full")
        real(directory, name, item)

    monkeypatch.setattr(judge, "_append", fails_on_the_second)
    with pytest.raises(OSError):
        judge.apply()
    assert {p.name: p.read_bytes() for p in sandbox.iterdir()} == before
    monkeypatch.setattr(judge, "_append", real)
    assert sum(judge.apply().values()) == 2


def test_a_row_is_never_glued_to_an_unterminated_one(sandbox):
    path = sandbox / "reversals.csv"
    path.write_bytes(path.read_bytes().rstrip(b"\r\n"))
    rows = len(curated.read_all())
    judge.save({"kind": "reversal", "publisher_id": "X", "reason": "seen",
                "evidence": "a map", "author": "a"})
    judge.apply()
    assert len(curated.read_all()) == rows + 1


def test_a_gesture_is_not_evidence(sandbox):
    with pytest.raises(judge.JudgeError):
        judge.save(_connector(evidence="OK"))
