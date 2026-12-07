"""The working parts of the judging page: what is at a dead end, and what a person
decided about it (INLAND.md WP2).

A decision is held as **pending** under data/interim/ in the format of data/curated/,
so it can be previewed, until it is applied there. Nothing here decides anything: a
reason and the evidence for it are required, and come from the person looking.
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
import shapely
from pyproj import Transformer

from . import config, crossings, curated, db, paths

PENDING = paths.INTERIM / "pending"
# Suggestions waiting for a person. Never read by the build, and never applied from here.
PROPOSALS = paths.INTERIM / "proposals.json"

_TO_BNG = Transformer.from_crs(4326, 27700, always_xy=True)
_TO_WGS = Transformer.from_crs(27700, 4326, always_xy=True)

_COLUMNS = {
    "reversals.csv": ["publisher_id", "reason", "evidence", "author", "dated"],
    "junctions.csv": ["node_publisher_id", "target_publisher_id", "reason", "evidence",
                      "author", "dated"],
    curated.DEAD_ENDS: ["node_id", "reason", "evidence", "author", "dated"],
}

# What tests/test_curated_files.py refuses as evidence, refused before it is written.
_GESTURES = {"", "-", "n/a", "na", "none", "yes", "ok", "obvious", "fixed", "tbd"}


class JudgeError(ValueError):
    """Something a person asked for cannot be recorded; the message says why."""


def to_bng(lon: float, lat: float) -> tuple[float, float]:
    e, n = _TO_BNG.transform(lon, lat)
    return round(e, 2), round(n, 2)


def _wgs(geometry):
    return shapely.transform(
        geometry, lambda c: pd.DataFrame(_TO_WGS.transform(c[:, 0], c[:, 1])).T.to_numpy())


def _feature(geometry, **properties) -> dict:
    return {"type": "Feature", "geometry": json.loads(shapely.to_geojson(_wgs(geometry))),
            "properties": {k: (None if pd.isna(v) else v) for k, v in properties.items()}}


# ----------------------------------------------------------------- what is there

def queue() -> list[dict]:
    path = paths.PUBLISHED / "audit" / "inland_queue.csv"
    if not path.exists():
        raise JudgeError("no queue yet: run `bin/rewt build`")
    frame = pd.read_csv(path)
    lon, lat = _TO_WGS.transform(frame["easting"].to_numpy(), frame["northing"].to_numpy())
    frame["lon"], frame["lat"] = lon, lat
    judged = {row["node_id"] for directory in (paths.CURATED, PENDING)
              for row in _read_csv(directory / "dead_ends.csv")}
    frame["explained"] = frame["node_id"].isin(judged)
    return json.loads(frame.to_json(orient="records"))


_NEAR_LINKS = """
SELECT e.link_id, coalesce(rl.parent_link_id, e.link_id) AS survey_id,
       l.publisher_id, l.name, e.form, e.origin, e.reversed, e.length_m,
       e.from_node, e.to_node, e.mode,
       coalesce(s.in_scope, false) AS in_scope,
       CASE WHEN r.reaches_tidal THEN 'drains'
            WHEN q.reaches_sea THEN 'sea' ELSE 'stranded' END AS state,
       ST_AsWKB(l.geom) AS wkb
FROM (SELECT link_id, publisher_id, name, geom FROM link
      UNION ALL SELECT link_id, publisher_id, name, geom FROM repair_link) l
