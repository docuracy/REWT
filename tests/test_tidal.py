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


def test_regions_cover_the_coast_and_the_literature_boxes_are_where_the_solent_and_poole_are():
    assert T.region(530000, 180000) == "east_southeast"      # Thames estuary
    assert T.region(330000, 180000) == "bristol_channel"     # Severn
    assert T.region(340000, 390000) == "north_west"          # Mersey
    import shapely
    assert shapely.contains(T.SOLENT, shapely.Point(440000, 100000))      # Southampton Water
    assert shapely.contains(T.POOLE_WEYMOUTH, shapely.Point(402000, 90000))  # Poole Harbour
    assert not shapely.contains(T.SOLENT, T.POOLE_WEYMOUTH.centroid)
