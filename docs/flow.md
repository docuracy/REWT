# The flow model

**What the figures on each link mean, and which of them to trust.** This page is for a reader
who is going to use the data. Read [the caveats and limitations](limitations) with it.

Every patch of ground is assigned to the first channel its water would reach. The rain that
falls there, less an estimate of what evaporates, becomes that channel's own runoff. The
runoff is then added up down the network, link by link, to the sea. The result is a **mean
annual flow** for every link, in cubic metres per second, for a network with no pumping,
abstraction or regulation, under modern rainfall.

## How it is worked out

1. **Direction.** Each link has an upstream and a downstream end. Ordnance Survey's direction
   is kept wherever the water can then reach the sea, and reversed, with a flag, where it
   cannot. Hand-traced lines and joins have no direction of their own. They take the way that
   leads to the sea by the shortest channel in metres, with tidal water counted at a hundredth
   of its length so that the tide is the base level. A traced line feeds the head of a surveyed
   river and does not leave it, a stretch in series is one channel running one way, and a height
   difference beyond three standard errors counts against a direction. A short table of
   documented directions overrides all of this (`conf/directions.csv`).
2. **Drainage area.** The network's non-tidal channels are cut into a 50 m terrain model, and
   each cell of ground is followed downhill to the first channel it meets.
3. **Rainfall.** The mean annual rainfall of 1961–1990, on a 1 km grid.
4. **Evaporation.** Turc's formula, which needs only the rainfall and the air temperature; the
   temperature is estimated from the height of the ground. The formula is not fitted to any
   river gauge.
5. **Adding up.** Flow and area are passed downstream. Where a channel divides, each branch
   takes an equal share, with three exceptions. A branch reaching an outlet within 100 m takes
   none if another goes further. A hand-traced side branch beside a surveyed exit takes a tenth
   of an equal share. A documented direction may state its own weight.

