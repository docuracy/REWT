"""Stage: the yardstick for the inland phase, and the queue to work down (INLAND.md).

**Stranded** is in-scope network reaching neither tidal water nor the sea network.
Length reaching the sea network only is coastal: reported beside it, and not worked.

The queue is the dead ends of the stranded network, ranked by the stranded length
standing above each. Not by catchment: a place can have a thousand kilometres above
it with every metre of it draining another way (D-063).
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import shapely

from .. import config, crossings, curated, db, graph, paths
from ..pipeline import PIPELINE, StageError, artefact
from ..report import Report, log

INLAND_QUEUE = artefact("inland_queue")
INLAND_BASIN = artefact("inland_basin")


def _lines() -> tuple[np.ndarray, np.ndarray]:
    """Every link's geometry, survey and added, by identifier."""
    frame = db.df(
        "SELECT link_id, ST_AsWKB(geom) AS wkb FROM link "
        "UNION ALL SELECT link_id, ST_AsWKB(geom) FROM repair_link ORDER BY 1")
    return frame["link_id"].to_numpy(), shapely.from_wkb([bytes(w) for w in frame["wkb"]])


def explained() -> set[str]:
    """The dead ends data/curated/dead_ends.csv accounts for, each with its reason."""
    judged = curated.read_dead_ends()
    unknown = curated.unknown_nodes(judged)
    if unknown:
        raise StageError(
            f"{curated.DEAD_ENDS} names node(s) the network does not have: "
            + ", ".join(unknown))
    return {j.subject for j in judged}


def suspect_connectors() -> pd.DataFrame:
    """Applied connectors that join a canal to a watercourse passing under it."""
    crossed = crossings.Crossings()
    rows = db.df(
        "SELECT subject, author, ST_AsWKB(geom) AS wkb FROM correction "
        "WHERE kind = 'connector' AND applied ORDER BY subject")
    out = []
    for subject, author, wkb in rows.itertuples(index=False):
        line = shapely.get_coordinates(shapely.from_wkb(bytes(wkb)))
        if culvert := crossed.joined_by(line):
            out.append((subject, culvert, author, round(line[0][0], 1), round(line[0][1], 1)))
    return pd.DataFrame(out, columns=["connector", "culvert", "author", "easting", "northing"])


def _joined(g, which: np.ndarray) -> np.ndarray:
    """A representative node for every node, merging the ends of the chosen edges."""
    parent = np.arange(g.n_nodes)

    def find(n: int) -> int:
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = int(parent[n])
        return n

    for a, b in zip(g.u[which], g.v[which]):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    return np.array([find(n) for n in range(g.n_nodes)])


