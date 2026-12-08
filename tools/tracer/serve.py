#!/usr/bin/env python3
"""The tracer, served from this machine, with the channels it can edit (D-123, D-124).

    bin/trace [port]

Serves `docs/` and one more thing, `POST /api/channels`: every channel in a box, with its
name, whether the pre-canal network keeps it, whether it still reaches an outlet, and why
it was removed. The page sends its own log with the request, so removals, restorations and
traces take effect at once. Nothing is written: the page's log remains the record.

Bound to 127.0.0.1 only. The answers rest on the restricted set's data (D-117) and are not to be
served to anyone else.
"""

from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "precanal")]

import run as P  # noqa: E402
from rewt import config  # noqa: E402

MOST_KM = 40          # a box wider or taller than this is refused: zoom in
DP = 5


class Channels:
    """The network and the rule's verdicts, loaded once; the state for a log, on request."""

    def __init__(self) -> None:
        self.net = net = P.Network()
        self.key = P.waterways(net)
        mode = "full" if P.EV.restricted_set_available()[0] else "open"
        self.v = P.decide(net, self.key, mode, P.stats(net, self.key),
                          P.edge_structures(net, self.key))
        self.tree = shapely.STRtree(net.lines)
        to_wgs = Transformer.from_crs(27700, 4326, always_xy=True)
        self.to_bng = Transformer.from_crs(4326, 27700, always_xy=True)
        xy, owner = shapely.get_coordinates(net.lines, return_index=True)
        lon, lat = to_wgs.transform(xy[:, 0], xy[:, 1])
        ll = np.round(np.column_stack([lon, lat]), DP)
        self.coords = np.split(ll, np.flatnonzero(np.diff(owner)) + 1)
        node_lon, node_lat = to_wgs.transform(net.xy[:, 0], net.xy[:, 1])
        self.node_ll = np.round(np.column_stack([node_lon, node_lat]), DP)
        self.names = net.e["name"].to_numpy()
        self.link_ids = net.e["link_id"].astype(str).to_numpy()
        self.why = dict(zip(self.v.index, self.v["why"]))
        self.base = P.events_from(None)[0]
        self.lock = threading.Lock()
        self.cache: tuple[str, tuple] = ("", ())

    def state(self, events: list[dict]) -> tuple:
        mine = [e for e in events if e.get("act") in ("edit", "trace", "withdraw")]
        stamp = ",".join(sorted(str(e.get("uuid")) for e in mine))
        with self.lock:
            if self.cache[0] != stamp or not self.cache[1]:
                net = self.net
                every = self.base + mine
                said = P.TR.edits(every)
                alive, removed = P.without(net, P.cut_mask(net, self.v, edits=said))
                joins = P.joined(net, alive, removed,
                                 float(config.param("precanal.join_within_m")),
                                 float(config.param("precanal.join_rise_m")))
                read = P.read_events(net, alive, every)
                joins += [(t["from_node"], t["to_node"], t["length_m"]) for t in read.links]
                self.cache = (stamp, (alive, net.connected(alive, joins), joins, said,
                                      len(read.links)))
            return self.cache[1]

    def box(self, bbox: list[float], events: list[dict]) -> dict:
        w, s, e, n = (float(x) for x in bbox)
        (x0, x1), (y0, y1) = self.to_bng.transform([w, e], [s, n])
        if max(x1 - x0, y1 - y0) > MOST_KM * 1000:
            return {"tooBig": True, "features": []}
        alive, connected, joins, said, traced = self.state(events)
        window = shapely.box(x0, y0, x1, y1)
        features = []
        for i in self.tree.query(window, predicate="intersects"):
            lid = self.link_ids[i]
            if alive[i]:
                state = "water" if connected[i] else "cutoff"
                why = "put back by you" if said.get(lid) == "restore" else ""
            else:
                state = "removed"
                why = ("taken out by you" if said.get(lid) == "remove"
                       else self.why.get(i, "joined only to a removed channel"))
            features.append({"type": "Feature", "properties": {
                "link_id": lid, "name": self.names[i], "state": state, "why": why,
                "edited": said.get(lid, "")},
                "geometry": {"type": "LineString", "coordinates": self.coords[i].tolist()}})
        for a, b, _ in joins:
            line = shapely.LineString([self.net.xy[a], self.net.xy[b]])
            if line.intersects(window):
                features.append({"type": "Feature", "properties": {"state": "join"},
                                 "geometry": {"type": "LineString", "coordinates": [
                                     self.node_ll[a].tolist(), self.node_ll[b].tolist()]}})
        return {"type": "FeatureCollection", "features": features,
                "edited": len(said), "traced": traced}


class Handler(http.server.SimpleHTTPRequestHandler):
    channels: Channels

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:
        # The page this server serves, and no other site open in the same browser.
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin", "")
        if (host.split(":")[0] not in ("localhost", "127.0.0.1")
                or (origin and origin != f"http://{host}")):
            self.send_error(403)
            return
        if self.path != "/api/channels":
            self.send_error(404)
            return
        try:
            ask = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            body = json.dumps(self.channels.box(ask["bbox"], ask.get("events", [])),
                              separators=(",", ":")).encode()
        except Exception as err:                          # said to the page, not swallowed
            self.send_error(400, str(err)[:200])
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print("Reading the network; this takes a minute.", flush=True)
    Handler.channels = Channels()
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
