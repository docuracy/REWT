#!/usr/bin/env python3
"""The network editor, served from this machine (D-123, D-124, D-125).

    bin/trace [port] [--mode open|full] [--lost]

`open` (the default) decides the canals from open evidence only (OS form and name, structures,
topology, OpenHistoricalMap, public gazetteers) with a stated default for what that leaves
undetermined; `full` adds the restricted evidence and stays on this machine. The mode is
printed at start and shown by /api/summary.

Serves `docs/` and a JSON API, all `POST` (the contract is DESIGN-D125.md):

    /api/channels   {bbox, events, policy}   every link in the box, with state and why; a box over
                                             60 km gets the overview (`overview: true`): the larger
                                             rivers and every cut-off piece, simplified
    /api/summary    {events, policy}         connected / cut-off km after the log
    /api/piece      {link_id, events, policy}   the cut-off water a link is part of (Wipe)
    /api/review     {kind, events, policy}   unreviewed canal / reservoir / cut-off features
    /api/ohm        {bbox, events}           OpenHistoricalMap channels, unlinked, adoptable
    /api/reservoir  {feature_id}             a reservoir's outline
    /api/diff       {events, policy, without} what the log changed against the same log without
                                             the events named (uuids): water newly cut off and
                                             newly connected, with ids, extent and km

The page sends its own log with each request and the server replays it
(`netstate.replay`, the function `bin/rewt precanal` uses too). Nothing is written: the
page's log remains the record.

Bound to 127.0.0.1 only. In `full` mode the answers rest on restricted evidence (D-117) and are
not to be served to anyone else; in `open` mode the restricted task queue under
`docs/trace/tasks/restricted/` is not served at all.
"""

from __future__ import annotations

import functools
import hashlib
import http.server
import json
import sys
import threading
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "precanal")]

sys.path.insert(0, str(ROOT / "tools" / "tracer"))

import netstate as NS  # noqa: E402
import run as P  # noqa: E402

MOST_KM = NS.MOST_KM  # a box wider or taller than this gets the overview (netstate.State.overview), not every link
KEEP = 4              # replayed states held, by stamp
ACTS = ("edit", "trace", "withdraw")


def _load_guides():
    """(geometries, STRtree), properties: the restricted set's deduplicated lines and Oksanen's two course files."""
    import glob
    import tempfile
    import zipfile

    import geopandas as gpd
    import numpy as np
    import shapely
    geoms, props = [], []
    s = P.EV.restricted_set_lines()
    s["k"] = (s.geometry.length / 1000).round(1)
    s = s.drop_duplicates(["NAME", "k"])
    for _, r in s.iterrows():
        if r.geometry is None or r.geometry.is_empty:
            continue
        op = r.opened if r.opened == r.opened else None
        geoms.append(r.geometry)
        props.append({"src": "restricted_set", "name": str(r.NAME or ""), "cls": str(r.cls),
                      "opened": None if op is None else int(op), "closed": str(r.CLOSED) if r.CLOSED else ""})
    okdir = ROOT.parent / "premodern-rivers" / "data" / "raw" / "oksanen"
    with tempfile.TemporaryDirectory() as t:
        for f, cls in (("direct_evidence", "direct"), ("indirect_evidence", "indirect")):
            z = okdir / f"{f}.zip"
            if not z.exists():
                continue
            zipfile.ZipFile(z).extractall(f"{t}/{f}")
            g = gpd.read_file(glob.glob(f"{t}/{f}/**/*.shp", recursive=True)[0]).set_crs(27700, allow_override=True)
            for k, (_, r) in enumerate(g.iterrows()):
                if r.geometry is None or r.geometry.is_empty:
                    continue
                geoms.append(r.geometry)
                props.append({"src": "oksanen", "name": str(r.get("Name") or ""), "cls": cls,
                              "evidence": str(r.get("Class") or ""), "key": f"{cls[0]}{k}"})
    arr = np.empty(len(geoms), object)
    arr[:] = geoms
    return (arr, shapely.STRtree(arr)), props


