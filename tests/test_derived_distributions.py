"""Derived artefacts, tested on their distribution and not only on their validity.

This file exists because of a delineation that passed every check there was. Burning
tidal water into the DEM produced **1,123 basins — a plausible count for a coastline
— from a conditioned surface with a sensible elevation range, and one of those basins
held 88% of the country.** Nothing about validity catches that: the raster was finite,
in range, and correctly projected; the basin count was reasonable; the total area was
reasonable. The only tell was the shape of the distribution, a median of 0.1 km²
against a largest of 181,672.

So the rule this file applies is: **a total is not a check.** A derived artefact that
is right in aggregate and wrong in distribution is the failure this project keeps
meeting — §6 makes the same argument about the audit, where a national 97% hides a
basin at 40%, and the basin at 40% is the entire finding.

Every threshold here is stated against a measurement, with the headroom written down,
so that a future failure can be told from a change of scale.
"""

from __future__ import annotations

import pytest

from conftest import require_tables


pytestmark = pytest.mark.db


# Measured on the first delineation that ran clean: 714 basins, 174,382 km² in total,
# largest 11,827 km² (River Aire) at 6.8% of the total, median 12.3 km², none under
# 1 km². The failed delineation scored 88% on the first of these and 0.1 km² on the
# third. Thresholds sit far enough from the good run to survive a change of scale and
# nowhere near far enough to admit the bad one.
MAX_SHARE_IN_ONE_BASIN = 0.25          # measured 0.068; the failure was 0.88
MIN_MEDIAN_AREA_KM2 = 1.0              # measured 12.3; the failure was 0.1
MIN_BASINS = 50                        # measured 714
MAX_BASINS = 20_000                    # a delineation this fragmented is noise


@pytest.fixture(scope="module")
def basins(con):
    require_tables(con, "basin")
    row = con.execute(
        "SELECT count(*), sum(area_km2), max(area_km2), median(area_km2) FROM basin"
    ).fetchone()
    if not row or not row[0]:
        pytest.skip("the basin table is empty; the basins stage has not run")
    count, total, largest, median = row
    return {"count": count, "total": total, "largest": largest, "median": median}


def test_no_single_basin_holds_most_of_the_country(basins, con):
    """The one that got past everything else.

    A basin holding most of the delineated area means the conditioning has merged
    catchments that no watershed separates — which is the §4.1 failure in raster
    form. *A shared estuary is not a shared catchment*, and neither is a flooded
    surface.
    """
    share = basins["largest"] / basins["total"]
    if share > MAX_SHARE_IN_ONE_BASIN:
        worst = con.execute(
            "SELECT label, outlet_node, round(area_km2, 1) FROM basin "
            "ORDER BY area_km2 DESC LIMIT 1"
        ).fetchone()
        # Report at the place, not only in the total (AGENTS.md).
        pytest.fail(
            f"one basin holds {share:.1%} of {basins['total']:,.0f} km² across "
            f"{basins['count']:,} basins: {worst[0]!r} at {worst[2]:,.1f} km², "
            f"outlet {worst[1]}. A single basin this large is catchments merged by "
            "the conditioning, not a catchment."
        )


def test_the_median_basin_is_not_a_sliver(basins):
    """Slivers plus one blob is what a flooded surface delineates.

    The count looks right and the total looks right; what gives it away is that the
    typical basin has become a fragment.
    """
    assert basins["median"] > MIN_MEDIAN_AREA_KM2, (
        f"the median basin is {basins['median']:.2f} km² across "
        f"{basins['count']:,} basins, with the largest at {basins['largest']:,.1f} "
        "km². A delineation of slivers around one blob has a plausible count and a "
        "plausible total and is wrong everywhere."
    )


def test_the_basin_count_is_of_the_right_order(basins):
    """Not a tight bound — a loose one, to catch a delineation that has collapsed."""
    assert MIN_BASINS <= basins["count"] <= MAX_BASINS, (
        f"{basins['count']:,} basins. Below {MIN_BASINS} the delineation has merged "
        f"the country; above {MAX_BASINS:,} it has shattered it."
    )


