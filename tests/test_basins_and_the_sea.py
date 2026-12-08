"""A catchment may not contain the sea, and rivers that share an estuary are not one.

**Repaired by D-120 (8 December 2026).** The delineation now stops at Boundary-Line's
high water line, so tidal water is never ground, and each river is delineated to where
its own water meets the sea. D-119 had only trimmed the drawn outlines, to the country
polygons, which run on to low water; the catchments behind them were still amalgams,
and the two sea-network tests below could no longer see that.
`test_rivers_that_share_an_estuary_are_separate_basins` can: it names the rivers.

What follows is the fault as found.

**The basin delineation swallowed the estuaries.** Reported by rewt-46 on 3 September
2026 and re-derived twice since: the tidal surface was not removed before delineation,
so every watercourse entering a common firth accumulates to one sink and the firth ends
up inside the resulting catchment. `River Nith` is 9,655 km² against a real catchment
near 1,230 and encloses the mid Solway and the Firth of Clyde; `River Earn` is 4,176 km²
and encloses open sea off Arbroath. It is not a Scottish fault — `River Deben` contains
sea off its own mouth and `River Lea` contains the mid Thames estuary.

**Nothing reported it.** `outletless_basins.unexplained` is 0, every stage passes and
`release-check` called the build green. The per-basin table is the deliverable of the
audit (PLAN.md §6: *a national 97% hides a basin at 40%, and the basin at 40% is the
entire finding*) and its denominators are wrong wherever a polygon includes sea.

These read `published/` only — the network GeoPackage and the audit's own per-basin
table — so they hold no database lock and any session can re-run them.

The two sea-network tests and their history below were written before D-120; the
numbers in them are dated where they are given.

**There is no threshold here, and that is deliberate.** The obvious test is "no basin
may enclose more than N km of sea", and the data does not support any N. Clipped to the
polygon, the smallest enclosures are 50.0, 70.7, 100.0 and 141.4 m — the 50 m
delineation cell and its diagonal — and the distribution is continuous upward from
there, the largest gap in the bottom 60 being 148.6 m. A basin whose outlet reaches the
coast legitimately touches the sea network at its mouth, and that case clips to a cell
or two rather than to zero, so "touches" cannot be separated from "contains" by a
length alone. Both tests below therefore compare the sea against something else that
was measured, rather than against a constant somebody chose.

**Measured against this repository's own sea network**, which `rules/0001.md` R-01 says
is probably mis-specified — the proposal is to define the coast by OS Mean High Water
instead. When that lands these numbers move, and the tests should be re-derived rather
than re-baselined.
"""

from __future__ import annotations

import json

import pytest

from rewt import paths

pytestmark = pytest.mark.published

NETWORK = paths.PUBLISHED / "rewt_stage1_network.gpkg"
BASIN_REACH = paths.PUBLISHED / "audit" / "basin_reach.json"

# The sea network enclosed by all in-scope basin polygons, clipped to them. 2,896.9 km on
# v0.2.0-alpha; 201.6 km once the outlines were clipped to the country polygons (D-119);
# 0.0 once the delineation stopped at high water (D-120). A measurement, not a target —
# see the test that uses it.
ENCLOSED_SEA_KM = 0.0