class Channels:
    """The network and the rule's verdicts, loaded once; the state for a log, on request."""

    def __init__(self, mode: str = "open") -> None:
        self.net = net = P.Network()
        self.key = P.waterways(net)
        self.mode = mode
        self.v = P.decide(net, self.key, mode, P.stats(net, self.key),
                          P.edge_structures(net, self.key), release=(mode == "open"))
        if mode == "open":
            assert not self.v["restricted"].any(), "open mode used restricted evidence"
        self.model = NS.Model(net, self.key, self.v)
        self.base = P.events_from(None)[0]
        self.lock = threading.Lock()
        self.cache: dict[str, NS.State] = {}
        self._ohm = self._rv = None

    def state(self, events: list[dict], policy: dict | None = None) -> NS.State:
        flagged = (policy or {}).get("flagged", "removed")
        if flagged not in ("removed", "present"):
            raise ValueError("policy.flagged is 'removed' or 'present'")
        mine = [e for e in events if isinstance(e, dict) and e.get("act") in ACTS]
        stamp = flagged + ":" + hashlib.sha1(",".join(sorted(
            str(e.get("uuid")) for e in mine)).encode()).hexdigest()
        with self.lock:
            hit = self.cache.pop(stamp, None)
            if hit is None:
                if not hasattr(self, "_bw"):
                    self._bw = {}                                 # the network after the base log alone, per policy
                bw = self._bw.get(flagged)
                if bw is None:
                    bw = self._bw[flagged] = NS.base_work(self.model, self.base, flagged)
                hit = NS.replay(self.model, self.base + mine, flagged, resume=bw)
            self.cache[stamp] = hit                       # most recent last
            while len(self.cache) > KEEP:
                del self.cache[next(iter(self.cache))]
            return hit

    def box(self, bbox, events, policy=None) -> dict:
        out = self.state(events, policy).box(bbox, MOST_KM)
        early = self.early()
        if early:
            for f in out.get("features", []):
                e = early.get(f["properties"].get("link_id"))
                if e:
                    f["properties"]["early"] = e
        return out

    def early(self) -> dict:
        """link_id -> "restricted_set" | "oksanen" for survey links named drain, sewer, dyke or dike that lie along
        a the restricted set line dated before 1600 (1600 itself is his earliest slice, not a date) or along one of
        Oksanen's courses (navigable before 1348). Empty unless --lost: the evidence is restricted."""
        if not getattr(self, "lost", False):
            return {}
        if getattr(self, "_early", None) is None:
            import numpy as np
            import shapely
            with self.lock:
                if getattr(self, "_guides", None) is None:
                    self._guides = _load_guides()
            (geoms, tree), props = self._guides
            hint = NS.State.HINT
            names = self.model.names
            out = {}
            idx = [i for i in range(len(names)) if hint.search(str(names[i]))]
            lines = self.model.net.lines
            for i in idx:
                ln = lines[i]
                if ln.length <= 0:
                    continue
                pts = shapely.line_interpolate_point(ln, np.linspace(0, ln.length, max(2, int(ln.length // 25) + 1)))
                hits = tree.query(pts, predicate="dwithin", distance=40.0)
                by = {}
                for pi, gi in zip(*hits):
                    q = props[gi]
                    if q["src"] == "restricted_set" and not (q.get("opened") and q["opened"] < 1600):
                        continue
                    by.setdefault(q["src"], set()).add(int(pi))
                share = {k: len(v) / len(pts) for k, v in by.items()}
                if share.get("restricted_set", 0) >= 0.5:
                    out[str(self.model.link_ids[i])] = "restricted_set"
                elif share.get("oksanen", 0) >= 0.5:
                    out[str(self.model.link_ids[i])] = "oksanen"
            self._early = out
        return self._early

    # -- the infrastructure points (bridges, fords, ferries, weirs, mills) --------------------------------
    INFRA_GPKG = ROOT / "data" / "interim" / "precanal" / "release" / "rewt-c1550-open-infrastructure.gpkg"

    def infra(self, bbox, events, policy=None) -> dict:
        """Points of the infrastructure layer in `bbox` (lon/lat), with what the owner has added, moved or removed
        (the `infra` op) applied. Open data throughout, so served in every mode."""
        import geopandas as gpd
        import numpy as np
        from pyproj import Transformer
        with self.lock:
            if getattr(self, "_infra", None) is None:
                if not self.INFRA_GPKG.exists():
                    self._infra = False
                else:
                    g = gpd.read_file(self.INFRA_GPKG)
                    self._infra = {"id": g["id"].to_numpy(), "x": g.geometry.x.to_numpy(), "y": g.geometry.y.to_numpy(),
                                   "type": g["type"].to_numpy(), "name": g["name"].fillna("").to_numpy(),
                                   "latest": g["latest_year"].to_numpy(), "earliest": g["earliest_year"].to_numpy(),
                                   "pre1550": g["pre1550"].to_numpy(), "flag": g["no_watercourse"].to_numpy(),
                                   "sources": g["sources"].to_numpy()}
        if not self._infra:
            return {"type": "FeatureCollection", "features": [], "available": False}
        d = self._infra
        ops = self.state(events, policy).infra_ops if events is not None else {}
        to27 = Transformer.from_crs(4326, 27700, always_xy=True)
        to_ll = Transformer.from_crs(27700, 4326, always_xy=True)
        w, s_, e, n = bbox
        (x0, x1), (y0, y1) = to27.transform([w, e], [s_, n])
        x, y = d["x"].copy(), d["y"].copy()
        keep = np.ones(len(x), bool)
        pos = {str(i): k for k, i in enumerate(d["id"])}
        for iid, o in ops.items():
            k = pos.get(iid)
            if k is None:
                continue
            if o.get("removed"):
                keep[k] = False
            elif "x" in o:
                x[k], y[k] = o["x"], o["y"]
        feats = []
        for k in np.flatnonzero(keep & (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)):
            lon, lat = to_ll.transform(x[k], y[k])
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                          "properties": {"id": str(d["id"][k]), "type": str(d["type"][k]), "name": str(d["name"][k]),
                                         "latest": None if d["latest"][k] != d["latest"][k] else int(d["latest"][k]),
                                         "earliest": None if d["earliest"][k] != d["earliest"][k] else int(d["earliest"][k]),
                                         "pre1550": bool(d["pre1550"][k]), "flag": bool(d["flag"][k]),
                                         "sources": str(d["sources"][k]), "moved": str(d["id"][k]) in ops}})
        for iid, o in ops.items():
            if o.get("add") and not o.get("removed") and x0 <= o["x"] <= x1 and y0 <= o["y"] <= y1:
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(o["lon"], 6), round(o["lat"], 6)]},
                              "properties": {"id": iid, "type": o["type"], "name": o["name"], "latest": o.get("latest"),
                                             "earliest": o.get("earliest"), "pre1550": o.get("latest") is not None and o["latest"] < 1550,
                                             "flag": False, "sources": "tracer", "moved": False}})
        return {"type": "FeatureCollection", "features": feats, "available": True}

    # -- the restricted set's and Oksanen's courses, as coloured guides (restricted, D-117; --lost only) ---------
    def guides(self, bbox, events=None, policy=None) -> dict:
        """Lines of the restricted set (restricted) and Oksanen (CC BY 4.0, ADS) in `bbox` (lon/lat), for the
        tracer's guide layers. Served only with --lost or in full mode; otherwise {"enabled": false}."""
        if not getattr(self, "lost", False):
            return {"enabled": False, "type": "FeatureCollection", "features": []}
        import numpy as np
        import shapely
        from pyproj import Transformer
        with self.lock:
            if getattr(self, "_guides", None) is None:
                self._guides = _load_guides()
        g27, props = self._guides
        to27 = Transformer.from_crs(4326, 27700, always_xy=True)
        w, s_, e, n = bbox
        x0, y0 = to27.transform(w, s_)
        x1, y1 = to27.transform(e, n)
        env = shapely.box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        if env.area > 80e3 ** 2:
            return {"enabled": True, "tooBig": True, "type": "FeatureCollection", "features": []}
        hit = g27[1].query(env, predicate="intersects")
        to_ll = Transformer.from_crs(27700, 4326, always_xy=True)
        feats = []
        taken = self.state(events, policy).adopted() if events is not None else set()
        for i in hit.tolist():
            for pn, ln in enumerate(shapely.get_parts(shapely.simplify(g27[0][i], 5.0))):
                if ln.geom_type != "LineString" or ln.is_empty:
                    continue
                xs, ys = to_ll.transform(*np.array(ln.coords)[:, :2].T)
                pr = props[i]
                if pr["src"] == "oksanen":
                    oid = f"oks:{pr['key']}-{pn}"
                    pr = {**pr, "oks_id": oid, "adopted": oid in taken}
                feats.append({"type": "Feature", "properties": pr,
                              "geometry": {"type": "LineString",
                                           "coordinates": [[round(a, 5), round(b, 5)] for a, b in zip(xs, ys)]}})
        return {"enabled": True, "type": "FeatureCollection", "features": feats}

    # -- OpenHistoricalMap, unlinked from the network -----------------------------------
    def ohm(self, bbox, events, policy=None) -> dict:
        try:
            if self._ohm is None:
                import ohm as OH  # tools/tracer/ohm.py, written by another session
                gdf = OH.load()
                self._ohm = (gdf, shapely.STRtree(gdf.geometry.to_numpy()))
        except Exception as err:
            return {"type": "FeatureCollection", "features": [], "available": False,
                    "error": f"OHM channels are not available: {err}"[:200]}
        gdf, tree = self._ohm
        w, s, e, n = (float(x) for x in bbox)
        (x0, x1), (y0, y1) = NS._TO_BNG.transform([w, e], [s, n])
        if max(x1 - x0, y1 - y0) > MOST_KM * 1000:
            return {"tooBig": True, "features": []}
        adopted = self.state(events, policy).adopted()
        out = []
        for i in tree.query(shapely.box(x0, y0, x1, y1), predicate="intersects"):
            r = gdf.iloc[int(i)]
            geoms = list(getattr(r.geometry, "geoms", [r.geometry]))
            for g in geoms:
                ll = NS.lonlat(np.asarray(g.coords)[:, :2])
                out.append({"type": "Feature", "properties": {
                    "ohm_id": str(r["ohm_id"]), "name": str(r.get("name") or ""),
                    "adopted": str(r["ohm_id"]) in adopted},
                    "geometry": {"type": "LineString", "coordinates": ll.tolist()}})
        return {"type": "FeatureCollection", "features": out, "available": True}

    def reservoir(self, feature_id: str) -> dict:
        try:
            if self._rv is None:
                import reservoirs as RV
                self._rv = {f["feature_id"]: f for f in RV.features(self.net)}
        except Exception as err:
            return {"available": False, "error": f"reservoirs are not available: {err}"[:200]}
        f = self._rv.get(feature_id)
        if f is None:
            return {"available": True, "found": False}
        poly = f.get("polygon_27700")
        geom = None
        if poly is not None:
            geom = shapely.transform(poly, lambda a: np.column_stack(
                NS._TO_WGS.transform(a[:, 0], a[:, 1])))
            geom = json.loads(shapely.to_geojson(geom))
        j = self.model.feature_no.get(feature_id)
        return {"available": True, "found": True, "feature_id": feature_id,
                "name": f.get("name", ""), "geometry": geom,
                "n_links": int(len(f["link_idx"])) if "link_idx" in f else 0,
                "km": round(float(self.net.length[f["link_idx"]].sum()) / 1000, 2)
                if "link_idx" in f else None, "in_editor": j is not None}