def test_every_basin_has_an_area(con):
    """`area_km2` is NOT NULL in the schema; this checks it is also meaningful."""
    require_tables(con, "basin")
    broken = con.execute(
        "SELECT basin_id, label, area_km2 FROM basin "
        "WHERE area_km2 IS NULL OR area_km2 <= 0 ORDER BY basin_id LIMIT 10"
    ).fetchall()
    assert not broken, (
        "basins with no area: " + "; ".join(f"{b[0]} ({b[1]})" for b in broken)
    )


def test_a_basin_without_an_outlet_is_the_coastal_case_and_not_the_rule(con):
    """*Count that case, do not drop it silently* (§6).

    A basin whose outlet could not be anchored to a network node is expected and is
    not a defect: **where a DEM is masked over the sea the outlet sits on nodata,
    which is itself confirmation that the component reaches tidal water.** The id
    scheme names them `rewt:basin-unanchored/…`, which is the right way to carry the
    case forward.

    What would be a defect is anchoring failing wholesale, because a basin with no
    outlet cannot answer §6's question — *what share of this basin can reach its own
    sea?* — as a complete question. Measured on the first clean delineation: 245 of
    714 basins unanchored, and 108 of the 343 in scope, covering 48,452 km². So the
    bound is set at half the in-scope basins, well above that and far below a
    collapse.
    """
    require_tables(con, "basin")
    total, unanchored, area = con.execute(
        "SELECT count(*), "
        "count(*) FILTER (WHERE outlet_node IS NULL), "
        "coalesce(sum(area_km2) FILTER (WHERE outlet_node IS NULL), 0) "
        "FROM basin WHERE in_scope"
    ).fetchone()
    if not total:
        pytest.skip("no basin is in scope; the scope rule has not run")
    share = unanchored / total
    assert share < 0.5, (
        f"{unanchored:,} of {total:,} in-scope basins have no outlet node "
        f"({share:.1%}, {area:,.0f} km²). A basin with no outlet cannot answer what "
        "share of itself reaches its own sea, and at this rate the anchoring has "
        "failed rather than met the coast."
    )


# D-122: measured on the D-120 delineation, 22 in-scope basins (135.6 km², 0.09% of
# the in-scope area) remain unanchored once a network ending on the high water line
# anchors its basin; before that, 361 (3,156.5 km², 2.1%). The bound sits between.
MAX_UNANCHORED_AREA_SHARE = 0.01


def test_a_river_that_reaches_the_high_water_line_anchors_its_basin(con):
    """The bound above is half the basins; this one is the measured state (D-122).

    D-120 left 361 in-scope basins unanchored and said their rivers stop short of the
    sea. Nearly all of them end ON the high water line, at a survey `outlet` node with
    no tidal reach beyond it. `_outlets` now anchors those, by the 100 m rule the sea
    stage already uses for a blocked mouth. If that tier stops working, the area comes
    back at about 2%.
    """
    require_tables(con, "basin")
    total_km2, unanchored_km2, unanchored = con.execute(
        "SELECT sum(area_km2), "
        "coalesce(sum(area_km2) FILTER (WHERE outlet_node IS NULL), 0), "
        "count(*) FILTER (WHERE outlet_node IS NULL) "
        "FROM basin WHERE in_scope"
    ).fetchone()
    if not total_km2:
        pytest.skip("no basin is in scope; the scope rule has not run")
    share = unanchored_km2 / total_km2
    assert share < MAX_UNANCHORED_AREA_SHARE, (
        f"{unanchored:,} in-scope basins ({unanchored_km2:,.0f} km², {share:.2%} of "
        "the in-scope area) have no outlet node. D-122 measured 0.09%. Rivers ending "
        "on the high water line are no longer anchoring their basins."
    )


# D-122: 1,300 in-scope links, 398.6 km of 100,893.6, end on a node in no basin on the
# D-120 delineation (0.40%); on the September 2026 build it was 8,688 km of 105,463
# (8.2%), when tidal water sat on no basin.
MAX_IN_SCOPE_SHARE_ON_NO_BASIN = 0.01


