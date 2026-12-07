"""Level canals drain either way (D-112), and the queue still sees a stranded one."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from rewt.stages import inland


def test_a_two_way_stretch_is_one_place():
    g = SimpleNamespace(n_nodes=5, u=np.array([0, 1, 3]), v=np.array([1, 2, 4]))
    place = inland._joined(g, np.array([True, True, False]))
    assert place[0] == place[1] == place[2]
    assert len({place[0], place[3], place[4]}) == 3


def test_only_canals_are_two_way_and_some_are(con):
    rows = con.execute(
        "SELECT l.form, l.name FROM edge e JOIN (SELECT link_id, form, name FROM link "
        "UNION ALL SELECT link_id, form, name FROM repair_link) l USING (link_id) "
        "WHERE e.mode = 'both'").fetchall()
    assert rows, "no link is two-way, so the rule is not running"
    wrong = [(f, n) for f, n in rows if f != "canal" and "Canal" not in (n or "")]
    assert not wrong, wrong[:5]


def test_a_lock_partway_along_a_link_keeps_it_one_way(con):
    through = con.execute(
        "SELECT count(*) FROM edge e JOIN link l USING (link_id) JOIN structure s "
        "ON s.kind = 'locks' AND ST_DWithin(l.geom, s.geom, 20) "
        "WHERE e.mode = 'both' AND ST_Distance(ST_StartPoint(l.geom), s.geom) > 100 "
        "AND ST_Distance(ST_EndPoint(l.geom), s.geom) > 100").fetchone()[0]
    assert through == 0
