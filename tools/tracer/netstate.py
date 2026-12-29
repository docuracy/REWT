"""The network the editor works on, and the one function that applies an event log to it (D-125).

`replay(model, events, policy)` is the whole of it: the modern network as the rule left it,
then every edit in the log, in the log's own order, then connectedness. The tracer's server
(`serve.py`) and `bin/rewt precanal` (`tools/precanal/run.py`) both call it, so that the same
log gives the same network in both.

Ops (`docs/../tools/tracer/DESIGN-D125.md`): remove / restore / unset / delete (a word per
link, the latest wins), split, realign, adopt, review, and `act: trace` (a drawn channel).
Every op that makes a line (trace, realign, adopt) autojoins its ends: to a node of the
kept network within `precanal.trace_snap_m`, else to the middle of a kept link within it,
which is split there. Children of a split are `<id>~<uuid8>a` / `~b`, from the event's uuid,
so a replay always names them the same. An op naming a link that has since been split or
realigned reaches the pieces that now stand where it did, so ops compose in any order.

Nothing here reads the database or writes anything. Connectedness is scipy's connected
components on the alive graph with the outlets in it; `decide()` is never run again.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from shapely.ops import substring

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools" / "precanal", ROOT / "tools" / "tracer"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run as P  # noqa: E402
import traces as TR  # noqa: E402
from inksmooth import smooth_trace  # noqa: E402
from rewt import config  # noqa: E402

DP = 5
NODE_BIAS_M = 2.0        # a node this much farther than the nearest link still wins a join
END_M = 1.0              # a cut this close to an end of a link is no cut: the end is used
NOT_ONE_NODE = "both ends join one node"

_TO_BNG = Transformer.from_crs(4326, 27700, always_xy=True)
_TO_WGS = Transformer.from_crs(27700, 4326, always_xy=True)

CANAL, RESERVOIR = 1, 2
FLAG_NAME = {0: "", CANAL: "canal", RESERVOIR: "reservoir"}
NEW_ORIGINS = ("traced", "adopted")
SHORT_M = 100.0          # metres: a connector this short between an unnamed OS line and a junction is not queued for a name


def _u8(e: dict) -> str:
    """Eight characters naming an event, the same on every replay."""
    raw = "".join(c for c in str(e.get("uuid", "")) if c.isalnum())[:8]
    return raw or hashlib.sha1(repr(sorted(e.items(), key=str)).encode()).hexdigest()[:8]


def lonlat(xy: np.ndarray) -> np.ndarray:
    lon, lat = _TO_WGS.transform(xy[:, 0], xy[:, 1])
    return np.round(np.column_stack([lon, lat]), DP)


class View:
    """What P.rejoin / P.joined need of a network, for the network as edited."""
    pieces = P.Network.pieces
    connected = P.Network.connected

    def __init__(self, n, u, v, xy, z, outlets, from_db):
        self.n, self.u, self.v, self.xy, self.z = n, u, v, xy, z
        self.outlets, self.from_db = outlets, from_db


MOST_KM = 60             # a box up to this is drawn link by link
LINK_CAP = 2000          # link ids carried per review item or diff side (n_links says how many in all)
OV_WHOLE_KM = 40         # a cut-off piece up to this is drawn whole; a bigger one by importance
OV_BUDGET = 1_400_000    # bytes: what an overview answer is kept under
# Per tier, for a box whose longer side is at least OV_SIDES[tier] km: (importance threshold in
# km of network upstream, simplify tolerance in m, smallest cut-off piece always drawn in km,
# decimals of a degree kept).
OV_SIDES = (1200, 600, 300, 150, 100, MOST_KM)
OV_TIERS = [(1800, 1500, 5.0, 3), (900, 700, 3.0, 3), (300, 350, 1.5, 3), (80, 150, 0.8, 4),
            (15, 60, 0.3, 4), (2, 25, 0.1, 5)]


def ov_tier(side_km: float) -> int:
    """The tier for a box of this size: 0 is the whole country, the last the nearest to detail."""
    for t, floor in enumerate(OV_SIDES):
        if side_km >= floor:
            return t
    return len(OV_SIDES) - 1


def england_wales(net: P.Network, link_ids: np.ndarray) -> np.ndarray:
    """True for each link with any part in England or Wales (Boundary-Line); Scotland is out of
    scope (Stephen, 9 Dec 2026). Cached beside the other evidence, keyed on the link ids.
    Without a database (test fixtures) every link is in."""
    if not net.from_db:
        return np.ones(len(link_ids), bool)
    from rewt import basins
    cache = P.ROOT / "data" / "interim" / "precanal" / "evidence" / "ew_mask.npz"
    stamp = hashlib.sha1("|".join(link_ids).encode()).hexdigest()
    if cache.exists():
        z = np.load(cache, allow_pickle=False)
        if str(z["stamp"]) == stamp:
            return z["mask"]
    area = basins.country_polygon(["England", "Wales"])
    shapely.prepare(area)
    mask = shapely.intersects(area, net.lines)
    if True:
        np.savez(cache, stamp=stamp, mask=mask)
    return mask


class Model:
    """The network and the rule's verdicts, prepared once; every replay starts from here."""

    def __init__(self, net: P.Network, key: pd.Series, v: pd.DataFrame,
                 features: list[dict] | None = None) -> None:
        self.net, self.key, self.v = net, key, v
        self.N = len(net.e)
        self.link_ids = net.e["link_id"].astype(str).to_numpy()
        self.idx = {k: i for i, k in enumerate(self.link_ids)}
        assert len(self.idx) == self.N, "link ids must be unique"
        self.names = net.e["name"].fillna("").astype(str).to_numpy()
        self.forms = net.e["form"].astype(str).to_numpy()
        self.connector = (net.e["origin"] == "connector").to_numpy()
        self.other = net.other(key)
        self.today = net.connected(np.ones(self.N, bool))
        self.why = np.full(self.N, "", object)
        self.why[v.index.to_numpy()] = v["why"].to_numpy()
        self.rule_cut = np.zeros(self.N, bool)
        self.rule_cut[v.index[v["made"] == "cut"]] = True
        self.snap_m = float(config.param("precanal.trace_snap_m"))
        self.within = float(config.param("precanal.join_within_m"))
        self.rise = float(config.param("precanal.join_rise_m"))
        self.tree = shapely.STRtree(net.lines)
        self.node_tree = shapely.STRtree(shapely.points(net.xy))
        both = np.concatenate([net.u, net.v])
        order = np.argsort(both, kind="stable")
        self.inc_edge = (order % self.N)[:]
        self.inc_ptr = np.searchsorted(both[order], np.arange(net.n + 1))
        xy, owner = shapely.get_coordinates(net.lines, return_index=True)
        ll = lonlat(xy)
        self.coords = np.split(ll, np.flatnonzero(np.diff(owner)) + 1)
        self.ew = england_wales(net, self.link_ids)
        self.set_features(features if features is not None else default_features(net, key, v))
        self._coast: np.ndarray | None = None
        self._imp: np.ndarray | None = None
        self.ov_cache: dict[tuple[int, int], list] = {}            # (tier, link) -> CRS84 coords

    # -- features: flagged canal and reservoir stretches, one id each ------------------

    def set_features(self, features: list[dict]) -> None:
        self.features = []
        self.flag = np.zeros(self.N, np.int8)
        self.feat = np.full(self.N, -1, np.int32)
        for f in features:
            idx = np.asarray(f["link_idx"], int)
            idx = idx[self.feat[idx] < 0] if len(idx) else idx
            if not len(idx):
                continue
            kind = RESERVOIR if f.get("kind") == "reservoir" else CANAL
            j = len(self.features)
            self.features.append({"feature_id": f["feature_id"], "name": f.get("name", ""),
                                  "kind": kind, "idx": idx, "why": f.get("why", ""),
                                  "keep": bool(f.get("keep", False))})
            self.feat[idx] = j
            self.flag[idx] = kind
        self.feature_no = {f["feature_id"]: j for j, f in enumerate(self.features)}
        self.keepf = np.array([f["keep"] for f in self.features] or [False], bool)
        self._info = None

    def coast(self) -> np.ndarray:
        """Metres along the full modern network from the nearest outlet, per node."""
        if self._coast is None:
            net = self.net
            g = coo_matrix((net.length + 1.0, (net.u, net.v)), shape=(net.n, net.n)).tocsr()
            self._coast = dijkstra(g, directed=False, indices=net.outlets, min_only=True)
        return self._coast

    def importance(self) -> np.ndarray:
        """Per link, once and direction-free: km of the full modern network upstream of it in the
        shortest-path tree from the outlets (the tree `coast` is the distance of), so a river's
        mouth is big and a headwater small. A link off the tree (a braid, a loop) or unreachable
        is 0. A named river is lifted to half the importance of its biggest stretch, so that
        the Severn is drawn to its source at a zoom where an unnamed brook of the same size is not."""
        if self._imp is None:
            net, N = self.net, self.N
            g = coo_matrix((net.length + 1.0, (net.u, net.v)), shape=(net.n, net.n)).tocsr()
            dist, pred, _ = dijkstra(g, directed=False, indices=net.outlets, min_only=True,
                                     return_predecessors=True)
            reach = np.isfinite(dist)
            half = np.zeros(net.n)                                  # km, each end takes half
            np.add.at(half, net.u, net.length / 2000.0)
            np.add.at(half, net.v, net.length / 2000.0)
            sub = half.copy()
            order = np.flatnonzero(reach)
            order = order[np.argsort(-dist[order], kind="stable")]
            par = np.where(pred >= 0, pred, -1)
            for c in order.tolist():                                # leaves first
                q = par[c]
                if q >= 0:
                    sub[q] += sub[c]
            # the link a tree step used: the shortest of the links between the pair
            a = np.concatenate([net.u, net.v]).astype(np.int64)
            b = np.concatenate([net.v, net.u]).astype(np.int64)
            key = a * net.n + b
            ln = np.concatenate([net.length, net.length])
            lid = np.concatenate([np.arange(N), np.arange(N)])
            o = np.lexsort((ln, key))
            key, lid = key[o], lid[o]
            child = np.flatnonzero(par >= 0)
            want = par[child].astype(np.int64) * net.n + child
            at = np.minimum(np.searchsorted(key, want), len(key) - 1)
            ok = key[at] == want
            imp = np.zeros(N)
            imp[lid[at[ok]]] = sub[child[ok]]
            named = self.names != ""
            if named.any():
                top = pd.Series(imp[named]).groupby(self.names[named]).transform("max").to_numpy()
                imp[named] = np.maximum(imp[named], top * 0.5)
            self._imp = imp
        return self._imp

    def info(self) -> list[dict]:
        """Per feature, once: where it is and how far from the coast."""
        if self._info is None:
            c = self.coast()
            out = []
            for f in self.features:
                idx = f["idx"]
                d = np.minimum(c[self.net.u[idx]], c[self.net.v[idx]])
                near = idx[int(np.argmin(d))]
                mid = self.net.lines[near].interpolate(0.5, normalized=True)
                b = shapely.total_bounds(self.net.lines[idx])
                (lon, lat), (w, s), (e, n) = (_TO_WGS.transform(mid.x, mid.y),
                                              _TO_WGS.transform(b[0], b[1]),
                                              _TO_WGS.transform(b[2], b[3]))
                out.append({"coast": float(d.min()), "lon": round(lon, DP), "lat": round(lat, DP),
                            "bbox": [round(min(w, e), DP), round(min(s, n), DP), round(max(w, e), DP), round(max(s, n), DP)]})
            self._info = out
        return self._info