def compute() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(queue, basins, totals). Reads only."""
    p = config.params()
    excluded = set(p("inland.excluded_basins"))

    edges = db.df(
        """
        SELECT e.edge_id, e.length_m, e.form, s.basin_id,
               coalesce(s.in_scope, false) AS in_scope,
               coalesce(r.reaches_tidal, false) AS tidal,
               coalesce(q.reaches_sea, false) AS sea
        FROM edge e
        LEFT JOIN link_scope s USING (link_id)
        LEFT JOIN link_reach r USING (link_id)
        LEFT JOIN link_sea_reach q USING (link_id)
        ORDER BY e.edge_id
        """
    )
    g = graph.load("edge")
    assert list(g.edge_ids) == list(edges["edge_id"]), "graph and table disagree"

    scope = edges["in_scope"].to_numpy(bool)
    unreached = ~(edges["tidal"] | edges["sea"]).to_numpy(bool)
    counted = scope & ~edges["basin_id"].isin(excluded).to_numpy()
    stranded = unreached & counted

    # ------------------------------------------------------------- per basin
    e = edges.assign(
        km=edges["length_m"] / 1000.0,
        stranded_km=np.where(stranded, edges["length_m"], 0) / 1000.0,
        sea_only_km=np.where(~edges["tidal"] & edges["sea"], edges["length_m"], 0) / 1000.0,
    )[scope]
    basins = (
        e.groupby("basin_id", dropna=False)[["km", "stranded_km", "sea_only_km"]].sum()
        .reset_index()
        .merge(db.df("SELECT basin_id, label FROM basin"), on="basin_id", how="left")
    )
    basins["excluded"] = basins["basin_id"].isin(excluded)
    basins = basins.sort_values(
        ["stranded_km", "basin_id"], ascending=[False, True]).reset_index(drop=True)

    # --------------------------------------------------------------- the queue
    # Dead ends of the unreached network: water arrives and nothing leaves. A stretch
    # of two-way water has no far end of its own, so its nodes are taken as one place.
    place = _joined(g, (g.mode == "both") & unreached)
    up, down = place[g.u], place[g.v]
    leaves = np.zeros(g.n_nodes, bool)
    leaves[up[up != down]] = True
    ends = np.unique(down[unreached])
    ends = ends[~leaves[ends]]

    by_down = graph._csr_by_key(down, g.n_nodes)
    seen_by_any = np.zeros(g.n_edges, bool)
    rows, members = [], []
    for end in ends:
        stack, places, above = [int(end)], {int(end)}, []
        while stack:
            for i in by_down.gather(np.asarray([stack.pop()], dtype=np.int64)):
                if not unreached[i]:
                    continue
                above.append(int(i))
                if int(up[i]) not in places:
                    places.add(int(up[i]))
                    stack.append(int(up[i]))
        above = np.asarray(above, dtype=np.int64)
        seen_by_any[above] = True
        km = float(g.length[above][stranded[above]].sum()) / 1000.0
        if km <= 0:
            continue
        arriving = [int(i) for i in by_down.gather(np.asarray([end], dtype=np.int64))]
        # The place to look: where the longest one-way water arrives, if any does.
        main = max(arriving, key=lambda i: (up[i] != down[i], g.length[i], g.edge_ids[i]))
        rows.append((str(g.nodes[g.v[main]]), km, str(g.edge_ids[main]),
                     edges["basin_id"].iat[main], edges["form"].iat[main]))
        members.append([str(n) for n in g.nodes[np.flatnonzero(place == end)]])
    queue = pd.DataFrame(
        rows, columns=["node_id", "stranded_km", "arriving_link", "basin_id", "form"])

    # ----------------------------------------------------- what is at the place
    link_ids, lines = _lines()
    row_of = {link_id: i for i, link_id in enumerate(link_ids)}
    drains = [row_of[i] for i in g.edge_ids[~unreached]]
    tree = shapely.STRtree(lines[drains])

    places = db.df(
        "SELECT node_id, easting, northing FROM node "
        "UNION ALL SELECT node_id, easting, northing FROM repair_node")
    names = db.df("SELECT link_id, name FROM link UNION ALL "
                  "SELECT link_id, name FROM repair_link")
    # A stretch of two-way water has several nodes: show the one nearest draining water,
    # which is where its outlet is most likely to be missing.
    at_node = dict(zip(places["node_id"], shapely.points(
        places["easting"].to_numpy(float), places["northing"].to_numpy(float))))
    for i, nodes in enumerate(members):
        if len(nodes) > 1:
            _, gap = tree.query_nearest(
                [at_node[n] for n in nodes], return_distance=True, all_matches=False)
            queue.at[i, "node_id"] = nodes[int(np.argmin(gap))]
    stretch = {queue.at[i, "node_id"]: nodes for i, nodes in enumerate(members)}

    queue = (queue.merge(places, on="node_id", how="left")
             .merge(names.rename(columns={"link_id": "arriving_link"}),
                    on="arriving_link", how="left")
             .merge(db.df("SELECT basin_id, label AS basin FROM basin"),
                    on="basin_id", how="left"))
    points = shapely.points(queue["easting"].to_numpy(), queue["northing"].to_numpy())
    (at, which), distance = tree.query_nearest(
        points, return_distance=True, all_matches=False)
    queue.loc[at, "draining_m"] = distance
    name_of = dict(zip(names["link_id"], names["name"]))
    queue.loc[at, "draining_name"] = [name_of.get(link_ids[drains[i]]) for i in which]

    refused = db.df(
        "SELECT subject, skip_reason, ST_AsWKB(geom) AS wkb FROM correction "
        "WHERE kind = 'connector' AND NOT applied ORDER BY subject")
    queue["refused"] = None
    if len(refused):
        near = float(p("inland.refused_near_m"))
        shapes = shapely.from_wkb([bytes(w) for w in refused["wkb"]])
        pairs = shapely.STRtree(shapes).query(points, predicate="dwithin", distance=near)
        for i, j in zip(*pairs):
            queue.at[i, "refused"] = refused["subject"].iat[j]

    crossed = crossings.Crossings()
    queue["culvert"] = [crossed.at(e, n) for e, n in zip(queue["easting"], queue["northing"])]

    queue = queue.sort_values(
        ["stranded_km", "node_id"], ascending=[False, True]).reset_index(drop=True)
    queue.insert(0, "rank", np.arange(1, len(queue) + 1))
    # A dead end a person has looked at and left, with their reason, is answered.
    answered = explained()
    queue["explained"] = [bool(answered.intersection(stretch[n])) for n in queue["node_id"]]

    # ----------------------------------------------------------------- totals
    big = float(p("inland.dead_end_km"))
    per_basin = float(p("inland.basin_km"))
    totals = {
        "in_scope_km": float(g.length[scope].sum()) / 1000.0,
        "stranded_km": float(g.length[stranded].sum()) / 1000.0,
        "stranded_links": int(stranded.sum()),
        "sea_only_km": float(basins["sea_only_km"].sum()),
        "excluded_stranded_km": float(g.length[unreached & scope & ~counted].sum()) / 1000.0,
        # Loops with no exit have no dead end to queue, so they are named here.
        "stranded_above_no_dead_end_km":
            float(g.length[stranded & ~seen_by_any].sum()) / 1000.0,
        "dead_ends": len(queue),
        "dead_ends_over_threshold": int(
            ((queue["stranded_km"] >= big) & ~queue["explained"]).sum()),
        "dead_ends_explained": int(queue["explained"].sum()),
        "basins_over_threshold": int(
            ((basins["stranded_km"] > per_basin) & ~basins["excluded"]).sum()),
    }
    return queue, basins, {k: round(v, 1) if isinstance(v, float) else v
                           for k, v in totals.items()}


@PIPELINE.stage(
    "inland",
    "the inland yardstick: stranded length per basin, and the ranked queue of dead ends",
    reads=["edge", "link", "repair_link", "node", "repair_node", "basin", "link_scope",
           "link_reach", "link_sea_reach", "correction", "structure"],
    writes=["inland_queue", "inland_basin"],
    params=["inland"],
    always=True,
)
def run() -> dict:
    p = config.params()
    con = db.get()
    report = Report("inland")
    queue, basins, totals = compute()

    for table, frame in (("inland_queue", queue), ("inland_basin", basins)):
        con.execute(f"DROP TABLE IF EXISTS {table}")
        with db.registered("_in", frame):
            con.execute(f"CREATE TABLE {table} AS SELECT * FROM _in")

    out = paths.PUBLISHED / "audit"
    out.mkdir(parents=True, exist_ok=True)
    queue.round({"stranded_km": 2, "draining_m": 1, "easting": 1, "northing": 1}).to_csv(
        out / "inland_queue.csv", index=False)
    basins[basins[["stranded_km", "sea_only_km"]].sum(axis=1) > 0].round(2).to_csv(
        out / "inland_basins.csv", index=False)

    suspect = suspect_connectors()
    suspect.to_csv(out / "canal_crossings.csv", index=False)
    totals["connectors_across_a_culvert"] = len(suspect)

    big, per_basin = p("inland.dead_end_km"), p("inland.basin_km")
    log.table(
        "the inland yardstick (INLAND.md)",
        ["measure", "now", "done when"],
        [
            ["stranded km", f"{totals['stranded_km']:,.0f}",
             f"under {p('inland.target_km'):g}"],
            [f"dead ends stranding {big:g} km or more",
             totals["dead_ends_over_threshold"], "each closed or explained"],
            [f"basins with over {per_basin:g} km stranded",
             totals["basins_over_threshold"], "none"],
            ["reaching the sea network only (coastal, parked)",
             f"{totals['sea_only_km']:,.0f} km", "not worked"],
        ],
    )
    log.frame("the head of the queue", queue.head(12)[
        ["rank", "stranded_km", "basin", "name", "easting", "northing", "draining_m"]], 12)

    report.add("totals", totals)
    report.write_json(out / "inland.json")
    return json.loads(json.dumps(totals))
