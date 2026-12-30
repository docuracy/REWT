# Routing

**A cost surface for coastal navigation: where a vessel could go on the water between the
mouths of the rivers.** It is the sea half of a network whose other half is the [modern
drainage](methodology). It exists so that *port to port* is computable: down one river, along
the coast and up another.

**A first version is on the [map]({{ '/viewer/' | relative_url }}).** Tick *Notional sailing route* to see one route round Britain, about 3,250 km, with a curve from each of 861 river mouths out to it. It is a raster calculation and not the hexagon construction described below: 500 m cells, a sea cell counted as usable when it is at least `sea.clearance_m` deep (EMODnet) and some British land can be seen from it by the rule on this page (a masthead of 10 m, and the land's own height), and the cheapest closed loop through those cells that winds once round Britain. A cell costs more near land, and more again in shallow water. The curve from a river mouth runs over any water, priced to keep away from the coast, so it takes the middle of an estuary. The route is a line for orientation, not a track that any vessel followed. It makes no claim about ships, seasons or dates, and it has not been checked against any recorded voyage. The median connector is 38 km and the longest 294 km: the long ones belong to mouths in the Severn estuary and on the Irish Sea coast, where the sighted water is far away. 31 mouths could not be reached from water.

**A note on the words *cell* and *hexagon*.** The sea is divided into hexagonal cells of equal size, using the [H3](https://h3geo.org/){:target="_blank"} grid, which tiles the globe with them. For each cell the question is how far land is in sight, and so whether the water is part of a coastal route. H3 is used to compute those sighted ranges. Where this page says *cell*, it means one of those hexagons.

**It makes no historical claim.** What has been built is geometry, depth, and what can be
seen from where. Weights, seasons, hulls and dates are all [deferred](epochs) to later stages.
Nothing on this page requires knowing when.

Every figure below is printed from the router's own artefacts. The files under
`docs/router/data/` carry their method in their own properties, and this page is generated
from them.

## Sight of land decides the surface

**A cell is in the network only if land can be seen from it.** Water out of sight of land is
not part of the surface at all. There is no threshold to tune: a route either keeps land in
view or it does not exist.

The range at which land drops below the horizon is `sqrt(2Rkh)`, which for the refraction
coefficient this uses is

**{{ site.data.routing.horizon.constant_km_per_sqrt_m }} × √(height in metres) kilometres**, with a refraction coefficient of
{{ site.data.routing.horizon.refraction_k }}.

**Not {{ site.data.routing.horizon.common_wrong_constant }}**, which most readers will supply
from memory and which corresponds to a refraction coefficient of
{{ site.data.routing.horizon.common_wrong_refraction_k }}. The difference is small and
systematic. The constant on this page is read out of the layer's own formula string when the
page is built, and checked against `sqrt(2Rk)` for the coefficient it names. If the two ever
disagree, the build stops.

**A sighted range has two terms.** Land goes below the horizon at a distance set by *its*
height, an observer sees over the horizon by a distance set by *theirs*, and a coast is in
sight when the two together span the gap. Every reach quoted from this layer is the land's
term. The water actually in sight extends a further
**{{ site.data.routing.horizon.observer_term_km }} km** beyond it.

{% if site.data.routing.horizon.ranges_are_floors %}**The observer is at sea level**,
{{ site.data.routing.layer.observer_height_m }} m, the one height that assumes nothing about a
vessel, so every range here is a floor, and any real eye adds to it.
{% else %}**The observer is not at sea level.** The height has a citation: {{ site.data.routing.layer.observer_height_basis_short }}

So these ranges are **not floors**. They assume someone is aloft. A lookout on deck at
{{ site.data.routing.horizon.deck_eye_m }} m has an observer term of
{{ site.data.routing.horizon.deck_term_km }} km and therefore sees
**{{ site.data.routing.horizon.deck_sees_less_km }} km less** than this surface allows. That
is the figure that matters, and it is not the same as that observer's own horizon.
{% endif %}

**Choosing a height is choosing a kind of ship.** It is the one parameter here that had to be
argued, because it is where geometry starts to describe somebody's vessel.

**Each cell carries the height that governs it:** {{ site.data.routing.layer.gov_h_m_definition }}
The surface is not a buffer round a coastline. A high headland projects sight much further
than the flat shore beside it, and the reach of a stretch of water is set by the highest
thing that can see it.

## What two voyages do and do not show

Two passages carry the calibration, **London to Skagen**, at the northern tip of Denmark,
and **Falmouth to Bordeaux**, each described as about a week's sailing in July, from
[eRutter](https://docuracy.github.io/Historical_Sea_Routing/){:target="_blank"}.

**Measured on a surface that permitted a stretch of blind sailing, the two came out 48%
apart. Measured on a surface where land must stay in sight, they agree to 6%.** The routes
and durations are the same. Only the geometry changed.

**That is consistent with the rule but is not evidence for it.** eRutter says of itself that
it is approximate, better for comparing routes than for settling times, so these are not two
independent measurements converging. They are two soft figures, each "about a week", implying
similar distances, and two approximate durations agreeing tests very little. What has been
shown is that a constraint changes the geometry in the direction coastwise sailing would
predict. That is a reason to keep the constraint, not to believe it.

**The week is an order of magnitude, not a threshold.** The surface is trimmed at roughly a
week's sailing of England and Wales. A rounded estimate of a voyage becomes a boundary
condition the moment the word *roughly* is dropped. Nothing here computes duration:
{{ site.data.routing.reach.time_not_computed }}

**A week is not a radius**: {{ site.data.routing.reach.not_a_radius }}

**The two anchors still disagree, and the disagreement is kept, not averaged away:**
{{ site.data.routing.reach.anchors_disagree }}

## What is not published here, and why

**No percentage of "sea that can see land".** Such a figure moves with the extent of the
model, the resolution of its grid and the height of its observer, with no change in the world.
It describes the model, not the sea. It is absent from the map's own panel for the same
reason.

**No cell, join or trace counts.** The grid's banding changed recently and the joins depend on
work not yet landed, so those numbers are still moving. They live in the artefacts, where a
reader can fetch today's.

**Nothing here is a route a vessel could follow.** The bathymetry beneath it is research data
published `{{ site.data.routing.layer.use_constraint }}`, a constraint on purpose, not on
redistribution. A topological surface is not navigation, and everything built on it is named
to keep that boundary.

## How it was checked

**{{ site.data.routing.layer.validated_against }}**

The distances are computed in {{ site.data.routing.layer.distance_crs }}, whose worst
projection error over this extent is {{ site.data.routing.layer.distance_crs_worst_error_pct }}%,
smaller than the {{ site.data.routing.layer.band_km }} km bands the surface is built in, so
it cannot move a cell from one band to another.

**Cells beyond sight are absent, not shaded.** A colour meaning *unknown* looks like an
answer. This is the rule the [audit](methodology) works to: an unknown must fail towards the
visible fault.

**What is the edge of the surface?** A boundary on a map asserts that something changes
there. The layer says what changes at this one: *{{ site.data.routing.layer.buffer_basis }}*

**There is no blind sailing at all.** The edge is the limit of sight, and a landmass enters
the network only where its sighted water touches sighted water already in it, because two
blind zones meeting is not a route. So **Land's End to Cork is not in this surface.** A
crossing that goes 56 km out of sight of land is not a passage this network can make,
whoever in fact made it.

## Looking at it

**The sighted surface is not drawn on the site's map.** The [map]({{ '/viewer/' | relative_url }}) draws the route and its connectors only. A picture of the surface itself, showing where sight reaches far out and where it clings to the shore, was part of an earlier build of the map and is not in this release.

---

*{{ site.data.routing.layer.attribution }}*

*Generated from `{{ site.data.routing.generated_from }}` by `{{ site.data.routing.generator }}`.
To correct a figure, correct the artefact and regenerate: an edit to this page is overwritten
at the next build.*

---

| | |
|---|---|
| [Methodology](methodology) | how the river network is made traversable, and why the sea is a test rather than a definition |
| [The rules](rules) | every general rule the build works to, in the order they apply |
| [Evidence](evidence) | what each source can and cannot say, and on what terms |
