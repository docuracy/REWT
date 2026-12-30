"""Verdicts held against evidence that did not decide them (D-121).

None of these sources decides a verdict in `run.py`, so each is an independent check:

- **Parish boundaries** (OS Boundary-Line, OGL, registered as `os_boundary_line`). A
  boundary that weaves across a channel and follows it (two or more crossings a km, and
  within 30 m of half its length or more) was drawn on an older watercourse. Against a
  `cut` stretch that is a disagreement; against `adapted` or `replaced`, agreement.
- **BGS Geology 50k superficial deposits**, sampled every ~250 m (WMS GetFeatureInfo; OGL
  per the WMS, a commercial fee per the dataset page, so a check only and never
  exported). An `adapted`, `replaced` or `river` stretch mostly off alluvium and tidal
  deposits disagrees; a `cut` there agrees. A cut on alluvium proves nothing.
- **The restricted set's waterways**, for the open mode: where the restricted set speaks, does the open
  verdict say the same? (Counts only; nothing of the restricted set is printed per place.)
- **GB1900** "old course" labels (CC0) near a `cut` stretch are listed, as places to
  look; they are not scored.

Writes `data/interim/precanal/<mode>/checks.csv`; prints counts and rates.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

ROOT = Path(__file__).resolve().parents[2]
PARISH = ROOT / "data" / "raw" / "os_boundary_line" / "extracted" / "Data" / "bdline_gb.gpkg"
EVID = ROOT / "data" / "interim" / "precanal" / "evidence"
BGS = EVID / "bgs_50k_points.jsonl"
GB1900_T, GB1900_L = EVID / "gb1900_hits_trans.csv", EVID / "gb1900_hits_loc.csv"

MIN_KM = 0.5
KEPT = {"earlier", "adapted", "replaced", "river"}
_FLOOD = re.compile(r"^(Alluvium|Alluvial fan|Warp|Hemington Gravel|Tufa)|Tidal|Intertidal|"
                    r"Saltmarsh|Marine and estuarine", re.I)


def _geoms(net, s: pd.DataFrame) -> np.ndarray:
    idx = pd.Index(net.e["link_id"].astype(str))
    out = []
    for ids in s["link_ids"]:
        e = idx.get_indexer(ids.split(";"))
        out.append(shapely.line_merge(shapely.union_all(net.lines[e[e >= 0]])))
    return np.array(out, dtype=object)


def parish(geoms: np.ndarray) -> pd.DataFrame:
    import geopandas as gpd
    x0, y0, x1, y1 = shapely.total_bounds(geoms)
    p = gpd.read_file(PARISH, layer="parish", columns=[], bbox=(x0 - 500, y0 - 500, x1 + 500, y1 + 500))
    bounds = shapely.get_parts(shapely.boundary(p.geometry.to_numpy()))
    bounds = shapely.get_parts(bounds) if len(bounds) else bounds
    tree = shapely.STRtree(bounds)
    rows = []
    for g in geoms:
        near = bounds[tree.query(g, predicate="dwithin", distance=300)]
        if not len(near):
            rows.append((0, 0.0))
            continue
        pts = shapely.get_coordinates(shapely.intersection(g, near))
        crossings = len(np.unique(np.round(pts), axis=0)) if len(pts) else 0
        n = max(2, int(g.length // 20) + 1)
        sample = shapely.line_interpolate_point(g, np.linspace(0, g.length, n))
        follow = float((shapely.distance(sample, shapely.union_all(near)) <= 30).mean())
        rows.append((crossings, follow))
    return pd.DataFrame(rows, columns=["parish_crossings", "parish_follow"])


def bgs(geoms: np.ndarray) -> pd.DataFrame:
    if not BGS.exists():
        return pd.DataFrame({"bgs_points": np.zeros(len(geoms), int), "bgs_flood": np.nan})
    xs, ys, fl = [], [], []
    for line in BGS.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        sup = [f.get("LEX_D") or "" for f in r["features"]
               if f.get("layer") == "BGS.50k.Superficial.deposits"]
        xs.append(r["x"]); ys.append(r["y"]); fl.append(any(_FLOOD.search(n) for n in sup))
    pts = shapely.points(np.column_stack([xs, ys]))
    fl = np.array(fl)
    gi, pi = shapely.STRtree(pts).query(geoms, predicate="dwithin", distance=50)
    d = pd.DataFrame({"g": gi, "p": pi}).drop_duplicates("p")   # a point to one stretch
    n = np.bincount(d["g"], minlength=len(geoms))
    f = np.bincount(d["g"], weights=fl[d["p"]], minlength=len(geoms))
    return pd.DataFrame({"bgs_points": n, "bgs_flood": np.where(n > 0, f / np.maximum(n, 1), np.nan)})


def gb1900(geoms: np.ndarray) -> np.ndarray:
    if not (GB1900_T.exists() and GB1900_L.exists()):
        return np.zeros(len(geoms), int)
    import csv
    from pyproj import Transformer
    tr = pd.read_csv(GB1900_T, header=None, usecols=[1, 2], names=["pin", "text"], dtype=str,
                     quoting=csv.QUOTE_NONE, on_bad_lines="skip")
    t = tr["text"].fillna("").str.lower()
    pins = set(tr.loc[t.str.contains(r"old course|old river|old bed|old channel|course of"), "pin"])
    loc = pd.read_csv(GB1900_L, header=None, usecols=[0, 7], names=["pin", "wkb"], dtype=str)
    loc = loc[loc["pin"].isin(pins)]
    if not len(loc):
        return np.zeros(len(geoms), int)
    p = shapely.from_wkb([bytes.fromhex(w.strip()) for w in loc["wkb"]])
    x, y = Transformer.from_crs(4326, 27700, always_xy=True).transform(
        shapely.get_x(p), shapely.get_y(p))
    gi, _ = shapely.STRtree(shapely.points(np.column_stack([x, y]))).query(
        geoms, predicate="dwithin", distance=200)
    return np.bincount(gi, minlength=len(geoms))


def score(s: pd.DataFrame) -> pd.DataFrame:
    weave = (s["parish_crossings"] / s["km"] >= 2) & (s["parish_follow"] >= 0.5)
    s["parish_says"] = np.where(weave, "older watercourse", "")
    s["parish_check"] = np.select(
        [weave & (s["made"] == "cut"), weave & s["made"].isin(KEPT)],
        ["disagrees", "agrees"], default="")
    off = (s["bgs_points"] >= 4) & (s["bgs_flood"] < 0.3)
    s["bgs_says"] = np.where(off, "off the floodplain", "")
    s["bgs_check"] = np.select(
        [off & s["made"].isin(KEPT), off & (s["made"] == "cut")], ["disagrees", "agrees"],
        default="")
    return s


def report(net, key, res: dict, out: Path) -> None:
    """Score every mode's stretches of 0.5 km or more, and the open verdicts against
    the restricted set's where it speaks. Prints rates; writes checks.csv per mode."""
    for mode, r in res.items():
        s = r["stretches"]
        s = s[(s["km"] >= MIN_KM) & s["made"].isin(KEPT | {"cut"})].reset_index(drop=True)
        g = _geoms(net, s)
        s = score(pd.concat([s, parish(g), bgs(g)], axis=1).assign(gb1900_old_course=gb1900(g)))
        s.drop(columns=["link_ids"]).to_csv(out / mode / "checks.csv", index=False)
        print(f"\n--- independent checks, {mode} mode: {len(s)} stretches of {MIN_KM} km or more "
              f"({s['km'].sum():,.0f} km)")
        for c in ("parish", "bgs"):
            col = s[f"{c}_check"]
            n = (col != "").sum()
            dis = (col == "disagrees").sum()
            print(f"  {c}: speaks on {n} ({s.loc[col != '', 'km'].sum():,.0f} km); disagrees "
                  f"{dis} ({s.loc[col == 'disagrees', 'km'].sum():,.0f} km)"
                  + (f", {dis / n:.0%} of stretches it speaks on" if n else ""))
            for made in ("cut", "earlier", "adapted", "replaced", "river"):
                m = s["made"] == made
                if m.any():
                    print(f"    {made}: {m.sum()} stretches, {(col[m] == 'disagrees').sum()} "
                          f"disagree, {(col[m] == 'agrees').sum()} agree")
            # The check's own noise: how often it says "older watercourse" or "off the
            # floodplain" on stretches decided by each kind of evidence. On `structure`
            # (an aqueduct or tunnel on the stretch itself) a cut is near certain, so the
            # rate there is the floor the other rates are read against.
            rate = s.groupby(["made", "decided_by"]).agg(
                stretches=("km", "size"), flagged=(f"{c}_says", lambda x: (x != "").sum()))
            rate["share"] = (rate["flagged"] / rate["stretches"]).round(3)
            print("    flagged, by verdict and deciding evidence:\n      " + rate[
                rate["stretches"] >= 5].to_string().replace("\n", "\n      "))
            r[f"{c}_rate"] = rate
        near = s[(s["made"] == "cut") & (s["gb1900_old_course"] > 0)]
        print(f"  GB1900 'old course' labels within 200 m of {len(near)} cut stretch(es)")
        r["checks"] = s

    if "full" in res:
        o, f = res["open"]["v"], res["full"]["v"]
        km = pd.Series(net.length[o.index] / 1000, index=o.index)
        sat = f["decided_by"] == "restricted_set"
        print("\n--- open verdicts where the restricted set speaks (full mode decided by the restricted set)")
        for by, g in o[sat].groupby("decided_by"):
            same = (g["made"] == f.loc[g.index, "made"])
            k = km[g.index]
            print(f"  open {'/'.join(sorted(set(g['made'])))} by {by}: {len(g)} edges "
                  f"{k.sum():,.0f} km; the restricted set's verdict the same on {k[same].sum():,.0f} km "
                  f"({k[same].sum() / max(k.sum(), 1e-9):.0%}); by verdict: " + ", ".join(
                      f"{m} {k[f.loc[g.index, 'made'] == m].sum():,.0f} km"
                      for m in sorted(set(f.loc[g.index, "made"]))))
