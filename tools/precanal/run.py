#!/usr/bin/env python3
"""A first run at the network before the canals (D-114). Reads the database, builds nothing.

    .venv/bin/python tools/precanal/run.py

Marks each canal-form or canal-named waterway by rule, takes out those marked `cut`,
rejoins severed water over short level gaps, and measures what then has no connection to
an outlet. **Direction is ignored throughout**: it is to be derived afterwards, so the
question here is only whether a connection exists.

Writes to data/interim/precanal/. These are rule verdicts and never a person's: a
waterway a person has judged goes in `data/curated/waterways.csv` (columns name, made,
reason, evidence, author, dated), which overrides the rule.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rewt import config, db  # noqa: E402

OUT = ROOT / "data" / "interim" / "precanal"
JUDGED = ROOT / "data" / "curated" / "waterways.csv"

# The basins the yardstick leaves out (INLAND.md), read rather than copied: this held
# the two estuary amalgams by id, and D-120 emptied the list in conf/params.yml.
_NOT_COUNTED = tuple(config.param("inland.excluded_basins"))

_EDGES = """
SELECT e.edge_id, e.link_id, e.from_node, e.to_node, e.length_m, e.form, e.origin,
       coalesce(l.name, '') AS name, ST_AsWKB(l.geom) AS wkb,
       coalesce(s.in_scope, false) AS in_scope, s.basin_id,
       coalesce(r.reaches_tidal, false) AS tidal,
       coalesce(z.reaches_sea, false) AS sea
FROM edge e
JOIN (SELECT link_id, name, geom FROM link
      UNION ALL SELECT link_id, name, geom FROM repair_link) l USING (link_id)
LEFT JOIN link_scope s USING (link_id)
LEFT JOIN link_reach r USING (link_id)
LEFT JOIN link_sea_reach z USING (link_id)
ORDER BY e.edge_id
"""

_NODES = """
SELECT n.node_id, n.easting, n.northing, h.elevation_m
FROM (SELECT node_id, easting, northing FROM node
      UNION SELECT node_id, easting, northing FROM repair_node) n
