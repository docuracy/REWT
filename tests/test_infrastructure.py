"""The infrastructure layer's date rules: a serial number is not a date, a map is not the crossing's origin."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools" / "infrastructure"))
import build  # noqa: E402


def test_a_serial_number_in_a_list_entry_is_not_a_year():
    for s in ("WHALTON 1393/6/156 SHILVINGTON 28-APR-69 BRIDGE II", "RIVER TYNE1001/5/103 High Level Bridge", "Bridge 1130 II"):
        assert not build.YEAR_CTX.search(s), s
    assert build.YEAR_CTX.search("Bridge, built in 1536 over the Trent").group(1) == "1536"
    assert build.YEAR_CTX.search("Packhorse bridge, c1480, ashlar").group(1) == "1480"


def test_cadw_dates_come_from_the_history_paragraph():
    t = "<p> History Vernacular packhorse bridge of probable medieval origin, altered in the C17. Exterior Narrow bridge of 1771 </p>"
    lo, hi, ex = build.cadw_date(t)
    assert (lo, hi) == (1066, 1539) and ex.lower() == "medieval"
    assert build.cadw_date(" History A small bridge built in 1771 (inscription). Exterior x ")[:2] == (1771, 1771)
    assert build.cadw_date(" History A bridge. Exterior late C18 ")[:2] == (None, None)       # only the History paragraph counts


def test_wikidata_precision_gives_a_range_not_a_point():
    assert build.wd_range("+1486-01-01T00:00:00Z", 9) == (1486, 1486)
    assert build.wd_range("+1480-01-01T00:00:00Z", 8) == (1480, 1489)
    assert build.wd_range("+1401-01-01T00:00:00Z", 7) == (1400, 1500)
    assert build.wd_range("+1000-01-01T00:00:00Z", 6) == (None, None)
    assert build.wd_range(float("nan"), float("nan")) == (None, None)


def test_the_same_crossing_in_two_sources_is_one_point_dated_by_the_earliest_evidence():
    rows = [build.rec("nhle", "n1", "bridge", "Old Bridge", 400000, 300000, 1800, 1833, "fabric", "listed", fabric=True),
            build.rec("leland", "l1", "bridge", "", 400040, 300000, None, 1543, "Leland", "map"),
            build.rec("ads", "a1", "ford", "Old Ford", 400040, 300000, None, 1200, "ADS", "documented")]
    g = build.merge(rows)
    b = g[g["type"] == "bridge"].iloc[0]
    assert len(g) == 2 and b.latest_year == 1543 and b.fabric_earliest == 1800 and b.sources == "nhle;leland"
    assert b.latest_year < build.CUTOFF and b["name"] == "Old Bridge"
