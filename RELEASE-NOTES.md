# REWT: the c.1550 river network of England and Wales

A connected network of the rivers of England and Wales as an approximation to how they stood before
the canals and the reservoirs, with an estimate of the mean annual flow on every link.

This edition, v0.3.1, adds the navigable-waterways files, and the direction of flow is decided by hydrology (distance in metres, with
documented rulings in `conf/directions.csv`) and not by the fewest links. The Don now divides at Stainforth.

Figures are from `flow.json`, `flowmodel.json` and `validation.json`, built on 30 December 2026.

## What it is

A topological network derived primarily from modern water channels (OS Open Rivers). Canals, other
artificial channels and reservoirs have been taken out wherever they are not needed for every stretch to
reach the sea. Some are kept as stand-ins for lost medieval channels, some lines were traced by hand from
historic maps, and a few gaps in the survey were joined.

"c.1550" is a label for the state of things before the canals and reservoirs. Almost no evidence from
before 1565 is held, and this is not a dated reconstruction.

- 115,810 links, 93,812 km, 892 outlets; every link has a route to the sea
- 1,571 hand-traced links (1,400 km), 216 joins across gaps in the survey (24 km), and 141 links adopted
  from Oksanen's pre-1348 navigable courses (CC BY 4.0)
- 3,147 links are marked as managed water (drains, sewers, dykes, the great Fen cuts, the low Gwent Levels)
- 299 links (151 km) run against the surveyed direction, and are flagged
- every link carries an estimated mean annual flow (`q_mean_m3s`), the drainage area above it, and a confidence

## Why it is released in this state

As far as we know nothing like it exists, under an open or a closed licence, for modelling late medieval
river flow in the absence of pumping, abstraction and the like. An open, connected and documented network
can be improved by others, so its faults are listed rather than hidden.

## Known limitations

- Weirs, mills and water meadows are not modelled.
- The Fens and the Levels have had their modern drains taken out and old courses traced in; links still named
  as drains, sewers or dykes, and the low Gwent Levels, are low confidence (10,386 links in all).
- Flow is mean annual flow from drainage area and 1961-1990 rainfall (HadUK-Grid), less evaporation by
  Turc's formula. It is not the climate or the land use of c.1550. There is no abstraction, pumping or regulation.
- Water is split equally at the 446 places where a channel divides, except that a hand-traced side branch beside a surveyed exit takes a tenth of an equal share. This is a placeholder.
- Tidal links carry fresh water only, assuming permanent low water at every outlet.
- 584 links (501 km) drain through Scotland and are flagged to be ignored.
- 3.8% of the land of England and Wales drains to the sea beside no mapped channel.
- Directions of traced lines, joins and level canals are assigned, not surveyed.
- Heights are missing or taken from coarse data at some nodes; the direction of a stretch is never decided from the
  heights alone.

## Comparison with modern gauges

A check of plausibility, not a calibration: the gauges measure today's regulated rivers, and the network here is a
different one. At the 27 gauges with no recorded influences, the median ratio of modelled to gauged flow is 0.91, and
85% are within a factor of 1.5. The median error (log scale) is 0.19, against 0.41 to 0.54 when the rainfall is shuffled
at random. For these comparisons the link was chosen as the nearby one closest in drainage area, which makes the
area agreement (92% of 408 gauges within 5%) weak evidence; with the nearest link alone it is 57%.

## Files

- `rewt-c1550-open.gpkg`: the network (links and nodes).
- `rewt-c1550-open-flow.gpkg`: the same with direction, outlets and tidal splits.
- `rewt-c1550-open-flowmodel.gpkg`: the same with the flow model's columns. [docs/flow.md](docs/flow.md) describes each.
- `rewt-c1550-open-infrastructure.gpkg`: weirs, locks, bridges and other points on or near the network, for reference.
- `rewt-c1550-flow.pmtiles`: the tiles behind the site's map.
- `route.geojson`: a notional sailing route round Britain and a shared network of deep channels joining the river mouths (a
  geometric construction, not a historical route; see the Navigation page). Built from EMODnet bathymetry (CC BY 4.0) and
  OS data (OGL v3).
- `navigable.geojson`: our links that lie along the courses Oksanen (2019) records as navigable before 1348 (CC BY 4.0), solid
  where his evidence is direct and dashed where it is indirect. His lines are not included.
- `flow.json`, `flowmodel.json`, `manifest.json`: the build's checks and provenance.
- `conf/link_ids.csv` (in the repository): the permanent identifier of every link, `rewt_id`. A later release
  never reuses one; a link that is split or replaced retires its id and says what became of it.

## Licence and credit

The network is built on OS Open Rivers (Open Government Licence v3.0, Contains OS data © Crown copyright and
database right). The hand-traced lines are released under CC BY-NC 4.0; every link says which it is (`origin`),
so a release without them can be made by leaving them out. The credits each source requires are listed in
[docs/flow.md](docs/flow.md) and on the Sources page of the site. Hand-traced lines were drawn by eye with
reference to the Ordnance Survey six-inch first-edition maps, courtesy of the National Library of Scotland; no map
image is included.
The eastward branch of the old Don past Thorne follows the description in White's *History, Gazetteer and
Directory of the West Riding of Yorkshire* (1837), as transcribed by GENUKI
(https://www.genuki.org.uk/big/eng/YKS/WRY/Thorne/Thorne37); the text is cited, not reproduced.

## Later work

Extending this network into a dated, temporal model is proposed for later work.
