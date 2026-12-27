# The flow model

**What the figures on each link mean, and which of them to trust.** This page is for a reader
who is going to use the data. Read [the caveats and limitations](limitations) with it.

## In one paragraph

Every patch of ground is assigned to the first channel its water would reach. The rain that
falls there, less an estimate of what evaporates, becomes that channel's own runoff. The
runoff is then added up down the network, link by link, to the sea. The result is a **mean
annual flow** for every link, in cubic metres per second, for a network with no pumping,
abstraction or regulation, under modern rainfall.

## How it is worked out

1. **Direction.** Each link has an upstream and a downstream end. Ordnance Survey's direction
   is kept wherever the water can then reach the sea, and reversed, with a flag, where it
   cannot.
2. **Drainage area.** The network's non-tidal channels are cut into a 50 m terrain model, and
   each cell of ground is followed downhill to the first channel it meets.
3. **Rainfall.** The mean annual rainfall of 1961–1990, on a 1 km grid.
4. **Evaporation.** Turc's formula, which needs only the rainfall and the air temperature; the
   temperature is estimated from the height of the ground. The formula is not fitted to any
   river gauge.
5. **Adding up.** Flow and area are passed downstream. Where a channel divides, each branch
   takes an equal share, except that a branch reaching an outlet within 100 m takes none if
   another goes further.

