"""What would a candidate correction gain? Answered without building or writing.

The build database is attached read-only to an in-memory one, and the build's own
`curated`, `repair`, `crawl` and `sea_reach` code runs there: its tables are written
to memory, and everything it only reads comes through views. So there is no second
implementation of the repair to drift from the first (D-107).

What it does not do: basins are not re-delineated, so scope is that of the survey
links as they stand, and the sea network is the one in the database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import curated, db, paths
from .report import Report, log

# What the stages below write. Everything else in the database is only read.
_WRITTEN = {"correction", "edge", "repair_link", "repair_node", "retirement",
            "link_reach", "seed", "link_sea_reach"}


@dataclass
class State:
    """One repaired network, reduced to what the comparison needs."""

    stranded: dict[str, float]        # survey link id -> metres reaching neither
    corrections: dict[str, tuple]     # correction id -> (kind, subject, applied, why)
    length: dict[str, float] = field(default_factory=dict)

    @property
    def km(self) -> float:
        return sum(self.stranded.values()) / 1000.0


def _scratch():
    con = db.memory(attach_build=True)
    tables = [r[0] for r in con.execute(
        "SELECT table_name FROM duckdb_tables() WHERE database_name = 'base'").fetchall()]
    for table in tables:
        if table not in _WRITTEN:
            con.execute(f'CREATE VIEW "{table}" AS SELECT * FROM base."{table}"')
    return con


def state(judgements: list) -> State:
    """Repair the network with these judgements and see what still cannot get out."""
    from .stages import crawl, curated_stage, repair, sea_reach

    quiet, log.quiet = log.quiet, True
    con = _scratch()
    try:
        with db.adopt(con):
            curated_stage.load(judgements)
            repair.apply(Report("preview"))
            g, admitted, _, _ = crawl.walk(crawl.seed_nodes())
            con.execute("CREATE TABLE link_reach (link_id VARCHAR, reaches_tidal BOOLEAN)")
            with db.registered("_r", _frame(g.link_ids, admitted)):
                con.execute("INSERT INTO link_reach SELECT * FROM _r")
            sea = sea_reach.walk(con)
            with db.registered("_s", sea[["link_id", "reaches_sea"]]):
                con.execute("CREATE TABLE link_sea_reach AS SELECT * FROM _s")
            return _read(con)
    finally:
        con.close()
        log.quiet = quiet


def _frame(link_ids, admitted):
    import pandas as pd

    return pd.DataFrame({"link_id": link_ids, "reaches_tidal": admitted})


# Per in-scope survey link: the length of it, or of the pieces it was cut into, that
# reaches neither tidal water nor the sea. Cutting a link must not look like a gain.
_STRANDED = """
WITH pieces AS (
    SELECT coalesce(rl.parent_link_id, e.link_id) AS survey_id,
           sum(e.length_m) FILTER (
               WHERE NOT coalesce(r.reaches_tidal, false)
                 AND NOT coalesce(s.reaches_sea, false)) AS stranded_m
    FROM edge e
    LEFT JOIN repair_link rl USING (link_id)
    LEFT JOIN link_reach r USING (link_id)
    LEFT JOIN link_sea_reach s USING (link_id)
    GROUP BY 1
)
SELECT l.link_id, l.length_m, coalesce(p.stranded_m, 0)
FROM link l
JOIN link_scope sc ON sc.link_id = l.link_id AND sc.in_scope
JOIN pieces p ON p.survey_id = l.link_id
"""


def _read(con) -> State:
    rows = con.execute(_STRANDED).fetchall()
    return State(
        stranded={i: m for i, _, m in rows if m > 0},
        length={i: length for i, length, _ in rows},
        corrections={
            r[0]: r[1:] for r in con.execute(
                "SELECT correction_id, kind, subject, applied, skip_reason "
                "FROM correction").fetchall()
        },
    )


def database_is_current() -> bool:
    """Whether the database holds the repair and crawl of `data/curated/` and of the
    code as they stand.

    Compares fingerprints directly. `stale_stages` cannot answer this: it never lists
    an `always` stage, which these are, and it writes its ledger table, which a
    read-only connection refuses."""
    from . import stages  # noqa: F401  (registers the stages)
    from .pipeline import PIPELINE

    with db.session(read_only=True) as con, db.adopt(con):
        recorded = dict(con.execute(
            "SELECT stage, fingerprint FROM stage_run WHERE status = 'ok'").fetchall())
        fps: dict[str, str] = {}
        for name in PIPELINE.plan(["sea_reach"]):
            deps = {d: fps[d] for d in PIPELINE.dependencies(name)
                    if d != name and d in fps}
            fps[name] = PIPELINE[name].fingerprint(deps)
    return all(recorded.get(n) == fps[n] for n in ("curated", "repair", "crawl"))


def baseline() -> State:
    """The network without the candidates: read from the database where it is current,
    and repaired afresh where `data/curated/` has moved on since it was built."""
    if database_is_current():
        with db.session(read_only=True) as con:
            return _read(con)
    return state(curated.read_all())


@dataclass
class Comparison:
    before: State
    after: State
    candidates: list[tuple]           # (kind, subject, applied, why)
    gained_km: float                  # stranded before, and now able to get out
    lost_km: float                    # able to get out before, and now stranded
    removed_km: float                 # stranded before, and now excluded: no gain


def difference(before: State, after: State) -> tuple[float, float, float]:
    """(gained, lost, removed) km. A link taken out of the network by an exclusion
    stops being stranded without anything having been connected."""
    removed = set(before.length) - set(after.length)
    ids = (set(before.stranded) | set(after.stranded)) - removed
    deltas = [before.stranded.get(i, 0) - after.stranded.get(i, 0) for i in ids]
    return (
        sum(d for d in deltas if d > 0) / 1000.0,
        -sum(d for d in deltas if d < 0) / 1000.0,
        sum(before.stranded.get(i, 0) for i in removed) / 1000.0,
    )


def _check_patch(patch: Path) -> None:
    wanted = set(curated.CLASSES.values())
    names = {p.name for p in patch.iterdir()} if patch.is_dir() else set()
    strays = sorted(n for n in names - wanted if n.endswith((".csv", ".geojson", ".json")))
    if strays or not names & wanted:
        raise curated.CuratedError(
            (f"{patch} holds {', '.join(strays)}, which would be ignored. " if strays
             else f"{patch} holds no candidate file. ")
            + f"A patch is a directory with any of {', '.join(sorted(wanted))}, in the "
              "format of data/curated/"
        )


def compare(patch: Path) -> Comparison:
    patch = Path(patch)
    _check_patch(patch)
    judgements = curated.read_all(patch)      # refuses a candidate that reuses a name
    new_ids = {j.correction_id for j in judgements
               if (paths.ROOT / j.source_file).resolve().parent == patch.resolve()}
    before = baseline()
    after = state(judgements)

    gained, lost, removed = difference(before, after)
    return Comparison(
        before=before,
        after=after,
        candidates=[after.corrections[i] for i in sorted(new_ids)],
        gained_km=gained,
        lost_km=lost,
        removed_km=removed,
    )
