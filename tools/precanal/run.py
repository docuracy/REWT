#!/usr/bin/env python3
"""The network before the canals (D-114, D-121). Reads the database, builds nothing.

    .venv/bin/python tools/precanal/run.py              # both modes, if the restricted set is here
    .venv/bin/python tools/precanal/run.py --open       # open evidence only
    .venv/bin/python tools/precanal/run.py --traces DIR # a directory of tracer logs
    .venv/bin/python tools/precanal/run.py --fetch      # git fetch origin traces first

Marks each edge of every canal-form or canal-named waterway `cut`, `earlier` (made
before `precanal.built_before`, so kept, D-123), `adapted`, `replaced`, `river`,
`undetermined` or `undetermined-drainage`, from the evidence and
recording for every verdict the evidence that decided it. Where the evidence differs
along a waterway the verdict does too, so a waterway that is part river and part cut is
reported as stretches. Then takes out what is `cut`, rejoins severed water over short
level gaps, adds the courses people have traced in the tracer, and measures what has no
connection to an outlet. **Direction is ignored throughout.**

**Two modes.** `open` decides from open evidence only: OS names and form, the Canal &
River Trust's structures, the topology, OpenHistoricalMap's CC0 and CC BY (NLS) ways
and the public-domain gazetteers. `full` adds the restricted set's waterways (D-117), whose
derivatives may not be published. The tracer's canal list is made from `full` and lives
in `docs/trace/tasks/restricted/` (D-123). Every output goes to `data/interim/precanal/<mode>/`.

These are rule verdicts and never a person's. A waterway a person has judged goes in
`tools/precanal/waterways.csv` (columns name, made, reason, evidence, author, dated),
which overrides the rule. A tracer skip saying a canal was a stream's channel is
reported as a suggestion, not applied.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rewt import config, db  # noqa: E402

import evidence as EV  # noqa: E402
import traces as TR  # noqa: E402

OUT = ROOT / "data" / "interim" / "precanal"
JUDGED = ROOT / "tools" / "precanal" / "waterways.csv"
JOINS = ROOT / "tools" / "precanal" / "joins.csv"
JOINS_RULE = ROOT / "tools" / "precanal" / "joins-isolated.csv"      # D-128
OUTLETS_RULE = ROOT / "tools" / "precanal" / "outlets-isolated.csv"   # D-128
EXPORTS = OUT / "traces"
MODES = ("open", "full")

# The basins the yardstick leaves out (INLAND.md), read rather than copied: this held
# the two estuary amalgams by id, and D-120 emptied the list in conf/params.yml.
_NOT_COUNTED = tuple(config.param("inland.excluded_basins"))

_EDGES = """
SELECT e.edge_id, e.link_id, e.from_node, e.to_node, e.length_m, e.form, e.origin, e.mode,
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
ORDER BY n.node_id
"""

_ALONE = "removing it cuts off under 1 km of other water"

# Named for what only a made channel has, though OS may draw it as river (D-124).
MADE_NAMES = r"(?:Tunnels?|Feeder)$"
NATURAL = r"(?:Brook|Beck|Burn|Water|Gill|Stream|brook)$|^(?:River|Afon|Nant) "

# Which deciding evidence each verdict may rest on, and whether it may leave data/.
RESTRICTED = {"restricted_set"}


class Network:
    def __init__(self, frames: dict | None = None) -> None:
        """From the database, read-only and briefly; or, for tests, from frames: `edges`
        (the _EDGES columns, with `wkb` or `geometry`), `nodes`, `seeds`, `structure`."""
        self.from_db = frames is None
        if frames is None:
            with db.session(read_only=True) as con:
                self.e = con.execute(_EDGES).df()
                nodes = con.execute(_NODES).df().drop_duplicates("node_id")
                seeds = [r[0] for r in con.execute("SELECT node_id FROM seed").fetchall()]
                self.structure = con.execute(
                    "SELECT kind, easting, northing FROM structure "
                    "WHERE kind IN ('aqueducts', 'tunnel_portals')").df()
            self.lines = shapely.from_wkb([bytes(w) for w in self.e["wkb"]])
        else:
            self.e = frames["edges"].reset_index(drop=True)
            nodes, seeds = frames["nodes"], frames["seeds"]
            self.structure = frames.get("structure", pd.DataFrame(
                {"kind": [], "easting": [], "northing": []}))
            self.lines = np.asarray(self.e["geometry"], dtype=object)
        ids = pd.Index(nodes["node_id"])
        self.node_id = ids
        self.xy = nodes[["easting", "northing"]].to_numpy(float)
        self.z = nodes["elevation_m"].to_numpy(float)
        self.u = ids.get_indexer(self.e["from_node"])
        self.v = ids.get_indexer(self.e["to_node"])
        assert (self.u >= 0).all() and (self.v >= 0).all(), "an edge names a node not held"
        self.n = len(ids)
        self.length = self.e["length_m"].to_numpy(float)
        self.counted = (self.e["in_scope"] & ~self.e["basin_id"].isin(_NOT_COUNTED)).to_numpy()

        # Outlets: tidal seeds, and the ends of water that reaches only the sea layer.
        leaving = np.zeros(self.n, bool)
        leaving[self.u] = True
        coastal = self.v[(self.e["sea"] & ~self.e["tidal"]).to_numpy()]
        self.outlets = np.union1d(ids.get_indexer(seeds), coastal[~leaving[coastal]])
        if frames is None and OUTLETS_RULE.exists():
            # Ends within the coast rule's reach (sea.max_coast_m) that the held sea stage never
            # made outlets (D-128): found by the isolated-water analysis, kept as a list.
            with OUTLETS_RULE.open(encoding="utf-8") as fh:
                extra = []
                for r in csv.DictReader(fh):
                    d = np.hypot(*(self.xy - (float(r["e"]), float(r["n"]))).T)
                    assert d.min() <= 5, "outlets-isolated.csv: no node within 5 m"
                    extra.append(int(np.argmin(d)))
            self.outlets = np.union1d(self.outlets, extra)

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

    def other(self, key: pd.Series) -> np.ndarray:
        """Water outside the canal set, less the build's connectors."""
        return (key == "").to_numpy() & (self.e["origin"] != "connector").to_numpy()