def test_in_scope_network_falls_in_some_basin(con):
    """*Report per basin as well as nationally* (AGENTS.md) — which reports nothing
    about network that is in no basin at all.

    A link is in scope by its basin or by its country (§4.1), and one in scope only by
    country appears in the national figure and in no basin's. The audit counts tidal
    termini outside any basin (5,242 of 13,030 on D-120, more than the 4,067 of
    September), but 3,919 of those are off Scotland, and the measure that matters is
    the in-scope network: this one, which fell twenty-fold.
    """
    require_tables(con, "link_scope", "link", "repair_link", "retirement")
    total, orphaned = con.execute(
        """
        SELECT sum(coalesce(l.length_m, r.length_m)),
               coalesce(sum(coalesce(l.length_m, r.length_m))
                        FILTER (WHERE s.basin_id IS NULL), 0)
        FROM link_scope s
        LEFT JOIN link l USING (link_id)
        LEFT JOIN repair_link r USING (link_id)
        WHERE s.in_scope
          AND NOT EXISTS (SELECT 1 FROM retirement t WHERE t.link_id = s.link_id)
        """
    ).fetchone()
    if not total:
        pytest.skip("no link is in scope; the scope rule has not run")
    share = orphaned / total
    assert share < MAX_IN_SCOPE_SHARE_ON_NO_BASIN, (
        f"{orphaned / 1000:,.1f} km of {total / 1000:,.1f} km in scope ({share:.2%}) "
        "ends on a node in no basin, so no per-basin figure counts it. D-122 measured "
        "0.40%; nodes on tidal water are no longer being placed by the network "
        "(`basins.place_off_the_ground`)."
    )


def test_scope_is_a_decision_with_a_reason(con):
    """*scope_reason* is why, in words: this is a decision, not a flag (§4.1).

    Nothing is deleted — out-of-scope basins are kept so the rule can be changed
    without re-reading the source, and "what was excluded, and was it right?" stays
    answerable. That is only true if each one says why.
    """
    require_tables(con, "basin")
    silent = con.execute(
        "SELECT count(*) FROM basin "
        "WHERE scope_reason IS NULL OR trim(scope_reason) = ''"
    ).fetchone()[0]
    assert not silent, (
        f"{silent:,} basins carry no scope_reason, so what was excluded cannot be "
        "checked"
    )


def test_the_network_is_of_the_order_the_plan_measured(con):
    """§6's calibration: *if these do not match, the loader is wrong.*

    PLAN.md §6 gives 192,865 links for Great Britain as shipped and about 198,000
    explicit nodes. This is a loose order-of-magnitude bound and not the calibration
    itself — the audit stage checks the figures properly, by form. What it catches is
    a loader that half-ran.
    """
    require_tables(con, "link", "node")
    links = con.execute("SELECT count(*) FROM link").fetchone()[0]
    nodes = con.execute("SELECT count(*) FROM node").fetchone()[0]
    assert 150_000 < links < 250_000, (
        f"{links:,} links, against §6's 192,865 for Great Britain as shipped. "
        "If the count is wrong the loader is wrong and nothing downstream is worth "
        "looking at."
    )
    assert 150_000 < nodes < 260_000, (
        f"{nodes:,} nodes, against §6's roughly 198,000"
    )


def test_this_project_has_introduced_no_self_loop(con):
    """*Any cycles that appear later were introduced by your own repairs* (§6).

    A link from a node back to itself is a cycle of one, and a closed loop with no
    exit strands everything above it while staying invisible in any total.

    The survey ships five, all `origin = 'survey'`, all inlandRiver, 326 m to 2,996 m,
    one of them Great Mussels Sewer — consistent with §6's statement that OS Open
    Rivers has no cycle of 10 km or more. Those are the survey's, and Stage 1 does not
    delete a geometry to correct it. What must not happen is this project adding one.
    """
    require_tables(con, "link")
    ours = con.execute(
        "SELECT link_id, publisher_id, origin, round(length_m, 1) FROM link "
        "WHERE from_node = to_node AND origin <> 'survey' ORDER BY length_m DESC"
    ).fetchall()
    assert not ours, (
        "self-loops this project created: "
        + "; ".join(f"{r[0]} ({r[2]}, {r[3]:,.1f} m)" for r in ours)
    )


