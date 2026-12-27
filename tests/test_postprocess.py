import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import LineString, Point, box

from tools.flowmodel import postprocess as PP


class Stub:
    """A tidal zone that is the box x >= 500."""
    poly = box(500, -50, 2000, 50)

    def inside(self, pts):
        return np.array([self.poly.contains(p) for p in pts])

    def touching(self, lines):
        return np.array([i for i, g in enumerate(lines) if self.poly.intersects(g)], int)


def frames():
    links = gpd.GeoDataFrame({
        "link_id": ["a", "b", "c"], "form": ["inlandRiver"] * 3, "from_node": ["n0", "n2", "n4"], "to_node": ["n1", "n3", "n5"],
        "length_m": [1000.0, 400.0, 1000.0], "uphill_m": [0.0, 0.0, 0.0], "split_from": ["", "", ""],
        "geometry": [LineString([(0, 0), (1000, 0)]),            # crosses once
                     LineString([(0, 0), (400, 0)]),             # wholly landward
                     LineString([(0, 0), (700, 0), (700, 100), (900, 100), (900, 0), (1200, 0)])]},   # leaves and re-enters: left whole
        crs=27700)
    nodes = gpd.GeoDataFrame({"node_id": [f"n{i}" for i in range(6)], "outlet": False,
                              "z_m": [10.0, 0.0, 5.0, 4.0, 3.0, 0.0], "z_source": "lidar-1m", "z_sigma_m": 1.0,
                              "geometry": [Point(0, 0)] * 6}, crs=27700)
    return links, nodes


def test_a_link_is_cut_where_tidal_water_begins_and_only_there():
    links, nodes = frames()
    out, n, stats = PP.split(links, nodes, Stub())
    ids = set(out.link_id)
    assert {"a~s1", "a~s2", "b"} <= ids and "a" not in ids
    assert stats["split_links"] == 1
    s1 = out[out.link_id == "a~s1"].iloc[0]
    s2 = out[out.link_id == "a~s2"].iloc[0]
    assert s1.split_from == "a" and abs(s1.geometry.length - 500) < 2 and s1.to_node == s2.from_node
    assert abs(s1.length_m + s2.length_m - 1000) < 3
    new = n[n.node_id == s1.to_node].iloc[0]
    assert new.z_source == "interpolated" and 4.0 < new.z_m < 6.0          # between 10 and 0, at half way
    # c leaves and re-enters the zone: left whole
    assert "c" in ids
    # running it again cuts nothing more
    again, _, st2 = PP.split(out, n, Stub())
    assert st2["split_links"] == 0 and len(again) == len(out)