JOIN edge e USING (link_id)
LEFT JOIN repair_link rl USING (link_id)
LEFT JOIN link_scope s USING (link_id)
LEFT JOIN link_reach r USING (link_id)
LEFT JOIN link_sea_reach q USING (link_id)
WHERE ST_Intersects(l.geom, ST_MakeEnvelope(?, ?, ?, ?))
"""


# What the saved judgements free, remembered for as long as they are unchanged.
_FREED: dict = {}


def _digest() -> str:
    files = sorted(PENDING.glob("*")) if PENDING.is_dir() else []
    return hashlib.sha256(b"".join(f.name.encode() + f.read_bytes() for f in files)).hexdigest()


def _freed_ids(result) -> list[str]:
    return [i for i in result.before.stranded
            if i in result.after.length and i not in result.after.stranded]


def _remember(result) -> None:
    """Keep what a save has just worked out, so drawing does not work it out again."""
    if result:
        _FREED[_digest()] = set(_freed_ids(result))


def _saved_effect() -> tuple[set[str], set[str]]:
    """The survey links the saved judgements turn, and those they would free."""
    turned = {r["publisher_id"] for r in _read_csv(PENDING / "reversals.csv")}
    if not _judged(PENDING) and not _read_csv(PENDING / "junctions.csv"):
        return turned, set()
    key = _digest()
    if key not in _FREED:
        result = _compare(PENDING)
        _FREED[key] = set(_freed_ids(result)) if result else set()
    return turned, _FREED[key]


def near(easting: float, northing: float, radius_m: float) -> dict:
    """Everything the page draws around a place, in WGS84. Opens the database only
    for the length of the call, so a build is not blocked while a person looks."""
    box = [easting - radius_m, northing - radius_m, easting + radius_m, northing + radius_m]
    envelope = "ST_MakeEnvelope(?, ?, ?, ?)"
    turned, freed = _saved_effect()
    with db.session(read_only=True) as con:
        links = con.execute(_NEAR_LINKS, box).df()
        structures = con.execute(
            f"SELECT kind, description, ST_AsWKB(geom) AS wkb FROM structure "
            f"WHERE ST_Intersects(geom, {envelope})", box).df()
        water = con.execute(
            f"SELECT ST_AsWKB(geom) AS wkb FROM water_body "
            f"WHERE ST_Intersects(geom, {envelope})", box).df()
        corrections = con.execute(
            f"SELECT subject, applied, skip_reason, ST_AsWKB(geom) AS wkb FROM correction "
            f"WHERE kind = 'connector' AND ST_Intersects(geom, {envelope})", box).df()

    # Drawn as it will be once the saved judgements are applied.
    saved = links["publisher_id"].isin(turned)
    links["saved_turn"] = saved
    links["reversed"] = links["reversed"].fillna(False).astype(bool) ^ saved
    links.loc[links["survey_id"].isin(freed) & (links["state"] == "stranded"),
              "state"] = "saved"

    def features(frame, flip: str | None = None) -> dict:
        out = []
        for row in frame.to_dict(orient="records"):
            geometry = shapely.from_wkb(bytes(row.pop("wkb")))
            if flip and row[flip]:
                geometry = shapely.reverse(geometry)     # draw the way the water goes
            out.append(_feature(geometry, **row))
        return {"type": "FeatureCollection", "features": out}

    return {
        "links": features(links, flip="reversed"),
        "structures": features(structures),
        "water": features(water),
        "connectors": features(corrections),
    }


def snap(lon: float, lat: float, within_m: float) -> dict:
    """Put a click onto the network: a node if one is close, else the nearest point of
    a link, else the place itself, which will resolve onto nothing."""
    e, n = to_bng(lon, lat)
    box = [e - within_m, n - within_m, e + within_m, n + within_m]
    on, at, extra = "nothing", shapely.Point(e, n), {}
    with db.session(read_only=True) as con:
        node = con.execute(
            "SELECT node_id, publisher_id, easting, northing FROM node "
            "WHERE easting BETWEEN ? AND ? AND northing BETWEEN ? AND ?",
            [box[0], box[2], box[1], box[3]]).fetchall()
        node = min(node, key=lambda r: (r[2] - e) ** 2 + (r[3] - n) ** 2, default=None)
        link = con.execute(
            "SELECT publisher_id, name, ST_AsWKB(geom), "
            "ST_Distance(geom, ST_Point(?, ?)) AS d FROM link "
            "WHERE ST_Intersects(geom, ST_MakeEnvelope(?, ?, ?, ?)) ORDER BY d, link_id "
            "LIMIT 1", [e, n, *box]).fetchone()
    snap_node = float(config.param("repair.connector_snap_node_m"))
    node_m = ((node[2] - e) ** 2 + (node[3] - n) ** 2) ** 0.5 if node else None
    # A node wins within the build's own snapping distance, or when the click is on it.
    if node and node_m <= within_m and (not link or node_m <= max(snap_node, link[3] + within_m / 3)):
        on, at = "node", shapely.Point(node[2], node[3])
        extra = {"node_id": node[0], "node_publisher_id": node[1]}
    elif link and link[3] <= within_m:
        line = shapely.from_wkb(bytes(link[2]))
        at = line.interpolate(line.project(shapely.Point(e, n)))
        on, extra = "link", {"publisher_id": link[0], "name": link[1]}
    lon, lat = _TO_WGS.transform(at.x, at.y)
    return {"on": on, "easting": round(at.x, 2), "northing": round(at.y, 2),
            "lon": lon, "lat": lat, **extra}


# ------------------------------------------------------------- what was decided

def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _append(directory: Path, name: str, item: dict) -> None:
    """Add one judgement to a directory in the format of data/curated/."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    if name == "connectors.geojson":
        doc = (json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "crs": {"properties": {"name": "urn:ogc:def:crs:EPSG::27700"}, "type": "name"},
            "features": [], "name": "connectors", "type": "FeatureCollection"})
        doc["features"].append(item)
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        return
    new = not path.exists()
    ending = _newline(path)
    if not new and not path.read_bytes().endswith(b"\n"):
        with path.open("ab") as fh:                 # or the row joins the last one
            fh.write(ending.encode())
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, _COLUMNS[name], lineterminator=ending)
        if new:
            writer.writeheader()
        writer.writerow(item)


