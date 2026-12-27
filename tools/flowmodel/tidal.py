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
  c.1550   the sea stood lower: `mhw_offset_m_c1550` (a tentative regional parameter with a range, see
           REGIONS) lowers high water, which dries the upper foreshore; `prism_c1550_m3` allows for that and
           for nothing else. Embankment, reclamation and coastal erosion are not modelled.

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

# Relative sea-level rise since c.1550, metres: (central, low, high). TENTATIVE. The research behind it was
# weakly sourced: tide-gauge rates of about 1.4 mm/yr over the 20th century, glacial isostatic subsidence of
# 0.5-1.2 mm/yr in the south and east, uplift in the north of Britain, and a small global signal before 1900.
# No source gave a 470-year figure; these are a stated assumption, not a measurement.
REGIONS = {
    "north_east": (0.3, 0.1, 0.5),
    "north_west": (0.4, 0.2, 0.6),
    "wales_west": (0.4, 0.2, 0.6),
    "bristol_channel": (0.8, 0.5, 1.0),
    "south": (0.6, 0.4, 0.9),
    "east_southeast": (0.8, 0.5, 1.0),
}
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


def region(x: float, y: float) -> str:
    if y > 400000 and x > 380000:
        return "north_east"
    if y > 330000 and x < 380000:
        return "north_west"
    if x < 300000 and 190000 <= y <= 330000:
        return "wales_west"
    if x < 400000 and 120000 <= y < 200000:
        return "bristol_channel"
    if y < 120000:
        return "south"
    return "east_southeast"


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

    reg = [region(x, y) for x, y in mxy]
    off = np.array([REGIONS[r][0] for r in reg]); lo = np.array([REGIONS[r][1] for r in reg]); hi = np.array([REGIONS[r][2] for r in reg])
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
        "region": reg,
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
