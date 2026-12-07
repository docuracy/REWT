"""The edit loop: what an edit to `data/curated/` rebuilds, and what it leaves alone.

None of these runs a build or opens the build database.
"""

from __future__ import annotations

import json
import shutil

import pytest

from rewt import paths
from rewt.pipeline import PIPELINE


@pytest.fixture(scope="module", autouse=True)
def _registered():
    import rewt.stages  # noqa: F401  (importing registers every stage)


def _fingerprints() -> dict[str, str]:
    """Every stage's fingerprint, with the arithmetic `run` uses."""
    fps: dict[str, str] = {}
    for name in PIPELINE.plan():
        deps = {d: fps[d] for d in PIPELINE.dependencies(name) if d != name and d in fps}
        fps[name] = PIPELINE[name].fingerprint(deps)
    return fps


def test_a_curated_edit_invalidates_what_is_built_from_it(tmp_path, monkeypatch):
    curated = tmp_path / "curated"
    shutil.copytree(paths.CURATED, curated)
    monkeypatch.setattr(paths, "CURATED", curated)
    # Terrain is keyed on database content; without this the test would open it.
    monkeypatch.setattr(paths, "DB_PATH", tmp_path / "absent.ddb")
    before = _fingerprints()

    with (curated / "reversals.csv").open("a", encoding="utf-8") as fh:
        fh.write("os:link/not-a-real-one,a reason,some evidence\n")
    after = _fingerprints()

    changed = {name for name in before if before[name] != after[name]}
    # Built from the repaired graph, so stale the moment a correction changes.
    assert {"curated", "repair", "basins", "screen", "sea"} <= changed, changed
    # Built from the survey and the terrain alone, which no correction touches.
    assert not changed & {"load", "census", "terrain", "high_water"}, changed


def test_a_link_cut_in_two_places_becomes_three_consecutive_pieces():
    """Each cut once cut the whole survey link afresh, so two corrections on one link
    left four overlapping pieces, with no way along the river from one cut to the
    other. 36 links and 213 km of duplicate length reached the published network."""
    from rewt import db
    from rewt.stages import repair

    con = db.memory()
    con.execute(
        "CREATE TABLE link AS SELECT 'l' AS link_id, 'p' AS publisher_id, "
        "'s' AS source_id, 'survey' AS origin, 'inlandRiver' AS form, "
        "NULL::VARCHAR AS name, NULL::VARCHAR AS name_alt, 'top' AS from_node, "
        "'bottom' AS to_node, ST_GeomFromText('LINESTRING (0 0, 1000 0)') AS geom")
    with db.adopt(con):
        children, retirement, nodes = repair._split_link(
            "l", [(700.0, 0.0), (300.0, 0.0), (700.0, 0.0)])
    con.close()

    assert [round(c["length_m"]) for c in children] == [300, 400, 300]
    assert children[0]["from_node"] == "top" and children[-1]["to_node"] == "bottom"
    assert all(a["to_node"] == b["from_node"] for a, b in zip(children, children[1:]))
    assert len(nodes) == 2
    assert retirement["superseded_by"] == ",".join(c["link_id"] for c in children)


def test_every_held_stage_exists():
    """A mistyped hold would silently hold nothing."""
    from rewt import config

    for name in config.param("build.hold", []) or []:
        assert name in PIPELINE, f"build.hold names {name!r}, which is no stage"


def test_an_acquired_source_is_never_replaced_unasked(tmp_path, monkeypatch):
    """The publisher serves only its current issue, so a refetch destroys the input
    the build was made from. This happened to the pinned OS Open Rivers."""
    import hashlib

    from rewt import acquire, config

    class Source:
        dir = tmp_path

        def get(self, key, default=None):
            return "os_downloads"

    (tmp_path / "archive").mkdir()
    (tmp_path / "extracted").mkdir()
    (tmp_path / "archive" / "a.zip").write_bytes(b"the issue we built from")
    entry = dict(source_id="x", issue="old", file_name="a.zip", url="u", bytes=1,
                 md5=None, acquired_at="t",
                 sha256=hashlib.sha256(b"the issue we built from").hexdigest())
    monkeypatch.setattr(config, "source", lambda _: Source())
    monkeypatch.setattr(acquire, "_load_ledger", lambda: {"x": entry})
    monkeypatch.setattr(acquire, "_os_product",
                        lambda _: pytest.fail("asked the publisher for a newer issue"))

    assert acquire.fetch_os_downloads("x").issue == "old"
    (tmp_path / "archive" / "a.zip").write_bytes(b"something else")
    with pytest.raises(acquire.AcquisitionError, match="recorded digest"):
        acquire.fetch_os_downloads("x")


