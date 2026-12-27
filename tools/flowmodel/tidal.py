"""Tidal flow at tidal links: peak flood and ebb by the tidal-prism method (D-130 extension).

    .venv/bin/python -m tools.flowmodel.tidal     ->  data/interim/flow/tidal.parquet

An ORDER-OF-MAGNITUDE layer (a factor of 1.5-2 at best), separate from `q_mean_m3s`, which it never
alters. For every link with `tidal_extent`:

  range    EOT20 (CC BY 4.0) M2 and S2 amplitudes at the link midpoint. Mean range 2*M2, mean spring range
           2*(M2+S2). EOT20 is 1/8 degree (about 12 km) and does not resolve estuaries, so ranges inside the
           Severn, Wash, Humber and Thames are UNDER-estimated; a link more than 12 km from a valid ocean
           cell is flagged `range_far`.
  wet area OpenMap Local `tidal_water` is the water surface at high water and the `foreshore` lies largely inside it (the water surface at high water is their union),
           so the mean water surface is tidal_water - half the foreshore. Each 200 m grid cell of that
           water within 4 km of a tidal link goes to its nearest tidal link, except cells whose nearest
           point is the seaward end of an outlet link (open sea beyond the mouth). Summed landward down the
           network with the flow model's `accumulate`.
  prism    P = range x mean water surface landward of the link.
  peak     Q_tide = pi P / 44,712 s (a sinusoid over the M2 period). Ebb peak = Q_tide + q_mean; flood
           peak = Q_tide - q_mean (negative means the flood never reverses the river at its peak).
           Minimum flow is slack water: 0.
  c.1550   the sea stood differently against the land: `mhw_offset_m_c1550` (with `_lo` and `_hi`, a likely
           range) is how much LOWER high water stood, from the gauged rise since 1900 plus 350 years of the
           geological rate of land movement (see "relative sea level since c.1550" below). It is negative
           where the land has outpaced the sea (Morecambe Bay northwards). A lower sea dries the upper
           foreshore; `prism_c1550_m3` allows for that and for nothing else (a negative offset keeps the
           modern prism). Embankment, reclamation, compaction and coastal erosion are not modelled.

Double tides: `m4_ratio` = M4/M2 from EOT20 (a hint only: the M2-M4 phase decides), and two regional
flags FROM THE LITERATURE, not from data (Solent and Southampton Water: double high water; Poole Harbour to
Weymouth: double low water), drawn as rough boxes.
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/interim/flow"
FLOW = ROOT / "data/interim/precanal/release/rewt-c1550-open-flowmodel.gpkg"
OML = ROOT / "data/raw/os_open_map_local/extracted/Data/opmplc_gb.gpkg"
EOT = ROOT / "data/raw/eot20/extracted/ocean_tides"
T_M2 = 44712.0                 # s, the M2 period
CELL = 200.0                   # m, the grid the water surface is counted on
REACH = 4_000.0                # m, water further than this from every tidal link is not counted (wide estuaries undercount, bays overcount)
FAR_M = 12_000.0               # m, a link further than this from a valid EOT20 cell is flagged
DOUBLE_RATIO = 0.10            # M4/M2 above which a double tide is possible (hint only)

# ---- relative sea level since c.1550 -------------------------------------------------------------------
# How much lower mean high water stood against the land in c.1550, metres, with a likely range. Two epochs,
# each taken from the kind of evidence that covers it (the tidal RANGE is assumed unchanged):
#
#   1900-2020  the rise the tide gauges measured: global mean sea level, 0.20 m [0.15-0.25] for 1901-2018
#              (IPCC AR6 WG1 SPM A.1.7), plus 120 years of the local "background" rate at the nearest gauges.
#              The background rate is the AR6 sea-level projections' vertical-land-motion component (Kopp et
#              al. 2014 method: the steady, non-climatic part of each tide-gauge record; CC BY 4.0), read
#              from data/raw/ar6_sea_level/ and smoothed over the 4 nearest gauges because short records
#              are noisy (Southend and Sheerness, 5 km apart, differ by 0.5 mm/yr).
#   1550-1900  350 years of the late Holocene geological rate of relative land movement: the "best estimates"
#              of Shennan & Horton (2002, J. Quaternary Sci. 17, 511-526) as tabulated per tide gauge by
#              Woodworth et al. (2009, Geophys. J. Int. 176, 19-30, Table 4), interpolated from the 3 nearest
#              sites. These rates are averages over about 4,000 years of dated shoreline evidence and are
#              dominated by glacial isostatic adjustment: the land is still rising where the ice was thick
#              (Scotland, Cumbria) and sinking around it (the south and east). Plus the small change in
#              global sea level over those centuries, -0.03 m +/- 0.07 (from the rates in Kopp et al. 2016,
#              PNAS 113, E1434: +0.3 mm/yr 1400-1600, -0.3 mm/yr 1600-1800, +0.4 mm/yr 1860-1900).
#
# South-west England: the 2002 estimate (-1.1 to -1.2 mm/yr) was revised to about -0.6 mm/yr when basal
# peats replaced compaction-prone ones (Massey et al. 2008; Shennan, Milne & Bradley 2009, GSA Today 19(9)),
# so -0.6 is used and the 2002 figure bounds the high side. Elsewhere the range allows +/-0.3 mm/yr on the
# geological rate (the 0.2 nominal error of Woodworth et al. and the 0.1-0.2 mm/yr over-estimate of
# subsidence that Gehrels 2010 argued for). Ranges are "likely" (about 17-83%), combined in quadrature.
#
# A NEGATIVE offset (Morecambe Bay, Cumbria, the Solway, Scotland) means the land has risen faster than the
# sea: high water stood HIGHER against the land in c.1550, not lower. Sediment compaction, embankment and
# changes in tidal range are not in these figures.
SEA = ROOT / "data/raw/ar6_sea_level/verticallandmotion-kopp14-verticallandmotion_localsl.zarr"
YEARS_GAUGE = 120.0                  # 1900-2020
YEARS_BEFORE = 350.0                 # 1550-1900
GMSL_1900_2020 = (0.20, 0.05)        # m, central and likely half-range (IPCC AR6 WG1 SPM A.1.7)
GMSL_1550_1900 = (-0.03, 0.07)       # m (Kopp et al. 2016 rates; the sea of 1550 stood a little above that of 1900)
GEO_ERR = 0.3                        # mm/yr either side of a geological rate
# (site, lon, lat, Shennan & Horton 2002 rate as in Woodworth et al. 2009 Table 4, rate used), mm/yr,
# positive = land rising against the sea. Coordinates are the tide gauges', to 0.01 degree.
GEOLOGICAL = [
    ("Wick", -3.09, 58.44, 0.42, 0.42), ("Aberdeen", -2.08, 57.14, 0.69, 0.69),
    ("Rosyth", -3.45, 56.02, 1.39, 1.39), ("Dunbar", -2.52, 56.00, 1.15, 1.15),
    ("North Shields", -1.44, 55.01, 0.00, 0.00), ("Whitby", -0.61, 54.49, -0.48, -0.48),
    ("Immingham", -0.19, 53.63, -0.78, -0.78), ("Lowestoft", 1.75, 52.47, -0.61, -0.61),
    ("Felixstowe", 1.35, 51.96, -0.73, -0.73), ("Southend", 0.72, 51.51, -0.85, -0.85),
    ("Tilbury", 0.37, 51.47, -0.74, -0.74), ("Sheerness", 0.74, 51.45, -0.85, -0.85),
    ("Dover", 1.32, 51.11, -0.67, -0.67), ("Portsmouth", -1.11, 50.80, -0.58, -0.58),
    ("Devonport", -4.19, 50.37, -1.23, -0.60), ("Newlyn", -5.54, 50.10, -1.12, -0.60),
    ("Holyhead", -4.62, 53.31, -0.29, -0.29), ("Liverpool", -3.02, 53.40, -0.21, -0.21),
    ("Heysham", -2.92, 54.03, 0.69, 0.69), ("Douglas", -4.47, 54.15, 0.45, 0.45),
    ("Portpatrick", -5.12, 54.84, 0.75, 0.75), ("Millport", -4.91, 55.75, 1.53, 1.53),
    ("Ullapool", -5.16, 57.90, 0.56, 0.56),
]


def idw(pts: np.ndarray, vals: np.ndarray, xy: np.ndarray, k: int) -> np.ndarray:
    """Inverse-distance-squared mean of the k nearest points (distance floored at 5 km). `vals` may be 2-D."""
    d, i = cKDTree(pts).query(xy, k=min(k, len(pts)))
    d, i = d.reshape(len(xy), -1), i.reshape(len(xy), -1)
    w = 1.0 / np.maximum(d, 5000.0) ** 2
    w /= w.sum(1, keepdims=True)
    v = np.asarray(vals, float)
    return (v[i] * w).sum(1) if v.ndim == 1 else (v[i] * w[:, :, None]).sum(1)


def geological_sites():
    """(BNG xy, rate used, least-subsiding bound, most-subsiding bound), mm/yr, positive = land rising."""
    lon, lat, r02, r = (np.array([g[j] for g in GEOLOGICAL], float) for j in (1, 2, 3, 4))
    x, y = Transformer.from_crs(4326, 27700, always_xy=True).transform(lon, lat)
    return np.column_stack([x, y]), r, r + GEO_ERR, np.minimum(r - GEO_ERR, r02)


def gauge_background():
    """AR6 background rate of relative sea-level rise at British tide gauges -> (BNG xy, [p17, p50, p83] mm/yr).

    One chunk of the store is enough: 5,000 samples, the years 2020-2060 against a 2005 base. The rate is
    constant in time, so it is the 2060 value over 55 years."""
    import json
    from numcodecs import Blosc  # lazy: only the build needs it (CI has neither the data nor numcodecs)

    def arr(name: str, key: str = "0") -> np.ndarray:
        m = json.loads((SEA / name / ".zarray").read_text())
        return np.frombuffer(Blosc().decode((SEA / name / key).read_bytes()), dtype=m["dtype"]).reshape(m["chunks"])

    lat, lon, yrs = arr("lat"), arr("lon"), arr("years")
    lon = np.where(lon > 180, lon - 360, lon)
    base = json.loads((SEA / ".zattrs").read_text())["baseyear"]
    gb = (lat > 50.0) & (lat < 61.0) & (lon < 2.5) & ((lon > -5.8) | (lat > 55.5)) & ~((lat < 51.08) & (lon > 1.5))
    v = arr("sea_level_change", "0.0.0")[:, 4, :][:, gb] / float(yrs[4] - base)        # mm/yr, samples x gauges
    q = np.nanpercentile(v, [17, 50, 83], axis=0).T
    x, y = Transformer.from_crs(4326, 27700, always_xy=True).transform(lon[gb], lat[gb])
    ok = np.isfinite(q).all(1)
    return np.column_stack([x, y])[ok], q[ok]


def offset_c1550(geo, geo_least, geo_most, bg17, bg50, bg83):
    """(central, low, high) metres by which high water stood lower against the land in c.1550.

    `geo*` are geological rates of land movement, mm/yr, positive = rising (least and most subsiding bounds);
    `bg*` the gauges' background rate of sea-level rise, mm/yr, positive = sea rising against the land."""
    geo, geo_least, geo_most, bg17, bg50, bg83 = (np.asarray(a, float) for a in (geo, geo_least, geo_most, bg17, bg50, bg83))
    recent = GMSL_1900_2020[0] + bg50 * YEARS_GAUGE / 1000.0
    before = GMSL_1550_1900[0] - geo * YEARS_BEFORE / 1000.0
    s_recent2 = GMSL_1900_2020[1] ** 2 + ((bg83 - bg17) / 2 * YEARS_GAUGE / 1000.0) ** 2
    s_lo = np.sqrt(s_recent2 + GMSL_1550_1900[1] ** 2 + ((geo_least - geo) * YEARS_BEFORE / 1000.0) ** 2)
    s_hi = np.sqrt(s_recent2 + GMSL_1550_1900[1] ** 2 + ((geo - geo_most) * YEARS_BEFORE / 1000.0) ** 2)
    c = recent + before
    return c, c - s_lo, c + s_hi


