"""The flow model's accumulation conserves water, splits it evenly, and the checks can fail (D-130)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools" / "flowmodel"), str(ROOT)]
import model as M  # noqa: E402
from tools.flowmodel import elevation as EL  # noqa: E402


def test_everything_that_falls_reaches_the_outlets_and_a_split_is_even():
    # 0 -> 1 -> (2, 3): the flow at 1 divides in two; outlets 2 and 3
    fu, fv = np.array([0, 1, 1]), np.array([1, 2, 3])
    local = np.array([4.0, 2.0, 0.0])
    q, split, done = M.accumulate(4, fu, fv, local)
    assert done == 4
    assert q.tolist() == [4.0, 2.0 + 2.0, 0.0 + 2.0] and split.tolist() == [False, True, True]
    assert q[[1, 2]].sum() == local.sum()          # the outlets together carry all of it


def test_a_cycle_leaves_water_unaccounted_so_the_check_can_fail():
    fu, fv = np.array([0, 1, 2]), np.array([1, 2, 1])      # 1 <-> 2 is a loop
    q, split, done = M.accumulate(3, fu, fv, np.ones(3))
    assert done < 3


def _raster(tmp_path):
    """A 10 x 10 raster of 100 m posts at 20 m, with a nodata hole (the sea) in its west column."""
    import rasterio
    from rasterio.transform import from_origin
    a = np.full((10, 10), 20.0, "float32")
    a[:, 0] = -9999.0
    path = tmp_path / "t50.tif"
    with rasterio.open(path, "w", driver="GTiff", height=10, width=10, count=1, dtype="float32",
                       crs="EPSG:27700", transform=from_origin(400000, 300100, 100, 100), nodata=-9999.0) as d:
        d.write(a, 1)
    return path


def test_heights_are_filled_in_order_and_never_minus_9999(tmp_path, monkeypatch):
    monkeypatch.setattr(EL, "T50", _raster(tmp_path))
    xy = np.array([[400250.0, 300050.0], [400350.0, 300050.0], [400450.0, 300050.0], [400050.0, 300050.0]])
    z0 = np.array([50.0, -9999.0, np.nan, -9999.0])
    tidal = np.array([False, False, False, True])
    z, src, sig = EL.fill(xy, z0, tidal, np.array([0, 1, 2]), np.array([1, 2, 3]))
    assert src[0] == "lidar-1m" and z[0] == 50.0
    assert src[1] == "terrain50" and z[1] == 20.0
    assert src[3] == "sea-assumed" and z[3] == 0.0           # a tidal node with no LiDAR is at the sea, not on the raster
    assert (z > -9000).all() and np.isfinite(sig).all()


def test_a_node_with_nothing_beneath_it_takes_its_neighbours(tmp_path, monkeypatch):
    monkeypatch.setattr(EL, "T50", _raster(tmp_path))
    far = np.array([[500000.0, 400000.0], [400250.0, 300050.0]])       # the first is off the raster
    z, src, _ = EL.fill(far, np.array([np.nan, 30.0]), np.array([False, False]), np.array([0]), np.array([1]))
    assert src[0] == "interpolated" and z[0] == 30.0