def _newline(path: Path) -> str:
    """Keep a file's own line endings, so an added row is a one-line diff."""
    return "\r\n" if path.exists() and b"\r\n" in path.read_bytes()[:4000] else "\n"


def entry(request: dict) -> tuple[str, dict]:
    """The file and the row a request from the page becomes."""
    reason = (request.get("reason") or "").strip()
    evidence = (request.get("evidence") or "").strip()
    author = (request.get("author") or "").strip()
    if reason.lower() in _GESTURES or evidence.lower() in _GESTURES or not author:
        raise JudgeError("a judgement needs a reason, the evidence for it, and who looked")
    common = {"reason": reason, "evidence": evidence, "author": author,
              "dated": date.today().isoformat()}
    kind = request.get("kind")
    if kind == "connector":
        coords = [list(to_bng(lon, lat)) for lon, lat in request.get("lonlat") or []]
        if len(coords) < 2 or coords[0] == coords[-1]:
            raise JudgeError("a connector runs from one place to another")
        e, n = coords[0]
        name = (request.get("name") or "").strip() or "connector"
        return "connectors.geojson", {
            "type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {"name": _unused_name(f"{name} at {e:,.0f} {n:,.0f}"), **common}}
    wanted = {"reversal": ("reversals.csv", ["publisher_id"]),
              "junction": ("junctions.csv", ["node_publisher_id", "target_publisher_id"]),
              "dead_end": ("dead_ends.csv", ["node_id"])}
    if kind not in wanted:
        raise JudgeError(f"no judgement of kind {kind!r}")
    filename, keys = wanted[kind]
    row = {k: (request.get(k) or "").strip() for k in keys}
    if not all(row.values()):
        raise JudgeError(f"a {kind} needs {' and '.join(keys)}; a link or node the build "
                         "itself added has no survey identifier to act on")
    return filename, {**row, **common}


def _unused_name(name: str) -> str:
    """A rule may already have proposed, and had refused, a connector from here. A
    person's judgement is another connector, so it needs another name."""
    taken = set()
    for directory in (paths.CURATED, PENDING):
        path = directory / "connectors.geojson"
        if path.exists():
            taken |= {f["properties"].get("name") for f in
                      json.loads(path.read_text(encoding="utf-8"))["features"]}
    candidate, number = name, 1
    while candidate in taken:
        number += 1
        candidate = f"{name}, judgement {number}"
    return candidate


def _check(directory: Path) -> None:
    """Refuse anything the build would refuse, before it is kept."""
    judgements = curated.read_all(directory)
    seen = {}
    for j in judgements:
        other = seen.setdefault((j.kind, j.correction_id), j)
        if other is not j:
            raise JudgeError(
                f"there is already a {j.kind} for {j.subject} ({other.source_file} row "
                f"{other.source_row}); to change it, edit that row")
    dead_ends = curated.read_dead_ends(paths.CURATED, directory)
    with db.session(read_only=True) as con, db.adopt(con):
        bad = [why for _, _, why in curated.resolve(judgements) if why]
        bad += [f"no node {n}" for n in curated.unknown_nodes(dead_ends)]
    if bad:
        raise JudgeError("; ".join(bad))


def _compare(directory: Path):
    """Run the build's repair over data/curated/ plus the corrections in `directory`,
    and refuse any of them the build would skip."""
    from . import preview as engine

    with tempfile.TemporaryDirectory() as tmp:
        patch = Path(tmp)
        for name in curated.CLASSES.values():
            if (directory / name).exists():
                shutil.copy(directory / name, patch / name)
        if not any(patch.iterdir()):
            return None
        result = engine.compare(patch)
    skipped = [f"{subject}: {why}" for _, subject, applied, why in result.candidates
               if not applied]
    if skipped:
        raise JudgeError("the build would not apply this. " + "; ".join(skipped))
    return result


def draft(request: dict, directory: Path) -> Path:
    """The pending judgements plus this one, in `directory`, checked."""
    if PENDING.is_dir():
        shutil.copytree(PENDING, directory, dirs_exist_ok=True)
    _append(directory, *entry(request))
    _check(directory)
    return directory


def _warnings(request: dict) -> list[str]:
    """What the build applies but a person should know: a connector running uphill."""
    if request.get("kind") == "reversal":
        with db.session(read_only=True) as con:
            both = con.execute(
                "SELECT count(*) FROM edge e JOIN link l USING (link_id) "
                "WHERE l.publisher_id = ? AND e.mode = 'both'",
                [request.get("publisher_id")]).fetchone()[0]
        return ["This length is level and already two-way: turning it changes nothing."
                ] if both else []
    if request.get("kind") != "connector":
        return []
    from .stages import repair

    line = shapely.LineString([to_bng(*c) for c in request["lonlat"]])
    out = []
    with db.session(read_only=True) as con, db.adopt(con):
        culvert = crossings.Crossings().joined_by(shapely.get_coordinates(line))
    if culvert:
        out.append(f"WARNING: this joins a canal to a watercourse beside {culvert}. The "
                   "watercourse probably passes under the canal and should not be joined.")
    frame = pd.DataFrame({"kind": ["connector"], "correction_id": ["draft"],
                          "wkb": [shapely.to_wkb(line)]})
    rise = repair._rises_by_correction(frame).get("draft")
    limit = float(config.param("connectors.max_rise_m"))
    if rise is not None and rise > limit:
        out.append(f"WARNING: this climbs {rise:,.1f} m on the 50 m terrain model. It "
                   "will be applied on your word; check which way the water runs.")
    return out


def preview(request: dict) -> dict:
    """What the pending judgements and this one would gain, together."""
    if request.get("kind") == "dead_end":
        raise JudgeError("leaving a dead end changes nothing to preview; save it")
    with tempfile.TemporaryDirectory() as tmp:
        if request.get("proposed"):
            directory = _with_pending(Path(tmp), _proposed(request))
        else:
            directory = draft(request, Path(tmp))
        result = _compare(directory)
    freed = _freed_ids(result)
    if request.get("proposed"):
        proposal = proposals()[request["node_id"]]
        warnings = [w for item in proposal["items"] for w in _warnings(item)]
    else:
        warnings = _warnings(request)
    if not set(freed) - _saved_effect()[1]:
        warnings.append("This frees nothing by itself: the water stops again further on. "
                        "If the change is right, save it and then look downstream for the "
                        "next fault, often another link drawn the wrong way.")
    return {
        "gained_km": result.gained_km, "lost_km": result.lost_km,
        "freed": freed, "warnings": warnings,
    }


def save(request: dict) -> list[dict]:
    """Keep a judgement, if the build would act on it. Preview need not come first."""
    result = None
    with tempfile.TemporaryDirectory() as tmp:
        directory = draft(request, Path(tmp))
        if request.get("kind") != "dead_end":
            result = _compare(directory)
    _append(PENDING, *entry(request))
    _remember(result)
    return pending()


def proposals() -> dict:
    """What has been suggested, by dead-end node, in the form the page draws it."""
    if not PROPOSALS.exists():
        return {}
    out = json.loads(PROPOSALS.read_text(encoding="utf-8"))
    judged = [row for directory in (paths.CURATED, PENDING)
              for row in _judged(directory)]
    for proposal in out.values():
        proposal["saved"] = all(_key(item) in judged for item in proposal["items"])
        for item in proposal["items"]:
            if item["kind"] == "connector":
                item["lonlat"] = [list(_TO_WGS.transform(*c)) for c in item["coordinates"]]
    return out


def _key(item: dict) -> tuple:
    """What a judgement acts on, however it is worded."""
    if item["kind"] == "connector":
        return ("connector", *(round(v) for c in item["coordinates"] for v in c))
    return ("reversal", item.get("publisher_id"))


def _judged(directory: Path) -> list[tuple]:
    out = [("reversal", r["publisher_id"]) for r in _read_csv(directory / "reversals.csv")]
    path = directory / "connectors.geojson"
    if path.exists():
        out += [_key({"kind": "connector", "coordinates": f["geometry"]["coordinates"]})
                for f in json.loads(path.read_text(encoding="utf-8"))["features"]
                # A rule's refused connector is not a person's judgement of the place.
                if "rule" not in f["properties"].get("author", "")]
    return out


def _proposed(request: dict) -> list[tuple[str, dict]]:
    """The rows a suggestion becomes once this person agrees with it. A reason or
    evidence they have rewritten replaces the suggested one in every part."""
    proposal = proposals().get(request.get("node_id"))
    author = (request.get("author") or "").strip()
    if not proposal:
        raise JudgeError("nothing is proposed here")
    if not author:
        raise JudgeError("say who looked")
    by = proposal["by"]
    out = []
    for item in proposal["items"]:
        reason = request.get("reason")
        evidence = request.get("evidence")
        reason = item["reason"] if reason is None else reason
        evidence = item["evidence"] if evidence is None else evidence
        if evidence.strip():
            evidence = f"{evidence.strip()} Proposed by {by}; confirmed on the map by {author}."
        out.append(entry({**item, "name": proposal["name"], "reason": reason,
                          "evidence": evidence, "author": f"{by}, confirmed by {author}"}))
    return out


def _with_pending(directory: Path, entries: list[tuple[str, dict]]) -> Path:
    """The pending judgements plus these, in `directory`, checked."""
    if PENDING.is_dir():
        shutil.copytree(PENDING, directory, dirs_exist_ok=True)
    for filename, row in entries:
        _append(directory, filename, row)
    _check(directory)
    return directory


def accept(request: dict) -> list[dict]:
    """A person agreeing with a suggestion: every part of it becomes pending, or none."""
    entries = _proposed(request)
    with tempfile.TemporaryDirectory() as tmp:
        result = _compare(_with_pending(Path(tmp), entries))
    for filename, row in entries:
        _append(PENDING, filename, row)
    _remember(result)
    return pending()


def remove(request: dict) -> list[dict]:
    """Take back one saved judgement, by its file and its place in that file."""
    name, index = request.get("file"), request.get("index")
    path = PENDING / str(name)
    if name == "connectors.geojson" and path.exists():
        doc = json.loads(path.read_text(encoding="utf-8"))
        rows = doc["features"]
    elif name in _COLUMNS and path.exists():
        rows = _read_csv(path)
    else:
        raise JudgeError("that is not saved")
    if not isinstance(index, int) or not 0 <= index < len(rows):
        raise JudgeError("that is not saved")
    del rows[index]
    if not rows:
        path.unlink()
    elif name == "connectors.geojson":
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    else:
        path.unlink()
        for row in rows:
            _append(PENDING, name, row)
    return pending()


def pending() -> list[dict]:
    out = []
    path = PENDING / "connectors.geojson"
    if path.exists():
        for index, f in enumerate(json.loads(path.read_text(encoding="utf-8"))["features"]):
            line = _wgs(shapely.LineString(f["geometry"]["coordinates"]))
            out.append({"file": path.name, "index": index, "what": f["properties"]["name"],
                        "reason": f["properties"]["reason"],
                        "lonlat": shapely.get_coordinates(line).tolist()})
    for name, columns in _COLUMNS.items():
        out += [{"file": name, "index": index, "what": " → ".join(r[c] for c in columns[:-4]),
                 "reason": r["reason"]}
                for index, r in enumerate(_read_csv(PENDING / name))]
    return out


def discard() -> list[dict]:
    shutil.rmtree(PENDING, ignore_errors=True)
    return []


def apply() -> dict:
    """Move the pending judgements into data/curated/. The build is the next step.

    All or nothing: the new files are written aside and swapped in, so a failure
    leaves data/curated/ as it was and everything still pending."""
    if not pending():
        raise JudgeError("nothing is pending")
    _check(PENDING)
    _compare(PENDING)
    done: dict[str, int] = {}
    with tempfile.TemporaryDirectory(dir=paths.CURATED.parent) as tmp:
        staged = Path(tmp)
        path = PENDING / "connectors.geojson"
        items = [(path.name, f) for f in
                 (json.loads(path.read_text(encoding="utf-8"))["features"]
                  if path.exists() else [])]
        items += [(name, row) for name in _COLUMNS for row in _read_csv(PENDING / name)]
        for name, item in items:
            if name not in done and (paths.CURATED / name).exists():
                shutil.copy(paths.CURATED / name, staged / name)
            _append(staged, name, item)
            done[name] = done.get(name, 0) + 1
        for name in done:
            (staged / name).replace(paths.CURATED / name)
    discard()
    return done