The sums balance: the 2,068 m³/s that runs off the land is what arrives at the outlets, and a
second method of calculation gives the same flows. That shows the arithmetic is sound. For whether the figures are right, see [the comparison with modern
gauges](limitations#how-well-it-agrees-with-modern-gauges).

## The files

The network is a GeoPackage in British National Grid (EPSG:27700), with a `links` layer and a
`nodes` layer. It has 115,810 links (93,812 km) and 116,238 nodes, 892 of which are outlets.

The files are deposited in an archive, [doi:10.5281/zenodo.25817028](https://doi.org/10.5281/zenodo.25817028){:target="_blank"} for this edition. The concept DOI, [10.5281/zenodo.22248272](https://doi.org/10.5281/zenodo.22248272){:target="_blank"}, always resolves to the newest edition; a result computed from this one should cite the edition's own DOI.

### The link itself

| column | meaning |
|---|---|
| `link_id` | the identifier of the link in this build |
| `rewt_id` | the permanent identifier, given at a release and never reused; empty in interim builds. A correction to a link keeps it; a split, replacement or deletion retires it, and `conf/link_ids.csv` says what came of it |
| `split_from` | for a link cut where tidal water begins (`~s1` landward, `~s2` seaward), the `link_id` it was cut from |
| `name` | the watercourse's name, where it has one |
| `form` | `inlandRiver`, `lake`, `tidalRiver`, `canal` or `join`; empty for connectors added when the modern network was repaired |
| `origin` | where the line comes from: Ordnance Survey, a survey link that was split, a hand-traced line, an adopted line, or a join |
| `length_m` | length in metres |
| `context` | true for the 90 links outside England and Wales that the water needs to reach an outlet |
| `connected`, `water` | whether the link drains to the sea; in this file, every link does |

### Direction

| column | meaning |
|---|---|
| `from_node`, `to_node` | the upstream and downstream ends; the line is drawn in that direction |
| `outlet_node` | the outlet its water was routed to when direction was decided |
| `direction_source` | `os` (as surveyed), `os-flipped` (reversed), `two-way` (level canal), `ruled` (a documented direction), `assigned` (traced or adopted lines) or `free` (joins) |
| `reversed`, `reversal_reason` | whether the surveyed direction was reversed, and why: `topology`, to reach the sea, or `cycle`, to break a loop |
| `uphill_m` | how far the downstream end stands above the upstream end; 0 if it does not |
| `dem_flag` | true where the heights along the channel clearly contradict its direction |
| `direction_confidence` | `high`, `medium` or `low`; low for every reversed, assigned or joined link |

### Flow

| column | meaning |
|---|---|
| `q_mean_m3s` | **mean annual flow leaving the link**, in m³/s |
| `area_km2` | the whole area draining to the link, including everything upstream |
| `area_scotland_km2` | how much of that area is in Scotland |
| `local_area_km2`, `local_q_m3s` | the area that drains straight to this link, and the flow from it |
| `runoff_mm` | the flow expressed as a depth of water over the whole area |

**A zero is not a dry river.** The terrain model's cells are 50 m across, and 13,039 links are
too short, or too close to another channel, to be given any ground of their own. Most of them
still carry water from upstream. The 2,262 with no area at all have nothing upstream either:
read those as *not resolved*.

### Flags

| column | links | meaning |
|---|---:|---|
| `tidal` | 6,739 | Ordnance Survey calls the link a tidal river. Its flow is fresh water passing through; no tide is modelled. The tide may reach further than the flag does |
| `managed` | 3,132 | on the Gwent Levels, or one of the great Fen drains, or named as a drain, sewer or dyke |
| `stand_in` | 2,503 | a join or connector, a traced or adopted line, or a channel the survey draws as canal |
| `split_above` | 4,944 | at or below a place where the channel divides, so its share is a placeholder |
| `stub_branch` | 9 | a very short branch to an outlet, given no water |
| `flow_scope` | 584 | `via_scotland` where the water reaches the sea through Scotland; otherwise `england_wales` |

## Which figures to trust

`confidence` sums up the flags. It is about the flow figure on that link, and it is a rule,
not a measured error.

| `confidence` | links | length | when | what to do |
|---|---:|---:|---|---|
| `high` | 104,845 | 83,818 km | none of the cases below | use, within the [general limits](limitations) |
| `medium` | 12 | 8 km | the heights contradict the direction | check the place first |
| `low` | 10,388 | 9,493 km | managed land, a stand-in, or below a division | do not rely on the single link; the total passing down is still conserved |
| `excluded` | 584 | 501 km | drains through Scotland | ignore |

**`high` does not mean accurate.** It means that no known problem applies. In particular it
does not take account of a reversed direction: 248 of the 303 reversed links are rated
`high`. If direction matters to you, filter on `direction_confidence` as well.

### Nodes

| column | meaning |
|---|---|
| `node_id` | the identifier used by `from_node`, `to_node` and `outlet_node` |
| `outlet` | true where water leaves the network for the sea |
| `z_m` | height in metres |
| `z_source` | `lidar-1m`, `terrain50`, or `sea-assumed` (0 m, at outlets and on tidal water with no other height) |
| `z_sigma_m` | the uncertainty assumed for that height, in metres |

## An optional layer: less town, a different woodland

The flow figures above use only rainfall and a standard estimate of evaporation. A second set of columns asks what would change if the land were covered as it may have been before
the canals: no towns, and woodland in other places. **It is off by default.** The main column, `q_mean_m3s`, is never altered; the new columns sit beside it and say so in their names.

**What it does.** For every 50 m cell it takes today's woodland and building footprints from OpenMap Local
(Open Government Licence) and changes the runoff in two ways. Woodland loses more water to evaporation, so
a cell that is more wooded than today runs off less (50 mm a year for each whole cell of extra woodland, with
a range of 0 to 150 shown in two further columns). Built-up ground sheds water that trees and fields would
hold, so taking the towns away lowers runoff (impervious ground is taken to be 2.5 times the building
footprint, and to lose 0.7 of the cell's evaporation to runoff). The changes are added up the network in the
same way as the rain.

**What the result looks like.** Over England and Wales it lowers mean annual flow by about 3%. It matters
most where towns are: about 11% on the Thames and 21% on the Lea, and less in the wooded, rural basins of the
Medway, Arun and Wey (3 to 7%). These are effects of the assumptions, not measurements. They are not calibrated to any gauge, and the urban term is the more generous guess.

### The woodland assumption

Nobody measured the woodland of England and Wales in 1550. The layer needs two figures it cannot look up, how much woodland there was and where it stood. Both are assumptions, explained here.

**How much: 8% of the ground, with 6% and 10% as a low and a high case.** Today's figure, measured the same
way, is about 11%. The 8% comes from four estimates, none of them for 1550 itself:

| Date | Share of the ground | Whose figure |
|---|---|---|
| 1086 | about 15% of England | Domesday Book, as read by Oliver Rackham and repeated in the Forestry Commission's statistics |
| c.1350 | about 10% of England, or about 6% | the Forestry Commission's table gives 10%; a 1998 summary by Rackham is reported as giving 6% |
| 17th century | about 8% of England | the Forestry Commission's table |
| 1688 | 7.7% of England and Wales | Gregory King: 3 million acres of "woods and coppices" in 39 million, with a further 3 million of forests and parks, only partly wooded |
| 1905 | 5.2% of England, 4.2% of Wales | the first woodland census |

The two estimates before 1550 disagree; the two after it agree at about 8%. The central case is therefore 8%, with the two readings of c.1350 as the low and high cases. An earlier version used 9%, inside the range but leaning on the higher reading alone.

Writers of the time thought wood was running short. Parliament legislated to preserve woods in 1543 and to
keep ironworks from timber in 1559, and William Harrison complained of the loss in 1577. These show that people were worried and that woods near ironworks, towns and navigable water were under pressure. They give no area, and an ironworks that coppiced its woods had a reason to keep them.

**Where: three steps, from the firmest to the weakest.**

1. *Ancient woodland was there.* Natural England and Natural Resources Wales each publish an inventory of
   ancient woodland: ground believed to have been wooded continuously since 1600. Ground wooded ever since
   1600 was almost certainly wooded fifty years earlier. This is 3.0% of England and Wales, and the layer
   keeps all of it, whatever grows there now.
2. *The rest has been lost, and is placed by two clues.* To reach 8% a further 5% of the ground has to be
   wooded, on land that is not woodland of that age now. The layer puts it where the place-names speak of
   wood and where ancient woods survive nearby, on the reasoning that lost woods stood in the same
   countrysides as the ones that remain. Each clue has half the weight. This step guesses at a pattern and cannot say that any one field was a wood.
3. *Today's other woodland is not counted as evidence.* Woodland that is not in an inventory grew up or was
   planted after 1600, or cannot be shown otherwise, and the largest blocks are twentieth-century conifer
   plantations on moor and heath. An earlier version let today's woodland steer half the placing, which put
   1550 woodland on Kielder Forest. It now steers none of it.

The place-name clue follows Oliver Rackham's method: the share of place-names that speak of woods or
clearings (wood, holt, -ley, -hurst, coed and the like) among all the names, smoothed over 6 km, on the
GB1900 transcription of the Ordnance Survey six-inch maps (CC0). It can say that the Weald and the Chilterns
are more wooded than the Fens. It cannot say how much wood there was, and it over-reads upland country where
*-ley* and *-royd* names mean clearings at the moorland edge.

**How well the names agree with the surviving woods.** Now that the inventories are held, this can be
measured. Across England and Wales, 74% of ancient woodland lies on the half of the land that the names rank
higher. The rank correlation is 0.52 between 10 km blocks and 0.26 between 500 m cells: the names find the
wooded districts but not the woods. The agreement also flatters the names, because the six-inch maps label
the woods themselves, so a wood standing in 1900 raises the rank where it stands.

**What changing the assumption does.** Very little to the national figure: the fall in mean flow is 2.8% at
6% woodland and 3.3% at 10%, against 3.0% at 8%, because the urban term is the larger one. The columns
`q_mean_landcover_wood_low_m3s` and `q_mean_landcover_wood_high_m3s` carry the two cases for every link.
Locally it matters more, and *where* matters more than *how much*. The Tyne's catchment is 20%
woodland today and under 6% in the scenario, because Kielder was moor. The Medway's goes from 19% to 24%.

**What would change it.** Three kinds of evidence would improve the placing, and none is used yet. The
woodland entries of Domesday Book, vill by vill, are published by Open Domesday, but the underlying data
carries a non-commercial share-alike licence, which this project does not mix with its own; they also
describe 1086, not 1550. The revised English inventory adds woods under two hectares, county by county, and
is not yet complete. County maps and estate surveys of the sixteenth and seventeenth centuries show woods
directly, but have not been gathered into a dataset anyone can use.

**What cannot be known from here.** How much of Wales was wooded before 1905: every early figure above is
for England, or for England and Wales together. Where the lost woods stood, wood by wood. How much of a
forest or park was trees and how much was open ground. Whether a wood was coppice or tall
trees, which use water differently. In Scotland no inventory is held, so the few Scottish
headwaters that drain into England keep today's woodland.

**Not checked.** Neither the woodland nor the urban effect has been compared with flows from before or after
the changes. Mean annual flow is the least affected quantity: floods and summer low flows would change more,
and are not modelled.

Using place names to estimate lost woodland is not new. Richard Blome, in *Britannia* (1673), wrote of Suffolk that its eastern parts, for five or six miles inland, were "generally heathy, sandy, full of little hills and springs, and very bleak, though heretofore it should seem to have been far more woody, as appears by the old Saxon names given to the Towns and places thereabouts", and he lists Holton, Walderswick, Hasilwood, Woodhall, Walton, Holt, Wald and Wowld, "being the same which wood in Saxon or old English". (Transcribed in the project's `markets` repository.) The land-cover layer here uses the same kind of evidence: it ranks areas by how wooded their names suggest they once were.

Sources for the figures: Forest Research, *Forestry Statistics 2021*, table 1.2; O. Rackham, "Trees and woodland in a cultural landscape: the history of woods in England" (1998), doi:10.1007/978-94-011-5324-9_14; Gregory King's estimate of 1688, as printed in W. H. R. Curtler, *A Short History of English Agriculture* (1909); Natural England, Ancient Woodland Inventory; Natural Resources Wales, Ancient Woodland Inventory 2021 (both under the Open Government Licence).

## Tides (an order-of-magnitude layer)

The mean flows in the network are freshwater flows, as if the sea stood at low water at every outlet. Where
the water is tidal, the flow that matters to a mill, a ferry or a ship is the tide itself, which is larger than the river's for most of the day. A separate layer estimates it for the 7,604 links in the tidal extent and does not change the freshwater figures.

**Method.** The tidal range at each link comes from EOT20, a global tide model fitted to satellite altimetry
(CC BY 4.0): the mean range is twice the M2 amplitude and the mean spring range twice M2 plus S2. The water
that moves in and out landward of a link, the *tidal prism*, is that range multiplied by the average area of
water behind the link, taken from the tidal-water and foreshore outlines of OS OpenMap Local (the mean of the
water's area at high and low water) and added up down the network. A sine-shaped tide gives a peak flow of
π × prism ÷ 44,712 s (the length of the M2 tide). On the ebb the river adds to that peak; on the flood it
takes from it. **The minimum is slack water, when nothing moves.** The layer gives peak flood and ebb for the
average tide and the average spring tide.

**How far to trust it.** At best within a factor of 1.5 to 2. EOT20 is a 12 km grid and does not resolve
estuaries, so ranges inside the Severn, Humber, Wash and Thames are too small, and the larger the estuary the
worse the error (at Southampton it gives a spring range of 2.4 m against an Admiralty figure of about 3.9 m;
at Immingham 5.7 m against about 6.8 m). More than half the tidal links are over 12 km from a valid model
cell and are flagged. The area of water behind a link is counted only within 4 km of the channel, so wide
estuaries are undercounted and open bays beside a mouth are overcounted. The result is a size, not a
measurement.

**Double tides.** Where the quarter-day (M4) tide is large compared with the main tide, the water can stand
at high or low water for hours or rise twice. The layer flags links where M4 is a tenth or more of M2 as a
possibility only; the timing of the two tides, which decides whether a tide really doubles, is not modelled.
It also marks two areas known from the literature, not computed: **double high water** in the Solent and
Southampton Water, and **double low water** from Poole Harbour to Weymouth. Those boxes are approximate.

**The sea stood differently against the land.** Two things have moved since about 1550. The sea has risen,
almost all of it since 1900: about 0.2 m worldwide. The land is also still adjusting to the loss of the ice
sheets, ten thousand years on. Scotland and the north-west of England, where the ice lay thick, are rising
against the sea by up to a millimetre and a half a year; the south and east of England, on the bulge around
the ice, are sinking by half a millimetre to a millimetre a year. These rates are measured. Dated
shoreline deposits, tide gauges and satellite positioning agree on the pattern, and differ by a few tenths of
a millimetre a year on the amounts. Over 470 years a sinking of 0.7 mm a year comes to a third of a metre,
more than the rise of the sea itself.

The layer adds the two at every tidal link. For 1900 to 2020 it takes what tide gauges recorded: the global
rise (0.20 m, likely 0.15 to 0.25; IPCC Sixth Assessment) and the steady local departure from it at the
nearest British gauges, from the land-motion part of the IPCC's sea-level projections (CC BY 4.0). For 1550
to 1900 it takes the geological rates of land movement of Shennan and Horton (2002), as listed gauge by gauge
by Woodworth and others (2009), with the south-west of England at the lower figure their authors later
arrived at (0.6 mm a year, not 1.2), and the slight fall in global sea level over those centuries (about
0.03 m; Kopp and others, 2016). Between sites the rates are interpolated.

| Coast | High water in c.1550, against the land, compared with today | Likely range |
|---|---|---|
| Thames, Essex, Suffolk, Norfolk, the Wash, the Humber, east Kent | 0.45 m lower | 0.3 to 0.6 |
| South coast, Devon and Cornwall, Bristol Channel and Severn, Pembrokeshire, Tees | 0.35 to 0.4 m lower | 0.2 to 0.6 |
| Cardigan Bay, north Wales, Dee, Mersey, Tyne | 0.2 to 0.3 m lower | 0.05 to 0.5 |
| Ribble | about the same, to 0.1 m lower | 0.25 lower to 0.15 higher |
| Morecambe Bay, Cumbria, Solway | 0.1 to 0.3 m **higher** | 0.4 higher to 0.05 lower |

In the last row the land has risen faster than the sea. Each link carries its own central, low and high
figure. One independent check: a salt marsh on the Isle of Wight records a rise of about 0.30 m since the
early 1700s (Long and others, 2014); the same arithmetic for the Solent over that period gives 0.28 m.

A lower sea dries the upper foreshore at high water, so the layer also gives a smaller c.1550 prism (where
the sea stood higher, the modern prism is kept). For tide mills this matters most. A mill works on the head
of water at its sill between the pond and the tide, and that head moved with the sea: a few tenths of a
metre is a large part of the working head of a small mill. No mill is modelled here, and the layer says
nothing about whether a particular mill could work.

What the figures leave out: they are changes in mean sea level against the land, and assume the tidal range
has not changed. In embanked and dredged estuaries it has: on the Thames in London high water has risen
faster than the sea. Marsh and fen that was drained has also sunk as its peat and silt compacted, locally by more
than everything above. The two kinds of evidence disagree by 0.3 to 0.6 mm a year on the Tyne, the Humber
and in Devon, which is most of the stated range. The Bristol Channel and west Wales have no site of their
own in the geological list; their figures are interpolated from Devon, Hampshire and Anglesey, as
Northumberland north of the Tyne is from the Tyne and Dunbar.

**Coast and channel change.** Coasts retreated and estuaries changed shape. Holderness and the cliffs of East
Anglia lost land; the Wash, the Humber, the Thames and the Severn levels were embanked and reclaimed. Both
changed the area of water, and so the prism, in ways this layer does not measure. Reclamation would
make the c.1550 prism larger than the figures given here, the lower sea smaller; the two do not cancel in
any place we can quantify.

## What it rests on

{% assign all = site.data.sources.sources -%}
{% assign wanted = "os_open_rivers|the channels, their names and forms;os_open_map_local|the outlines of lakes and reservoirs;os_boundary_line|the extent of England, Wales and Scotland;os_terrain_50|drainage areas, and heights where there is no LiDAR;ea_lidar_composite_dtm_1m|heights in England;nrw_lidar_dtm_1m|heights in Wales;scottish_gov_lidar_dtm|heights in Scotland;haduk_grid_rainfall|rainfall;eidc_uk_reservoir_inventory|which water bodies are reservoirs;oksanen_navigation|141 links adopted from his pre-1348 navigable courses;crt_navigation_structures|locks and other structures, in deciding what is a canal;emodnet_bathymetry|where rivers meet the sea, in the modern network;ancient_woodland_england|ground wooded since 1600 in England, in the optional land-cover layer;ancient_woodland_wales|ground wooded since 1600 in Wales, in the optional land-cover layer;gb1900_raw_dump|woodland place-names, in the optional land-cover layer;eot20_ocean_tides|tidal range, in the tidal layer;ar6_sea_level_vlm|land movement, in the sea-level offsets of the tidal layer" | split: ";" -%}
| Source | Used for | Licence | Credit required |
|---|---|---|---|
{% for w in wanted %}{% assign p = w | split: "|" %}{% assign s = all | where: "id", p[0] | first %}| {{ s.title }} | {{ p[1] }} | {{ s.licence }} | {{ s.attribution }} |
{% endfor %}

[Sources](sources) lists every dataset registered with the project, including those this model
does not use. The gauges of the National River Flow Archive were used only for comparison; no
gauge's values are published here.

The hand-traced lines are released under [Creative Commons Attribution-NonCommercial 4.0](https://creativecommons.org/licenses/by-nc/4.0/){:target="_blank"} (CC BY-NC 4.0). Every other line carries the licence of the survey it comes from, listed below. Every link says which it is (`origin`), so anyone who needs a release free of the non-commercial condition can leave the traced lines out.

The hand-traced lines were drawn by eye with reference to the Ordnance Survey six-inch first-edition maps, courtesy of the [National Library of Scotland](https://maps.nls.uk/). No map image is reproduced.

The eastward branch of the old Don, from Stainforth past Thorne, is not on the survey. Its course follows the description in the transcript of William White's *History, Gazetteer and Directory of the West Riding of Yorkshire* (1837), entry for Thorne, published by [GENUKI](https://www.genuki.org.uk/big/eng/YKS/WRY/Thorne/Thorne37){:target="_blank"}: the Don divided at Stainforth, one channel going by Seadike bank to Tudworth and another passing close to Thorne, the two uniting to form the old Don, which flowed by Crowle, Eastoft, Haldenby and Fockerby to the Trent at Adlingfleet. The text is cited, not reproduced; the line itself was traced over the maps.
