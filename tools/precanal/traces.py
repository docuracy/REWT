"""Traced courses, read from the tracer's event log and made into links (D-121).

The tracer (`docs/trace/`) commits one JSON line per act to `traces/<login>/<batch>.jsonl`
on the `traces` branch. This module only READS that branch (`git show`, after an optional
`git fetch origin traces`), or a directory laid out the same way, which is how the tests
give it fixtures. It never writes to it.

What it does with the folded log:

- A `trace` on a canal (`cn-`) or reservoir (`rv-`) task whose two ends each lie within
  `precanal.trace_snap_m` of water left in the network becomes a link of origin `traced`.
  An end may meet a channel anywhere along it, not only at a junction: it is joined to the
  nearer end of that channel, which is the same connected water. An end that finds no
  water is named, and the trace is not used.
- An `edit` (D-124) is a person saying a channel should be taken out or put back, by link
  id. The latest word on a link wins; `unset` returns it to the rule.
- A canal task skipped as "the stream passes under the canal" joins each point where the
  canal cut that water to the nearest point where the same removed canal met water that
  still connects, within `precanal.under_within_m`.
- A canal task skipped as "the canal was this stream's channel" is a SUGGESTION that the
  waterway is adapted. It is reported and never applied: it is one contributor's reading
  of one sheet, and a verdict is a judgement only when a person writes it in
  `tools/precanal/waterways.csv`.

The fold follows the tracer's own order (`docs/trace/js/log.js`, `compareEvents`):
created, author, seq, uuid; events are idempotent by uuid. A `withdraw` has no defined
target in the tracer yet; one whose payload names an event's `uuid` (as `target` or
`withdraws`) removes that event, and any other is reported as unresolved.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]

# The tracer's quick-skip reasons for canal tasks (docs/trace/js/queue.js). A test holds
# these to the file, so a reworded button cannot silently stop being read.
PASSES_UNDER = "The stream passes under the canal, drawn as continuing"
WAS_CHANNEL = "The canal was this stream's channel, so the mark is wrong"
TASK_PREFIXES = ("cn-", "rv-")


def _same(reason: str, skip: str) -> bool:
    """A quick-skip reason, allowing a contributor to have added words after it."""
    norm = lambda s: " ".join(str(s).replace("’", "'").split()).casefold()  # noqa: E731
    return norm(reason).startswith(norm(skip))


def parse_jsonl(text: str) -> list[dict]:
    out = []
    for line in (text or "").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass        # as the tracer does: a corrupt line does not lose the rest
    return out


def load(source: str | Path, fetch: bool = False, repo: Path = ROOT) -> tuple[list[dict], str]:
    """Events from a directory (every *.jsonl under it) or a git ref of `repo` (every file
    under `traces/` on it). Returns (events, a description of where they came from)."""
    p = Path(source)
    if p.is_dir():
        files = sorted(p.rglob("*.jsonl"))
        events = [e for f in files for e in parse_jsonl(f.read_text(encoding="utf-8"))]
        return events, f"{len(files)} file(s) under {p}"
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True,  # noqa: E731
                                    capture_output=True, text=True).stdout
    if fetch:
        git("fetch", "--quiet", "origin", "traces")          # read-only on the remote
    ref = str(source)
    try:
        sha = git("rev-parse", "--verify", "--quiet", ref + "^{commit}").strip()
    except subprocess.CalledProcessError:
        return [], f"no ref {ref!r}: no traces read"
    files = [f for f in git("ls-tree", "-r", "--name-only", sha, "--", "traces/").splitlines()
             if f.endswith(".jsonl")]
    events = [e for f in files for e in parse_jsonl(git("show", f"{sha}:{f}"))]
    return events, f"{len(files)} file(s) at {ref} ({sha[:10]})"


def fold(events: list[dict]) -> tuple[list[dict], list[str]]:
    """Deduplicated, ordered, with resolvable withdrawals applied. Returns (events, notes)."""
    by = {e["uuid"]: e for e in events if isinstance(e, dict) and e.get("uuid")}
    order = sorted(by.values(), key=lambda e: (str(e.get("created", "")), str(e.get("author", "")),
                                               e.get("seq") or 0, e["uuid"]))
    notes, gone = [], set()
    for e in order:
        if e.get("act") != "withdraw":
            continue
        p = e.get("payload") or {}
        target = p.get("target") or p.get("withdraws") if isinstance(p, dict) else None
        if target in by:
            gone.add(target)
        else:
            notes.append(f"withdraw {e['uuid']} names no event; not applied")
    return [e for e in order if e["uuid"] not in gone and e.get("act") != "withdraw"], notes


def course(e: dict) -> list | None:
    """The traced LineString's coordinates (CRS84), or None."""
    p = e.get("payload")
    try:
        v = p["annotation"]["target"]["selector"]["value"]
    except (TypeError, KeyError):
        return None
    if isinstance(v, dict) and v.get("type") == "LineString" and len(v.get("coordinates", [])) >= 2:
        return v["coordinates"]
    return None


@dataclass
class Read:
    """What the log asks of the network."""
    links: list[dict] = field(default_factory=list)        # trace -> link, snapped
    edits: dict[str, str] = field(default_factory=dict)    # link id -> remove | restore
    under: list[dict] = field(default_factory=list)        # passes-under skips
    suggest: list[dict] = field(default_factory=list)      # "canal was the channel" skips
    unused: list[dict] = field(default_factory=list)       # named, with why
    notes: list[str] = field(default_factory=list)


_TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)


# The ops of an `edit` event (D-125). One without an `op` is the old form and means `to`.
OPS = ("split", "realign", "delete", "adopt", "review", "infra")


def payload(e: dict) -> dict:
    p = e.get("payload")
    return p if isinstance(p, dict) else {}


def field(e: dict, key: str, default=None):
    """A field of an event's payload, else of the event itself (the page may put either)."""
    p = payload(e)
    return p[key] if key in p else e.get(key, default)


def op_of(e: dict) -> str:
    return str(field(e, "op", "") or "")


def geometry(e: dict) -> list | None:
    """A LineString's CRS84 coordinates from an event: a `geometry` (bare, or a Feature), or
    the annotation selector a `trace` carries. None if there is none."""
    g = field(e, "geometry")
    if isinstance(g, dict) and g.get("type") == "Feature":
        g = g.get("geometry")
    if isinstance(g, dict) and g.get("type") == "LineString" and len(g.get("coordinates", [])) >= 2:
        return g["coordinates"]
    return course(e)


def edits(events: list[dict]) -> dict[str, str]:
    """What people have said to take out (`remove`) or put back (`restore`), by link id.
    `op: delete` is `remove`. The other ops are not about one word per link; see netstate."""
    out: dict[str, str] = {}
    for e in fold(events)[0]:
        if e.get("act") != "edit":
            continue
        p = payload(e)
        op = op_of(e)
        if op and op != "delete":
            continue
        ids = p.get("link_ids") or ([p["link_id"]] if p.get("link_id") else [])
        to = p.get("to") or ("remove" if op == "delete" else None)
        for lid in ids:
            if to in ("remove", "restore"):
                out[str(lid)] = to
            else:
                out.pop(str(lid), None)
    return out


def read(events: list[dict], node_xy: np.ndarray, live_node: np.ndarray, snap_m: float,
         channels: tuple | None = None) -> Read:
    """Sort the folded events into what the run applies, suggests and leaves.

    `live_node` marks the nodes a traced end may snap to: those of water left in the
    network, never of a removed channel. `channels` is (lines, from nodes, to nodes) of that
    water, so that an end meeting a channel between its junctions is found too."""
    said = edits(events)
    events, notes = fold(events)
    out = Read(notes=notes, edits=said)
    idx = np.flatnonzero(live_node)
    tree = shapely.STRtree(shapely.points(node_xy[idx]))

    along = shapely.STRtree(channels[0]) if channels else None

    def snap(x: float, y: float) -> tuple[int, float]:
        p = shapely.Point(x, y)
        j = tree.query_nearest(p, max_distance=snap_m, return_distance=True)
        if len(j[0]):
            return int(idx[j[0][0]]), float(j[1][0])
        if along is not None:
            k = along.query_nearest(p, max_distance=snap_m, return_distance=True)
            if len(k[0]):
                i = int(k[0][0])
                ends = int(channels[1][i]), int(channels[2][i])
                return min(ends, key=lambda n: np.hypot(*(node_xy[n] - (x, y)))), float(k[1][0])
        return -1, float("nan")

    for e in events:
        tid = str(e.get("task_id") or "")
        base = {"uuid": e.get("uuid"), "task_id": tid, "author": e.get("author"),
                "dated": e.get("dated"), "reason": e.get("reason")}
        if e.get("act") == "edit":
            continue                                    # gathered above, whatever the task
        if not tid.startswith(TASK_PREFIXES):
            out.unused.append({**base, "why": "not a canal or reservoir task"})
            continue
        act = e.get("act")
        if act == "trace":
            c = course(e)
            if c is None:
                out.unused.append({**base, "why": "a trace with no line"})
                continue
            xs, ys = _TO_BNG.transform(*np.asarray(c, float)[:, :2].T)
            line = shapely.LineString(np.column_stack([xs, ys]))
            a, da = snap(xs[0], ys[0])
            b, db = snap(xs[-1], ys[-1])
            if a < 0 or b < 0:
                end = "both ends" if a < 0 and b < 0 else ("its start" if a < 0 else "its end")
                out.unused.append({**base, "why": f"{end} not within {snap_m:g} m of water in the network",
                                   "easting": round(xs[0]), "northing": round(ys[0])})
                continue
            if a == b:
                out.unused.append({**base, "why": "both ends snap to one node",
                                   "easting": round(xs[0]), "northing": round(ys[0])})
                continue
            out.links.append({**base, "from_node": a, "to_node": b, "snap_from_m": round(da, 1),
                              "snap_to_m": round(db, 1), "length_m": round(line.length, 1),
                              "wkt": line.wkt})
        elif act == "skip" and tid.startswith("cn-") and _same(e.get("reason", ""), PASSES_UNDER):
            out.under.append(base)
        elif act == "skip" and tid.startswith("cn-") and _same(e.get("reason", ""), WAS_CHANNEL):
            out.suggest.append({**base, "lon": e.get("lon"), "lat": e.get("lat")})
        else:
            out.unused.append({**base, "why": f"{act}: recorded, nothing to apply"})
    return out