def sea_level_offsets(xy: np.ndarray, background=None):
    """Offsets at BNG points -> (central, low, high, geological rate, gauge background rate)."""
    gp, g, g_least, g_most = geological_sites()
    G = idw(gp, np.column_stack([g, g_least, g_most]), xy, 3)
    bp, bq = background if background is not None else gauge_background()
    B = idw(bp, bq, xy, 4)
    c, lo, hi = offset_c1550(G[:, 0], G[:, 1], G[:, 2], B[:, 0], B[:, 1], B[:, 2])
    return c, lo, hi, G[:, 0], B[:, 1]

SOLENT = shapely.box(420000, 90000, 475000, 118000)          # rough box, E and N (m); literature, not data
POOLE_WEYMOUTH = shapely.box(360000, 70000, 412000, 95000)   # rough box; literature, not data


def peaks(prism_m3, q_fresh):
    """(tidal peak, ebb peak, flood peak) in m3/s for a prism and the freshwater flow. Slack water is 0."""
    qt = np.pi * np.asarray(prism_m3, float) / T_M2
    return qt, qt + q_fresh, qt - q_fresh


def prism_c1550(range_m, offset_m, tw_m2, fs_m2):
    """Prism with high water `offset_m` lower than today: the upper foreshore (linear flats between low and
    high water) stays dry at high water, so the mean water surface is tw - fs * (1 + f) / 2, f = offset/range."""
    f = np.clip(np.asarray(offset_m, float) / np.maximum(range_m, 0.05), 0, 1)
    return range_m * (tw_m2 - fs_m2 * (1 + f) / 2)


