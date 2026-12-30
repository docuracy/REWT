"""The sea network on a raster small enough to reason about (tools/router/sea_network.py).

A 40 x 30 grid of 100 m cells. Rows 0-19 are open sea, rows 20-29 are land. A tidal channel one fine cell
(25 m) wide runs south into the land for 500 m. The loop is the top row.
"""
import sys
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "router"))
import sea_network as sn  # noqa: E402

CELL, K, H, W = 100.0, 4, 30, 40
X0, Y1 = 0.0, H * CELL
CHANNEL_COL = 20 * K + 1                       # a fine column inside coarse column 20
CHANNEL_ROWS = np.arange(20 * K, 25 * K)       # 500 m into the land


def world(with_channel=True):
    water = np.zeros((H, W), bool)
    water[:20] = True
    depth = np.full((H, W), 30.0)
    fine = (CHANNEL_ROWS, np.full(len(CHANNEL_ROWS), CHANNEL_COL)) if with_channel else None
    net = sn.build_net(water, depth, X0, Y1, CELL, fine, K)
    f = CELL / K
    land = shapely.box(0, 0, W * CELL, Y1 - 20 * CELL)
    if with_channel:
        cut = shapely.box(X0 + CHANNEL_COL * f, Y1 - (CHANNEL_ROWS[-1] + 1) * f, X0 + (CHANNEL_COL + 1) * f, Y1 - 20 * CELL)
        land = shapely.difference(land, cut)
    sources = net.idx_coarse[0, :].astype(np.int64)
    return net, land, sources


def routed(net, sources, e, n, discount):
    cost = sn.base_cost(net.depth, 2.0, 50.0)
    d0, pred0 = sn.forest(net, cost, sources)
    node, klass, metres = sn.attach(net, np.isfinite(d0), e, n, 100.0, 1500.0)
    got = node >= 0
    key = np.zeros(net.n + 1, np.int64)
    key[:net.n] = np.round(net.x / CELL)       # order along the loop: by easting
    pred, mouths, used = sn.shared_forest(net, cost, sources, node[got], key, discount=discount, bits=1)
    return node, klass, metres, pred, mouths


def test_nothing_is_drawn_over_land():
    net, land, sources = world()
    f = CELL / K
    head = (X0 + (CHANNEL_COL + 0.5) * f, Y1 - (CHANNEL_ROWS[-1] + 0.5) * f)      # the head of the channel
    e, n = np.array([head[0], 500.0, 3500.0]), np.array([head[1], Y1 - 19.5 * CELL, Y1 - 19.5 * CELL])
    node, klass, _, pred, mouths = routed(net, sources, e, n, 0.5)
    assert list(klass) == ["water", "water", "water"]
    over = lambda g: shapely.intersection(g, land).length  # noqa: E731
    lines = [sn.tidy(shapely.LineString(np.column_stack([net.x[p], net.y[p]])), over) for p, _ in sn.chains(pred, mouths, node)]
    assert lines and sum(g.length for g in lines) > 1500
    assert sum(over(g) for g in lines) == 0.0
    # and the check can fail: a straight line from the channel head to the loop does cross land
    assert over(shapely.LineString([head, (500.0, Y1 - 50.0)])) > 100.0


def test_an_outlet_on_land_is_attached_or_listed_never_dropped():
    net, _, sources = world()
    f = CELL / K
    cx = X0 + (CHANNEL_COL + 0.5) * f
    e = np.array([cx + 60.0, cx + 700.0, cx + 700.0, cx])          # beside the channel; inland; far inland; in it
    n = np.array([Y1 - 2300.0, Y1 - 2600.0, Y1 - 2950.0 - 1500.0, Y1 - 2300.0])
    node, klass, metres, pred, mouths = routed(net, sources, e, n, 0.5)
    assert list(klass) == ["near", "snapped", "unattached", "water"]
    assert node[2] == -1 and (node[[0, 1, 3]] >= 0).all()
    assert 0 < metres[0] <= 100 < metres[1] <= 1500 < metres[2]
    assert (mouths[node[[0, 1, 3]]] >= 1).all()
    assert mouths[pred < 0].sum() == 3                             # the three attached outlets reach the loop, and only those


def test_a_closed_off_water_cell_is_not_an_attachment():
    # a pond: water, but not joined to the loop
    water = np.zeros((H, W), bool)
    water[:20] = True
    water[25, 5] = True
    net = sn.build_net(water, np.full((H, W), 30.0), X0, Y1, CELL, None, K)
    d0, _ = sn.forest(net, sn.base_cost(net.depth, 2.0, 50.0), net.idx_coarse[0, :].astype(np.int64))
    node, klass, metres = sn.attach(net, np.isfinite(d0), [550.0], [Y1 - 2550.0], 100.0, 1500.0)
    assert klass[0] == "snapped" and metres[0] > 400


def test_shared_water_costs_less_than_exclusive():
    net, _, sources = world(with_channel=False)
    e, n = np.array([1050.0, 2050.0]), np.array([Y1 - 1950.0, Y1 - 1950.0])       # two mouths 1 km apart
    node, _, _, pred_x, mouths_x = routed(net, sources, e, n, 1.0)
    _, _, _, pred_s, mouths_s = routed(net, sources, e, n, 0.5)
    exclusive, shared = sn.union_m(net, pred_x, mouths_x), sn.union_m(net, pred_s, mouths_s)
    assert mouths_x.max() == 1 and abs(exclusive - 2 * 1900.0) < 1.0              # each straight out, alone
    assert mouths_s.max() == 2 and shared < exclusive - 500.0                     # they join, and the tree is shorter
    trunk = [m for _, m in sn.chains(pred_s, mouths_s, node)]
    assert sorted(trunk) == [1, 1, 2]


def test_shallow_water_is_penalised():
    c = sn.base_cost(np.array([100.0, 50.0, 10.0, 2.0, 1.0, np.nan]), 2.0, 50.0)
    assert list(c[:4]) == [1.0, 1.0, 5.0, 10.0] and c[4] == sn.SHALLOW and c[5] == sn.SHALLOW
