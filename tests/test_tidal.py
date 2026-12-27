"""The tidal layer's arithmetic. The EOT20 files and OpenMap Local are not needed (CI has neither)."""
import numpy as np

from tools.flowmodel import tidal as T


def test_peak_flow_is_pi_prism_over_the_m2_period_and_the_river_adds_to_the_ebb_and_takes_from_the_flood():
    qt, ebb, flood = T.peaks(1.0e8, 50.0)
    assert abs(qt - np.pi * 1e8 / 44712) < 1e-6
    assert ebb - qt == 50.0 and qt - flood == 50.0
    assert T.peaks(0.0, 3.0)[2] < 0           # no tide: the "flood" is just the river reversed, i.e. negative


def test_a_lower_sea_dries_the_upper_foreshore_and_shrinks_the_prism_but_never_below_the_low_water_surface():
    tw, fs = 10e6, 4e6                         # m2
    today = T.prism_c1550(4.0, 0.0, tw, fs)
    assert abs(today - 4.0 * (tw - fs / 2)) < 1
    lower = T.prism_c1550(4.0, 1.0, tw, fs)
    assert lower < today
    assert abs(T.prism_c1550(4.0, 9.0, tw, fs) - 4.0 * (tw - fs)) < 1     # offset capped at the range


def test_sea_level_offset_adds_the_gauged_rise_since_1900_to_350_years_of_the_geological_rate():
    # a coast sinking 0.85 mm/yr (Essex), gauges 0.2 mm/yr above the global rise: 0.20 + 0.024 - 0.03 + 0.2975
    c, lo, hi = T.offset_c1550(-0.85, -0.55, -1.15, 0.0, 0.2, 0.4)
    assert abs(c - 0.4915) < 1e-6
    assert lo < c < hi and 0.10 < c - lo < 0.20 and abs((c - lo) - (hi - c)) < 1e-9
    # land rising 0.7 mm/yr (Morecambe Bay) outpaces the sea: high water stood HIGHER in c.1550
    assert T.offset_c1550(0.69, 0.99, 0.39, -0.6, -0.4, -0.2)[0] < 0
    # a wider bound on the subsiding side (the south-west's 2002 figure) widens only the high side
    c2, lo2, hi2 = T.offset_c1550(-0.60, -0.30, -1.23, 0.0, 0.0, 0.0)
    assert hi2 - c2 > c2 - lo2 + 0.05


def test_the_geological_table_is_on_the_british_coast_and_interpolation_returns_a_site_at_a_site():
    pts, r, least, most = T.geological_sites()
    assert len(pts) == len(T.GEOLOGICAL) == 23
    assert (pts[:, 0] > 100000).all() and (pts[:, 0] < 660000).all() and (pts[:, 1] > 0).all()
    assert (least > r).all() and (most < r).all()
    names = [g[0] for g in T.GEOLOGICAL]
    k = names.index("Newlyn")
    assert r[k] == -0.60 and abs(most[k] - -1.12) < 1e-9            # revised rate used, 2002 rate as the bound
    at = T.idw(pts, r, pts[[names.index("Sheerness")]] + 100.0, 3)   # 100 m from the gauge
    assert abs(at[0] - -0.85) < 0.01
    # the pattern the layer exists to carry: land rising in the north-west, sinking in the south-east
    assert r[names.index("Heysham")] > 0 > r[names.index("Liverpool")] > r[names.index("Tilbury")]


def test_offsets_at_points_without_the_ar6_files_using_a_stand_in_background():
    from pyproj import Transformer
    t = Transformer.from_crs(4326, 27700, always_xy=True)
    xy = np.array([t.transform(0.37, 51.47), t.transform(-2.92, 54.03)])       # Tilbury, Heysham
    bg = (xy.copy(), np.array([[-0.2, 0.0, 0.2], [-0.6, -0.4, -0.2]]))
    c, lo, hi, geo, b = T.sea_level_offsets(xy, bg)
    assert 0.35 < c[0] < 0.55 and c[1] < 0 and (lo < c).all() and (c < hi).all()
    assert geo[0] < -0.7 and geo[1] > 0.6 and abs(b[1] - -0.4) < 0.01


def test_the_literature_boxes_are_where_the_solent_and_poole_are():
    import shapely
    assert shapely.contains(T.SOLENT, shapely.Point(440000, 100000))      # Southampton Water
    assert shapely.contains(T.POOLE_WEYMOUTH, shapely.Point(402000, 90000))  # Poole Harbour
    assert not shapely.contains(T.SOLENT, T.POOLE_WEYMOUTH.centroid)