class Handler(http.server.SimpleHTTPRequestHandler):
    channels: Channels

    def log_message(self, *args) -> None:
        pass

    def end_headers(self) -> None:
        # Never let the browser keep a module: one stale file among the new ones fails the
        # whole import graph, and the page then sits on "starting…" with no message.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _closed(self) -> bool:
        """In open mode nothing derived from restricted evidence is served, whatever the page asks."""
        if getattr(self.channels, "mode", "open") == "open" and "/tasks/restricted/" in self.path:
            self.send_error(404)
            return True
        return False

    def do_GET(self) -> None:
        if not self._closed():
            super().do_GET()

    def do_HEAD(self) -> None:
        if not self._closed():
            super().do_HEAD()

    def answer(self, path: str, ask: dict):
        c, ev, pol = self.channels, ask.get("events", []), ask.get("policy")
        if path == "/api/channels":
            return c.box(ask["bbox"], ev, pol)
        if path == "/api/summary":
            return {**c.state(ev, pol).summary, "mode": c.mode}
        if path == "/api/review":
            if ask.get("kind") == "lost" and not getattr(c, "lost", False):
                return {"kind": "lost", "total": 0, "items": []}          # restricted: only with --lost or full mode (D-117)
            return c.state(ev, pol).review(ask["kind"], int(ask.get("limit", 100000)))
        if path == "/api/piece":
            return c.state(ev, pol).patch(str(ask["link_id"]))
        if path == "/api/chain":
            return c.state(ev, pol).chain(str(ask["link_id"]), frozenset(c.early()))
        if path == "/api/infra":
            return c.infra(ask["bbox"], ask.get("events", []), ask.get("policy"))
        if path == "/api/within":
            return c.state(ev, pol).within(ask["ring"], frozenset(c.early()))
        if path == "/api/guides":
            return c.guides(ask["bbox"], ask.get("events"), ask.get("policy"))
        if path == "/api/ohm":
            return c.ohm(ask["bbox"], ev, pol)
        if path == "/api/reservoir":
            return c.reservoir(str(ask["feature_id"]))
        if path == "/api/diff":
            gone = {str(u) for u in ask.get("without", [])}
            then = [e for e in ev if not (isinstance(e, dict) and str(e.get("uuid")) in gone)]
            return c.state(ev, pol).diff(c.state(then, pol))
        return None

    def do_POST(self) -> None:
        # The page this server serves, and no other site open in the same browser.
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin", "")
        if (host.split(":")[0] not in ("localhost", "127.0.0.1")
                or (origin and origin != f"http://{host}")):
            self.send_error(403)
            return
        if self.path not in ("/api/channels", "/api/summary", "/api/review", "/api/ohm", "/api/guides", "/api/chain", "/api/within", "/api/infra",
                             "/api/reservoir", "/api/diff", "/api/piece"):
            self.send_error(404)
            return
        try:
            ask = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            body = json.dumps(self.answer(self.path, ask), separators=(",", ":")).encode()
        except Exception as err:                          # said to the page, not swallowed
            self.send_error(400, str(err)[:200])
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    args = sys.argv[1:]
    mode = "open"
    if "--mode" in args:
        i = args.index("--mode")
        mode = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    lost = "--lost" in args          # serve the Lost waterways worklist (restricted, D-117) in open mode too
    if lost:
        args.remove("--lost")
    if mode not in ("open", "full"):
        sys.exit("--mode is open or full")
    if mode == "full" and not P.EV.restricted_set_available()[0]:
        sys.exit("full mode needs the restricted evidence on this machine: " + P.EV.restricted_set_available()[1])
    port = int(args[0]) if args else 8765
    print(f"Reading the network ({mode} mode); this takes a minute.", flush=True)
    Handler.channels = Channels(mode)
    Handler.channels.lost = lost or mode == "full"
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", port), functools.partial(Handler, directory=str(ROOT / "docs")))
    print(f"Tracer:  http://localhost:{port}/trace/#cls=canal\n"
          f"         http://localhost:{port}/trace/#cls=reservoir\nCtrl-C stops it.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