def test_a_connector_may_not_reuse_a_name(tmp_path):
    from rewt import curated

    existing = next(j for j in curated.read_all() if j.kind == "connector")
    feature = {
        "type": "Feature",
        "properties": {"name": existing.subject, "reason": "r", "evidence": "e"},
        "geometry": {"type": "LineString",
                     "coordinates": [[400000, 300000], [400010, 300000]]},
    }
    (tmp_path / "connectors.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [feature]}))
    with pytest.raises(curated.CuratedError, match="already exists"):
        curated.read_all(tmp_path)


def test_an_exclusion_is_not_counted_as_a_gain():
    from rewt import preview

    before = preview.State(stranded={"a": 5000.0, "b": 2000.0}, corrections={},
                           length={"a": 5000.0, "b": 2000.0, "c": 1000.0})
    after = preview.State(stranded={"c": 1000.0}, corrections={},
                          length={"b": 2000.0, "c": 1000.0})
    # `a` excluded, `b` connected, `c` newly stranded.
    assert preview.difference(before, after) == (2.0, 1.0, 5.0)


@pytest.mark.parametrize("name", ["curated", "repair", "crawl"])
def test_preview_trusts_the_database_only_while_it_is_current(name, tmp_path, monkeypatch):
    """A baseline read from a stale database credits the candidate with every
    correction added since the build."""
    from rewt import db, preview

    monkeypatch.setattr(paths, "DB_PATH", tmp_path / "t.ddb")
    monkeypatch.setattr(db, "_local", type(db._local)())
    fps = _fingerprints()
    with db.session() as con:
        con.execute("CREATE TABLE stage_run (stage VARCHAR, fingerprint VARCHAR, status VARCHAR)")
        for stage in ("curated", "repair", "crawl"):
            con.execute("INSERT INTO stage_run VALUES (?, ?, 'ok')", [stage, fps[stage]])
    assert preview.database_is_current()
    with db.session() as con:
        con.execute("UPDATE stage_run SET fingerprint = 'old' WHERE stage = ?", [name])
    assert not preview.database_is_current()


def test_no_survey_link_is_longer_in_pieces_than_it_was_whole(con):
    """The build's own network, so that cutting once per correction cannot return."""
    from conftest import require_tables

    require_tables(con, "link", "repair_link")
    over = con.execute("""
        SELECT l.link_id, l.length_m, sum(r.length_m)
        FROM repair_link r JOIN link l ON l.link_id = r.parent_link_id
        GROUP BY 1, 2 HAVING sum(r.length_m) > l.length_m + 1
    """).fetchall()
    assert not over, f"{len(over)} links have overlapping pieces, e.g. {over[:3]}"


def test_shared_code_does_not_rerun_terrain(tmp_path, monkeypatch):
    """Twelve minutes, and it cannot change a cell of the surface."""
    from rewt import pipeline

    monkeypatch.setattr(paths, "DB_PATH", tmp_path / "absent.ddb")
    before = _fingerprints()
    real = pipeline._module_digest
    monkeypatch.setattr(pipeline, "_module_digest",
                        lambda name: "edited" if name == "rewt.db" else real(name))
    after = _fingerprints()
    assert before["repair"] != after["repair"], "the edit reached nothing: no test"
    assert before["terrain"] == after["terrain"]


def test_the_inland_yardstick_accounts_for_all_the_stranded_length(con):
    """Per basin and in total must be the same water, and every basin left out of the
    count must exist: a mistyped id would quietly exclude nothing."""
    from conftest import require_tables

    from rewt import config

    require_tables(con, "inland_queue", "inland_basin", "basin")
    for basin_id in config.param("inland.excluded_basins"):
        assert con.execute("SELECT count(*) FROM basin WHERE basin_id = ?",
                           [basin_id]).fetchone()[0] == 1, basin_id
    by_basin, headline = con.execute(
        "SELECT (SELECT sum(stranded_km) FROM inland_basin), "
        "(SELECT sum(e.length_m) / 1000 FROM edge e "
        " JOIN link_scope s USING (link_id) "
        " LEFT JOIN link_reach r USING (link_id) "
        " LEFT JOIN link_sea_reach q USING (link_id) "
        " WHERE s.in_scope AND NOT coalesce(r.reaches_tidal, false) "
        " AND NOT coalesce(q.reaches_sea, false) "
        " AND NOT list_contains(?, coalesce(s.basin_id, '')))",
        [config.param("inland.excluded_basins")]).fetchone()
    assert headline > 0 and abs(by_basin - headline) < 0.1