def waterways(net: Network) -> pd.Series:
    """The canal set as named waterways; unnamed lengths by connected run."""
    e = net.e
    in_set = (((e["form"] == "canal") | e["name"].str.contains("Canal")
               | e["name"].str.contains(MADE_NAMES, regex=True))
              & (e["origin"] != "connector")).to_numpy()
    unnamed = in_set & (e["name"] == "").to_numpy()
    run = pd.Series(net.pieces(unnamed)[net.u], index=e.index)
    # Named for its first link id, which survives a rebuild where a piece number would not.
    first = e["link_id"][unnamed].groupby(run[unnamed]).min()
    key = np.where(unnamed, "unnamed " + run.map(first).fillna("").astype(str), e["name"])
    key = np.where(in_set, key, "")
    return pd.Series(key, index=e.index, name="waterway")


def name_rule(plain: str) -> tuple[str, str, str] | None:
    """What a waterway's name alone says. `name` binds above every other source.

    A navigation's name does not settle anything: a navigation is river and cut, and on
    canal form OS draws the cuts. Where the restricted set speaks on canal-form edges named as a
    navigation, it calls 96% of their length canal (D-121). So `name-navigation` leaves
    the edge undetermined, and any finer evidence decides first."""
    if plain.startswith(("River ", "Afon ")):
        return "adapted", "name", "named as a river"
    if "Navigation" in plain:
        return ("undetermined", "name-navigation",
                "named as a navigation, which holds both river and cut")
    if "Canal" not in plain and plain and re.search(NATURAL, plain):
        return "river", "name", "a natural name on canal form"
    if "Aqueduct" in plain or plain == "New River":
        return "cut", "name", "named as an aqueduct"
    if "Canal" not in plain and re.search(MADE_NAMES, plain):
        return "cut", "name", "named as a canal tunnel or feeder"
    if plain and "Canal" not in plain:
        return "undetermined-drainage", "name", "a drain or channel; not judged in this pass"
    return None


def stats(net: Network, key: pd.Series) -> pd.DataFrame:
    """Per waterway, whatever the mode: what removing it alone cuts off, the structures
    on it, and a place. Per edge: whether a structure is on that edge."""
    structures = shapely.STRtree(shapely.points(
        net.structure["easting"].to_numpy(float), net.structure["northing"].to_numpy(float)))
    before = net.connected(np.ones(len(net.e), bool))
    rows = []
    for name, mask in key.groupby(key).groups.items():
        if not name:
            continue
        m = np.zeros(len(net.e), bool)
        m[mask] = True
        cut_off = net.km(before & ~m & (key == "").to_numpy() & ~net.connected(~m))
        built = len(np.unique(structures.query(net.lines[m], predicate="dwithin",
                                               distance=20)[1]))
        rows.append((name, round(net.length[m].sum() / 1000, 1), round(cut_off, 1), built,
                     int(net.xy[net.u[mask[0]]][0]), int(net.xy[net.u[mask[0]]][1])))
    return pd.DataFrame(rows, columns=["waterway", "km", "cuts_off_km", "structures",
                                       "easting", "northing"]).set_index("waterway")


def edge_structures(net: Network, key: pd.Series) -> np.ndarray:
    tree = shapely.STRtree(shapely.points(
        net.structure["easting"].to_numpy(float), net.structure["northing"].to_numpy(float)))
    cs = np.flatnonzero((key != "").to_numpy())
    on = np.zeros(len(net.e), bool)
    on[cs[np.unique(tree.query(net.lines[cs], predicate="dwithin", distance=20)[0])]] = True
    return on