def test_the_surveys_own_self_loops_are_still_the_five_we_know_about(con):
    """A known figure, so a change in it is visible rather than absorbed.

    Not an assertion that five is correct — it is what OS ships. If this fails
    because the count moved, the survey was reissued or the loader changed, and
    either is worth a look before anything downstream is trusted.
    """
    require_tables(con, "link")
    count = con.execute(
        "SELECT count(*) FROM link WHERE from_node = to_node AND origin = 'survey'"
    ).fetchone()[0]
    assert count == 5, (
        f"the survey now ships {count:,} self-looping links, not the 5 measured on "
        "OS Open Rivers issue 2026-04. Check the issue before trusting the audit."
    )


def test_the_in_scope_population_is_a_projection_and_not_a_join(con):
    """`in_scope_link` is now the one definition of the in-scope network, and the
    disagreement that would have contradicted it is what consolidating it removed.

    **D-079 was caught because five files disagreed.** Four said 105,699.0 km and
    `basins.json` said 105,462.8, and the fix — one named population, read by every
    caller — is right and also spends the mechanism that found it. What replaces it has
    to be an invariant, because there is no longer a second opinion.

    Three things are asserted, and none of them subsumes another.

    **The population is not empty.** `require_tables` establishes that the tables exist,
    not that they hold rows: against an empty `link_scope` every count below is 0, every
    comparison holds, and the test passes green having measured nothing (D-082 — before
    an empty answer may mean *absent*, the same call must have returned non-empty once).
    rewt-46 found this test committing the fault it was written to guard.

    **The view neither multiplies nor loses rows.** It LEFT JOINs `link` and
    `repair_link` on `link_id`, and two left joins return one row per matching pair: an
    id appearing twice in `repair_link`, or once in each table, returns two rows. Both
    `count(*)` and `sum(length_m)` inflate together, so they stay consistent with each
    other and nothing looks wrong. Equality with the underlying `link_scope` selection
    is what catches it, and it catches any join added to the view later without anyone
    having to think about this again. rewt-46's invariant.

    **Every row has a length**, which the equality does NOT cover and which is worth
    saying because it is easy to assume it does. An id in NEITHER table still yields
    exactly one row from two left joins, so the counts stay equal while `length_m` is
    null: `count(*)` counts it, `sum(length_m)` skips it, and the published link count
    and kilometre total quietly measure different populations. Such a row also USED to
    be labelled `is_repair` — the column was `l.link_id IS NULL`, which an absent row
    satisfies exactly as a repair link does, so it wore a known category rather than
    looking like an error. `2d3cb46` made it `r.link_id IS NOT NULL`, so the mislabelling
    is gone and the null length is the only remaining signal, which is why this
    assertion is the one that has to hold.

    **Nothing suggests any of the three occurs today**, and that is measured rather than
    assumed. `published/rewt_stage1_network.gpkg`'s `link` layer is an unfiltered
    `UNION ALL` of `link` and `repair_link` joined to `link_scope`
    (`rewt/stages/export.py:69`), and it holds 195,568 rows with 195,568 distinct
    `link_id`s and no null `length_m` — so on the last build the two tables were
    disjoint, neither held a duplicate id, and `link_scope` had at most one row per id.
    `in_scope AND NOT retired` over that layer gives 127,121 links and 105,699.0 km,
    which is `sea_reach.in_scope_km` to the decimal. Those are properties of one build's
    data, not constraints on the schema, which is why they are asserted here.

    **Written without a database connection, and exercised anyway.** Every branch was
    run against synthetic tables in an in-memory DuckDB built from this same
    `IN_SCOPE_LINK_DDL`: a healthy population and a retired-exclusion case pass, and an
    orphan id, a duplicate in `repair_link`, an id in both tables, and an empty
    population each fail on their own assertion and no other. What has not been run is
    this test against the BUILD, which is rewt-e8's connection and first happens inside
    `rewt check`.
    """
    from conftest import require_tables, table_names

    require_tables(con, "link_scope", "link", "repair_link", "retirement")
    if "in_scope_link" not in table_names(con):
        # NOT `schema.in_scope_view()`. That does DROP VIEW / CREATE VIEW through
        # `db.get()`, and the `con` fixture opens READ-ONLY whenever the build's own
        # connection is not already in the process — which is every run outside
        # `rewt check`. DuckDB refuses: "Cannot execute statement of type CREATE on
        # database rewt which is attached in read-only mode". So the fallback could not
        # run in the one circumstance it existed for, and the test failed for a reason
        # that had nothing to do with its subject. rewt-e8 hit it within the hour.
        #
        # The alternative offered was to inline the DDL as a subquery, which works
        # read-only. Declined, because it would move the subject: the three faults here
        # — an unresolvable id, a duplicate, an id in both tables — are properties of
        # the DATA and not of the DDL text, and what the audit read is the view the
        # BUILD created. Testing a freshly-composed copy of the definition would answer
        # a question nobody is asking.
        pytest.skip(
            "the database has no `in_scope_link` view. It is created during the build "
            "by rewt/stages/basins.py, so this describes a database built since "
            "f570dbd. Run `rewt build`."
        )

    shared = con.execute(
        "SELECT count(*) FROM link l JOIN repair_link r USING (link_id)"
    ).fetchone()[0]
    base = con.execute(
        "SELECT count(*) FROM link_scope s WHERE s.in_scope "
        "AND NOT EXISTS (SELECT 1 FROM retirement t WHERE t.link_id = s.link_id)"
    ).fetchone()[0]
    rows, unmeasured = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE length_m IS NULL) FROM in_scope_link"
    ).fetchone()

    assert base > 0, (
        "no link is in scope and unretired, so every comparison below holds vacuously "
        "and this test has measured nothing. Either the build did not run the scope "
        "stage or `link_scope` is empty."
    )
    assert rows == base, (
        f"`in_scope_link` returns {rows:,} rows where `link_scope` selects {base:,}. "
        + (
            "More means the left joins fanned out: a link_id in both `link` and "
            "`repair_link`, or twice in one of them, returns a row per pair and "
            "inflates the count and the kilometres together, so they agree with each "
            "other and with nothing else."
            if rows > base
            else "Fewer means the view is dropping rows the population contains, which "
            "two LEFT JOINs cannot do — so something else in it is filtering."
        )
    )
    assert shared == 0, (
        f"{shared:,} link_id(s) are in BOTH `link` and `repair_link`. This does not "
        "show up as fan-out — two left joins on one id return one row per PAIR, and "
        "1 x 1 is 1, so the count invariant above passes cleanly through it. What "
        "happens instead is that `COALESCE(l.length_m, r.length_m)` silently prefers "
        "`link`'s length, along with its form, name and BOTH node ids — so the row "
        "would publish the pre-repair attributes under a repaired link, which is a "
        "wrong answer rather than a missing one (rewt-46). That may be the right "
        "preference; nothing states it, and until something does the two tables must "
        "stay disjoint, which is also what lets the export be an unfiltered UNION ALL."
    )
    assert unmeasured == 0, (
        f"{unmeasured:,} row(s) of `in_scope_link` have no length: their `link_scope` "
        "id is in neither `link` nor `repair_link`. The row count above still matches, "
        "because two left joins yield exactly one row for an id they cannot resolve — "
        "so `count(*)` counts it, `sum(length_m)` does not, and the published link "
        "count and kilometre total measure different populations. Nothing else marks "
        "such a row: since 2d3cb46 `is_repair` is `r.link_id IS NOT NULL`, so an "
        "unresolvable id is correctly not called a repair link and is called nothing "
        "at all."
    )