class Constituent:
    """One EOT20 constituent: amplitude in metres on a 1/8 degree grid, masked on land."""

    def __init__(self, name: str) -> None:
        import netCDF4  # lazy: only the build needs it (CI has no netCDF4)
        d = netCDF4.Dataset(EOT / f"{name}_ocean_eot20.nc")
        lat, lon = d["lat"][:].data, d["lon"][:].data
        a = np.ma.filled(d["amplitude"][:], np.nan).astype(float) / 100.0
        d.close()
        a[(a > 100) | (a < 0)] = np.nan
        la = np.flatnonzero((lat > 48) & (lat < 57))
        lo = np.flatnonzero((lon > 350) | (lon < 6))
        self.a = a[np.ix_(la, lo)]
        self.lat = lat[la]
        self.lon = np.where(lon[lo] > 180, lon[lo] - 360, lon[lo])


def grid_points(c: Constituent):
    la, lo = np.meshgrid(c.lat, c.lon, indexing="ij")
    ok = np.isfinite(c.a)
    x, y = Transformer.from_crs(4326, 27700, always_xy=True).transform(lo[ok], la[ok])
    return np.column_stack([x, y]), ok


def sample(cons: dict[str, Constituent], xy: np.ndarray):
    """Inverse-distance mean of the 4 nearest valid ocean cells for every constituent; distance to the nearest."""
    pts, ok = grid_points(cons["M2"])
    tree = cKDTree(pts)
    d, i = tree.query(xy, k=4)
    w = 1.0 / np.maximum(d, 100.0)
    w /= w.sum(1, keepdims=True)
    out = {}
    for k, c in cons.items():
        v = c.a[ok]
        out[k] = (v[i] * w).sum(1)
    return out, d[:, 0]