The sums balance: the 2,068 m³/s that runs off the land is what arrives at the outlets, and a
second method of calculation gives the same flows. That shows the arithmetic is sound, not
that the figures are right. For that, see [the comparison with modern
gauges](limitations#how-well-it-agrees-with-modern-gauges).

## The files

The network is a GeoPackage in British National Grid (EPSG:27700), with a `links` layer and a
`nodes` layer. It has 115,336 links (94,779 km) and 115,778 nodes, 892 of which are outlets.

The files will be deposited in an archive with a DOI once the site is published; the link will be given here.

### The link itself

| column | meaning |
|---|---|
| `link_id` | the identifier of the link |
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
| `direction_source` | `os` (as surveyed), `os-flipped` (reversed), `two-way` (level canal), `assigned` (traced or adopted lines) or `free` (joins) |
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
| `managed` | 11,431 | in an Internal Drainage District, on the Gwent Levels, or one of the great Fen drains |
| `stand_in` | 2,503 | a join or connector, a traced or adopted line, or a channel the survey draws as canal |
| `split_above` | 4,944 | at or below a place where the channel divides, so its share is a placeholder |
| `stub_branch` | 9 | a very short branch to an outlet, given no water |
| `flow_scope` | 584 | `via_scotland` where the water reaches the sea through Scotland; otherwise `england_wales` |

## Which figures to trust

`confidence` sums up the flags. It is about the flow figure on that link, and it is a rule,
not a measured error.

| `confidence` | links | length | when | what to do |
|---|---:|---:|---|---|
| `high` | 96,977 | 77,045 km | none of the cases below | use, within the [general limits](limitations) |
| `medium` | 13 | 9 km | the heights contradict the direction | check the place first |
| `low` | 17,762 | 17,224 km | managed land, a stand-in, or below a division | do not rely on the single link; the total passing down is still conserved |
| `excluded` | 584 | 501 km | drains through Scotland | ignore |

**`high` does not mean accurate.** It means that no known problem applies. In particular it
does not take account of a reversed direction: 195 of the 279 reversed links are rated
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

The flow figures above use rainfall and a standard estimate of evaporation, and nothing else about the
ground. A second set of columns asks what would change if the land were covered as it may have been before
the canals: no towns, and woodland in other places. **It is off by default.** The main flow column,
`q_mean_m3s`, is never altered; the new columns sit beside it and say so in their names.

**What it does.** For every 50 m cell it takes today's woodland and building footprints from OpenMap Local
(Open Government Licence) and changes the runoff in two ways. Woodland loses more water to evaporation, so
a cell that is more wooded than today runs off less (50 mm a year for each whole cell of extra woodland, with
a range of 0 to 150 shown in two further columns). Built-up ground sheds water that trees and fields would
hold, so taking the towns away lowers runoff (impervious ground is taken to be 2.5 times the building
footprint, and to lose 0.7 of the cell's evaporation to runoff). The changes are added up the network in the
same way as the rain.

**What the result looks like.** Over England and Wales it lowers mean annual flow by about 3% (2.5% to 3.4%
across the woodland range). It matters most where towns are: about 11% on the Thames and 21% on the Lea, and
much less in the wooded, rural basins of the Medway, Arun and Wey (3 to 7%). These are the effects of the
assumptions, not measurements. They are not calibrated to any gauge, and the urban term is the more
generous of the two guesses.

**Where c.1550 woodland comes from: it does not.** Nothing held says how much of England and Wales was wooded
then, or where. The layer therefore takes a national share as a stated assumption (9% of the ground, a
figure of the order of 8 to 10% from the literature, against about 11% today) and places it by two
clues: where woodland is today, and a place-name rank. The rank follows Oliver Rackham's method: the share of
place-names that speak of woods or clearings (wood, holt, -ley, -hurst, coed and the like) among all the
names, smoothed over 6 km, on the GB1900 transcription of the Ordnance Survey six-inch maps (CC0). It can say
that the Weald and the Chilterns are more wooded than the Fens. It cannot say how much wood there was, and the
names are read from maps of c.1900. It also over-reads upland country where *-ley* and *-royd* names mean
clearings in moorland edge, so some Pennine ground ranks high. Changing the national share moves every
figure; the rest of the model does not depend on it.

**Not checked.** The usual test for such a rank is against the ancient-woodland inventories, which this project
does not hold, so no agreement figure is claimed for it. Neither the woodland nor the urban effect has been
compared with flows from before or after the changes. Mean annual flow is the least affected quantity: floods
and summer low flows would change more, and are not modelled.

Using place names to estimate lost woodland is not new. Richard Blome, in *Britannia* (1673), wrote of Suffolk that its eastern parts, for five or six miles inland, were "generally heathy, sandy, full of little hills and springs, and very bleak, though heretofore it should seem to have been far more woody, as appears by the old Saxon names given to the Towns and places thereabouts", and he lists Holton, Walderswick, Hasilwood, Woodhall, Walton, Holt, Wald and Wowld, "being the same which wood in Saxon or old English". (Transcribed in the project's `markets` repository.) The land-cover layer here uses the same kind of evidence: it ranks areas by how wooded their names suggest they once were.

## What it rests on, and the credit each source requires

{% assign all = site.data.sources.sources -%}
{% assign wanted = "os_open_rivers|the channels, their names and forms;os_open_map_local|the outlines of lakes and reservoirs;os_boundary_line|the extent of England, Wales and Scotland;os_terrain_50|drainage areas, and heights where there is no LiDAR;ea_lidar_composite_dtm_1m|heights in England;nrw_lidar_dtm_1m|heights in Wales;scottish_gov_lidar_dtm|heights in Scotland;haduk_grid_rainfall|rainfall;ada_internal_drainage_districts|which land is managed drainage;eidc_uk_reservoir_inventory|which water bodies are reservoirs;crt_navigation_structures|locks and other structures, in deciding what is a canal;emodnet_bathymetry|where rivers meet the sea, in the modern network" | split: ";" -%}
| Source | Used for | Licence | Credit required |
|---|---|---|---|
{% for w in wanted %}{% assign p = w | split: "|" %}{% assign s = all | where: "id", p[0] | first %}| {{ s.title }} | {{ p[1] }} | {{ s.licence }} | {{ s.attribution }} |
{% endfor %}

[Sources](sources) lists every dataset registered with the project, including those this model
does not use. The gauges of the National River Flow Archive were used only for comparison; no
gauge's values are published here.

The hand-traced lines are released under [Creative Commons Attribution-NonCommercial 4.0](https://creativecommons.org/licenses/by-nc/4.0/){:target="_blank"} (CC BY-NC 4.0). Every other line carries the licence of the survey it comes from, listed below, and every link says which it is (`origin`), so the traced lines can be left out by anyone who needs a release free of the non-commercial condition.

The three lines adopted from OpenHistoricalMap are being retraced, and will be gone from the release before it is published.