def gather(net: Network, key: pd.Series, mode: str) -> pd.DataFrame:
    """The evidence per canal-set edge for this mode, indexed by edge."""
    cs = np.flatnonzero((key != "").to_numpy())
    if mode == "full":
        ev = EV.restricted_set_evidence(
            net.lines[cs], list(key.iloc[cs]), net.lines,
            within=float(config.param("precanal.restricted_set_within_m")),
            lost_share=float(config.param("precanal.lost_share")),
            lost_within=float(config.param("precanal.replaced_within_m")))
    else:
        ev = pd.DataFrame({"sat_verdict": "", "sat_opened": np.nan}, index=range(len(cs)))
    ev = ev.join(EV.ohm_dates(net.lines[cs], open_only=(mode == "open")))
    ev.index = cs
    return ev


_RESTRICTED_SET = {
    "canal": ("cut", "on a line the restricted set records as a canal"),
    "river": ("adapted", "on a line the restricted set records as a river navigation"),
    "converted": ("adapted", "a river course the restricted set records as converted to a canal"),
    "replaced": ("replaced", "a canal the restricted set records as bypassing a river course, now lost, "
                             "beside it"),
    "conflict": ("undetermined", "the restricted set records both a river navigation and a canal here"),
}


def decide(net: Network, key: pd.Series, mode: str, st: pd.DataFrame,
           on_edge: np.ndarray, ev: pd.DataFrame | None = None,
           release: bool = False) -> pd.DataFrame:
    """A verdict per canal-set edge, the evidence that decided it, and a date where one
    is known (D-116). Indexed by edge. With `release` (open mode only), what open evidence
    leaves undetermined gets the release default (`open_default`) before dates are filled,
    so the default is dated and tested against `precanal.built_before` like any other."""
    assert mode in MODES
    ev = gather(net, key, mode) if ev is None else ev
    judged = {}
    if JUDGED.exists():
        with JUDGED.open(encoding="utf-8") as fh:
            judged = {r["name"]: r for r in csv.DictReader(fh)}
    gaz = EV.gazetteer_dates().set_index("waterway")

    # A canal-named link that OS draws as river, with no canal at either end, is a stream
    # that took the canal's name (D-124).
    cs = ev.index.to_numpy()
    touching = np.bincount(np.concatenate([net.u[cs], net.v[cs]]), minlength=net.n)
    alone = ((net.e["form"] != "canal").to_numpy() & (touching[net.u] == 1)
             & (touching[net.v] == 1))

    rows = []
    for i in ev.index:
        w = key.iat[i]
        plain = "" if w.startswith("unnamed ") else w
        nm = name_rule(plain)
        sat = ev.at[i, "sat_verdict"] if mode == "full" else ""
        if w in judged:
            made, by, why = judged[w]["made"], "judged", "judged: " + judged[w]["author"]
        elif nm and nm[1] == "name":
            made, by, why = nm
        elif on_edge[i]:
            made, by, why = ("cut", "structure",
                             "a recorded aqueduct or tunnel mouth on this stretch")
        elif alone[i]:
            made, by, why = ("river", "form",
                             "drawn as a river, with no canal joining either end")
        elif sat:
            made, why = _RESTRICTED_SET[sat]
            by = "restricted_set"
        elif nm:
            made, by, why = nm
        elif st.at[w, "structures"]:
            made, by, why = ("cut", "structure-waterway",
                             f"{st.at[w, 'structures']} recorded aqueduct(s) or tunnel mouth(s) "
                             f"on this waterway, none on this stretch")
        elif st.at[w, "cuts_off_km"] < 1.0:
            made, by, why = "cut", "topology", _ALONE
        else:
            made, by, why = ("undetermined", "none",
                             "other water depends on it, and no evidence here settles it")
        rows.append((i, w, made, by, why))
    v = pd.DataFrame(rows, columns=["edge", "waterway", "made", "decided_by", "why"]
                     ).set_index("edge")
    together(net, key, v)
    if release:
        assert mode == "open", "the release default is for open mode"
        v = open_default(net, v)

    # Dates, for what was made (D-116): the restricted set, then OHM, then the gazetteers.
    v["opened"], v["opened_source"] = np.nan, ""
    built = v["made"].isin(["cut", "replaced"])
    for col, src in (("sat_opened", "the restricted set (restricted, D-117)"), ("ohm_opened", None)):
        if col not in ev:
            continue
        fill = built & v["opened"].isna() & ev[col].notna()
        v.loc[fill, "opened"] = ev.loc[fill[fill].index, col]
        v.loc[fill, "opened_source"] = src or ("OpenHistoricalMap, " + ev.loc[fill[fill].index,
                                                                            "ohm_licence"])
    g = v["waterway"].map(gaz["gaz_opened"]) if len(gaz) else pd.Series(np.nan, index=v.index)
    fill = built & v["opened"].isna() & g.notna()
    v.loc[fill, "opened"] = g[fill]
    v.loc[fill, "opened_source"] = v.loc[fill, "waterway"].map(gaz["gaz_opened_source"])
    v["act"] = v["waterway"].map(gaz["act"]) if len(gaz) else np.nan
    v["act_source"] = v["waterway"].map(gaz["act_source"]).fillna("") if len(gaz) else ""
    v.loc[~built, ["act"]] = np.nan
    v.loc[~built, "act_source"] = ""
    # What was made before the target date stays in the network (D-123). The year is kept,
    # so that later works can be switched in by date.
    before = int(config.param("precanal.built_before"))
    early = built & (v["opened"] < before)
    v.loc[early, "why"] = [f"opened {int(y)}, before {before}" for y in v.loc[early, "opened"]]
    v.loc[early, ["made", "decided_by"]] = ["earlier", "date"]
    v["restricted"] = v["decided_by"].isin(RESTRICTED) | v["opened_source"].str.startswith(
        ("the restricted set", "OpenHistoricalMap, CC BY-SA"))
    if mode == "open":
        assert not v["restricted"].any(), "open mode used restricted evidence"
    return v