def wet_cells(links: gpd.GeoDataFrame, outlet_end: np.ndarray):
    """Grid cells of mean water surface near tidal links -> (link row, tw area m2, foreshore area m2)."""
    tw = gpd.read_file(OML, layer="tidal_water")
    fs = gpd.read_file(OML, layer="foreshore")
    twu = shapely.union_all(tw.geometry.values)
    fsu = shapely.union_all(fs.geometry.values)
    shapely.prepare(twu); shapely.prepare(fsu)
    geoms = links.geometry.values
    # vertices every 100 m along each tidal link; the seaward end of an outlet link is marked
    vx, vy, vlink, vend = [], [], [], []
    for r, g in enumerate(geoms):
        n = max(int(g.length // 100), 1)
        d = np.linspace(0, g.length, n + 1)
        p = shapely.line_interpolate_point(g, d)
        vx.append(shapely.get_x(p)); vy.append(shapely.get_y(p)); vlink.append(np.full(len(d), r))
        e = np.zeros(len(d), bool)
        if outlet_end[r]:
            e[-1] = True
        vend.append(e)
    vx, vy, vlink, vend = map(np.concatenate, (vx, vy, vlink, vend))
    tree = cKDTree(np.column_stack([vx, vy]))
    x0, y0, x1, y1 = vx.min() - REACH, vy.min() - REACH, vx.max() + REACH, vy.max() + REACH
    tw_a = np.zeros(len(geoms)); fs_a = np.zeros(len(geoms))
    step = 50000.0
    for xa in np.arange(x0, x1, step):
        for ya in np.arange(y0, y1, step):
            gx, gy = np.meshgrid(np.arange(xa + CELL / 2, min(xa + step, x1), CELL), np.arange(ya + CELL / 2, min(ya + step, y1), CELL))
            gx, gy = gx.ravel(), gy.ravel()
            d, _ = tree.query(np.column_stack([gx, gy]), distance_upper_bound=REACH)
            near = np.isfinite(d)
            if not near.any():
                continue
            gx, gy = gx[near], gy[near]
            inw = shapely.contains_xy(twu, gx, gy)
            inf = shapely.contains_xy(fsu, gx, gy)
            keep = inw | inf
            if not keep.any():
                continue
            gx, gy, inw, inf = gx[keep], gy[keep], inw[keep], inf[keep]
            _, j = tree.query(np.column_stack([gx, gy]))
            keep_ = np.ones(len(gx), bool)           # every kept cell is high-water surface (tidal_water or foreshore)
            use = ~vend[j]                       # open sea beyond a mouth is not the estuary's
            np.add.at(tw_a, vlink[j][use], np.where(keep_[use], CELL * CELL, 0.0))
            np.add.at(fs_a, vlink[j][use], np.where(inf[use], CELL * CELL, 0.0))
    return tw_a, fs_a


def main() -> pd.DataFrame:
    from tools.flowmodel.model import accumulate
    L = gpd.read_file(FLOW, layer="links")
    N = gpd.read_file(FLOW, layer="nodes")
    idx = {k: i for i, k in enumerate(N.node_id)}
    n = len(N)
    fu = L.from_node.map(idx).to_numpy(); fv = L.to_node.map(idx).to_numpy()
    tid = L.tidal_extent.to_numpy(bool)
    outlet = N.outlet.to_numpy(bool)
    T = L[tid].reset_index(drop=True)
    mid = shapely.line_interpolate_point(T.geometry.values, 0.5, normalized=True)
    mxy = np.column_stack([shapely.get_x(mid), shapely.get_y(mid)])

    cons = {k: Constituent(k) for k in ("M2", "S2", "M4")}
    amp, dist = sample(cons, mxy)
    m2, s2, m4 = amp["M2"], amp["S2"], amp["M4"]
    mean_r = 2 * m2
    spring_r = 2 * (m2 + s2)
    ratio = m4 / np.maximum(m2, 1e-6)

    outlet_end = outlet[fv[tid]]
    tw_a, fs_a = wet_cells(T, outlet_end)
    # landward sums down this network
    loc_tw = np.zeros(len(L)); loc_fs = np.zeros(len(L))
    loc_tw[tid] = tw_a; loc_fs[tid] = fs_a
    TW, _, _ = accumulate(n, fu, fv, loc_tw)
    FS, _, _ = accumulate(n, fu, fv, loc_fs)
    TW, FS = TW[tid], FS[tid]
    area = TW - 0.5 * FS                               # mean water surface, m2

    off, lo, hi, geo_rate, bg_rate = sea_level_offsets(mxy)
    off, lo, hi = np.round(off, 2), np.round(lo, 2), np.round(hi, 2)
    q = T.q_mean_m3s.to_numpy()

    prism = lambda r, d: prism_c1550(r, d, TW, FS)

    P_mean, P_spring = mean_r * area, spring_r * area
    qt_mean, qt_spring = peaks(P_mean, 0)[0], peaks(P_spring, 0)[0]
    P50 = prism(mean_r, off)
    s = shapely.points(mxy[:, 0], mxy[:, 1])
    df = pd.DataFrame({
        "link_id": T.link_id.to_numpy(),
        "tidal_range_mean_m": np.round(mean_r, 2), "tidal_range_spring_m": np.round(spring_r, 2),
        "range_far": dist > FAR_M, "range_cell_km": np.round(dist / 1000, 1),
        "m4_ratio": np.round(ratio, 3),
        "double_tide_m4": ratio >= DOUBLE_RATIO,
        "double_high_water_literature": shapely.contains(SOLENT, s),
        "double_low_water_literature": shapely.contains(POOLE_WEYMOUTH, s),
        "wet_area_km2": np.round(area / 1e6, 3),
        "foreshore_km2": np.round(FS / 1e6, 3),
        "prism_mean_m3": np.round(P_mean), "prism_spring_m3": np.round(P_spring),
        "q_tide_peak_mean_m3s": np.round(qt_mean), "q_tide_peak_spring_m3s": np.round(qt_spring),
        "q_ebb_peak_mean_m3s": np.round(qt_mean + q), "q_flood_peak_mean_m3s": np.round(qt_mean - q),
        "q_ebb_peak_spring_m3s": np.round(qt_spring + q), "q_flood_peak_spring_m3s": np.round(qt_spring - q),
        "q_min_m3s": 0.0,
        "land_rate_geological_mm_yr": np.round(geo_rate, 2), "sea_rate_gauge_background_mm_yr": np.round(bg_rate, 2),
        "mhw_offset_m_c1550": off, "mhw_offset_m_c1550_lo": lo, "mhw_offset_m_c1550_hi": hi,
        "prism_c1550_m3": np.round(P50),
        "prism_c1550_lo_m3": np.round(prism(mean_r, hi)), "prism_c1550_hi_m3": np.round(prism(mean_r, lo)),
        "q_freshwater_m3s": np.round(q, 3),
    })
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "tidal.parquet", index=False)
    return df


def validate() -> pd.DataFrame:
    """EOT20 mean spring range at a few ports against approximate Admiralty values (recalled, NOT verified)."""
    cons = {k: Constituent(k) for k in ("M2", "S2", "M4")}
    ports = {"Dover": (1.32, 51.11, 5.9), "Liverpool": (-3.02, 53.45, 8.4), "Avonmouth": (-2.71, 51.51, 12.3),
             "Immingham": (-0.19, 53.63, 6.8), "Southampton": (-1.40, 50.90, 3.9), "Newlyn": (-5.55, 50.10, 4.7)}
    t = Transformer.from_crs(4326, 27700, always_xy=True)
    rows = []
    for k, (lon, lat, ref) in ports.items():
        x, y = t.transform(lon, lat)
        a, d = sample(cons, np.array([[x, y]]))
        rows.append({"port": k, "eot20_spring_range_m": round(float(2 * (a["M2"][0] + a["S2"][0])), 2),
                     "approx_admiralty_m": ref, "nearest_cell_km": round(float(d[0]) / 1000, 1)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print(validate().to_string(index=False))
    d = main()
    print(len(d), "tidal links; range_far", int(d.range_far.sum()))
    print(d.describe().T[["min", "50%", "max"]].to_string())
    sys.exit(0)