@pytest.fixture(scope="module")
def sea_inside_basins():
    """Sea network km enclosed by each in-scope basin, clipped to the polygon.

    Clipped, not summed whole. Summing the full length of every route that intersects
    a polygon counts water far outside it — 24,205.5 km by that reading against
    2,896.9 km actually enclosed, an eightfold difference — and the question is what
    the polygon contains.
    """
    geopandas = pytest.importorskip("geopandas", reason="geopandas reads the GeoPackage")

    for path in (NETWORK, BASIN_REACH):
        if not path.exists():
            pytest.skip(f"{paths.rel(path)} does not exist; the export stage has not run")

    basins = geopandas.read_file(NETWORK, layer="basin", engine="pyogrio")
    in_scope = basins[basins["in_scope"]][["basin_id", "label", "area_km2", "geometry"]]
    if not len(in_scope):
        pytest.skip("no basin is in scope; the delineation has not run")

    sea = geopandas.read_file(NETWORK, layer="sea_route", engine="pyogrio")
    if not len(sea):
        pytest.skip(
            "the published GeoPackage has no sea_route layer. The sea network is "
            "exported only when the sea stage has built it (rewt/stages/export.py)."
        )

    clipped = geopandas.overlay(
        sea[["link_id", "geometry"]], in_scope, how="intersection", keep_geom_type=True
    )
    clipped["sea_km"] = clipped.geometry.length / 1000
    per_basin = clipped.groupby("basin_id", dropna=False)["sea_km"].sum()

    # `dropna=False`, and it is not a nicety: 76 of the 334 in-scope basins carry no
    # label, and grouping on a null key silently drops the row. That is how the first
    # reading of this measurement reported 87 basins where there are 110 — a selector
    # that excluded a quarter of the population and returned a plausible total (D-070,
    # D-081).
    rows = {r["basin_id"]: r for r in json.loads(BASIN_REACH.read_text(encoding="utf-8"))}
    meta = in_scope.set_index("basin_id")
    return [
        {
            "basin_id": basin_id,
            "label": meta.at[basin_id, "label"] or "(no label)",
            "area_km2": float(meta.at[basin_id, "area_km2"]),
            "sea_km": float(sea_km),
            # A basin with no audit row has no network in it at all, which is a
            # stronger form of the same fault, not a reason to skip it. Four of the
            # 110 are in that state and an inner join loses them.
            "network_km": float(rows.get(basin_id, {}).get("km", 0.0)),
        }
        for basin_id, sea_km in per_basin.items()
    ]


def test_no_in_scope_basin_holds_more_sea_than_river(sea_inside_basins):
    """The threshold-free statement of the fault: a catchment that is more sea than
    river is not a catchment on any definition.

    It needs no constant, no tolerance and no judgement about where a mouth ends. It
    is also a floor rather than a full account — a basin can enclose 480 km of sea and
    still hold more river than sea, and `River Earn` does — so it is deliberately the
    weakest claim that cannot be argued with, and the companion test below carries the
    rest.

    **The network figure is the audit's own per-basin length**, which D-079 records as
    possibly summed over the naive in-scope population (`link_scope JOIN link`, which
    loses the 2,435 links living in `repair_link`). If that is corrected this set may
    change. That is a reason to look again, not to weaken the comparison.
    """
    drowned = sorted(
        (b for b in sea_inside_basins if b["sea_km"] > b["network_km"]),
        key=lambda b: b["sea_km"] - b["network_km"],
        reverse=True,
    )
    assert not drowned, (
        f"{len(drowned)} in-scope basin(s) enclose more sea network than river "
        f"network. The tidal surface is not being removed before delineation, so a "
        f"shared estuary accumulates to one sink and the firth falls inside the "
        f"catchment (PLAN.md §4.1, occurring in the topographic delineation rather "
        f"than in the component test it was written about). Their per-basin "
        f"reachability denominators are wrong:\n      "
        + "\n      ".join(
            f"{b['label']} ({b['basin_id']}): {b['sea_km']:,.1f} km of sea against "
            f"{b['network_km']:,.1f} km of river, in {b['area_km2']:,.1f} km²"
            for b in drowned
        )
    )


def test_the_sea_enclosed_by_the_basins_is_not_growing(sea_inside_basins):
    """The whole quantity, pinned to what was measured rather than to a limit.

    No sea network lies inside an in-scope basin polygon since D-120 (201.6 km after
    D-119, where routes crossed ground between the high and low water lines). The right
    answer is nearly zero, so this fails when it GROWS and not when it falls. A fall is the repair working, and the number here
    should then be lowered to whatever was achieved, so the next regression is caught
    against the improved figure and not against the old damage.

    Recorded rather than asserted because a delineation change can move it in either
    direction for good reasons: it is a tripwire on a known fault, and it says so.
    """
    total = sum(b["sea_km"] for b in sea_inside_basins)
    assert total <= ENCLOSED_SEA_KM + 0.5, (
        f"in-scope basin polygons now enclose {total:,.1f} km of the sea network, "
        f"against {ENCLOSED_SEA_KM:,.1f} km when this was measured. The delineation "
        f"has swallowed more sea than it had. If a change to the sea network or to "
        f"the delineation makes this legitimate, re-derive the figure and say in this "
        f"docstring what moved it — R-01 (OS Mean High Water as the coast) is the "
        f"change most likely to."
    )