def default_features(net: P.Network, key: pd.Series, v: pd.DataFrame) -> list[dict]:
    """Agent C's features (`features.py`, `reservoirs.py`) if they are there, else the rule's own cut
    stretches, so that the editor works before it is."""
    out: list[dict] = []
    try:
        import features as FT  # type: ignore
        out += [{**f, "kind": "canal"} for f in FT.canal_features(net, key, v)]
    except Exception as err:                           # said, not swallowed
        print(f"netstate: canal features unavailable ({err}); using the rule's stretches",
              file=sys.stderr)
        out = []
    else:
        try:
            import reservoirs as RV  # type: ignore
            out += [{**f, "kind": "reservoir"} for f in RV.features(net)]
        except Exception as err:
            print(f"netstate: reservoirs unavailable ({err}); none flagged", file=sys.stderr)
        return out
    idx = {k: i for i, k in enumerate(net.e["link_id"].astype(str))}
    s = P.stretches(net, key, v)
    for r in s[s["made"] == "cut"].itertuples():
        out.append({"feature_id": "cn:" + hashlib.sha1(str(r.stretch).encode()).hexdigest()[:10],
                    "name": r.waterway, "kind": "canal", "why": r.why,
                    "link_idx": np.array([idx[x] for x in r.link_ids.split(";")]), "km": r.km})
    return out


# ──────────────────────────────────────────────────────────────────────────────────────
#  The replay
# ──────────────────────────────────────────────────────────────────────────────────────

