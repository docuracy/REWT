# Flow-readiness audit of the assembled c.1550 open network (26 Dec 2026)

Built from the tracer log (3,066 events: the 85th export folded into the older log by uuid, because
the browser log had lost the 8-16 Dec events) with `release.py standins`, `export`, `flow.py`.
Files: `data/interim/precanal/release/rewt-c1550-open-flow.gpkg` (+ `flow.json`). Tests: 378 passed.

## The network
115,427 links, 94,783 km, 115,949 nodes, 892 outlets. Nothing is cut off in any material way:
- 115,336 links (94,780 km) `drains`; 78 links (2.2 km) `cut off`; 13 links (1.0 km) `isolated`.
- Every link that has a route has a downstream path to an outlet; no sink other than an outlet
  (rooted); 81 tiny pieces without an outlet are the 92 links / 4.0 km above.
- Water arriving at the outlets, by a length-weighted routing: 94,709 of 94,783 km (see 1 below).
- Outlets are the coast: 434 are reached by a tidal link; the 458 others end inland-form streams,
  and of the 375 with an elevation none is above 6.6 m (Gwent reens, Cumbrian marsh).
- Largest mouths are the right ones: Humber 13,701; Severn 9,826; Thames 3,974 (+2,554 second
  mouth); Great Ouse 3,656; Mersey 2,907; Eden 2,163; Tyne 2,119; Ribble 1,876 (km of channel above).

## Faults that would corrupt a flow estimate
1. **One OS self-loop (Ray Gut, Essex, 581 m, node 575732/186387).** An accumulation in topological
   order never reaches the node, so 16.7 km of creek below it get no flow (74 km short in total).
   Skip self-loops when accumulating (or delete the link). 
2. **121 links (106 km) run uphill by more than 2 m** where both ends have an elevation (9 by over 10 m,
   worst 62 m). 110 are OS's own direction, 11 were flipped by the orienter. D-007 makes the DEM a screen
   only, so these are not changed; list and check the worst before trusting them.
3. **Elevation is missing at 14,262 nodes, stored as -9999 not null** (12%; 517 of 892 outlets, fine).
   Any code reading `z_m` must mask -9999.
4. **447 nodes divide flow** (4 divide three ways) and 149 parallel link pairs (braids). An equal split
   is a placeholder only. 45 river systems have several outlets (57,388 links), max 4.

## What the flow model still needs (none exists in the repo)
- **Rainfall**: nothing is held (HadUK-Grid 1 km, OGL, is the obvious open source; to be registered).
- **Catchment area for each link**: nothing is held. Terrain 50 is held but D-007 keeps the DEM a
  screen. Option: allocate every land cell to the nearest channel then accumulate down the directed
  network (no DEM direction needed), checked against NRFA catchment areas (D-080 notes some figures were
  quoted from memory and not verified). Fens/Levels would need their drainage districts.
- Border rivers (Till, Tweed, Liddel Water) draw from Scotland; their inflow is missing.
- Tidal links (4,231 km) and lakes (1,579 km) need a rule: flow passes through, not accumulates.
- The 1,347 traced and assigned-direction links (1,073 km) and 215 joins have a plausible, not surveyed,
  direction.

## Re-run after the second review (export 87, 3,189 events replayed)
115,336 links, 94,779 km, 892 outlets. Every link has a path to an outlet: links without a path 0, cut off 0,
isolated 0, rooted sinks 0, directed cycles 0, self-loops 0. Direction faults 1 and the loose ends are closed.
Still open from above: uphill links (2), missing elevation (3), divergences (4), and the whole of the
flow-model list. The loop at Ray Gut was deleted.

## The flow model built on it (D-130)
Elevation filled (no -9999; 14,254 nodes from Terrain 50), seaward orientation with reversal flags, catchments
re-burned with this network, rainfall and Turc runoff, even-split accumulation, Scotland, drainage districts
and tidal flags. Conservation exact, second solver agrees. NRFA plausibility: area within 5% at 92% (matched by
area) or 57% (matched by distance only); flow median ratio 0.91 at 27 uninfluenced gauges. See D-130.
Run order: `tools/tracer/flow.py`, `tools/flowmodel/condition.py`, `catchments.py`, `model.py`, `validate.py`.
Outputs: `release/rewt-c1550-open-flowmodel.gpkg` and `flowmodel.json`.