# Rivers that share an estuary, each found by its name in the survey and a box around
# its own freshwater course, (E min, E max, N min, N max) in EPSG:27700. The boxes keep
# a name to the river meant: there are several Esks, Dons and Derwents.
SHARED_ESTUARIES = {
    "the Solway": {
        "River Nith": (250_000, 310_000, 560_000, 620_000),
        "River Annan": (300_000, 325_000, 560_000, 620_000),
        "River Esk": (325_000, 345_000, 565_000, 600_000),
        "River Eden": (330_000, 390_000, 490_000, 570_000),
    },
    "the Humber": {
        "River Trent": (380_000, 490_000, 300_000, 420_000),
        "River Aire": (380_000, 470_000, 410_000, 470_000),
        "River Don": (410_000, 470_000, 390_000, 420_000),
    },
    "the Tay": {
        "River Tay": (260_000, 320_000, 720_000, 780_000),
        "River Earn": (260_000, 320_000, 700_000, 730_000),
    },
    "the Severn": {
        "Afon Hafren": (370_000, 395_000, 205_000, 240_000),
        "Afon Gwy": (320_000, 360_000, 195_000, 250_000),
    },
    "the Thames": {
        "River Thames": (400_000, 530_000, 160_000, 200_000),
        "River Lea": (500_000, 540_000, 180_000, 230_000),
        "River Medway": (540_000, 580_000, 130_000, 175_000),
    },
}


def test_rivers_that_share_an_estuary_are_separate_basins():
    """**A shared estuary is not a shared catchment** (PLAN.md §4.1, D-080, D-120).

    The fault the sea-network tests above stopped seeing once D-119 trimmed the
    outlines: Terrain 50 gives the sea heights, the delineation took them for ground,
    and every river entering a firth drained to one sink. On the build before D-120 the
    Nith and the Annan were one basin, the Aire and the Don were one ("River Aire",
    11,873.5 km², unanchored), and the Lea and the Medway were one.

    Each river is found by name inside a box around its own course, and given the
    basin holding most of its length there. Within an estuary no two may share one. No
    threshold, and nothing that a change of granularity can pass by accident: an
    amalgam puts two named rivers in one basin, and that is all this asks.
    """
    pyogrio = pytest.importorskip("pyogrio", reason="pyogrio reads the GeoPackage")
    if not NETWORK.exists():
        pytest.skip(f"{paths.rel(NETWORK)} does not exist; the export stage has not run")
    names = sorted({n for rivers in SHARED_ESTUARIES.values() for n in rivers})
    links = pyogrio.read_dataframe(
        NETWORK, layer="link", read_geometry=False,
        columns=["name", "form", "to_node", "length_m", "basin_id"],
        where="form = 'inlandRiver' AND name IN ("
        + ", ".join(f"'{n}'" for n in names) + ")",
    )
    nodes = pyogrio.read_dataframe(
        NETWORK, layer="node", read_geometry=False,
        columns=["node_id", "easting", "northing"],
    ).set_index("node_id")
    links = links.join(nodes, on="to_node")

    shared = []
    for estuary, rivers in SHARED_ESTUARIES.items():
        basin_of = {}
        for name, (e0, e1, n0, n1) in rivers.items():
            here = links[
                (links["name"] == name)
                & links["easting"].between(e0, e1)
                & links["northing"].between(n0, n1)
            ]
            # The presence half: a river that cannot be found here is not "separate".
            assert here["length_m"].sum() > 10_000, (
                f"{name} has only {here['length_m'].sum() / 1000:,.1f} km of "
                f"inlandRiver in its box; the survey or the box has changed"
            )
            by_basin = here.groupby("basin_id")["length_m"].sum()
            assert len(by_basin), f"no link of {name} in its box has a basin"
            basin_of[name] = by_basin.idxmax()
        seen = {}
        for name, basin in basin_of.items():
            if basin in seen:
                shared.append(f"{estuary}: {seen[basin]} and {name} are both {basin}")
            seen.setdefault(basin, name)
    assert not shared, (
        "rivers that share an estuary have been delineated as one catchment. The "
        "delineation is treating tidal water as ground (D-080, D-120):\n      "
        + "\n      ".join(shared)
    )