class _Work:
    """The network as it is being edited. Rows 0..N-1 are the base links; N.. are the ones
    made by the log, in order."""

    def __init__(self, m: Model, policy: str) -> None:
        self.m, self.policy = m, policy
        N = self.N = m.N
        self.dead = np.zeros(N, bool)
        self.user = np.zeros(N, np.int8)                  # 1 remove, 2 restore
        self.renames: dict[int, str] = {}                 # base row -> the name the log gave it
        self.x: dict[str, list] = {k: [] for k in (
            "id", "u", "v", "line", "name", "form", "origin", "flag", "feat", "conn", "other",
            "counted", "today", "why", "dead", "user", "ohm")}
        self.nodes: list[tuple[float, float]] = []        # extra nodes, numbered from net.n
        self.alias: dict[str, int] = {}                   # live id -> row, where not the base row
        self.children: dict[str, list[str]] = {}
        self.at_node: dict[int, list[int]] = defaultdict(list)    # extra node -> extra rows
        self.decision: dict[int, str] = {}                # feature -> proxy | remove | done
        self.lost_done: set[str] = set()                  # Lost waterways items marked reviewed
        self.infra: dict[str, dict] = {}                  # crossing id -> what the owner did: add / move / remove
        self.auto: dict[int, str] = {}                    # feature -> why, where the verdict is the rule's suggestion
        self.edited: dict[str, str] = {}
        self.unused: list[dict] = []
        self.count = 0

    # row accessors ----------------------------------------------------------------
    def get(self, r: int, k: str):
        m = self.m
        if r >= self.N:
            return self.x[k][r - self.N]
        return {"u": lambda: int(m.net.u[r]), "v": lambda: int(m.net.v[r]),
                "line": lambda: m.net.lines[r], "id": lambda: m.link_ids[r],
                "name": lambda: self.renames.get(r, m.names[r]), "form": lambda: m.forms[r], "origin": lambda: "survey",
                "flag": lambda: int(m.flag[r]), "feat": lambda: int(m.feat[r]),
                "conn": lambda: bool(m.connector[r]), "other": lambda: bool(m.other[r]),
                "counted": lambda: bool(m.net.counted[r]), "today": lambda: bool(m.today[r]),
                "why": lambda: m.why[r], "dead": lambda: bool(self.dead[r]),
                "user": lambda: int(self.user[r]), "ohm": lambda: ""}[k]()

    def set(self, r: int, k: str, val) -> None:
        if r >= self.N:
            self.x[k][r - self.N] = val
        elif k == "dead":
            self.dead[r] = val
        elif k == "user":
            self.user[r] = val
        elif k == "name":
            self.renames[r] = val
        else:
            raise KeyError(k)

    def node_xy(self, n: int) -> tuple[float, float]:
        net = self.m.net
        return tuple(net.xy[n]) if n < net.n else self.nodes[n - net.n]

    def new_node(self, x: float, y: float) -> int:
        self.nodes.append((float(x), float(y)))
        k = len(self.nodes)
        buf = getattr(self, "_nbuf", None)                # the same points as an array, grown by doubling,
        if buf is None or k > len(buf):                   # so a join can measure them all at once
            new = np.empty((max(1024, 2 * k), 2))
            if buf is not None:
                new[:len(buf)] = buf
            buf = self._nbuf = new
        buf[k - 1] = (x, y)
        return self.m.net.n + k - 1

    def add(self, **kw) -> int:
        for k in self.x:
            self.x[k].append(kw.get(k, {"dead": False, "user": 0, "flag": 0, "feat": -1,
                                        "conn": False, "other": False, "counted": True,
                                        "today": False, "why": "", "name": "", "form": "inlandRiver",
                                        "origin": "traced", "ohm": ""}.get(k)))
        r = self.N + len(self.x["id"]) - 1
        self.alias[kw["id"]] = r
        for n in (kw["u"], kw["v"]):
            self.at_node[n].append(r)
        return r

    # what stands where an id once did ----------------------------------------------
    def resolve(self, link_id: str) -> list[int]:
        r = self.alias.get(link_id)
        if r is not None:
            return [] if self.get(r, "dead") else [r]
        i = self.m.idx.get(link_id)
        if i is not None and not self.dead[i]:
            return [i]
        return [q for c in self.children.get(link_id, []) for q in self.resolve(c)]

    # is it in the network as it now stands -------------------------------------------
    def removed(self, r: int) -> bool:
        u = self.get(r, "user")
        if u:
            return u == 1
        f = self.get(r, "feat")
        dec = self.decision.get(f) if f >= 0 else None
        if dec == "remove":
            return True
        keep = f >= 0 and bool(self.m.keepf[f])         # listed but not removed by the rule
        return self.policy == "removed" and self.get(r, "flag") > 0 and dec != "proxy" and not keep

    def kept(self, r: int) -> bool:
        return not self.get(r, "dead") and not self.removed(r)

    def touching(self, n: int) -> list[int]:
        net = self.m.net
        rows = []
        if n < net.n:
            rows = list(self.m.inc_edge[self.m.inc_ptr[n]:self.m.inc_ptr[n + 1]])
        return rows + self.at_node.get(n, [])

    # -- cutting a link ---------------------------------------------------------------
    def split_row(self, r: int, d: float, e: dict) -> int:
        """Cut row r at distance d along it. Returns the new node."""
        line = self.get(r, "line")
        tag = _u8(e)
        pid = self.get(r, "id")
        pt = line.interpolate(d)
        node = self.new_node(pt.x, pt.y)
        self.set(r, "dead", True)
        self.alias.pop(pid, None)
        keep = {k: self.get(r, k) for k in ("name", "form", "origin", "flag", "feat", "conn", "other",
                                            "counted", "today", "why", "user", "ohm")}
        ids = []
        for suffix, (a, b), (u, v) in (("a", (0, d), (self.get(r, "u"), node)),
                                       ("b", (d, line.length), (node, self.get(r, "v")))):
            cid = f"{pid}~{tag}{suffix}"
            self.add(id=cid, u=u, v=v, line=substring(line, a, b), **keep)
            ids.append(cid)
        self.children[pid] = ids
        for cid in ids:
            self.edited[cid] = "split"
        return node

    def join(self, x: float, y: float, e: dict, exclude=()) -> int:
        """The node an end at (x, y) joins: a kept node within snap, else a split of a kept
        link within snap, else a new free end."""
        m, snap = self.m, self.m.snap_m
        p = shapely.Point(x, y)
        best = (np.inf, -1)
        for n in m.node_tree.query(p, predicate="dwithin", distance=snap):
            d = float(np.hypot(*(m.net.xy[n] - (x, y))))
            if d < best[0] and any(self.kept(r) and r not in exclude for r in self.touching(int(n))):
                best = (d, int(n))
        if self.nodes:                           # the drawn nodes: those within snap, nearest first (ties: earliest)
            dd = np.hypot(self._nbuf[:len(self.nodes), 0] - x, self._nbuf[:len(self.nodes), 1] - y)
            for j in sorted(np.flatnonzero(dd <= snap), key=lambda j: (dd[j], j)):
                n, d = m.net.n + int(j), float(dd[j])
                if d >= best[0]:
                    break
                if any(self.kept(r) and r not in exclude for r in self.touching(n)):
                    best = (d, n)
                    break
        near = [(float(shapely.distance(m.net.lines[i], p)), int(i)) for i in
                m.tree.query(p, predicate="dwithin", distance=snap)]
        if self.x["line"]:                       # the drawn lines, in one vectorised test
            k = len(self.x["line"])                  # the lines as an array, kept and grown between calls
            buf, have = getattr(self, "_lbuf", (None, 0))
            if buf is None or k > len(buf):
                grown = np.empty(max(1024, 2 * k), object)
                if buf is not None:
                    grown[:have] = buf[:have]
                buf = grown
            if have < k:
                buf[have:k] = self.x["line"][have:k]
            self._lbuf = (buf, k)
            drawn = buf[:k]
            near += [(float(shapely.distance(drawn[j], p)), self.N + int(j))
                     for j in np.flatnonzero(shapely.dwithin(drawn, p, snap))]
        near = [(d, r) for d, r in near if r not in exclude and self.kept(r)]
        # THE NEARER OF A NODE AND A LINK, not a node before any line. An end drawn on a channel
        # is on that channel; taking a node up to `snap` (50 m) away instead moved the end to
        # somewhere else entirely, where nobody could see it. A node wins only if it is not
        # appreciably farther than the line (NODE_BIAS_M), so a join near a junction still uses it.
        if best[1] >= 0 and best[0] <= snap and (not near or best[0] <= min(near)[0] + NODE_BIAS_M):
            return best[1]
        if near:
            d, r = min(near)
            line = self.get(r, "line")
            at = float(line.project(p))
            if at < END_M:
                return self.get(r, "u")
            if line.length - at < END_M:
                return self.get(r, "v")
            return self.split_row(r, at, e)
        return self.new_node(x, y)

    def draw(self, e: dict, coords: list, link_id: str, origin: str, name: str = "",
             ohm: str = "", like: int | None = None, op: str = "") -> int | None:
        """A line from CRS84 coordinates, its ends autojoined. Returns its row, or None."""
        xs, ys = _TO_BNG.transform(*np.asarray(coords, float)[:, :2].T)
        pts = np.column_stack([xs, ys])
        exclude = (like,) if like is not None else ()
        a = self.join(*pts[0], e, exclude)
        b = self.join(*pts[-1], e, exclude)
        if a == b:
            self.unused.append({"uuid": e.get("uuid"), "why": NOT_ONE_NODE, "link_id": link_id})
            return None
        pts[0], pts[-1] = self.node_xy(a), self.node_xy(b)
        line = shapely.LineString(pts)
        carry = {}
        if like is not None:
            carry = {k: self.get(like, k) for k in ("form", "flag", "feat", "conn", "other",
                                                    "counted", "today", "why", "user")}
        r = self.add(id=link_id, u=a, v=b, line=line, name=name, origin=origin, ohm=ohm,
                     **({"form": "inlandRiver"} if like is None else carry))
        self.edited[link_id] = op or origin
        return r

    # -- the ops ------------------------------------------------------------------------
    def word(self, ids: list[str], to: str) -> None:
        for lid in ids:
            rows = self.resolve(str(lid))
            if not rows:
                self.unused.append({"why": "no such link", "link_id": str(lid)})
            for r in rows:
                self.set(r, "user", {"remove": 1, "restore": 2}.get(to, 0))
                rid = self.get(r, "id")
                if to in ("remove", "restore"):
                    self.edited[rid] = to
                else:
                    self.edited.pop(rid, None)

    def apply(self, e: dict) -> bool:
        """One folded event. True if it was one of the user's own ops (it counts as an edit)."""
        act, m = e.get("act"), self.m
        if act == "trace":
            c = TR.course(e) or TR.geometry(e)
            if c is None:
                self.unused.append({"uuid": e.get("uuid"), "why": "a trace with no line"})
                return False
            c = smooth_trace(e, c)        # a trace drawn before the smoothing existed
            return self.draw(e, c, "tr~" + _u8(e), "traced",
                             name=str(TR.field(e, "name", "") or ""), op="trace") is not None
        if act != "edit":
            return False
        p, op = TR.payload(e), TR.op_of(e)
        if op in ("", "delete"):
            ids = p.get("link_ids") or ([p["link_id"]] if p.get("link_id") else [])
            self.word([str(i) for i in ids], p.get("to") or ("remove" if op == "delete" else "unset"))
            return True
        if op == "rename":
            name = str(p.get("new_name") or "").strip()
            ids = p.get("link_ids") or ([p["link_id"]] if p.get("link_id") else [])
            rows = [q for i in ids for q in self.resolve(str(i))]
            if not rows:
                self.unused.append({"uuid": e.get("uuid"), "why": "rename: no such link"})
                return False
            for r in rows:
                self.set(r, "name", name)
            return True
        if op == "split":
            rows = self.resolve(str(TR.field(e, "link_id")))
            if not rows:
                self.unused.append({"uuid": e.get("uuid"), "why": "split: no such link"})
                return False
            pt = shapely.Point(*_TO_BNG.transform(float(TR.field(e, "lon")), float(TR.field(e, "lat"))))
            d, r = min((float(shapely.distance(self.get(r, "line"), pt)), r) for r in rows)
            line = self.get(r, "line")
            at = float(line.project(pt))
            if at < END_M or line.length - at < END_M:
                self.unused.append({"uuid": e.get("uuid"), "why": "split: at an end of the link"})
                return False
            self.split_row(r, at, e)
            return True
        if op in ("realign", "adopt"):
            c = TR.geometry(e)
            if c is None:
                self.unused.append({"uuid": e.get("uuid"), "why": f"{op}: no line"})
                return False
            if op == "adopt":
                oid = str(TR.field(e, "ohm_id"))
                lid = "ohm~" + oid
                live = self.resolve(lid)
                if live:                                    # adopted already: adopting again
                    self.word([lid], "restore")             # at most puts it back
                    return True
                return self.draw(e, c, lid, "adopted", name=str(TR.field(e, "name", "") or ""),
                                 ohm=oid, op="adopt") is not None
            rows = self.resolve(str(TR.field(e, "link_id")))
            if not rows:
                self.unused.append({"uuid": e.get("uuid"), "why": "realign: no such link"})
                return False
            mid = shapely.LineString(np.column_stack(
                _TO_BNG.transform(*np.asarray(c, float)[:, :2].T))).interpolate(0.5, normalized=True)
            r = min(rows, key=lambda q: float(shapely.distance(self.get(q, "line"), mid)))
            lid, name = self.get(r, "id"), self.get(r, "name")
            self.set(r, "dead", True)
            self.alias.pop(lid, None)
            made = self.draw(e, c, lid, self.get(r, "origin"), name=name,
                             ohm=self.get(r, "ohm"), like=r, op="realign")
            if made is None:                                # not made: the old line stands
                self.set(r, "dead", False)
                self.alias.pop(lid, None)
                if r >= self.N:
                    self.alias[lid] = r
                return False
            return True
        if op == "infra":                                  # a point of the infrastructure layer placed, moved or removed
            iid, to = str(TR.field(e, "infra_id")), str(TR.field(e, "to"))
            d = self.infra.setdefault(iid, {})
            if to == "remove":
                d["removed"] = True
            elif to in ("add", "move"):
                d.pop("removed", None)
                d["lon"], d["lat"] = float(TR.field(e, "lon")), float(TR.field(e, "lat"))
                d["x"], d["y"] = _TO_BNG.transform(d["lon"], d["lat"])
                if to == "add":
                    d.update(add=True, type=str(TR.field(e, "type", "bridge") or "bridge"), name=str(TR.field(e, "infra_name", "") or ""))
                    for k in ("earliest", "latest"):
                        v = TR.field(e, k, None)
                        d[k] = None if v in (None, "") else int(v)
            else:
                self.unused.append({"uuid": e.get("uuid"), "why": f"infra: unknown action {to!r}"})
                return False
            return True
        if op == "review":
            fid, verdict = str(TR.field(e, "feature_id")), TR.field(e, "verdict")
            if fid.startswith(("lost:", "task:", "infra:", "names:")):          # a Lost waterways item: reviewed, nothing to edit
                (self.lost_done.add if verdict == "done" else self.lost_done.discard)(fid)
                return True
            j = m.feature_no.get(fid)
            if j is None:                       # the id has moved: the links it was made on say where
                for lid in TR.field(e, "link_ids", None) or []:
                    k = m.idx.get(str(lid))
                    if k is not None and m.feat[k] >= 0:
                        j = int(m.feat[k])
                        break
            if j is None:
                self.unused.append({"uuid": e.get("uuid"), "why": f"review: no feature {fid}"})
                return False
            if verdict in ("proxy", "remove", "done"):   # done: looked at, left as the rule has it
                self.decision[j] = verdict
            else:
                self.decision.pop(j, None)
            # A suggestion by the rule (`auto`) stands in until a person says something else; it
            # does not count as reviewed. Any later verdict replaces it.
            if TR.field(e, "auto", False) and verdict == "proxy":
                self.auto[j] = str(TR.field(e, "why", "") or "suggested stand-in")
            else:
                self.auto.pop(j, None)
            return True
        self.unused.append({"uuid": e.get("uuid"), "why": f"unknown op {op!r}"})
        return False


