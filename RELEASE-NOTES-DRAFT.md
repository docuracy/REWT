# DRAFT release notes: REWT, the c.1550 network of England and Wales

<!-- DRAFT for the owner. Not published. Figures are from data/interim/precanal/release/flow.json and
     flowmodel.json, and data/interim/flow/validation.json, as built on 26 December 2026. Re-check them if
     anything is rebuilt. The archive deposit follows publication of the site. -->

A connected network of the rivers of England and Wales as an approximation to how they stood before
the canals and the reservoirs, with an estimate of the mean annual flow on every link.

## What it is

A topological network derived primarily from modern water channels (OS Open Rivers). Canals, other
artificial channels and reservoirs have been taken out wherever they are not needed for every stretch to
reach the sea. Some are kept as stand-ins for lost medieval channels, some lines were traced by hand from
historic maps, and a few gaps in the survey were joined.

"c.1550" is a label for the state of things before the canals and reservoirs. Almost no evidence from
before 1565 is held, and this is not a dated reconstruction.

- 115,336 links, 94,779 km, 892 outlets; every link has a route to the sea
- 1,342 hand-traced links (1,067 km) and 214 joins (24 km)
- 279 links (117 km) run against the surveyed direction, and are flagged

## Why it is released in this state

As far as we know nothing like it exists, under an open or a closed licence, for modelling late medieval
river flow in the absence of pumping, abstraction and the like. An open, connected and documented network
can be improved by others, so its faults are listed rather than hidden.

## Known limitations

- Weirs, mills and water meadows are not modelled.
- The Fens and the Levels have had their modern drains taken out and old courses traced in; links still named as drains, sewers or dykes, and the low Gwent Levels, are low confidence.
- Flow is mean annual flow from drainage area and 1961-1990 rainfall (HadUK-Grid), less evaporation by
  Turc's formula. It is not the climate or the land use of c.1550. There is no abstraction, pumping or regulation.
- Water is split equally at the 446 places where a channel divides. This is a placeholder.
- Tidal links carry fresh water only, assuming permanent low water at every outlet.
- 584 links (501 km) drain through Scotland and are flagged to be ignored.
- 3.7% of the land of England and Wales drains to the sea beside no mapped channel.
- Directions of traced lines, joins and level canals are assigned, not surveyed.
- 560 links (366 km) end more than 2 m higher than they start, by the heights held.

## Comparison with modern gauges

A check of plausibility, not a calibration: the gauges measure today's regulated rivers. Taking the nearest
link, drainage area is within 5% of the gauge's at 57% of 408 gauges. At the 27 gauges with no recorded
influences the median ratio of modelled to gauged flow is 0.91, and 85% are within a factor of 1.5; for these the
link was chosen as the nearby one closest in drainage area. The median error is 0.19, against 0.40 to 0.46 when the
rainfall is shuffled at random.

## Files

<!-- TODO(owner): list the files released, with their layers. docs/flow.md describes the columns. -->

## Licence and credit

<!-- TODO(owner):
     1. The licence of the hand-traced lines is not decided (D-037, D-126), and so neither is the licence of the
        whole. State both here.
     2. The two flow GeoPackages contain three adopted OpenHistoricalMap lines (5.6 km, Afon Gelyn), one of them
        CC BY-SA 2.0. Remove them or credit and license them. rewt-c1550-open.gpkg leaves them out.
     3. Copy the credits from the table in docs/flow.md, which is generated from conf/sources.yml. -->

## Later work

the restricted canal dataset of the navigable waterways of England and Wales exists, and extending this network
into a dated, temporal model is proposed for later work.