# A main river, a box on its freshwater course in EPSG:27700, and the label the basin
# holding most of it there must carry. Before D-122 the first four read "River Swale",
# "River Cam", "River South Tyne" and "River Ivel": the label was the named river with
# the most length in the basin, and that is whichever tributary is longest. The last
# four were right before and are here so that a fix for the first four cannot quietly
# rename them (the first attempt called the Mersey "River Beal" and the Trent "River
# Humber").
MAIN_RIVERS = {
    "River Ouse": (440_000, 470_000, 440_000, 465_000),        # York
    "River Great Ouse": (540_000, 565_000, 275_000, 300_000),  # the Ely Ouse
    "River Tyne": (385_000, 420_000, 558_000, 568_000),        # Hexham to Wylam
    "River Parrett": (330_000, 350_000, 115_000, 135_000),     # Langport
    "River Mersey": (375_000, 395_000, 385_000, 395_000),      # Stockport
    "River Trent": (440_000, 480_000, 330_000, 350_000),       # Nottingham
    "Afon Gwy": (340_000, 360_000, 230_000, 245_000),          # Hereford
    "River Thames": (440_000, 520_000, 165_000, 185_000),      # Reading to Kingston
}


def test_a_basin_is_labelled_for_the_river_it_drains_by():
    """A label is for reading, and nothing is decided on it, but a reader decides on it:
    a basin called "River Cam" is not where anyone looks for the Great Ouse (D-122)."""
    pyogrio = pytest.importorskip("pyogrio", reason="pyogrio reads the GeoPackage")
    if not NETWORK.exists():
        pytest.skip(f"{paths.rel(NETWORK)} does not exist; the export stage has not run")
    links = pyogrio.read_dataframe(
        NETWORK, layer="link", read_geometry=False,
        columns=["name", "form", "to_node", "length_m", "basin_id"],
        where="form = 'inlandRiver' AND name IN ("
        + ", ".join(f"'{n}'" for n in MAIN_RIVERS) + ")",
    )
    nodes = pyogrio.read_dataframe(
        NETWORK, layer="node", read_geometry=False,
        columns=["node_id", "easting", "northing"],
    ).set_index("node_id")
    links = links.join(nodes, on="to_node")
    label = pyogrio.read_dataframe(
        NETWORK, layer="basin", read_geometry=False, columns=["basin_id", "label"],
    ).set_index("basin_id")["label"]

    wrong = []
    for name, (e0, e1, n0, n1) in MAIN_RIVERS.items():
        here = links[
            (links["name"] == name)
            & links["easting"].between(e0, e1)
            & links["northing"].between(n0, n1)
        ]
        assert here["length_m"].sum() > 10_000, (
            f"{name} has only {here['length_m'].sum() / 1000:,.1f} km of inlandRiver in "
            "its box; the survey or the box has changed"
        )
        basin = here.groupby("basin_id")["length_m"].sum().idxmax()
        if label.get(basin) != name:
            wrong.append(f"{name}: its basin {basin} is labelled {label.get(basin)!r}")
    assert not wrong, (
        "basins labelled for something other than the river they drain by "
        "(rewt/stages/basins.py `_labels`):\n      " + "\n      ".join(wrong)
    )