class State:
    """The network for one log and policy, with what the page asks of it."""

    def __init__(self, m: Model, w: _Work, edits: int, extra_joins=()) -> None:
        net = m.net
        N, X = w.N, len(w.x["id"])
        self.m, self.N, self.X, self.edits = m, N, X, edits
        self.unused = w.unused
        self.ids = np.concatenate([m.link_ids, np.array(w.x["id"], str)]) if X else m.link_ids
        U = self.u = np.concatenate([net.u, np.array(w.x["u"], int)])
        V = self.v = np.concatenate([net.v, np.array(w.x["v"], int)])
        self.n = net.n + len(w.nodes)
        self.xy = np.vstack([net.xy, np.array(w.nodes, float).reshape(-1, 2)])
        z = np.concatenate([net.z, np.full(len(w.nodes), np.nan)])
        # Outlets: the network's, and the ends of traced channels the owner has joined to the sea (outlets-traced.csv).
        self.outlets = _traced_outlets(net.outlets, self.xy, net.n)
        cat = lambda base, k, dt: np.concatenate([base, np.array(w.x[k], dt)])  # noqa: E731
        self.dead = cat(w.dead, "dead", bool)
        user = cat(w.user, "user", np.int8)
        flag = cat(m.flag, "flag", np.int8)
        feat = cat(m.feat, "feat", np.int32)
        conn = cat(m.connector, "conn", bool)
        self.other = cat(m.other, "other", bool)
        self.counted = cat(net.counted, "counted", bool)
        self.today = cat(m.today, "today", bool)
        self.origin = np.concatenate([np.full(N, "survey", object),
                                      np.array(w.x["origin"], object)])
        self.length = np.concatenate([net.length, np.array([ln.length for ln in w.x["line"]], float)])
        code = np.zeros(max(len(m.features), 1), np.int8)
        for j, d in w.decision.items():
            code[j] = {"proxy": 1, "remove": 2, "done": 3}[d]
        dec = np.where(feat >= 0, code[np.maximum(feat, 0)], 0)
        autof = np.zeros(max(len(m.features), 1), bool)
        for j in w.auto:
            autof[j] = True
        self.auto_why = dict(w.auto)
        self.autol = np.where(feat >= 0, autof[np.maximum(feat, 0)], False)
        self.dec, self.feat, self.flag = dec, feat, flag
        keepl = np.where(feat >= 0, m.keepf[np.maximum(feat, 0)], False)
        rule = (flag > 0) & (dec != 1) & ~keepl if w.policy == "removed" else np.zeros_like(dec, bool)
        self.user_removed = user == 1
        removed = (user == 1) | ((user != 2) & ((dec == 2) | rule))
        removed &= ~self.dead
        on_cut = np.zeros(self.n, bool)
        on_cut[U[removed]] = on_cut[V[removed]] = True
        orphan = conn & (on_cut[U] | on_cut[V]) & ~removed & ~self.dead
        self.removed = removed | orphan
        self.orphan = orphan
        self.user = user
        self.alive = ~self.dead & ~self.removed
        view = View(self.n, U, V, self.xy, z, self.outlets, net.from_db)
        self.joins = P.joined(view, self.alive, self.removed, m.within, m.rise) + list(extra_joins)
        self.piece = view.pieces(self.alive, self.joins)
        good = np.zeros(self.piece.max() + 1, bool)
        good[self.piece[self.outlets]] = True
        self.connected = self.alive & good[self.piece[U]]
        self.edited = w.edited
        self.renames = w.renames
        self.x_lines = w.x["line"]
        self.x_why = w.x["why"]
        self.x_name = np.array(w.x["name"], object)
        self.x_form = np.array(w.x["form"], object)
        self.x_ohm = w.x["ohm"]
        self.lost_done = w.lost_done
        self.infra_ops = w.infra
        self.x_ll = [lonlat(np.asarray(ln.coords)) for ln in w.x["line"]]
        self.x_tree = shapely.STRtree(w.x["line"]) if X else None
        self._feat_km = None
        live_out = np.zeros(self.n, bool)
        live_out[U[self.alive]] = live_out[V[self.alive]] = True
        ew = np.concatenate([m.ew, np.ones(X, bool)])
        self.ew = ew
        # Cut off: a piece with no outlet that holds water the modern network had connected, or new
        # lines; its never-connected links (a join or trace has tied them in) are part of it.
        unc = self.alive & ~self.connected & self.counted & ew
        hot = np.zeros(int(self.piece.max()) + 1, bool)
        hot[self.piece[U[unc & (self.today | (self.origin != "survey"))]]] = True
        lost = unc & hot[self.piece[U]]
        self.lost = lost
        self.summary = {
            "outlets": int(live_out[self.outlets].sum()),
            "connected_km": round(float(self.length[self.connected & self.counted & ew].sum()) / 1000, 1),
            "cutoff_km": round(float(self.length[lost].sum()) / 1000, 1),
            "edits": edits, "joins": len(self.joins)}

    # -- per-link text -----------------------------------------------------------------
    def name(self, i: int) -> str:
        return str(self.renames.get(i, self.m.names[i]) if i < self.N else self.x_name[i - self.N])

    def form(self, i: int) -> str:
        return str(self.m.forms[i] if i < self.N else self.x_form[i - self.N])

    def state(self, i: int) -> str:
        if self.removed[i]:
            return "removed"
        if self.origin[i] in NEW_ORIGINS:
            return "new"
        return "water" if self.connected[i] else "cutoff"

    def why(self, i: int) -> str:
        if self.user_removed[i]:
            return "taken out by you"
        if self.dec[i] == 2:
            return "reviewed: removed"
        if self.orphan[i]:
            return "joined only to a removed channel"
        base = str(self.m.why[i] if i < self.N else self.x_why[i - self.N])
        if self.removed[i]:
            return base or ("a reservoir" if self.flag[i] == RESERVOIR else "flagged")
        if self.user[i] == 2:
            return "put back by you"
        if self.dec[i] == 1:
            if self.autol[i]:
                return "suggested stand-in: " + self.auto_why.get(int(self.feat[i]), "")
            return "kept as a proxy for a lost channel"
        f = int(self.feat[i])
        if f >= 0 and self.m.keepf[f] and self.dec[i] == 0:
            return "no open evidence settles it: kept, listed for review"
        return ""

    def link_id(self, i: int) -> str:
        return str(self.ids[i])

    # -- what the page asks --------------------------------------------------------------
    def box(self, bbox: list[float], most_km: float = 60) -> dict:
        m = self.m
        w, s, e, n = (float(q) for q in bbox)
        (x0, x1), (y0, y1) = _TO_BNG.transform([w, e], [s, n])
        if max(x1 - x0, y1 - y0) > most_km * 1000:
            return self.overview(bbox)
        window = shapely.box(x0, y0, x1, y1)
        rows = [(int(i), m.coords[i]) for i in m.tree.query(window, predicate="intersects")
                if not self.dead[i] and m.ew[i]]
        if self.x_tree is not None:
            rows += [(self.N + int(j), self.x_ll[j])
                     for j in self.x_tree.query(window, predicate="intersects")
                     if not self.dead[self.N + j]]
        names = self.m.features
        out = []
        for i, c in rows:
            lid = self.link_id(i)
            j = int(self.feat[i])
            out.append({"type": "Feature", "properties": {
                "link_id": lid, "name": self.name(i), "form": self.form(i),
                "state": self.state(i), "flag": FLAG_NAME[int(self.flag[i])],
                "feature_id": names[j]["feature_id"] if j >= 0 else "",
                "decision": {0: "", 1: "proxy", 2: "remove", 3: "done"}[int(self.dec[i])],
                "why": self.why(i), "edited": self.edited.get(lid, ""),
                "km": round(float(self.length[i]) / 1000, 3),
                "connected": bool(self.connected[i])},
                "geometry": {"type": "LineString", "coordinates": c.tolist()}})
        if self.joins:
            ja = np.array([j[0] for j in self.joins])
            jb = np.array([j[1] for j in self.joins])
            lo = np.minimum(self.xy[ja], self.xy[jb])
            hi = np.maximum(self.xy[ja], self.xy[jb])
            hit = np.flatnonzero((hi[:, 0] >= x0) & (lo[:, 0] <= x1) & (hi[:, 1] >= y0)
                                 & (lo[:, 1] <= y1))
            if len(hit):
                ends = lonlat(np.vstack([self.xy[ja[hit]], self.xy[jb[hit]]]))
                k = len(hit)
                for q in range(k):
                    out.append({"type": "Feature", "properties": {"state": "join"},
                                "geometry": {"type": "LineString",
                                             "coordinates": [ends[q].tolist(), ends[k + q].tolist()]}})
        return {"type": "FeatureCollection", "features": out, "summary": self.summary}

    # -- the whole country: only what matters at this scale -----------------------------
    def overview(self, bbox: list[float], budget: int = OV_BUDGET) -> dict:
        """The network for a box too big to draw link by link (D-125, low zoom).

        A link is drawn when the km of network upstream of it (`Model.importance`) reaches the
        threshold for the box's size (`ov_tier`), which falls as the box shrinks towards
        `MOST_KM`. Always drawn whatever their size: links the user has touched, drawn or
        adopted lines, and every cut-off piece of the tier's `piece_km` or more, so that what an
        edit stranded stays in sight. Removed links come in at a quarter of the threshold.
        Geometry is simplified to the tier's tolerance. If the answer would pass `budget` bytes
        the threshold is raised for the importance-ranked links only, never for the always-drawn."""
        m, N = self.m, self.N
        w, s, e, n = (float(q) for q in bbox)
        (x0, x1), (y0, y1) = _TO_BNG.transform([w, e], [s, n])
        side = max(x1 - x0, y1 - y0) / 1000
        tier = ov_tier(side)
        thr, tol, piece_km, dp = OV_TIERS[tier]
        pad = side * 50                                           # 5%, in metres
        net = m.net
        ux, uy = net.xy[net.u, 0], net.xy[net.u, 1]
        vx, vy = net.xy[net.v, 0], net.xy[net.v, 1]
        inbox = (((ux >= x0 - pad) & (ux <= x1 + pad) & (uy >= y0 - pad) & (uy <= y1 + pad))
                 | ((vx >= x0 - pad) & (vx <= x1 + pad) & (vy >= y0 - pad) & (vy <= y1 + pad)))
        live = inbox & ~self.dead[:N] & m.ew
        imp = m.importance()
        purple = (self.alive & ~self.connected & self.ew
                  & (self.today | (self.origin != "survey")))
        pk = np.bincount(self.piece[self.u[purple]], weights=self.length[purple] / 1000,
                         minlength=int(self.piece.max()) + 1)
        pcs = pk[self.piece[self.u]]
        small = purple & (pcs >= piece_km) & (pcs <= OV_WHOLE_KM)     # shown whole
        big = purple & (pcs > OV_WHOLE_KM)                             # shown by importance, quartered
        touched = np.zeros(N, bool)
        for lid in self.edited:
            i = m.idx.get(lid)
            if i is not None:
                touched[i] = True
        must = live & (small[:N] | touched)
        rank = np.where(self.removed[:N] | big[:N], imp * 4, imp)
        rest = live & ~must & (rank >= thr)
        idx = np.flatnonzero(must | rest)
        coords = self._ov_coords(idx, tier, tol, dp)
        out = [self._ov_feature(i, c, m.features) for i, c in zip(idx.tolist(), coords)]
        sizes = np.array([len(json.dumps(f, separators=(",", ":"))) + 1 for f in out])
        if sizes.sum() > budget:                       # keep the most important that fit
            fixed = must[idx]
            room = budget - int(sizes[fixed].sum())
            cand = np.flatnonzero(~fixed)
            cand = cand[np.argsort(-rank[idx[cand]], kind="stable")]
            keep = cand[np.cumsum(sizes[cand]) <= room]
            thr = float(rank[idx[keep[-1]]]) if len(keep) else float(thr)
            mask = fixed.copy()
            mask[keep] = True
            out = [f for f, k in zip(out, mask) if k]
        names = m.features
        if self.x_tree is not None:
            window = shapely.box(x0, y0, x1, y1)
            for j in self.x_tree.query(window, predicate="intersects"):
                if not self.dead[N + j]:
                    out.append(self._ov_feature(N + int(j), self.x_ll[j].tolist(), names))
        return {"type": "FeatureCollection", "features": out, "summary": self.summary,
                "overview": True, "tier": tier, "threshold_km": round(float(thr), 1),
                "tolerance_m": tol}

    def _ov_coords(self, idx: np.ndarray, tier: int, tol: float, dp: int) -> list:
        cache = self.m.ov_cache
        miss = [i for i in idx.tolist() if (tier, i) not in cache]
        if miss:
            lines = self.m.net.lines[miss]
            if tol:
                lines = shapely.simplify(lines, tol)
            xy, owner = shapely.get_coordinates(lines, return_index=True)
            lon, lat = _TO_WGS.transform(xy[:, 0], xy[:, 1])
            ll = np.round(np.column_stack([lon, lat]), dp)
            for i, part in zip(miss, np.split(ll, np.flatnonzero(np.diff(owner)) + 1)):
                cache[(tier, i)] = part.tolist()
        return [cache[(tier, i)] for i in idx.tolist()]

    def _ov_feature(self, i: int, c, names) -> dict:
        lid = self.link_id(i)
        st = self.state(i)
        j = int(self.feat[i])
        p = {"link_id": lid, "state": st, "km": round(float(self.length[i]) / 1000, 2)}
        for k, val in (("name", self.name(i)), ("flag", FLAG_NAME[int(self.flag[i])]),
                       ("feature_id", names[j]["feature_id"] if j >= 0 else ""),
                       ("decision", {0: "", 1: "proxy", 2: "remove", 3: "done"}[int(self.dec[i])]),
                       ("edited", self.edited.get(lid, "")),
                       ("why", self.why(i) if st != "water" else "")):
            if val:
                p[k] = val
        return {"type": "Feature", "properties": p,
                "geometry": {"type": "LineString", "coordinates": c}}

    def review(self, kind: str, limit: int = 100000, min_km: float = 0.1) -> dict:
        m = self.m
        if kind in ("cutoff", "isolated"):
            return self._cutoff(limit, min_km, kind)
        if kind == "loose":
            return self._loose(limit)
        if kind == "retrace":
            return self._retrace(limit)
        if kind == "lost":
            return self._lost(limit)
        if kind == "tasks":
            return self._tasks(limit)
        if kind == "infra":
            return self._infra(limit)
        if kind == "names":
            return self._names(limit)
        want = {"canal": CANAL, "reservoir": RESERVOIR}[kind]
        info = m.info()
        live = ~self.dead & (self.feat >= 0) & self.ew
        F = max(len(m.features), 1)
        km = np.bincount(self.feat[live], self.length[live] / 1000, minlength=F)
        cnt = np.bincount(self.feat[live], minlength=F)
        gone = np.bincount(self.feat[live & self.removed], minlength=F)
        items = []
        # Reviewed: a verdict, or any hand on its links (put back, remove, delete, split, realign).
        # (A split alone is not: its halves are the same feature, still to be reviewed.)
        touched = ((self.dec != 0) & ~self.autol) | (self.user != 0)
        hand = {i for i, op in self.edited.items() if op not in ("split", "") and not i.startswith(("tr~", "ohm~"))}
        if hand:
            touched = touched | np.array([str(i) in hand for i in self.ids], bool)
        reviewed = set(np.unique(self.feat[touched & (self.feat >= 0)]).tolist())
        rows = np.flatnonzero(live)
        rows = rows[np.argsort(self.feat[rows], kind="stable")]
        cut = np.searchsorted(self.feat[rows], np.arange(F + 1))
        for j, f in enumerate(m.features):
            if f["kind"] != want or cnt[j] == 0 or j in reviewed:
                continue
            mine = rows[cut[j]:cut[j + 1]][:LINK_CAP]
            items.append({"feature_id": f["feature_id"], "name": f["name"], "km": round(float(km[j]), 2),
                          "lon": info[j]["lon"], "lat": info[j]["lat"], "bbox": info[j]["bbox"],
                          "why": f["why"], "flag": FLAG_NAME[want],
                          "state": "removed" if gone[j] * 2 >= cnt[j] else "water",
                          "n_links": int(cnt[j]), "link_ids": [self.link_id(int(q)) for q in mine],
                          "_c": info[j]["coast"]})
        items.sort(key=lambda d: (-d["km"], d["_c"], d["feature_id"]))
        for d in items:
            del d["_c"]
        return {"kind": kind, "total": len(items), "items": items[:limit]}

    def _cutoff(self, limit: int, min_km: float, kind: str = "cutoff") -> dict:
        """Pieces with no outlet. "cutoff": water that had one in the modern network. "isolated"
        (D-128): water OS Open Rivers never connected to the sea, in a piece with none of the
        former, that the join rules could not repair: a gap to trace, or a real sink."""
        m = self.m
        unc = self.alive & ~self.connected & self.ew
        hot = np.zeros(int(self.piece.max()) + 1, bool)
        hot[self.piece[self.u[unc & (self.today | (self.origin != "survey"))]]] = True
        if kind == "loose":
            mask = unc            # every piece with no outlet, of either class, however small
        else:
            mask = (unc & hot[self.piece[self.u]]) if kind == "cutoff" else (unc & ~hot[self.piece[self.u]] & self.counted)
        idx = np.flatnonzero(mask)
        if not len(idx):
            return {"kind": kind, "total": 0, "items": []}
        pc = self.piece[self.u[idx]]
        order = np.argsort(pc, kind="stable")
        idx, pc = idx[order], pc[order]
        starts = np.flatnonzero(np.r_[True, pc[1:] != pc[:-1]])
        coast = m.coast()
        # Where a piece was cut from the network: a node it shares with a link that is out
        # (removed by the user, the rule or a verdict). Of several, the one nearest the coast.
        gone = self.removed & ~self.dead
        on_gone = np.zeros(self.n, bool)
        on_gone[self.u[gone]] = on_gone[self.v[gone]] = True
        reach = np.full(self.n, np.inf)
        reach[:m.net.n] = coast
        items = []
        for a, b in zip(starts, np.r_[starts[1:], len(idx)]):
            rows = idx[a:b]
            km = float(self.length[rows][self.counted[rows]].sum()) / 1000
            if km < min_km:
                continue
            nu = np.minimum(np.where(self.u[rows] < m.net.n, coast[np.minimum(self.u[rows], m.net.n - 1)], np.inf),
                            np.where(self.v[rows] < m.net.n, coast[np.minimum(self.v[rows], m.net.n - 1)], np.inf))
            near = int(rows[int(np.argmin(nu))])
            first = min(self.link_id(int(q)) for q in rows)
            pts = np.vstack([self.xy[self.u[rows]], self.xy[self.v[rows]]])
            b0, b1 = pts.min(0), pts.max(0)
            (w, s), (e, n) = _TO_WGS.transform(*b0), _TO_WGS.transform(*b1)
            w, e, s, n = min(w, e), max(w, e), min(s, n), max(s, n)     # grid north is not true north
            lon, lat = _TO_WGS.transform(*self.xy[self.u[near]])
            ends = np.unique(np.concatenate([self.u[rows], self.v[rows]]))
            ends = ends[on_gone[ends]]
            if len(ends):
                at = int(ends[np.argmin(reach[ends])])
                bx, by = _TO_WGS.transform(*self.xy[at])
                brk = {"lon": round(bx, DP), "lat": round(by, DP), "where": "removed link"}
            else:
                brk = {"lon": round((w + e) / 2, DP), "lat": round((s + n) / 2, DP),
                       "where": "middle of the piece"}
            was_cut = bool(hot[self.piece[self.u[rows[0]]]])
            items.append({"feature_id": {"cutoff": "cut:", "isolated": "iso:", "loose": "loose:"}[kind] + hashlib.sha1(first.encode()).hexdigest()[:10],
                          "name": next((self.name(int(q)) for q in rows if self.name(int(q))), ""),
                          "km": round(km, 2), "lon": round(lon, DP), "lat": round(lat, DP),
                          "bbox": [round(min(w, e), DP), round(min(s, n), DP), round(max(w, e), DP), round(max(s, n), DP)],
                          "why": ("cut off from every outlet" if (kind == "cutoff" or (kind == "loose" and was_cut)) else
                                  "never connected to the sea in OS Open Rivers: trace the missing link, or leave it if the water sinks"),
                          "flag": "", "state": "cutoff",
                          "n_links": int(len(rows)), "break": brk,
                          "link_ids": [self.link_id(int(q)) for q in rows[:LINK_CAP]],
                          "_c": float(nu.min())})
        items.sort(key=lambda d: (-d["km"], d["_c"], d["feature_id"]))
        for d in items:
            del d["_c"]
        return {"kind": kind, "total": len(items), "items": items[:limit]}

    LOST = Path(__file__).resolve().parents[2] / "data" / "interim" / "precanal" / "lost-waterways.json"

    def _lost(self, limit: int) -> dict:
        """Lost waterways (restricted, D-117; `tools/tracer/gen_lost.py`): lines in a restricted dataset
        that no line of the network follows. Full mode only: the server refuses it in open mode.
        An item leaves once lines drawn since cover 60% of it, within 100 m. No verdict."""
        if not self.LOST.exists():
            return {"kind": "lost", "total": 0, "items": []}
        items = [it for it in json.loads(self.LOST.read_text())["items"] if it["feature_id"] not in self.lost_done]
        drawn = [self.x_lines[j] for j in range(self.X)
                 if self.alive[self.N + j] and not self.removed[self.N + j] and self.origin[self.N + j] in NEW_ORIGINS]
        if drawn:
            tree = shapely.STRtree(drawn)
            keep = []
            for it in items:
                pts = shapely.points(np.asarray(it["pts"]))
                idx, d = tree.query_nearest(pts, return_distance=True, all_matches=False)
                dist = np.full(len(pts), np.inf)
                dist[idx[0]] = d
                if (dist <= 100).mean() < 0.6:
                    keep.append(it)
            items = keep
        items = [{k: v for k, v in it.items() if k != "pts"} for it in items]
        return {"kind": "lost", "total": len(items), "items": items[:limit]}

    INFRA = Path(__file__).resolve().parents[2] / "data" / "interim" / "precanal" / "infra-flagged.json"

    def _infra(self, limit: int) -> dict:
        """Crossings dated before 1550 with no water within 150 m (`tools/tracer/gen_infra.py`). An item leaves
        when a line of the network comes within 150 m of its point, or when it is marked Reviewed."""
        if not self.INFRA.exists():
            return {"kind": "infra", "total": 0, "items": []}
        items = []
        for it in json.loads(self.INFRA.read_text())["items"]:
            if it["feature_id"] in self.lost_done:
                continue
            op = self.infra_ops.get(it["feature_id"].split(":", 1)[1], {})
            if op.get("removed"):
                continue
            if "x" in op:                                  # the owner has moved it: judge it where it now is
                pad = 0.0025
                it = {**it, "x": op["x"], "y": op["y"], "lon": round(op["lon"], 5), "lat": round(op["lat"], 5),
                      "bbox": [op["lon"] - pad, op["lat"] - pad, op["lon"] + pad, op["lat"] + pad]}
            items.append(it)
        live = np.flatnonzero(self.alive & ~self.removed)
        lines = np.concatenate([np.asarray(self.m.net.lines, object), np.array(self.x_lines, object)]) if self.X \
            else np.asarray(self.m.net.lines, object)
        tree = shapely.STRtree(lines[live])
        pts = shapely.points([it["x"] for it in items], [it["y"] for it in items])
        near = set(tree.query(pts, predicate="dwithin", distance=150.0)[0].tolist()) if len(items) else set()
        keep = [{k: v for k, v in it.items() if k not in ("x", "y")} for n, it in enumerate(items) if n not in near]
        return {"kind": "infra", "total": len(keep), "items": keep[:limit]}

    TASKS = Path(__file__).resolve().parents[2] / "data" / "interim" / "precanal" / "tasks.json"

    def _tasks(self, limit: int) -> dict:
        """Jobs for the owner after a rebuild (`tools/tracer/gen_tasks.py`). An item leaves when it is
        settled: `until` "settled" = none of its links is alive and cut off; "connected" = every link
        is alive and connected to an outlet. Reviewed (`task:<n>`, verdict done) also takes it off."""
        if not self.TASKS.exists():
            return {"kind": "tasks", "total": 0, "items": []}
        pos = {}
        for i, v in enumerate(self.ids):
            pos[str(v)] = i
        keep = []
        for it in json.loads(self.TASKS.read_text())["items"]:
            if it["feature_id"] in self.lost_done:
                continue
            rows = [pos[i] for i in it.get("link_ids", []) if i in pos]
            live = [r for r in rows if self.alive[r] and not self.removed[r]]
            if it.get("until") == "connected":
                if rows and len(live) == len(rows) and all(self.connected[r] for r in live):
                    continue
            elif not any(not self.connected[r] for r in live):
                continue
            keep.append({k: v for k, v in it.items() if k != "until"})
        return {"kind": "tasks", "total": len(keep), "items": keep[:limit]}

    def unnamed_chains(self) -> dict:
        """The unnamed traced (and Oksanen-adopted) links, grouped into chains that run between confluences: two
        links belong to one chain only if they meet at a node where exactly two live links meet, so a chain
        never crosses a confluence. Also, for each chain, the name it simply continues: a chain end at such a
        node whose other link is named (a river is not renamed where nothing joins it), unless the two ends
        disagree. Returns {"chains": [[row...]...] in drawing order, "names": array of per-link names,
        "touch": {node: [names of live links there]}, "continues": {chain index: name}}."""
        N = self.N
        names = np.array([self.name(i) for i in range(len(self.ids))], object)
        live = self.alive & ~self.removed
        deg = np.bincount(np.concatenate([self.u[live], self.v[live]]), minlength=self.n)
        oks = {q for q in range(N, len(self.ids)) if self.origin[q] == "adopted" and str(self.x_ohm[q - N]).startswith("oks:")}
        cand = [int(q) for q in np.flatnonzero(live & (names == "")) if q >= N and (self.origin[q] == "traced" or q in oks)]
        parent = {q: q for q in cand}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        first: dict[int, list[int]] = defaultdict(list)
        for q in cand:
            for n in (int(self.u[q]), int(self.v[q])):
                if deg[n] == 2:
                    first[n].append(q)
        for qs in first.values():
            for q in qs[1:]:
                parent[find(q)] = find(qs[0])
        runs: dict[int, list[int]] = defaultdict(list)
        for q in cand:
            runs[find(q)].append(q)
        chains = sorted((sorted(v) for v in runs.values()), key=min)
        at: dict[int, list[str]] = defaultdict(list)
        for q in np.flatnonzero(live & (names != "")):
            for n in (int(self.u[q]), int(self.v[q])):
                if names[q] not in at[n]:
                    at[n].append(str(names[q]))
        continues: dict[int, str] = {}
        inc: dict[int, list[int]] = defaultdict(list)
        for q in np.flatnonzero(live):
            inc[int(self.u[q])].append(int(q))
            inc[int(self.v[q])].append(int(q))
        for k, qs in enumerate(chains):
            ends = defaultdict(int)
            for q in qs:
                ends[int(self.u[q])] += 1
                ends[int(self.v[q])] += 1
            got = set()
            for n, d in ends.items():
                if d != 1:
                    continue
                # walk on from this end through plain joins (two live links), over unnamed links of any origin,
                # to the first named link; a junction or a dead end stops the walk with nothing found
                prev, node, seen = set(qs), n, 0
                while deg[node] == 2 and seen < 200:
                    nxt = [int(q) for q in inc.get(node, []) if q not in prev]
                    if len(nxt) != 1:
                        break
                    q = nxt[0]
                    if names[q] != "":
                        got.add(str(names[q]))
                        break
                    prev.add(q)
                    node = int(self.v[q]) if int(self.u[q]) == node else int(self.u[q])
                    seen += 1
            if len(got) == 1:
                continues[k] = next(iter(got))
                continue
            # Between two junctions: a name carried by links at both ends is the stretch's own (a side channel or
            # braid of that river), if it is the only name the two ends share.
            free = [n for n, d in ends.items() if d == 1]
            if len(free) >= 2:
                common = set.intersection(*[set(at.get(n, [])) for n in free])
                if len(common) == 1:
                    continues[k] = next(iter(common))
        # Several hops: a short run of unnamed chains (at most HOPS) that is the only way between two links of one
        # name takes that name, whichever way it flows. A river is not renamed across a tributary or two.
        HOPS = 12
        free: dict[int, list[int]] = {}
        by_node: dict[int, list[int]] = defaultdict(list)
        for k, qs in enumerate(chains):
            cnt: dict[int, int] = defaultdict(int)
            for q in qs:
                cnt[int(self.u[q])] += 1
                cnt[int(self.v[q])] += 1
            free[k] = [n for n, d in cnt.items() if d == 1]
            for n in free[k]:
                by_node[n].append(k)
        found: dict[tuple, list[list[int]]] = defaultdict(list)       # (nodes, name) -> the paths between them

        def walk(node, name, start, path, nodes):
            for k in by_node.get(node, []):
                if k in path:
                    continue
                for far in free[k]:
                    if far == node or far in nodes:
                        continue
                    if name in at.get(far, []):
                        found[(frozenset((start, far)), name)].append(path + [k])
                    elif len(path) + 1 < HOPS:
                        walk(far, name, start, path + [k], nodes | {far})
        for t in [n for n in by_node if at.get(n)]:
            for name in at[t]:
                walk(t, name, t, [], {t})
        multi: dict[int, set[str]] = defaultdict(set)
        for (_, name), paths in found.items():
            uniq = {tuple(sorted(p)) for p in paths}
            if len(uniq) == 1:
                for k in paths[0]:
                    multi[k].add(name)
        for k, got in multi.items():
            if k not in continues and len(got) == 1:
                continues[k] = next(iter(got))
        # A chain whose two ends each meet only unnamed OS Open Rivers links is just the join across a gap in the OS
        # data: there is nothing to name it from, and the owner asked for those not to be queued.
        gap: set[int] = set()
        for k, qs in enumerate(chains):
            ends = defaultdict(int)
            for q in qs:
                ends[int(self.u[q])] += 1
                ends[int(self.v[q])] += 1
            free = [n for n, d in ends.items() if d == 1]
            if len(free) < 2:
                continue
            ok = True
            for n in free:
                other = [int(q) for q in np.flatnonzero(live & ((self.u == n) | (self.v == n))) if q not in qs]
                if not other or any(names[q] != "" or self.origin[q] in NEW_ORIGINS for q in other):
                    ok = False
                    break
            if ok:
                gap.add(k)
        # A very short chain (under SHORT_M) joining an unnamed OS line to a junction is a connector, not a river: it
        # stays unnamed and is not queued.
        for k, qs in enumerate(chains):
            if k in gap or k in continues or sum(self.length[q] for q in qs) >= SHORT_M:
                continue
            ends = defaultdict(int)
            for q in qs:
                ends[int(self.u[q])] += 1
                ends[int(self.v[q])] += 1
            free = [n for n, d in ends.items() if d == 1]
            if len(free) != 2:
                continue
            kinds = []
            for n in free:
                other = [int(q) for q in np.flatnonzero(live & ((self.u == n) | (self.v == n))) if q not in qs]
                if other and all(names[q] == "" and self.origin[q] not in NEW_ORIGINS for q in other):
                    kinds.append("os")
                else:
                    kinds.append("junction" if deg[n] >= 3 else "")
            if sorted(kinds) == ["junction", "os"]:
                gap.add(k)
        return {"chains": chains, "names": names, "touch": at, "continues": continues, "gap": gap}

    def _pair_order(self, c: dict, queue: list[int]) -> list[int]:
        """The Names queue in the order drawn, except that stretches on either side of a single unnamed stretch
        come one after the other, then that stretch: name the two with the same name and the one between takes it
        (the shared-name rule), so it never needs asking. `queue` and the result are chain indexes."""
        chains = c["chains"]
        inq = set(queue)
        ends: dict[int, list[int]] = {}
        at_node: dict[int, list[int]] = defaultdict(list)
        for k in queue:
            cnt: dict[int, int] = defaultdict(int)
            for q in chains[k]:
                cnt[int(self.u[q])] += 1
                cnt[int(self.v[q])] += 1
            ends[k] = [n for n, d in cnt.items() if d == 1]
            for n in ends[k]:
                at_node[n].append(k)
        mids: dict[int, list[tuple[int, list[int]]]] = defaultdict(list)   # chain -> [(middle, chains on the far side)]
        middle: set[int] = set()
        for m in queue:
            if len(ends[m]) != 2:
                continue
            a, b = ([x for x in at_node[n] if x != m] for n in ends[m])
            if a and b:
                middle.add(m)
                for x in a:
                    mids[x].append((m, b))
                for y in b:
                    mids[y].append((m, a))
        order, seen = [], set()
        for seed in [k for k in queue if k not in middle] + [k for k in queue if k in middle]:
            todo = [seed]
            while todo:
                k = todo.pop(0)
                if k in seen or k not in inq:
                    continue
                seen.add(k)
                order.append(k)
                follow = []
                for m, far in mids.get(k, []):
                    follow += [y for y in far if y not in seen and y not in middle] + [m]
                todo = follow + todo
        return order

    def _names(self, limit: int) -> dict:
        """Hand-traced (and Oksanen-adopted) channels with no name, one chain between confluences at a time, in the
        order they were drawn. A chain that simply continues a named river leaves the list: it is named at the next
        rebuild (`infer_names.py`), so naming one stretch settles those downstream as far as the next confluence.
        It also leaves when any of its links is named, removed, or marked Reviewed (`names:<first link id>`).
        `hints` are the names of the live links that touch the chain."""
        N = self.N
        c = self.unnamed_chains()
        items, continued = [], {}
        for k, qs in enumerate(c["chains"]):
            fid = "names:" + self.link_id(qs[0])
            if k in c["continues"]:
                continued[fid] = c["continues"][k]
                continue
            if k in c["gap"] or fid in self.lost_done:
                continue
            items.append((k, qs))
        keep = self._pair_order(c, [k for k, _ in items])
        by_k = dict(items)
        items = [(k, by_k[k]) for k in keep]
        out = []
        for k, qs in items:
            fid = "names:" + self.link_id(qs[0])
            hints: list[str] = []
            for q in qs:
                for n in (int(self.u[q]), int(self.v[q])):
                    for h in c["touch"].get(n, []):
                        if h not in hints:
                            hints.append(h)
            pts = np.vstack([np.asarray(self.x_ll[q - N]) for q in qs])
            mid = np.asarray(self.x_ll[qs[len(qs) // 2] - N])
            m = mid[len(mid) // 2]
            out.append({"feature_id": fid, "name": "", "km": round(float(self.length[qs].sum()) / 1000, 2),
                          "lon": float(m[0]), "lat": float(m[1]),
                          "bbox": [float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())],
                          "why": "unnamed " + ("trace" if self.origin[qs[0]] == "traced" else "adopted line")
                                 + (f"; touches {', '.join(hints[:4])}" if hints else "; touches no named water"),
                          "hints": hints[:8], "n_links": len(qs),
                          "link_ids": [self.link_id(q) for q in qs[:LINK_CAP]]})
        return {"kind": "names", "total": len(out), "items": out[:limit], "continued": continued}

    def _retrace(self, limit: int) -> dict:
        """Lines adopted from OpenHistoricalMap (CC BY-SA 2.0), to be retraced from the maps so the
        release does not carry that licence. One item per OHM way still in the network. Nothing has
        a verdict: an item leaves when every link of the way is removed or deleted. Trace the
        replacement first and join it, then remove the adopted line, or the water it carried is cut off."""
        by: dict[str, list[int]] = {}
        for q in np.flatnonzero(self.alive & ~self.removed & (self.origin == "adopted")):
            q = int(q)
            if str(self.x_ohm[q - self.N]).startswith("oks:"):     # Oksanen's, CC BY 4.0: attributed, not retraced
                continue
            by.setdefault(str(self.x_ohm[q - self.N]), []).append(q)
        items = []
        for oid, rows in sorted(by.items()):
            pts = [self.xy[self.u[q]] for q in rows] + [self.xy[self.v[q]] for q in rows]
            ll = [_TO_WGS.transform(*p) for p in pts]
            w, e = min(a for a, _ in ll), max(a for a, _ in ll)
            so, no = min(b for _, b in ll), max(b for _, b in ll)
            pad = 0.002
            items.append({"feature_id": "ohm:" + oid, "name": self.name(rows[0]),
                          "km": round(float(self.length[rows].sum()) / 1000, 2),
                          "lon": round((w + e) / 2, DP), "lat": round((so + no) / 2, DP),
                          "bbox": [round(w - pad, DP), round(so - pad, DP), round(e + pad, DP), round(no + pad, DP)],
                          "why": f"adopted from OpenHistoricalMap way {oid} (CC BY-SA 2.0): retrace it from the maps, join the new line, then remove this one",
                          "flag": "", "state": "water", "n_links": len(rows),
                          "link_ids": [self.link_id(q) for q in rows[:LINK_CAP]]})
        return {"kind": "retrace", "total": len(items), "items": items[:limit]}

    def _loose(self, limit: int) -> dict:
        """The loose ends the flow model cannot take (D-129): every piece with no outlet, of either
        class and of any size, and every link that starts and ends at the same node (an OS error that
        no routing can pass). Nothing has a verdict; an item leaves when the water is connected,
        wiped, or the loop is deleted."""
        d = self._cutoff(limit, 0.0, "loose")
        m = self.m
        loops = np.flatnonzero(self.alive & self.ew & (self.u == self.v))
        for q in loops:
            q = int(q)
            lon, lat = _TO_WGS.transform(*self.xy[self.u[q]])
            e = 1e-4
            d["items"].append({"feature_id": "loop:" + hashlib.sha1(self.link_id(q).encode()).hexdigest()[:10],
                               "name": self.name(q), "km": round(float(self.length[q]) / 1000, 3),
                               "lon": round(lon, DP), "lat": round(lat, DP),
                               "bbox": [round(lon - 5 * e, DP), round(lat - 5 * e, DP), round(lon + 5 * e, DP), round(lat + 5 * e, DP)],
                               "why": "starts and ends at the same node, so no flow can pass it: delete it, or realign it to the channel it should follow",
                               "flag": "", "state": "water", "n_links": 1,
                               "break": {"lon": round(lon, DP), "lat": round(lat, DP), "where": "the loop's node"},
                               "link_ids": [self.link_id(q)]})
        d["total"] = len(d["items"])
        return d

    HINT = re.compile(r"drain|sewer|dyke|dike", re.I)

    def chain(self, link_id: str, skip: set[str] | frozenset = frozenset()) -> dict:
        """The run of drains, sewers and dykes this link belongs to: every link still in the network
        whose name says so and which is joined to it through others that do (any node, either direction).
        Links in `skip` (early evidence: built before 1600 in the restricted set, or in Oksanen's courses) are
        not taken, and stop the run. For the editor's Remove: one click takes the run."""
        at = np.flatnonzero(self.ids == str(link_id))
        if not len(at):
            return {"error": "no such link"}
        r = int(at[0])
        names = np.array([self.name(i) for i in range(len(self.ids))], object)
        hit = np.fromiter((bool(self.HINT.search(n)) for n in names), bool, len(names))
        ok = hit & self.alive & ~self.removed & (self.u != self.v)
        if skip:
            ok &= ~np.isin(self.ids, list(skip))
        if not ok[r]:
            return {"link_ids": [str(link_id)] if self.alive[r] and not self.removed[r] else [], "km": 0.0, "kept_early": int(str(link_id) in skip)}
        rows = np.flatnonzero(ok)
        nn = self.n
        g = coo_matrix((np.ones(len(rows)), (self.u[rows], self.v[rows])), shape=(nn, nn))
        _, lab = connected_components(g, directed=False)
        mine = rows[lab[self.u[rows]] == lab[self.u[r]]]
        early_edge = 0
        if skip:
            near = self.alive & ~self.removed & np.isin(self.ids, list(skip)) & hit
            nodes = set(self.u[mine].tolist()) | set(self.v[mine].tolist())
            early_edge = int(sum(1 for q in np.flatnonzero(near) if self.u[q] in nodes or self.v[q] in nodes))
        return {"link_ids": [str(i) for i in self.ids[mine]], "km": round(float(self.length[mine].sum()) / 1000, 2),
                "kept_early": early_edge}

    def within(self, ring_ll, skip: set[str] | frozenset = frozenset()) -> dict:
        """Every link still in the network that lies mostly (more than half its length) inside the
        polygon `ring_ll` (lon/lat), for the editor's Remove-by-polygon. Links in `skip` (early
        evidence) are left out and counted. Hand-drawn lines are taken too: the user drew the polygon."""
        import shapely
        xy = np.array(_TO_BNG.transform(*np.asarray(ring_ll, float).T)).T
        poly = shapely.Polygon(xy)
        if not poly.is_valid:
            poly = shapely.make_valid(poly)
        lines = np.concatenate([np.asarray(self.m.net.lines, object), np.array(self.x_lines, object)]) if self.X \
            else np.asarray(self.m.net.lines, object)
        live = np.flatnonzero(self.alive & ~self.removed)
        b = shapely.bounds(lines[live])
        x0, y0, x1, y1 = poly.bounds
        near = live[(b[:, 2] >= x0) & (b[:, 0] <= x1) & (b[:, 3] >= y0) & (b[:, 1] <= y1)]
        if not len(near):
            return {"link_ids": [], "km": 0.0, "kept_early": 0}
        shapely.prepare(poly)
        g = lines[near]
        inside = shapely.length(shapely.intersection(g, poly))
        tot = np.maximum(shapely.length(g), 1e-9)
        take = near[inside / tot > 0.5]
        early = np.isin(self.ids[take], list(skip)) if skip else np.zeros(len(take), bool)
        take = take[~early]
        return {"link_ids": [str(i) for i in self.ids[take]],
                "km": round(float(self.length[take].sum()) / 1000, 2), "kept_early": int(early.sum())}

    def patch(self, link_id: str) -> dict:
        """The water this link is part of, for the editor's Wipe: every link of its piece still in
        the network, but only when the piece reaches no outlet. A piece that does is a river system,
        and wiping it is refused. Hand-drawn and adopted lines stay (they are the user's work)."""
        at = np.flatnonzero(self.ids == str(link_id))
        if not len(at):
            return {"error": "no such link"}
        r = int(at[0])
        if not self.alive[r]:
            return {"removed": True, "link_ids": [], "km": 0.0}
        if self.connected[r]:
            return {"connected": True, "link_ids": [], "km": 0.0}
        mine = self.alive & (self.piece[self.u] == self.piece[self.u[r]])
        take = mine & (self.origin == "survey")
        return {"link_ids": [str(i) for i in self.ids[take]],
                "km": round(float(self.length[take].sum()) / 1000, 2),
                "kept_drawn": int((mine & ~take).sum())}

    def diff(self, before: "State") -> dict:
        """What changed from `before` to this state, link by link (by id, so split children and
        drawn lines compare too): water newly cut off, and water newly reaching an outlet. Each
        side: km (counted, England and Wales, as the summary counts), number of links, their
        bounding box and a point on the largest, and up to LINK_CAP ids."""
        N, idx = self.N, self.m.idx

        def side(now_mask: np.ndarray, then_mask: np.ndarray) -> dict:
            # Base rows are the same link in both states, so they compare by row (a million of
            # them: np.isin on object ids took minutes). Only rows made by a log compare by id,
            # and a base id may have moved to such a row (realign) or back.
            then_x = {str(i) for i in before.ids[N:][then_mask[N:]]}
            was_base = lambda i: (i in idx and bool(then_mask[idx[i]])) or i in then_x  # noqa: E731
            rows = np.flatnonzero(now_mask[:N] & ~then_mask[:N])
            if then_x:
                rows = rows[[self.link_id(int(q)) not in then_x for q in rows]] if len(rows) else rows
            extra = [N + int(j) for j in np.flatnonzero(now_mask[N:])
                     if not was_base(self.link_id(N + int(j)))]
            rows = np.concatenate([rows, np.array(extra, int)]).astype(int)
            if not len(rows):
                return {"km": 0.0, "n_links": 0, "link_ids": []}
            km = float(self.length[rows][self.counted[rows] & self.ew[rows]].sum()) / 1000
            pts = np.vstack([self.xy[self.u[rows]], self.xy[self.v[rows]]])
            (w, s), (e, n) = _TO_WGS.transform(*pts.min(0)), _TO_WGS.transform(*pts.max(0))
            big = int(rows[int(np.argmax(self.length[rows]))])
            mx, my = (self.xy[self.u[big]] + self.xy[self.v[big]]) / 2
            lon, lat = _TO_WGS.transform(mx, my)
            return {"km": round(km, 2), "n_links": int(len(rows)),
                    "bbox": [round(min(w, e), DP), round(min(s, n), DP), round(max(w, e), DP), round(max(s, n), DP)],
                    "lon": round(lon, DP), "lat": round(lat, DP),
                    "link_ids": [self.link_id(int(q)) for q in rows[:LINK_CAP]]}
        return {"cut": side(self.lost, before.lost),
                "joined": side(self.connected & ~self.dead, before.connected & ~before.dead),
                "summary": self.summary, "before": before.summary}

    def adopted(self) -> set[str]:
        return {self.x_ohm[j] for j in range(self.X)
                if self.x_ohm[j] and not self.dead[self.N + j] and not self.removed[self.N + j]}


TRACED_OUTLETS = Path(__file__).resolve().parents[1] / "precanal" / "outlets-traced.csv"


def _traced_outlets(base: np.ndarray, xy: np.ndarray, n0: int) -> np.ndarray:
    """`base` plus the traced-channel nodes listed in outlets-traced.csv (a node within 5 m of each row; a row
    that finds none is skipped, since the channel may have been withdrawn)."""
    if not TRACED_OUTLETS.exists() or len(xy) <= n0:
        return base
    import csv
    extra = []
    with TRACED_OUTLETS.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = np.hypot(*(xy[n0:] - (float(r["e"]), float(r["n"]))).T)
            if d.min() <= 5:
                extra.append(n0 + int(np.argmin(d)))
    return np.union1d(base, extra) if extra else base


def _fork(w: _Work) -> _Work:
    """A copy of a half-made network that can be edited without touching the original (the model is shared)."""
    import copy
    memo = {id(w.m): w.m}
    for ln in w.x["line"]:                      # lines are never changed once made: share them
        memo[id(ln)] = ln
    c = object.__new__(_Work)
    for k, v in w.__dict__.items():
        c.__dict__[k] = v if k == "m" else copy.deepcopy(v, memo)
    return c


def base_work(m: Model, base: list[dict], policy: str = "removed") -> dict:
    """The network after the base log alone, kept so that a request need only replay what it adds
    (`replay(..., resume=...)`). Replaying thousands of drawn lines on every edit was the slow part."""
    w = _Work(m, policy)
    folded = TR.fold(base)[0]
    n = 0
    for e in folded:
        n += bool(w.apply(e))
    return {"m": m, "policy": policy, "work": w, "n": n, "uuids": [e["uuid"] for e in folded]}


def replay(m: Model, events: list[dict], policy: str = "removed", extra_joins=(), resume: dict | None = None) -> State:
    """THE function: the network for this log. Used by the server and by `bin/rewt precanal`.
    `resume`: a `base_work` result; used only if the folded log begins with exactly its events,
    otherwise (a withdrawal of a base event, an edit dated before one) the whole log is replayed."""
    assert policy in ("removed", "present"), policy
    folded = TR.fold(events)[0]
    if resume and resume["m"] is m and resume["policy"] == policy:
        ids = resume["uuids"]
        if len(folded) >= len(ids) and [e["uuid"] for e in folded[:len(ids)]] == ids:
            w, n = _fork(resume["work"]), resume["n"]
            for e in folded[len(ids):]:
                n += bool(w.apply(e))
            return State(m, w, n, extra_joins)
    w = _Work(m, policy)
    n = 0
    for e in folded:
        n += bool(w.apply(e))
    return State(m, w, n, extra_joins)


def unconnected_km(s: State) -> float:
    """What `precanal` reports: other water alive and not connected, in km."""
    return float(s.length[s.other & s.alive & ~s.connected & s.counted].sum()) / 1000.0
