"""The infrastructure point layer: bridges, fords, ferries, weirs and watermills, each with an earliest and
a latest year, so that what stood before 1550 can be filtered.

    .venv/bin/python tools/infrastructure/build.py

Sources (all open; read in place, never copied into this repository):
  * ADS, Bridges of Medieval England to c.1250 (Brookes, Rye & Oksanen 2019), CC BY 4.0, via ../markets
  * Leland (1535-43), Saxton (1574-78) and Hollar (1660s) crossings: the owner's transcriptions, CC BY 4.0
  * Historic England NHLE points (OGL v3) with construction dates parsed from the list-entry text (OGL v3)
  * Wikidata (CC0): bridges, fords, weirs, watermills
Open Domesday is share-alike and is NOT used; OpenStreetMap is ODbL and is NOT used.

Dates. `latest_year` is the latest year by which the thing is evidenced to have stood; `earliest_year` the
earliest it can have been built, where the source says (a listed bridge "C15": 1400-1500). A point with no
date has neither, and is never counted as pre-1550. `pre1550` is `latest_year < 1550`, nothing else. A map
that dates a mill (Mills of Britain, 1729-1836) gives only a latest year of that date: not used here.

A crossing mentioned by several sources is one point (same type within 120 m); its dates are those of the
member with the earliest `latest_year` (existed by then), and the dates of any listed fabric are kept apart.

Flag: `no_watercourse` is set for a point dated before 1550 that lies more than 150 m from every line of
the c.1550 network. Such a point needs a look: a lost channel, a misplaced point, or a bridge over something
the network does not hold.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer

ROOT = pathlib.Path(__file__).resolve().parents[2]
MARKETS = ROOT.parent / "markets" / "data" / "river-crossings"
WD = ROOT / "data" / "raw" / "wikidata_infrastructure"
NET = ROOT / "data" / "interim" / "precanal" / "release" / "rewt-c1550-open.gpkg"
BDLINE = ROOT / "data" / "raw" / "os_boundary_line" / "extracted" / "Data" / "bdline_gb.gpkg"
OUT = ROOT / "data" / "interim" / "precanal" / "release" / "rewt-c1550-open-infrastructure.gpkg"
MERGE_M = 120.0
NEAR_M = 150.0
CUTOFF = 1550
RANK = {"nhle": 0, "cadw": 0, "coflein": 1, "ads": 1, "wikidata": 2, "leland": 3, "saxton": 4, "hollar": 5}
LICENCE = {"nhle": "OGL v3.0 (Historic England)", "cadw": "OGL v3.0 (Cadw)", "coflein": "OGL v3.0 (RCAHMW, Coflein)", "ads": "CC BY 4.0 (Brookes, Rye & Oksanen 2019, ADS)",
           "wikidata": "CC0 (Wikidata)", "leland": "CC BY 4.0 (project transcription)",
           "saxton": "CC BY 4.0 (project transcription)", "hollar": "CC BY 4.0 (project transcription)"}
to27 = Transformer.from_crs(4326, 27700, always_xy=True)


def rec(src, sid, typ, name, x, y, lo, hi, basis, conf, fabric=False):
    return {"src": src, "src_id": str(sid), "type": typ, "name": name or "", "x": float(x), "y": float(y),
            "earliest": None if pd.isna(lo) else int(lo), "latest": None if pd.isna(hi) else int(hi),
            "basis": basis, "conf": conf, "fabric": fabric}


def ads():
    d = pd.read_csv(MARKETS / "ads_bridges1250_ew.csv")
    return [rec("ads", f"ads:{i}", "bridge", r.Location.lstrip("?"), r.Easting, r.Northing, None, r.Built_by,
                f"ADS Bridges to c.1250: attested {r.Attested}; Built_by is the year by which it stood",
                "documented") for i, r in d.iterrows()]


def viae():
    d = pd.read_csv(MARKETS / "viae_regiae_ew.csv")
    last = {"leland": 1543, "saxton": 1578, "hollar": 1669}
    out = []
    for _, r in d.iterrows():
        if r.kind not in ("bridge", "ford", "ferry"):
            continue
        x, y = to27.transform(r.lon, r.lat)
        out.append(rec(r.source, f"{r.source}:{r.id}", r.kind, "" if str(r.title).startswith("Unnamed") else r.title, x, y,
                       None, last[r.source], f"shown on {r.source_full} ({r.date}); it stood by then", "map"))
    return out


# A year in a list entry is often a serial number ("1393/6/156", "Bridge 1130", a district's year): accept one only
# when the sentence puts it where a date goes, and drop entries whose name says the structure is not a crossing.
YEAR_CTX = re.compile(r"(?:\bc\.?\s*|\bcirca\s+|\b(?:built|rebuilt|dated|dating|erected|constructed|completed|founded|"
                      r"in|by|of|from|until|after|before|and|to)\s+)(1[0-9]\d\d)\b(?![/\d-])", re.I)
ALWAYS_NOT = re.compile(r"\b(railway|viaduct|aqueduct|tramway|station|canal)\b", re.I)
NOT_CROSSING = re.compile(r"\b(platform|wall|cave|chapel|hall|castle|house|farm|inn|mill|tower|gatehouse|lodge|church|cottage|"
                          r"garden|gardens|pavilion|gazebo|fernery|pergolas?|terrace|barn|arch|motte|monument|memorial|cross|stable|"
                          r"park|abbey|priory|palace|cathedral|moat)\b", re.I)
NORMAN = {"roman": (43, 410), "saxon": (410, 1066), "norman": (1066, 1154), "medieval": (1066, 1539)}


def nhle():
    d = pd.read_csv(MARKETS / "nhle_crossings_ew.csv")
    d = d[(d.role == "structure") & d["class"].isin(["bridge", "bridge_fused", "footbridge", "ford", "ferry"])]
    h = pd.read_csv(MARKETS / "he_construction_dates.csv").set_index("list_entry")
    out = []
    for _, r in d.iterrows():
        nm = str(r["name"])
        compound = bool(re.search(r",| and | with |including|attached", nm, re.I))
        if ALWAYS_NOT.search(nm) or (NOT_CROSSING.search(nm) and (compound or not re.search(r"\b(bridge|ford|ferry)\s*(\(.*\))?$", nm, re.I))):
            continue
        typ = "bridge" if r["class"] in ("bridge", "bridge_fused", "footbridge") else r["class"]
        lo = hi = None
        basis = "Historic England listing; the list entry gives no construction date"
        if r.list_entry in h.index:
            e = h.loc[r.list_entry]
            fx = str(e.first_expr).lower()
            if e.basis == "medieval":
                key = next((k for k in NORMAN if k in fx), "medieval")
                lo, hi = NORMAN[key]
            elif e.basis == "century" and not pd.isna(e.year_min):
                lo, hi = e.year_min, e.year_max
            elif e.basis == "year" and not pd.isna(e.year_min) and YEAR_CTX.search(str(e.sentence)):
                lo, hi = e.year_min, e.year_max
            if lo is not None:
                basis = f"Historic England list entry {r.list_entry}: \"{e.first_expr}\" (fabric date, parsed from the text)"
        out.append(rec("nhle", f"nhle:{r.list_entry}", typ, str(r["name"]).title(), r.easting, r.northing, lo, hi, basis,
                       "listed" if lo is not None else "undated", fabric=lo is not None))
    return out


CENT = re.compile(r"\b(?:(early|mid|late)[ -]+)?(?:C(\d{1,2})|(\d{1,2})(?:st|nd|rd|th)[ -]century)\b", re.I)


def cadw_date(text):
    """(earliest, latest, expression) from the History paragraph of a Cadw report, or (None, None, '')."""
    t = re.sub(r"<[^>]+>", " ", text)
    t = re.sub(r"\s+", " ", t)
    i = t.find(" History ")
    j = t.find(" Exterior ", i + 1)
    h = t[i:j if j > i else i + 900] if i >= 0 else ""
    cands = []
    for m in YEAR_CTX.finditer(h):
        cands.append((m.start(), int(m.group(1)), int(m.group(1)), m.group(1)))
    for m in CENT.finditer(h):
        c = int(m.group(2) or m.group(3))
        lo, hi = (c - 1) * 100, c * 100
        third = {"early": (lo, lo + 33), "mid": (lo + 33, lo + 66), "late": (lo + 66, hi)}.get((m.group(1) or "").lower())
        cands.append((m.start(), *(third or (lo, hi)), m.group(0)))
    m = re.search(r"\b(medieval|Norman|Roman)\b", h, re.I)
    if m:
        lo, hi = NORMAN[m.group(1).lower()]
        cands.append((m.start(), lo, hi, m.group(0)))
    if not cands:
        return None, None, ""
    _, lo, hi, ex = min(cands)
    return lo, hi, ex


def cadw():
    f = ROOT / "data" / "raw" / "cadw" / "listed_crossings.json"
    r = ROOT / "data" / "raw" / "cadw" / "reports.jsonl"
    if not f.exists():
        return []
    text = {}
    if r.exists():
        for line in r.open():
            j = json.loads(line)
            text[j["id"]] = j["text"]
    out = []
    for ft in json.loads(f.read_text())["features"]:
        p = ft["properties"]
        nm = p["Name"] or ""
        compound = bool(re.search(r",| and | with |including|attached", nm, re.I))
        if p["RecordNumber"] not in text or ALWAYS_NOT.search(nm) or not re.search(r"bridge|pont\b|ford\b|ferry|weir", nm, re.I):
            continue
        if NOT_CROSSING.search(nm) and (compound or not re.search(r"\b(bridge|ford|ferry|weir)\s*(\(.*\))?$", nm, re.I)):
            continue
        typ = "ford" if re.search(r"\bford\b", nm, re.I) and not re.search(r"bridge", nm, re.I) else "ferry" if re.search(r"ferry", nm, re.I) \
            else "weir" if re.search(r"\bweir\b", nm, re.I) else "bridge"
        lo, hi, ex = cadw_date(text[p["RecordNumber"]])
        x, y = ft["geometry"]["coordinates"][0]
        out.append(rec("cadw", f"cadw:{p['RecordNumber']}", typ, nm, x, y, lo, hi,
                       f"Cadw listed building {p['RecordNumber']}: \"{ex}\" (fabric date, parsed from the report)" if lo is not None
                       else "Cadw listing; the report gives no construction date", "listed" if lo is not None else "undated", fabric=lo is not None))
    return out


def coflein():
    """Welsh mills whose Coflein period class includes 'Medieval' (NMRW terrestrial sites, OGL v3.0). A class, not a year:
    'Medieval' is taken as 1066-1539, 'Early Medieval' as 410-1065. Post-medieval records carry no pre-1550 evidence and
    are left out (they would be undated candidates only)."""
    f = ROOT / "data" / "raw" / "coflein" / "mills.json"
    if not f.exists():
        return []
    out = []
    for ft in json.loads(f.read_text())["features"]:
        p = ft["properties"]
        if re.search(r"windmill|mill pond|mill race|mill house|mill stone|millstone|mill leat|mill dam", p["site_type"] or "", re.I):
            continue
        per = p["period"] or ""
        if re.search(r"(?<!Post )(?<!Early )Medieval", per):
            lo, hi = 1066, 1539
        elif re.search(r"Early Medieval", per):
            lo, hi = 410, 1065
        else:
            continue
        x, y = ft["geometry"]["coordinates"]
        out.append(rec("coflein", f"coflein:{p['nprn']}", "watermill", str(p["name"]).title(), x, y, lo, hi,
                       f"Coflein site {p['nprn']} ({p['site_type'].lower()}), period class \"{per}\" (a class, not a year)", "listed"))
    return out


def cadw_mills():
    f = ROOT / "data" / "raw" / "cadw" / "listed_mills.json"
    r = ROOT / "data" / "raw" / "cadw" / "reports.jsonl"
    if not f.exists() or not r.exists():
        return []
    text = {}
    for line in r.open():
        j = json.loads(line)
        text[j["id"]] = j["text"]
    out = []
    for ft in json.loads(f.read_text())["features"]:
        p = ft["properties"]
        nm = p["Name"] or ""
        t = text.get(p["RecordNumber"], "")
        if not t or re.search(r"windmill|steam|tower mill|mill house|millhouse|farm|cottage|terrace|hall\b|mill street|mill lane|mill road", nm, re.I):
            continue
        if not re.search(r"water ?wheel|leat\b|mill ?race|mill ?stream|water[- ]powered|overshot|undershot|breast ?shot|water[- ]?mill|\bweir\b", t, re.I):
            continue                                   # a listed mill with no water in its report is not taken as a watermill
        lo, hi, ex = cadw_date(t)
        x, y = ft["geometry"]["coordinates"][0]
        out.append(rec("cadw", f"cadw:{p['RecordNumber']}", "watermill", nm, x, y, lo, hi,
                       f"Cadw listed building {p['RecordNumber']}: \"{ex}\" (fabric date, parsed from the report)" if lo is not None
                       else "Cadw listing; the report gives no construction date", "listed" if lo is not None else "undated", fabric=lo is not None))
    return out


def wd_range(v, p):
    """(earliest, latest) years from a Wikidata time and its precision (6 millennium, 7 century, 8 decade, 9+ year)."""
    if pd.isna(v) or pd.isna(p):
        return None, None
    m = re.match(r"\+?(\d{1,4})-", str(v))
    y = int(m.group(1)) if m else None
    if y is None or p < 7:
        return None, None
    if p == 7:                                            # a century: the stored year is 1400 or 1401 for the 15th
        return (y - 100, y + 100) if y % 100 == 0 else ((y - 1) // 100 * 100, (y - 1) // 100 * 100 + 100)
    if p == 8:
        return y, y + 9
    return y, y


def wikidata():
    out = []
    for typ in ("bridge", "ford", "weir", "watermill"):
        f = WD / f"{typ}.csv"
        if not f.exists() or f.stat().st_size < 50:
            continue
        d = pd.read_csv(f)
        for _, r in d.drop_duplicates("item").iterrows():
            m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", str(r.coord))
            if not m:
                continue
            lo = hi = None
            basis = "Wikidata item with no date"
            for col, pc, what in (("inc", "incp", "inception"), ("open", "openp", "opening"), ("start", "startp", "start")):
                lo, hi = wd_range(r[col], r[pc])
                if lo is not None:
                    yr = re.match(r"\+?(\d+)", str(r[col])).group(1)
                    basis = f"Wikidata {what} {yr} (precision {int(r[pc])})"
                    break
            x, y = to27.transform(float(m.group(1)), float(m.group(2)))
            out.append(rec("wikidata", r["item"].rsplit("/", 1)[-1], typ, r.itemLabel if not str(r.itemLabel).startswith("Q") else "",
                           x, y, lo, hi, basis, "crowd-sourced" if lo is not None else "undated"))
    return out


def merge(rows):
    df = pd.DataFrame(rows)
    pts = shapely.points(df.x.to_numpy(), df.y.to_numpy())
    parent = np.arange(len(df))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for typ, idx in df.groupby("type").groups.items():
        idx = np.array(sorted(idx))
        tree = shapely.STRtree(pts[idx])
        a, b = tree.query(pts[idx], predicate="dwithin", distance=MERGE_M)
        for i, j in zip(idx[a], idx[b]):
            if i < j:
                parent[find(i)] = find(j)
    df["cl"] = [find(i) for i in range(len(df))]
    out = []
    for _, g in df.groupby("cl"):
        g = g.assign(rank=g.src.map(RANK)).sort_values("rank")
        pos = g.iloc[0]
        dated = g[g.latest.notna()]
        ev = dated.sort_values(["latest", "rank"]).iloc[0] if len(dated) else None
        fab = g[g.fabric & g.latest.notna()]
        named = g[g.name != ""]
        out.append({"id": "I" + hashlib.sha1((pos.type + "|" + pos.src + "|" + pos.src_id).encode()).hexdigest()[:8].upper(), "type": pos.type, "name": named.iloc[0]["name"] if len(named) else "",
                    "x": pos.x, "y": pos.y,
                    "earliest_year": None if ev is None or pd.isna(ev.earliest) else int(ev.earliest),
                    "latest_year": None if ev is None else int(ev.latest),
                    "date_basis": "" if ev is None else ev.basis,
                    "fabric_earliest": None if not len(fab) or pd.isna(fab.iloc[0].earliest) else int(fab.iloc[0].earliest),
                    "fabric_latest": None if not len(fab) else int(fab.iloc[0].latest),
                    "sources": ";".join(sorted(set(g.src), key=RANK.get)), "n_sources": int(g.src.nunique()),
                    "source_ids": ";".join(g.src_id), "licence": "; ".join(LICENCE[s] for s in sorted(set(g.src), key=RANK.get)),
                    "confidence": ("documented" if "ads" in set(g.src) else "listed" if len(fab) else "map" if len(dated) and
                                   set(dated.src) <= {"leland", "saxton", "hollar"} else "crowd-sourced" if len(dated) else "undated")})
    return pd.DataFrame(out)


TRACES = ROOT / "data" / "interim" / "precanal" / "traces"


def tracer_ops() -> dict:
    """What the owner has done to points in the Tracer (the `infra` op: add, move, remove), later events winning and
    withdrawn ones not counting. {infra_id: {removed | add/type/name/earliest/latest | lon, lat}}."""
    sys.path.insert(0, str(ROOT / "tools" / "precanal"))
    import traces as TR
    events = []
    for f in sorted(TRACES.glob("*.jsonl")):
        events += [json.loads(line) for line in f.open() if line.strip()]
    ops: dict = {}
    for e in TR.fold(events)[0]:
        p = e.get("payload") or {}
        if p.get("op") != "infra":
            continue
        d = ops.setdefault(str(p["infra_id"]), {})
        if p.get("to") == "remove":
            d["removed"] = True
        elif p.get("to") in ("add", "move"):
            d.pop("removed", None)
            d["lon"], d["lat"] = float(p["lon"]), float(p["lat"])
            if p["to"] == "add":
                d.update(add=True, type=p.get("type") or "bridge", name=p.get("infra_name") or "",
                         earliest=p.get("earliest") or None, latest=p.get("latest") or None)
    return ops


def main() -> None:
    rows = ads() + viae() + nhle() + cadw() + cadw_mills() + coflein() + wikidata()
    ew = gpd.read_file(BDLINE, layer="country_region").to_crs(27700)
    ew = ew[ew["Name"].isin(["England", "Wales"])] if "Name" in ew else ew
    df = merge(rows)
    g = gpd.GeoDataFrame(df, geometry=shapely.points(df.x.to_numpy(), df.y.to_numpy()), crs=27700).drop(columns=["x", "y"])
    inside = shapely.contains_xy(shapely.buffer(shapely.union_all(ew.geometry.values), 500.0), shapely.get_x(g.geometry.values), shapely.get_y(g.geometry.values)) \
        if len(ew) else np.ones(len(g), bool)
    g = g[inside].reset_index(drop=True)
    ops = tracer_ops()
    moved = set()
    if ops:
        xs, ys = shapely.get_x(g.geometry.values).copy(), shapely.get_y(g.geometry.values).copy()
        pos = {i: k for k, i in enumerate(g["id"])}
        for iid, o in ops.items():
            k = pos.get(iid)
            if k is not None and "lon" in o and not o.get("removed"):
                xs[k], ys[k] = to27.transform(o["lon"], o["lat"])
                moved.add(iid)
        g["geometry"] = shapely.points(xs, ys)
        g = g[~g["id"].isin([i for i, o in ops.items() if o.get("removed")])].reset_index(drop=True)
        extra = []
        for iid, o in ops.items():
            if o.get("add") and not o.get("removed"):
                x, y = to27.transform(o["lon"], o["lat"])
                lo, hi = o.get("earliest"), o.get("latest")
                extra.append({"id": iid, "type": o["type"], "name": o["name"], "earliest_year": lo, "latest_year": hi,
                              "date_basis": "placed by the project from the maps" if hi is None else f"placed by the project; stood by {hi}",
                              "fabric_earliest": None, "fabric_latest": None, "sources": "tracer", "n_sources": 1, "source_ids": f"tracer:{iid}",
                              "licence": "CC BY-NC 4.0 (project)", "confidence": "placed by hand", "geometry": shapely.Point(x, y)})
        if extra:
            g = pd.concat([g, gpd.GeoDataFrame(extra, geometry="geometry", crs=27700)], ignore_index=True)
    g["position"] = ["tracer" if i in moved else "source" for i in g["id"]]
    net = gpd.read_file(NET, layer="links")
    tree = shapely.STRtree(net.geometry.values)
    idx, dist = tree.query_nearest(g.geometry.values, return_distance=True, all_matches=False)
    d = np.full(len(g), np.inf)
    lid = np.array([""] * len(g), object)
    d[idx[0]] = dist
    lid[idx[0]] = net.link_id.to_numpy()[idx[1]]
    g["d_net_m"] = np.round(d, 1)
    g["link_id"] = lid
    g["pre1550"] = g.latest_year.notna() & (g.latest_year < CUTOFF)
    g["no_watercourse"] = g.pre1550 & (g.d_net_m > NEAR_M)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    g.to_file(OUT, layer="infrastructure", driver="GPKG")
    man = {"points": len(g), "by_type": g["type"].value_counts().to_dict(),
           "pre1550": int(g.pre1550.sum()), "pre1550_by_type": g[g.pre1550]["type"].value_counts().to_dict(),
           "dated": int(g.latest_year.notna().sum()), "no_watercourse": int(g.no_watercourse.sum()),
           "no_watercourse_by_source": g[g.no_watercourse].sources.value_counts().head(12).to_dict(),
           "multi_source": int((g.n_sources > 1).sum()), "confidence": g.confidence.value_counts().to_dict()}
    OUT.with_suffix(".json").write_text(json.dumps(man, indent=2))
    print(json.dumps(man, indent=2))


if __name__ == "__main__":
    main()