def together(net: Network, key: pd.Series, v: pd.DataFrame) -> None:
    """The one-at-a-time test misses two channels that stand in for each other. So take
    every cut out at once, and put back singly each waterway's edges marked only by that
    test: where that reconnects 1 km or more, a person must judge it."""
    cuts = np.zeros(len(net.e), bool)
    cuts[v.index[v["made"] == "cut"]] = True
    other = net.other(key)
    without_ = net.km(other & net.connected(~cuts))
    alone = v[v["decided_by"] == "topology"]
    for w, idx in alone.groupby("waterway").groups.items():
        back = np.zeros(len(net.e), bool)
        back[idx] = True
        gain = net.km(other & net.connected(~cuts | back)) - without_
        if gain >= 1.0:
            v.loc[idx, ["made", "decided_by", "why"]] = [
                "undetermined", "together", f"needed once other cuts are out ({gain:.1f} km)"]


def stretches(net: Network, key: pd.Series, v: pd.DataFrame) -> pd.DataFrame:
    """Runs of connected edges of one waterway sharing a verdict and its evidence. Named
    for the lowest link id in the run, which survives a rebuild."""
    grp = pd.factorize(v["waterway"] + "\x00" + v["made"] + "\x00" + v["decided_by"]
                       + "\x00" + v["why"])[0]
    a = pd.factorize(pd.MultiIndex.from_arrays([
        np.concatenate([grp, grp]), np.concatenate([net.u[v.index], net.v[v.index]])]))[0]
    m = len(v)
    graph = coo_matrix((np.ones(m), (a[:m], a[m:])), shape=(a.max() + 1, a.max() + 1))
    run = connected_components(graph, directed=False)[1][a[:m]]
    v = v.assign(run=run, link_id=net.e["link_id"].iloc[v.index].to_numpy(),
                 km=net.length[v.index] / 1000)
    rows = []
    for _, g in v.groupby("run"):
        first = g.index[np.argmin(g["link_id"].to_numpy())]
        mid = net.lines[first].interpolate(0.5, normalized=True)
        rows.append({
            "waterway": g["waterway"].iat[0], "stretch": g["link_id"].min(),
            "made": g["made"].iat[0], "decided_by": g["decided_by"].iat[0],
            "why": g["why"].iat[0], "km": round(g["km"].sum(), 2), "edges": len(g),
            "opened": g["opened"].min(), "opened_source": "; ".join(sorted(
                set(g["opened_source"]) - {""})),
            "act": g["act"].min(), "act_source": "; ".join(sorted(set(g["act_source"]) - {""})),
            "restricted": bool(g["restricted"].any()),
            "easting": int(mid.x), "northing": int(mid.y),
            "link_ids": ";".join(sorted(g["link_id"])),
        })
    return pd.DataFrame(rows).sort_values(["waterway", "km"], ascending=[True, False])


def rejoin(net: Network, alive: np.ndarray, removed: np.ndarray, within: float,
           rise: float | None, joins: list | None = None) -> list[tuple]:
    """Join severed water to connected water close by. From a node where a removed
    channel was, to the nearest connected node within `within` metres that is not more
    than `rise` metres higher (None: heights not consulted). Repeats, since a join can
    bring the next piece within reach. `joins` already made are kept and built on."""
    was_cut = np.zeros(net.n, bool)
    was_cut[net.u[removed]] = was_cut[net.v[removed]] = True
    live_node = np.zeros(net.n, bool)
    live_node[net.u[alive]] = live_node[net.v[alive]] = True
    points = shapely.points(net.xy)
    joins = list(joins or [])
    made: list[tuple] = []
    while True:
        piece = net.pieces(alive, joins + made)
        good = np.zeros(piece.max() + 1, bool)
        good[piece[net.outlets]] = True
        targets = np.flatnonzero(live_node & good[piece])
        sources = np.flatnonzero(live_node & ~good[piece] & was_cut)
        if not len(sources) or not len(targets):
            return made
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
            return made
        made += [(s, t, d) for d, s, t in sorted(best.values())]