LEFT JOIN node_elevation h USING (node_id)
"""

_ALONE = "removing it cuts off under 1 km of other water"

NATURAL = r"(?:Brook|Beck|Burn|Water|Gill|Stream|brook)$|^(?:River|Afon|Nant) "


class Network:
    def __init__(self) -> None:
        with db.session(read_only=True) as con:
            self.e = con.execute(_EDGES).df()
            nodes = con.execute(_NODES).df().drop_duplicates("node_id")
            seeds = [r[0] for r in con.execute("SELECT node_id FROM seed").fetchall()]
            self.structure = con.execute(
                "SELECT kind, easting, northing FROM structure "
                "WHERE kind IN ('aqueducts', 'tunnel_portals')").df()
        ids = pd.Index(nodes["node_id"])
        self.xy = nodes[["easting", "northing"]].to_numpy(float)
        self.z = nodes["elevation_m"].to_numpy(float)
        self.u = ids.get_indexer(self.e["from_node"])
        self.v = ids.get_indexer(self.e["to_node"])
        assert (self.u >= 0).all() and (self.v >= 0).all(), "an edge names a node not held"
        self.n = len(ids)
        self.length = self.e["length_m"].to_numpy(float)
        self.counted = (self.e["in_scope"] & ~self.e["basin_id"].isin(_NOT_COUNTED)).to_numpy()
        self.lines = shapely.from_wkb([bytes(w) for w in self.e["wkb"]])

        # Outlets: tidal seeds, and the ends of water that reaches only the sea layer.
        leaving = np.zeros(self.n, bool)
        leaving[self.u] = True
        coastal = self.v[(self.e["sea"] & ~self.e["tidal"]).to_numpy()]
        self.outlets = np.union1d(ids.get_indexer(seeds), coastal[~leaving[coastal]])

    def pieces(self, alive: np.ndarray, joins=()) -> np.ndarray:
        """The connected piece of every node, direction ignored."""
        i = np.flatnonzero(alive)
        a = np.concatenate([self.u[i], np.array([j[0] for j in joins], int)])
        b = np.concatenate([self.v[i], np.array([j[1] for j in joins], int)])
        graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(self.n, self.n))
        return connected_components(graph, directed=False)[1]

    def connected(self, alive: np.ndarray, joins=()) -> np.ndarray:
        """Per edge: alive, and in a piece holding an outlet."""
        piece = self.pieces(alive, joins)
        good = np.zeros(piece.max() + 1, bool)
        good[piece[self.outlets]] = True
        return alive & good[piece[self.u]]

    def km(self, mask: np.ndarray) -> float:
        return float(self.length[mask & self.counted].sum()) / 1000.0


def waterways(net: Network) -> pd.DataFrame:
    """The canal set as named waterways; unnamed lengths by connected run."""
    e = net.e
    in_set = (((e["form"] == "canal") | e["name"].str.contains("Canal"))
              & (e["origin"] != "connector")).to_numpy()
    unnamed = in_set & (e["name"] == "").to_numpy()
    run = pd.Series(net.pieces(unnamed)[net.u], index=e.index)
    # Named for its first link id, which survives a rebuild where a piece number would not.
    first = e["link_id"][unnamed].groupby(run[unnamed]).min()
    key = np.where(unnamed, "unnamed " + run.map(first).fillna("").astype(str), e["name"])
    key = np.where(in_set, key, "")
    return pd.Series(key, index=e.index, name="waterway")


def classify(net: Network, key: pd.Series) -> pd.DataFrame:
    structures = shapely.STRtree(shapely.points(
        net.structure["easting"].to_numpy(float), net.structure["northing"].to_numpy(float)))
    everything = np.ones(len(net.e), bool)
    before = net.connected(everything)
    judged = {}
    if JUDGED.exists():
        with JUDGED.open(encoding="utf-8") as fh:
            judged = {r["name"]: r for r in csv.DictReader(fh)}

    rows = []
    for name, mask in key.groupby(key).groups.items():
        if not name:
            continue
        m = np.zeros(len(net.e), bool)
        m[mask] = True
        cut_off = net.km(before & ~m & (key == "").to_numpy() & ~net.connected(~m))
        on_line = structures.query(net.lines[m], predicate="dwithin", distance=20)[1]
        built = len(np.unique(on_line))
        plain = "" if name.startswith("unnamed ") else name
        series = pd.Series([plain])

        if name in judged:
            made, why = judged[name]["made"], "judged: " + judged[name]["author"]
        elif plain.startswith(("River ", "Afon ")) or "Navigation" in plain:
            made, why = "adapted", "named as a river or a navigation"
        elif "Canal" not in plain and plain and series.str.contains(NATURAL)[0]:
            made, why = "river", "a natural name on canal form"
        elif "Aqueduct" in plain or plain == "New River":
            made, why = "cut", "named as an aqueduct"
        elif plain and "Canal" not in plain:
            made, why = "undetermined-drainage", "a drain or channel; not judged in this pass"
        elif built:
            made, why = "cut", f"{built} recorded aqueduct(s) or tunnel mouth(s) on it"
        elif cut_off < 1.0:
            made, why = "cut", _ALONE
        else:
            made, why = "undetermined", "other water depends on it"
        rows.append((name, made, why, round(net.length[m].sum() / 1000, 1),
                     round(cut_off, 1), built,
                     int(net.xy[net.u[mask[0]]][0]), int(net.xy[net.u[mask[0]]][1])))
    return pd.DataFrame(rows, columns=["waterway", "made", "why", "km", "cuts_off_km",
                                       "structures", "easting", "northing"]
                        ).sort_values(["cuts_off_km", "km"], ascending=False)


def rejoin(net: Network, alive: np.ndarray, removed: np.ndarray, within: float,
           rise: float | None) -> list[tuple]:
    """Join severed water to connected water close by. From a node where a removed
    channel was, to the nearest connected node within `within` metres that is not more
    than `rise` metres higher (None: heights not consulted). Repeats, since a join can
    bring the next piece within reach."""
    was_cut = np.zeros(net.n, bool)
    was_cut[net.u[removed]] = was_cut[net.v[removed]] = True
    live_node = np.zeros(net.n, bool)
    live_node[net.u[alive]] = live_node[net.v[alive]] = True
    points = shapely.points(net.xy)
    joins: list[tuple] = []
    while True:
        piece = net.pieces(alive, joins)
        good = np.zeros(piece.max() + 1, bool)
        good[piece[net.outlets]] = True
        targets = np.flatnonzero(live_node & good[piece])
        sources = np.flatnonzero(live_node & ~good[piece] & was_cut)
        if not len(sources):
            return joins
        tree = shapely.STRtree(points[targets])
        si, ti = tree.query(points[sources], predicate="dwithin", distance=within)
        best: dict[int, tuple] = {}
        for s, t in zip(sources[si], targets[ti]):
            if rise is not None and not net.z[t] <= net.z[s] + rise:
                continue            # a missing height refuses too
            d = float(np.hypot(*(net.xy[s] - net.xy[t])))
            p = piece[s]
            if p not in best or d < best[p][0]:
                best[p] = (d, int(s), int(t))
        if not best:
            return joins
        joins += [(s, t, d) for d, s, t in sorted(best.values())]


def together(net: Network, key: pd.Series, table: pd.DataFrame) -> None:
    """The one-at-a-time test misses two channels that stand in for each other. So take
    every cut out at once, and put back singly each one marked only by that test: where
    that reconnects 1 km or more, a person must judge it."""
    cuts = key.isin(table.loc[table["made"] == "cut", "waterway"]).to_numpy()
    other = (key == "").to_numpy() & (net.e["origin"] != "connector").to_numpy()
    without = net.km(other & net.connected(~cuts))
    for i in table.index[table["why"] == _ALONE]:
        back = (key == table.at[i, "waterway"]).to_numpy()
        gain = net.km(other & net.connected(~cuts | back)) - without
        if gain >= 1.0:
            table.loc[i, ["made", "why", "cuts_off_km"]] = [
                "undetermined", "needed once other cuts are out", round(gain, 1)]


def if_cut(net: Network, key: pd.Series, table: pd.DataFrame, within: float,
           rise: float) -> pd.Series:
    """For each waterway awaiting a person: how much more water stays unconnected if the
    answer is `cut`, on top of the rule cuts and after the same joins."""
    other = (key == "").to_numpy() & (net.e["origin"] != "connector").to_numpy()
    rules = set(table.loc[table["made"] == "cut", "waterway"])

    def unconnected(names: set) -> float:
        alive, removed = without(net, key, names)
        joins = rejoin(net, alive, removed, within, rise)
        return net.km(other & alive & ~net.connected(alive, joins))

    base = unconnected(rules)
    return pd.Series({w: round(unconnected(rules | {w}) - base, 1)
                      for w in table.loc[table["made"] == "undetermined", "waterway"]})


def without(net: Network, key: pd.Series, names: set) -> tuple[np.ndarray, np.ndarray]:
    """(alive, removed) with these waterways out. A connector the build made onto a
    removed channel goes with it."""
    removed = key.isin(names).to_numpy()
    on_cut = np.zeros(net.n, bool)
    on_cut[net.u[removed]] = on_cut[net.v[removed]] = True
    connector = (net.e["origin"] == "connector").to_numpy()
    return ~(removed | (connector & (on_cut[net.u] | on_cut[net.v]))), removed


def left_behind(net: Network, key: pd.Series, alive: np.ndarray, joins: list,
                other: np.ndarray) -> pd.Series:
    """For each removed waterway, the water still unconnected that touched it. A piece
    touching several is counted against each, so the column does not sum."""
    piece = net.pieces(alive, joins)
    lost = other & alive & ~net.connected(alive, joins) & net.connected(np.ones(len(net.e), bool))
    size = np.bincount(piece[net.u[lost]], weights=net.length[lost] * net.counted[lost],
                       minlength=piece.max() + 1) / 1000.0
    here = ~alive & (key != "").to_numpy()
    touched = pd.DataFrame({
        "waterway": np.concatenate([key[here], key[here]]),
        "piece": np.concatenate([piece[net.u[here]], piece[net.v[here]]]),
    }).drop_duplicates()
    touched["km"] = size[touched["piece"]]
    return touched.groupby("waterway")["km"].sum()


def main() -> None:
    net = Network()
    key = waterways(net)
    table = classify(net, key)
    together(net, key, table)
    table = table.sort_values(["cuts_off_km", "km"], ascending=False)
    within = float(config.param("precanal.join_within_m"))
    rise = float(config.param("precanal.join_rise_m"))

    other = (key == "").to_numpy() & (net.e["origin"] != "connector").to_numpy()
    connector = (net.e["origin"] == "connector").to_numpy()
    everything = np.ones(len(net.e), bool)
    print(f"today: {net.km(other & ~net.connected(everything)):,.0f} km of other water "
          f"has no connection to an outlet, direction ignored")
    summary = table.groupby("made").agg(waterways=("km", "size"), km=("km", "sum"))
    print("\n" + summary.round(0).to_string())

    for label, out_classes in (("rule and judged cuts out", {"cut"}),
                               ("undetermined canals out too", {"cut", "undetermined"})):
        alive, removed = without(
            net, key, set(table.loc[table["made"].isin(out_classes), "waterway"]))
        print(f"\n{label}: {net.km(removed):,.0f} km removed")
        print(f"  not rejoined: {net.km(other & alive & ~net.connected(alive)):,.0f} km "
              f"unconnected")
        for w, r in ((within / 2, rise), (within, rise), (within, None), (within * 3, rise)):
            joins = rejoin(net, alive, removed, w, r)
            print(f"  joins to {w:,.0f} m, {'any height' if r is None else f'rise <= {r} m'}: "
                  f"{net.km(other & alive & ~net.connected(alive, joins)):,.0f} km "
                  f"unconnected, {len(joins)} joins")

    # The chosen run, written out to be looked at.
    alive, removed = without(net, key, set(table.loc[table["made"] == "cut", "waterway"]))
    joins = rejoin(net, alive, removed, within, rise)

    table["left_unconnected_km"] = table["waterway"].map(
        left_behind(net, key, alive, joins, other)).round(1)
    print("\nremoved waterways with the most water still unconnected beside them:")
    print(table[table["made"] == "cut"].nlargest(15, "left_unconnected_km")[
        ["waterway", "why", "left_unconnected_km", "easting", "northing"]].to_string(index=False))

    table["unconnected_if_cut_km"] = table["waterway"].map(
        if_cut(net, key, table, within, rise))

    OUT.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT / "waterways.csv", index=False)
    pd.DataFrame(
        [(int(net.xy[s][0]), int(net.xy[s][1]), int(net.xy[t][0]), int(net.xy[t][1]),
          round(d), round(float(net.z[s] - net.z[t]), 2)) for s, t, d in joins],
        columns=["from_e", "from_n", "to_e", "to_n", "metres", "fall_m"],
    ).to_csv(OUT / "joins.csv", index=False)

    ask = table[table["made"] == "undetermined"]
    print(f"\nfor a person: {len(ask)} waterways, {(ask['cuts_off_km'] >= 5).sum()} of "
          f"them with 5 km or more of other water depending on them")
    ask = table[table["made"] == "undetermined"]
    print(ask.head(28)[["waterway", "km", "cuts_off_km", "unconnected_if_cut_km",
                        "easting", "northing"]]
          .to_string(index=False))


if __name__ == "__main__":
    main()
