#!/usr/bin/env python3
"""Plausibility check of the flow model against the National River Flow Archive (D-130).

    .venv/bin/python tools/flowmodel/validate.py

NRFA gauges measure the MODERN network: abstraction, discharges, pumping, reservoirs and canal transfers
all act on them, and the c.1550 network is a different one. So this is a plausibility check and never a
calibration: nothing is fitted to it (the runoff formula is Turc's, from heights and rainfall alone).
  * AREA is unaffected by abstraction: it is compared for every gauge with 100 km2 or more.
  * FLOW is compared only at gauges with no entry in NRFA's `factors-affecting-runoff`.
Stations are fetched from the NRFA web service at run time (NRFA's terms are bespoke: per-station values
are neither stored in the repository nor published; only the summary statistics are).
Controls that can fail: the same comparison with the rainfall shuffled over the links must be worse, and
the gauge-to-link match is also made on a deliberately wrong (area-blind) rule to show what it is worth.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
REL = ROOT / "data/interim/precanal/release"
OUT = ROOT / "data/interim/flow"
URL = ("https://nrfaapps.ceh.ac.uk/nrfa/ws/station-info?station=*&format=json-object&fields="
       "id,catchment-area,easting,northing,gdf-mean-flow,factors-affecting-runoff,saar-1961-1990,station-type")


def stations() -> pd.DataFrame:
    raw = json.load(urllib.request.urlopen(URL, timeout=120))["data"]
    return pd.DataFrame(raw)


def match(L, st, area_col, blind=False):
    """For each gauge, the link within 400 m whose accumulated area is nearest the gauge's."""
    pts = np.array([[g.coords[len(g.coords) // 2][0], g.coords[len(g.coords) // 2][1]] for g in L.geometry])
    tree = cKDTree(pts)
    found = []
    for r in st.itertuples():
        near = tree.query_ball_point([r.easting, r.northing], 400)
        near = [k for k in near if L.flow_scope.iat[k] == "england_wales" and not L.tidal.iat[k]]
        if not near:
            found.append(-1); continue
        if blind:                                   # the nearest link by distance only, area ignored
            d = [np.hypot(pts[j][0] - r.easting, pts[j][1] - r.northing) for j in near]
            found.append(near[int(np.argmin(d))]); continue
        a = L[area_col].to_numpy()[near]
        found.append(near[int(np.argmin(np.abs(np.log((a + 1) / r.area)))) ])
    return np.array(found)


def main() -> dict:
    L = gpd.read_file(REL / "rewt-c1550-open-flowmodel.gpkg", layer="links")
    st = stations()
    st = st.rename(columns={"catchment-area": "area", "gdf-mean-flow": "qobs", "factors-affecting-runoff": "factors"})
    st = st[st.area.notna() & (st.area >= 100) & st.easting.notna()].reset_index(drop=True)
    k = match(L, st, "area_km2")
    ok = k >= 0
    s = st[ok].copy(); kk = k[ok]
    s["area_m"] = L.area_km2.to_numpy()[kk]; s["q_m"] = L.q_mean_m3s.to_numpy()[kk]
    s["ratio_a"] = s.area_m / s.area
    near = s[(s.ratio_a > 0.5) & (s.ratio_a < 2.0)]            # a link on the right river (area within a factor 2)
    natural = near[(near.factors.isna() | (near.factors.astype(str).str.strip() == "")) & near.qobs.notna() & (near.qobs > 0)]
    qr = natural.q_m / natural.qobs
    shuffled = []
    rng = np.random.default_rng(550)
    for _ in range(5):                                          # shuffle the rainfall (runoff) over links, re-accumulate
        import sys; sys.path.insert(0, str(ROOT / "tools/flowmodel"))
        import model as MD
        loc = pd.read_parquet(OUT / "local.parquet")
        perm = rng.permutation(len(loc))
        N = gpd.read_file(REL / "rewt-c1550-open-flow.gpkg", layer="nodes")
        ix = {a: i for i, a in enumerate(N.node_id)}
        F = gpd.read_file(REL / "rewt-c1550-open-flow.gpkg", layer="links")
        fu = F.from_node.map(ix).to_numpy(); fv = F.to_node.map(ix).to_numpy()
        # shuffle runoff PER UNIT AREA (keep the areas): rainfall is moved, the basins are not
        rate = (loc.local_runoff_m3yr / loc.local_area_km2.where(loc.local_area_km2 > 0)).to_numpy()
        rate = np.nan_to_num(rate)
        sh = rate[perm] * loc.local_area_km2.to_numpy() * 1.0 / MD.YEAR
        qs, _, _ = MD.accumulate(len(N), fu, fv, sh)
        qq = qs[kk][natural.index.map(lambda i: list(s.index).index(i))]
        shuffled.append(float(np.median(np.abs(np.log(qq / natural.qobs.to_numpy())))))
    kb = match(L, st, "area_km2", blind=True)
    ob = kb >= 0
    rb = L.area_km2.to_numpy()[kb[ob]] / st.area.to_numpy()[ob]
    rb = rb[np.isfinite(rb)]
    res = {
        "area_blind_matches": int(len(rb)),
        "area_blind_within_5pct": round(float((np.abs(rb - 1) < 0.05).mean()) * 100, 1),
        "area_blind_within_20pct": round(float((np.abs(rb - 1) < 0.20).mean()) * 100, 1),
        "area_blind_median_ratio": round(float(np.median(rb)), 3),
        "gauges_100km2_or_more": int(len(st)), "matched_within_400m": int(ok.sum()),
        "area_within_5pct": round(float((np.abs(near.ratio_a - 1) < 0.05).mean()) * 100, 1),
        "area_within_20pct": round(float((np.abs(near.ratio_a - 1) < 0.20).mean()) * 100, 1),
        "area_ratio_median": round(float(near.ratio_a.median()), 3),
        "natural_gauges": int(len(natural)),
        "flow_ratio_median": round(float(qr.median()), 3),
        "flow_within_factor_1_5_pct": round(float(((qr > 1 / 1.5) & (qr < 1.5)).mean()) * 100, 1),
        "median_abs_log_error": round(float(np.median(np.abs(np.log(qr)))), 3),
        "median_abs_log_error_shuffled_rainfall": [round(x, 3) for x in shuffled],
    }
    print(json.dumps(res, indent=1))
    (OUT / "validation.json").write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    main()
