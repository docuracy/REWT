"""How a basin is anchored and what it is called, on small graphs built by hand (D-122).

No database and no raster: these are the rules themselves, so a change to them fails
here before it moves 339 basin identifiers or renames the Tyne in a build.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from rewt import graph
from rewt.stages import basins as stage


def _graph(edges: list[tuple[str, str, float, str]]) -> graph.Graph:
    """(from, to, length_m, form) rows, all flowing downstream, link id = edge id."""
    nodes = sorted({n for e in edges for n in e[:2]})
    index = {n: i for i, n in enumerate(nodes)}
    ids = np.asarray([f"e{i}" for i in range(len(edges))], dtype=object)
    return graph.Graph(
        edge_ids=ids,
        link_ids=ids.copy(),
        u=np.asarray([index[e[0]] for e in edges], dtype=np.int64),
        v=np.asarray([index[e[1]] for e in edges], dtype=np.int64),
        length=np.asarray([e[2] for e in edges], dtype=float),
        form=np.asarray([e[3] for e in edges], dtype=object),
        mode=np.asarray(["downstream"] * len(edges), dtype=object),
        nodes=np.asarray(nodes, dtype=object),
        node_index=index,
    )


def _placed(rows: list[tuple[str, int, str | None, str]]) -> pd.DataFrame:
    """(node_id, raster_id, placed_by, terminus) rows, as `place_off_the_ground` leaves
    them."""
    frame = pd.DataFrame(rows, columns=["node_id", "raster_id", "placed_by", "terminus"])
    frame["easting"] = 0.0
    frame["northing"] = 0.0
    return frame


def test_length_above_counts_everything_upstream_once_on_a_tree():
    g = _graph([
        ("a", "c", 100.0, "inlandRiver"),
        ("b", "c", 50.0, "inlandRiver"),
        ("c", "d", 10.0, "inlandRiver"),
    ])
    above = dict(zip(g.nodes, g.length_above()))
    assert above == {"a": 0.0, "b": 0.0, "c": 150.0, "d": 160.0}
    # And it agrees with the exact traversal wherever the network does not braid.
    exact = g.upstream_length(np.arange(g.n_nodes))
    assert np.allclose(g.length_above(), exact)


def test_length_above_survives_a_cycle():
    """Tidal water and two-way canals make cycles; a cycle must not stop the sum."""
    g = _graph([
        ("a", "b", 10.0, "inlandRiver"),
        ("b", "c", 5.0, "tidalRiver"),
        ("c", "b", 5.0, "tidalRiver"),
        ("c", "d", 1.0, "tidalRiver"),
    ])
    above = dict(zip(g.nodes, g.length_above()))
    assert above["d"] == 21.0
    assert above["b"] == above["c"] == 20.0


# A basin (raster 1) whose river ends at a sink with no tidal reach, a basin (2) with a
# tidal terminus and a coastal sink as well, and a basin (3) whose river ends inland.
OUTLET_EDGES = [
    ("brit_up", "brit_mouth", 1000.0, "inlandRiver"),
    ("tyne_up", "tyne_mouth", 5000.0, "tidalRiver"),
    ("burn_up", "burn_end", 200.0, "inlandRiver"),
    ("hole_up", "hole_end", 300.0, "inlandRiver"),
]
OUTLET_NODES = [
    ("brit_up", 1, "ground", "inland"), ("brit_mouth", 1, "ground", "inland"),
    ("tyne_up", 2, "ground", "inland"), ("tyne_mouth", 2, "network", "tidal"),
    ("burn_up", 2, "ground", "inland"), ("burn_end", 2, "ground", "inland"),
    ("hole_up", 3, "ground", "inland"), ("hole_end", 3, "ground", "inland"),
]


def test_a_network_ending_on_the_high_water_line_anchors_its_basin():
    g = _graph(OUTLET_EDGES)
    coast = pd.Series({"brit_mouth": 0.1, "burn_end": 2.0, "hole_end": 4_500.0})
    out = stage._outlets(_placed(OUTLET_NODES), g, coast, 100.0).set_index("raster_id")
    assert out.at[1, "outlet_node"] == "brit_mouth"
    # A tidal terminus still wins where there is one: no anchored basin moves.
    assert out.at[2, "outlet_node"] == "tyne_mouth"
    # A river ending 4.5 km inland is not given an outlet (D-013).
    assert 3 not in out.index


def test_without_the_coast_the_old_two_kinds_are_all_there_is():
    g = _graph(OUTLET_EDGES)
    out = stage._outlets(_placed(OUTLET_NODES), g).set_index("raster_id")
    assert set(out.index) == {2}


def test_a_basin_is_named_for_its_main_river_and_not_its_longest_tributary():
    """The Tyne read "River South Tyne": the tributary is longer than the main river
    is on ground, so a rule on length alone names the tributary."""
    g = _graph([
        ("st_head", "st_mid", 40_000.0, "inlandRiver"),
        ("st_mid", "confluence", 30_000.0, "inlandRiver"),
        ("nt_head", "confluence", 50_000.0, "inlandRiver"),
        ("confluence", "tidal_limit", 25_000.0, "inlandRiver"),
        ("tidal_limit", "mouth", 20_000.0, "tidalRiver"),
        ("canal_a", "confluence", 90_000.0, "canal"),
    ])
    names = pd.Series({
        "e0": "River South Tyne", "e1": "River South Tyne", "e2": "River North Tyne",
        "e3": "River Tyne", "e4": "River Tyne", "e5": "A Very Long Canal",
    })
    nodes = _placed([
        (n, 7, "ground", "inland")
        for n in ("st_head", "st_mid", "nt_head", "confluence", "tidal_limit", "canal_a")
    ] + [("mouth", 7, "network", "tidal")])
    assert stage._labels(nodes, g, 0.5, names) == {7: "River Tyne"}


def test_shared_tidal_water_does_not_name_a_basin():
    """Tidal water goes to the largest basin reaching it, so the Trent's basin holds
    the Humber. Counting it named the Trent "River Humber"."""
    g = _graph([
        ("trent_up", "trent_low", 30_000.0, "inlandRiver"),
        ("trent_low", "falls", 10_000.0, "tidalRiver"),
        ("falls", "spurn", 60_000.0, "tidalRiver"),
    ])
    names = pd.Series({"e0": "River Trent", "e1": "River Trent", "e2": "River Humber"})
    nodes = _placed([
        ("trent_up", 4, "ground", "inland"), ("trent_low", 4, "ground", "inland"),
        ("falls", 4, "network", "tidal"), ("spurn", 4, "network", "tidal"),
    ])
    assert stage._labels(nodes, g, 0.5, names) == {4: "River Trent"}
