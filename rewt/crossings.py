"""Where a watercourse passes under a canal, so the two must not be joined.

A culvert in the Canal & River Trust register marks water crossing the canal's line,
not water entering or leaving it. A named canal and another watercourse lying close
beside one are two channels at two levels, however near they are in plan.
"""

from __future__ import annotations

import numpy as np
import shapely

from . import config, db

_LINES = """
SELECT l.name, l.origin, ST_AsWKB(l.geom) AS wkb FROM edge e
JOIN (SELECT link_id, name, origin, geom FROM link
      UNION ALL SELECT link_id, name, origin, geom FROM repair_link) l USING (link_id)
ORDER BY e.edge_id
"""


class Crossings:
    """Read once from the open database, then asked about places and connectors."""

    def __init__(self) -> None:
        lines = db.df(_LINES)
        name = lines["name"].fillna("")
        canal = (name.str.contains("Canal|Navigation")
                 & ~name.str.startswith(("River ", "Afon "))
                 & (lines["origin"] != "connector")).to_numpy()
        shapes = shapely.from_wkb([bytes(w) for w in lines["wkb"]])
        self.canal = shapely.STRtree(shapes[canal])
        self.other = shapely.STRtree(shapes[~canal & (lines["origin"] != "connector").to_numpy()])
        culverts = db.df("SELECT description, waterway, easting, northing FROM structure "
                         "WHERE kind = 'culverts' ORDER BY easting, northing")
        self.culverts = culverts
        self.tree = shapely.STRtree(shapely.points(
            culverts["easting"].to_numpy(float), culverts["northing"].to_numpy(float)))

    def _culvert(self, point, within: float) -> str | None:
        found = self.tree.query(point, predicate="dwithin", distance=within)
        if not len(found):
            return None
        row = self.culverts.iloc[int(np.min(found))]
        return f"{row['description'] or 'culvert'} ({row['waterway']})"

    def at(self, easting: float, northing: float) -> str | None:
        """The culvert beside a place where a canal and another watercourse both are."""
        point = shapely.Point(easting, northing)
        radius = float(config.param("inland.culvert_near_m"))
        for tree in (self.canal, self.other):
            if not len(tree.query(point, predicate="dwithin", distance=radius)):
                return None
        return self._culvert(point, radius)

    def joined_by(self, coordinates) -> str | None:
        """The culvert, if a line from `coordinates[0]` to `coordinates[-1]` joins a
        canal to another watercourse beside one."""
        ends = [shapely.Point(coordinates[0]), shapely.Point(coordinates[-1])]
        on_canal = [bool(len(self.canal.query(p, predicate="dwithin", distance=1.0)))
                    for p in ends]
        if on_canal[0] == on_canal[1]:
            return None
        radius = float(config.param("inland.culvert_join_m"))
        return next((c for p in ends if (c := self._culvert(p, radius))), None)