def standing_joins(net: Network) -> list[tuple]:
    """Stand-in links written down in joins.csv (D-124), each a straight line between two
    nodes, for a lost course not yet traced. A row whose ends find no node is an error."""
    out = []
    for path in (JOINS, JOINS_RULE):
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                ends = []
                for k in ("from", "to"):
                    d = np.hypot(*(net.xy - (float(r[k + "_e"]), float(r[k + "_n"]))).T)
                    assert d.min() <= 5, f"{path.name}: no node within 5 m of its {k} end"
                    ends.append(int(np.argmin(d)))
                out.append((*ends, float(np.hypot(*(net.xy[ends[0]] - net.xy[ends[1]])))))
    return out


def joined(net: Network, alive: np.ndarray, removed: np.ndarray, within: float,
           rise: float) -> list[tuple]:
    """The written stand-ins, then the rule's short joins built on them."""
    fixed = standing_joins(net) if net.from_db else []
    return fixed + rejoin(net, alive, removed, within, rise, joins=fixed)


def without(net: Network, removed: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(alive, removed) with these edges out. A connector the build made onto a removed
    channel goes with it."""
    on_cut = np.zeros(net.n, bool)
    on_cut[net.u[removed]] = on_cut[net.v[removed]] = True
    connector = (net.e["origin"] == "connector").to_numpy()
    return ~(removed | (connector & (on_cut[net.u] | on_cut[net.v]))), removed


def cut_mask(net: Network, v: pd.DataFrame, classes=("cut",),
             edits: dict[str, str] | None = None) -> np.ndarray:
    """The edges that come out: by verdict, then as people have edited them (D-124)."""
    m = np.zeros(len(net.e), bool)
    m[v.index[v["made"].isin(classes)]] = True
    if edits:
        said = net.e["link_id"].map(edits).to_numpy()
        m[said == "remove"] = True
        m[said == "restore"] = False
    return m


def severed(net: Network, key: pd.Series, alive: np.ndarray, removed: np.ndarray,
            joins: list, min_km: float = 0.0) -> list[dict]:
    """Water left with no way to an outlet that had one before, as connected pieces,
    largest first: each the tracer's canal task (`cn-` id, stable across runs: the
    lowest link id among the piece's edges touching the removed channel, else the lowest
    in the piece). Shared with tools/tracer/gen_severed.py."""
    everything = np.ones(len(net.e), bool)
    other = net.other(key)
    connected = net.connected(alive, joins)
    lost = other & alive & ~connected & net.connected(everything) & net.counted
    piece = net.pieces(alive, joins)
    edge_piece = piece[net.u]
    was_cut = np.zeros(net.n, bool)
    was_cut[net.u[removed]] = was_cut[net.v[removed]] = True
    live_node = np.zeros(net.n, bool)
    live_node[net.u[alive]] = live_node[net.v[alive]] = True
    severs = was_cut & live_node
    link_ids = net.e["link_id"].astype(str).to_numpy()
    rem = np.flatnonzero(removed)

    sizes = np.bincount(edge_piece[lost], weights=net.length[lost], minlength=piece.max() + 1)
    pieces = np.flatnonzero(sizes > 0)
    out = []
    for p in pieces[np.argsort(-sizes[pieces], kind="stable")]:
        km = sizes[p] / 1000
        if km < min_km:
            continue
        in_piece = np.flatnonzero(alive & (edge_piece == p))
        at = np.flatnonzero(severs & (piece == p))
        touching = in_piece[np.isin(net.u[in_piece], at) | np.isin(net.v[in_piece], at)]
        anchor = min(link_ids[touching]) if len(touching) else min(link_ids[in_piece])
        met_edges = rem[np.isin(net.u[rem], at) | np.isin(net.v[rem], at)]
        out.append({"id": "cn-" + hashlib.sha1(anchor.encode()).hexdigest()[:10],
                    "piece": int(p), "km": km, "edges": in_piece, "at": at,
                    "met": sorted(set(key.iloc[met_edges]) - {""}), "met_edges": met_edges})
    return out


def traced_joins(net: Network, key: pd.Series, alive: np.ndarray, removed: np.ndarray,
                 joins: list, read: TR.Read, tasks: list[dict], within: float
                 ) -> tuple[list[tuple], pd.DataFrame]:
    """Links of origin `traced`: each snapped trace, and for each "passes under" skip the
    joins from where the canal cut the water to where the same canal met connected
    water. Returns (joins, a row per link and per thing not applied)."""
    out, rows = [], []
    for t in read.links:
        out.append((t["from_node"], t["to_node"], t["length_m"]))
        rows.append({**t, "kind": "trace", "applied": True})
    by_id = {t["id"]: t for t in tasks}
    piece = net.pieces(alive, joins + out)
    good = np.zeros(piece.max() + 1, bool)
    good[piece[net.outlets]] = True
    live_node = np.zeros(net.n, bool)
    live_node[net.u[alive]] = live_node[net.v[alive]] = True
    for s in read.under:
        task = by_id.get(s["task_id"])
        if task is None:
            rows.append({**s, "kind": "passes under", "applied": False,
                         "why": "no such task in this run"})
            continue
        canal = task["met_edges"]
        bank = np.zeros(net.n, bool)
        bank[net.u[canal]] = bank[net.v[canal]] = True
        cand = np.flatnonzero(bank & live_node & good[piece])
        for a in task["at"]:
            c = cand[piece[cand] != piece[a]]
            d = np.hypot(*(net.xy[c] - net.xy[a]).T) if len(c) else np.array([])
            if not len(c) or d.min() > within:
                rows.append({**s, "kind": "passes under", "applied": False, "from_node": int(a),
                             "why": f"no connected water where this canal was within {within:g} m"})
                continue
            b = int(c[np.argmin(d)])
            out.append((int(a), b, float(d.min())))
            rows.append({**s, "kind": "passes under", "applied": True, "from_node": int(a),
                         "to_node": b, "length_m": round(float(d.min()), 1)})
    for u in read.unused:
        rows.append({**u, "kind": "unused", "applied": False})
    for g in read.suggest:
        task = by_id.get(g["task_id"])
        rows.append({**g, "kind": "suggests adapted", "applied": False,
                     "waterways": "; ".join(task["met"]) if task else "",
                     "why": "a contributor's reading, reported and not applied"
                            + ("" if task else "; no such task in this run")})
    df = pd.DataFrame(rows)
    for end in ("from", "to"):
        if f"{end}_node" in df:
            ok = df[f"{end}_node"].notna()
            xy = net.xy[df.loc[ok, f"{end}_node"].astype(int)]
            df.loc[ok, f"{end}_e"], df.loc[ok, f"{end}_n"] = xy[:, 0].round(), xy[:, 1].round()
    return out, df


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


def if_cut(net: Network, key: pd.Series, v: pd.DataFrame, within: float,
           rise: float) -> pd.Series:
    """For each waterway with undetermined edges: how much more water stays unconnected
    if those edges are `cut`, on top of the cuts and after the same joins."""
    other = net.other(key)
    rules = cut_mask(net, v)

    def unconnected(extra: np.ndarray) -> float:
        alive, removed = without(net, rules | extra)
        joins = joined(net, alive, removed, within, rise)
        return net.km(other & alive & ~net.connected(alive, joins))

    base = unconnected(np.zeros(len(net.e), bool))
    out = {}
    und = v[v["made"] == "undetermined"]
    for w, idx in und.groupby("waterway").groups.items():
        m = np.zeros(len(net.e), bool)
        m[idx] = True
        out[w] = round(unconnected(m) - base, 1)
    return pd.Series(out, dtype=float)


def waterway_table(net: Network, v: pd.DataFrame, st: pd.DataFrame) -> pd.DataFrame:
    """Per waterway: km under each verdict, what decided them, and its place."""
    v = v.assign(km=net.length[v.index] / 1000)
    km = v.pivot_table(index="waterway", columns="made", values="km", aggfunc="sum",
                       fill_value=0.0).round(2)
    km.columns = [f"km_{c}" for c in km.columns]
    main = v.groupby(["waterway", "made"])["km"].sum().reset_index().sort_values(
        ["waterway", "km"], ascending=[True, False])
    n = main.groupby("waterway").size()
    made = main.drop_duplicates("waterway").set_index("waterway")["made"]
    made = made.where(n.reindex(made.index) == 1, "mixed: " + made + " most")
    by = v.groupby("waterway")["decided_by"].agg(lambda s: "; ".join(sorted(set(s))))
    t = st.join(pd.DataFrame({"made": made, "decided_by": by})).join(km)
    t["restricted"] = v.groupby("waterway")["restricted"].any()
    return t.reset_index().sort_values(["cuts_off_km", "km"], ascending=False)


def open_default(net: Network, v: pd.DataFrame) -> pd.DataFrame:
    """The open release's default for what open evidence leaves undetermined (D-126). An edge
    OS draws as canal form, whose waterway is named as a canal or a navigation, and that
    `together` did not hold back (removing it does not cut off 1 km or more), is taken as made:
    `cut`, decided_by `open-default`. Everything else undetermined stays so (kept in the
    network, listed for review by the tracer). Uses OS form and name only."""
    forms = net.e["form"].astype(str).to_numpy()
    v = v.copy()
    named = v["waterway"].astype(str).str.contains("Canal|Navigation", regex=True) \
        & ~v["waterway"].astype(str).str.startswith("unnamed ")
    hit = ((v["made"] == "undetermined") & (v["decided_by"] != "together")
           & named.to_numpy() & (forms[v.index.to_numpy()] == "canal"))
    v.loc[hit, "decided_by"] = "open-default"
    v.loc[hit, "why"] = "canal form, named as a canal or navigation: taken as made by default"
    v.loc[hit, "made"] = "cut"
    return v


def run_mode(net: Network, key: pd.Series, mode: str, st: pd.DataFrame, on_edge: np.ndarray,
             read: TR.Read | None, tasks: list[dict], quiet: bool = False,
             said: dict[str, str] | None = None, events: list[dict] | None = None,
             model=None) -> dict:
    """One mode, end to end. Writes data/interim/precanal/<mode>/ and returns figures.

    With `events`, the figure after the traces is the editor's own: `netstate.replay` of the
    whole log (split, realign, adopt, review, trace, delete), which the tracer's server calls
    too, so the two give the same network for the same log (D-125)."""
    say = (lambda *a: None) if quiet else print
    within = float(config.param("precanal.join_within_m"))
    rise = float(config.param("precanal.join_rise_m"))
    under_m = float(config.param("precanal.under_within_m"))
    other = net.other(key)
    everything = np.ones(len(net.e), bool)

    v = decide(net, key, mode, st, on_edge, release=(mode == "open"))
    s = stretches(net, key, v)
    t = waterway_table(net, v, st)
    f = {"mode": mode, "today_km": net.km(other & ~net.connected(everything))}

    say(f"\n=== {mode} evidence ===")
    v_km = v.assign(km=net.length[v.index] / 1000)
    by = v_km.groupby(["made", "decided_by"]).agg(edges=("km", "size"), km=("km", "sum"))
    by["stretches"] = s.groupby(["made", "decided_by"]).size()
    by["waterways"] = v_km.groupby(["made", "decided_by"])["waterway"].nunique()
    say(by.round(1).to_string())
    f["by_evidence"] = by

    for label, classes in (("cuts out", ("cut",)), ("undetermined out too", ("cut", "undetermined"))):
        alive, removed = without(net, cut_mask(net, v, classes, said))
        joins = joined(net, alive, removed, within, rise)
        f[label] = (net.km(removed), net.km(other & alive & ~net.connected(alive)),
                    net.km(other & alive & ~net.connected(alive, joins)), len(joins))
        say(f"{label}: {f[label][0]:,.0f} km removed; unconnected {f[label][1]:,.0f} km, "
            f"{f[label][2]:,.0f} km after {len(joins)} joins within {within:g} m "
            f"rising <= {rise:g} m")

    alive, removed = without(net, cut_mask(net, v, edits=said))
    joins = joined(net, alive, removed, within, rise)
    traced, tr_rows = ([], pd.DataFrame())
    if read is not None:
        traced, tr_rows = traced_joins(net, key, alive, removed, joins, read, tasks, under_m)
    f["after_traces_km"] = net.km(other & alive & ~net.connected(alive, joins + traced))
    f["traced"] = len(traced)
    if events is not None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tracer"))
        import netstate as NS                       # the editor's replay (D-125)
        model = model or NS.Model(net, key, v)
        under = []
        if read is not None:                        # the "passes under" joins; links are in the replay
            under = traced_joins(net, key, alive, removed, joins,
                                 dataclasses.replace(read, links=[]), tasks, under_m)[0]
        shown = NS.replay(model, events, "removed", extra_joins=under)
        f["after_traces_km"] = NS.unconnected_km(shown)
        f["traced"] = shown.summary["edits"]
        f["replay"] = shown.summary
    say(f"with {f['traced']} {'edit(s) and traced link(s)' if events is not None else 'traced link(s)'} as well: {f['after_traces_km']:,.0f} km unconnected")
    if events is not None:       # the editor's own measure (England and Wales, water connected today), which differs
        r = f["replay"]
        say(f"  the editor's figure for the same log: {r['connected_km']:,.1f} km connected, "
            f"{r['cutoff_km']:,.1f} km cut off")

    t["left_unconnected_km"] = t["waterway"].map(
        left_behind(net, key, alive, joins + traced, other)).round(1)
    t["unconnected_if_cut_km"] = t["waterway"].map(if_cut(net, key, v, within, rise))
    if read is not None and len(read.suggest):
        sugg = tr_rows[tr_rows["kind"] == "suggests adapted"]
        names = {w for ws in sugg["waterways"] for w in ws.split("; ") if w}
        t["traced_suggests"] = np.where(t["waterway"].isin(names), "adapted", "")

    d = OUT / mode
    d.mkdir(parents=True, exist_ok=True)
    t.to_csv(d / "waterways.csv", index=False)
    s.to_csv(d / "stretches.csv", index=False)
    v.assign(link_id=net.e["link_id"].iloc[v.index].to_numpy()).to_csv(d / "edges.csv")
    pd.DataFrame(
        [(int(net.xy[a][0]), int(net.xy[a][1]), int(net.xy[b][0]), int(net.xy[b][1]),
          round(dd), round(float(net.z[a] - net.z[b]), 2)) for a, b, dd in joins],
        columns=["from_e", "from_n", "to_e", "to_n", "metres", "fall_m"],
    ).to_csv(d / "joins.csv", index=False)
    tr_rows.to_csv(d / "traced.csv", index=False)

    und = t[t["km_undetermined"] > 0] if "km_undetermined" in t else t.iloc[:0]
    f["undetermined"] = und
    f["v"], f["stretches"], f["table"] = v, s, t
    say(f"waterways with undetermined stretches: {len(und)}, "
        f"{(und['cuts_off_km'] >= 5).sum()} with 5 km or more of other water depending on them")
    if not quiet:
        say(und.head(30)[["waterway", "made", "km", "km_undetermined", "cuts_off_km",
                          "unconnected_if_cut_km", "easting", "northing"]].to_string(index=False))
    return f


def events_from(source: str | None, fetch: bool = False) -> tuple[list[dict], str]:
    """Tracer events: from `source` if one is named, else the `traces` branch together with
    the logs exported from the tracer and put under data/interim/precanal/traces/."""
    if source:
        return TR.load(source, fetch=fetch)
    events, where = TR.load("origin/traces", fetch=fetch)
    if EXPORTS.is_dir():
        more, also = TR.load(EXPORTS)
        events, where = events + more, f"{where}; {also}"
    return events, where


def read_events(net: Network, alive: np.ndarray, events: list[dict]) -> TR.Read:
    live_node = np.zeros(net.n, bool)
    live_node[net.u[alive]] = live_node[net.v[alive]] = True
    i = np.flatnonzero(alive)
    return TR.read(events, net.xy, live_node, float(config.param("precanal.trace_snap_m")),
                   channels=(net.lines[i], net.u[i], net.v[i]))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--open", action="store_true", help="open evidence only")
    ap.add_argument("--traces", help="a git ref or a directory of tracer logs (default: "
                    "origin/traces and data/interim/precanal/traces/)")
    ap.add_argument("--no-traces", action="store_true")
    ap.add_argument("--fetch", action="store_true", help="git fetch origin traces first")
    a = ap.parse_args(argv)

    net = Network()
    key = waterways(net)
    st = stats(net, key)
    on_edge = edge_structures(net, key)

    modes = ["open"]
    if not a.open:
        ok, why = EV.restricted_set_available()
        if ok:
            modes.append("full")
        else:
            print(f"full mode skipped: {why}")

    # The canal tasks are the ones the tracer's list was made from: the fullest evidence,
    # rule joins only. Their ids resolve a skip to the places where the canal cut the water.
    v_tasks = decide(net, key, modes[-1], st, on_edge, release=(modes[-1] == "open"))
    events, where = ([], "") if a.no_traces else events_from(a.traces, a.fetch)
    said = TR.edits(events)
    alive, removed = without(net, cut_mask(net, v_tasks, edits=said))
    within = float(config.param("precanal.join_within_m"))
    rise = float(config.param("precanal.join_rise_m"))
    tasks = severed(net, key, alive, removed, joined(net, alive, removed, within, rise))

    read = None
    if not a.no_traces:
        read = read_events(net, alive, events)
        print(f"traces: {len(events)} event(s) from {where}; {len(read.links)} trace(s) "
              f"snapped, {len(read.under)} passes-under, {len(read.suggest)} suggestion(s), "
              f"{len(said)} channel(s) edited, {len(read.unused)} not used" + "".join("\n  " + n for n in read.notes))

    res = {m: run_mode(net, key, m, st, on_edge, read, tasks, said=said,
                       events=None if a.no_traces else events) for m in modes}

    if "full" in res:
        import check as CK
        o, f = res["open"]["v"], res["full"]["v"]
        km = net.length[o.index] / 1000
        diff = o["made"] != f["made"]
        print(f"\nopen against full: {diff.sum()} of {len(o)} edges differ in verdict, "
              f"{km[diff.to_numpy()].sum():,.0f} of {km.sum():,.0f} km")
        x = pd.crosstab(o["made"], f["made"], values=km, aggfunc="sum").fillna(0).round(0)
        print("km, open verdict (rows) by full verdict (columns):\n" + x.to_string())
        CK.report(net, key, res, OUT)


if __name__ == "__main__":
    sys.modules.setdefault("run", sys.modules["__main__"])     # netstate imports it by name
    main()
