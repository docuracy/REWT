# Stage 1 — a traversable modern network

**Current work: [INLAND.md](INLAND.md)** — the inland network first; coastal connections later.

**Scope: this document, and nothing beyond it.** Stage 1 produces one thing — a river
network for England and Wales in which the water can get from any stretch to the sea. It
makes **no historical claim at all**. Everything about dates, old courses, attestation and
flow belongs to later stages and must not leak into this one.

Read [the methodology](https://docuracy.github.io/REWT/methodology) first for why the
order of work is what it is. This plan assumes it.

---

## 1. What "traversable" means, precisely

From every link, following flow direction downstream, you reach tidal water.
Equivalently: **no node has inflows and no outflow**, except at the sea.

Note there is no second escape clause. Because scope is whole basins (§4.1) and every
basin drains to a coast, **an exit at the edge of the study area is not a legitimate
terminus — it is a defect.** Anything that appears to leave sideways means the scope was
drawn wrong, not that the water went somewhere unmodelled.

OS Open Rivers ships a topology — roughly 197,000 explicit nodes, with flow direction and
names, and it is very nearly the only open British watercourse product that does. What it
does not offer, and does not claim to, is this property. Supplying it is the whole of
Stage 1.

**Exit condition.** The audit in §6 runs clean, or every exception is named with a reason.
No node carries more than a nominal catchment draining into nowhere.

**Explicitly out of scope.** Dating channels. Removing canals or drains. Oksanen or any
attested course. Flow modelling. Tiles, maps, products, releases. If a task requires
knowing what year it is, it is not Stage 1.

---

## 2. Reproducibility comes first, not last

**One command from an empty checkout to the finished network, producing the same result
every time.** Build this before building anything it will run, because retrofitting it is
what the earlier work could not do.

The requirements, each drawn from a specific failure:

- **Declare every input; hard-code no URL.** Sources live in a configuration file with
  licence and attribution, and are fetched by one module. An unregistered source is an
  error, not a warning.
- **Inputs are immutable and checksummed.** Record a digest at acquisition; verify on use.
- **Every stage is idempotent** — it clears what it wrote before writing it. A stage that
  appends leaves the second run's output describing the first run's world.
- **No cached intermediate is ever preferred to the configuration that produced it**
  without a recorded fingerprint of that configuration. A corrected setting sat unused for
  a month behind a cached raster, and nothing said so.
- **Declare stage inputs and outputs so the order is enforced, not remembered.** In the
  earlier work one stage rebuilt a table another had written columns into; running them in
  the wrong order produced a plausible network with stale values on it.
- **Deterministic ordering** wherever a result depends on iteration order; a seed wherever
  anything is sampled.
- **The audit is part of the build**, not a script someone remembers to run.

---

## 3. Data model

Keep it small. Stage 1 needs four tables and no more.

**`link`** — one row per watercourse segment. Publisher id (stable, and the reason the
curated corrections survive a rebuild), geometry, name, length, and the two node ids.

**`node`** — one row per junction, with geometry and a terminus classification (sea,
boundary of scope, or neither).

**`basin`** — one row per delineated catchment, with geometry, its outlet node, and
whether it is in scope. This is the unit the audit reports in (§6) and the unit scope is
decided on (§4.1); it is derived, not acquired, and it is re-derived after repair.

**`correction`** — what was applied and why, one row per curated judgement, so the
difference between the survey and the published network is inspectable rather than
implied.

**Store the nodes already oriented**, so `from_node` is upstream and `to_node` downstream
for every row whatever the source. OS encodes direction *relative to the digitised line*,
and in the earlier work four separate places had to remember to flip it. Resolve it once,
at load.

**Never delete a link to correct it.** Retire it with a reason and keep it. The audit trail
is part of the product, and a retired link is how a reader tells a correction from an
omission.

---

## 4. Acquisition

Four sources, all Ordnance Survey, all open and all redistributable — so the repository
can go public without a licence review. Attribution for every one of them: *Contains OS
data © Crown Copyright and database rights 2026.*

| source | why Stage 1 needs it |
|---|---|
| **OS Open Rivers** | the network: geometry, topology, names, direction |
| **OS Terrain 50** | basins (§4.1), and a weak national screen on direction (§5) |
| **OS Boundary-Line** | the England-and-Wales polygon the scope rule tests against |
| **OS OpenMap – Local** | water-body polygons, for crossings only (§5) |

Plus two fetched **per section, never nationally**, for adjudicating a single link:
**EA LiDAR Composite DTM 1 m** (England, WCS) and **Welsh Government / NRW LiDAR DTM 1 m**
(Wales, tile catalogue). Both OGL. §5 has the endpoints and the traps.

OS Open Rivers is reissued twice a year, so **record which issue was used** — a result
that cannot name its input cannot be reproduced.

Resist adding more. Every extra source is a licence to check, a checksum to keep and a
reason to defer the thing that actually needs doing.

### 4.1 Scope is decided on basins, not on the border

**A basin is in scope if any part of it lies in England or Wales; the whole of that basin
then is, Scottish headwaters included.** Everything draining only to Scotland — Forth,
Tay, Clyde, Spey — leaves the project.

Clipping to the political line would replace one wrong answer with another. The Tweed
reaches the sea at Berwick with four fifths of its basin in Scotland; the Border Esk rises
in Cumbria and reaches the Solway in Dumfriesshire. Cut either at the border and
everything below the cut has lost most of the water that made it.

**Do not use the network's connected components as basins.** This is the cheap test, it
looks right, and it fails instructively: OS Open Rivers models the Solway Firth as
connected tidal water, so the Annan, the Border Esk and the Eden all land in a *single*
component — and the test drags Dumfriesshire into an England-and-Wales project because
three rivers share an estuary. **A shared estuary is not a shared catchment.** Only a
topographic delineation tells them apart, which is why Terrain 50 is in the list above and
why basins must be delineated before scope is decided.

**Two rules, and the second is not a fudge.** A link is in scope if its downstream end
falls in an in-scope basin, **or** if it falls in England or Wales. The second is needed
because tidal water is masked out of a DEM and so sits on no basin at all; without it the
scope silently drops the tidal Thames, the Humber, and the navigable head of every major
estuary in the country. For calibration, the earlier work put 72,367 links and 50,851 km
outside scope, and kept 122,104 links and 101,875 km.

**Nothing is deleted.** Out-of-scope links are flagged, not dropped, so the rule can be
changed without re-reading the source and "what was excluded, and was it right?" stays
answerable.

**Basins are recomputed after repair, not before.** Repair changes connectivity, so an
early delineation is provisional. Use a generous provisional scope to avoid doing national
work, and re-derive basins once the network is closed.

---

## 5. Making it traversable

### Start at the sea and crawl uphill

**Do not patch the network where it looks broken. Grow it from the sea, and let whatever
fails to arrive be the report.** Seed at tidal termini; admit a link only when the node at
its downstream end is already in the network; repeat until nothing more is admitted.

The two framings sound equivalent and are not. Patching asks *is this hole closed?*, and
answers yes for a hole whose closure leads somewhere else broken — in the earlier work a
link-by-link check reported every gap bridged while 3,440 km of river was still draining
into nowhere. The crawl asks the only question that matters, *can the water get out?*, and
cannot answer yes for a reach that cannot.

It also yields the audit for nothing. What the crawl did not reach **is** the defect list,
ranked by how much water stands above each entry, and every entry has a place.

**Seeds are a finding, not a parameter.** A seed is a node with no outflow standing at
tidal water. Take them from the survey's own `form = tidalRiver`, not from a coastline: a
coastline decides the question by distance from a modern shore, and is wrong at exactly
the estuaries where the answer matters. Seed anywhere in an in-scope basin, **including
Scotland** — the Border Esk's mouth is in Dumfriesshire, and a basin seeded only inside
England and Wales would strand the whole of it. Write the seed set out and look at it.

### The metadata will not tell you which links are wrong

Worth knowing before you plan around the flow-direction attribute: **it carries almost no
signal.** Of 194,471 links in Great Britain, **three** are recorded as flowing against the
digitised line. Direction *is* digitised order. A line drawn backwards is therefore
invisible in the attributes, and identical in every respect to one drawn correctly — which
is why the faults in §5's table are found from the graph and not from the columns, and why
a single earlier pass turned up 245 of one class alone.

So a node with inflows and no outflow is a *symptom* with several causes, and the table
below is how to tell them apart.

This is the substance. **Almost every fault is one of three shapes, and one question
separates them: *which end of the stranded link touches the network?***

| finding | what it is | remedy |
|---|---|---|
| downstream end is a node with inflows and **no outflow** | a real gap | a **connector** |
| **upstream** end touches a draining line at ~0 m | drawn backwards | a **reversal** |
| the end sits *on* another channel with no node | no gap at all | a **junction** |
| a reach two basins need in **opposite** directions | neither | `mode: both` |

Ask it **of every inflow separately**, not of the first that answers. Three channels
arrive at a sink; reversing the wrong one gives the node an outflow pointing deeper into
the same stranded region, and the total improves while the place stays broken.

**Find them yourself.** The predecessor accumulated 31 connectors, 17 reversals and 25
junctions, each checked at a place by a person. They are deliberately **not** carried
across (see `data/README.md`): they were made against that build's graph, and an audit
handed its answers is not an audit. Derive the candidates from §6, adjudicate them, and
record each as a curated judgement of your own.

Consult them afterwards, as a **validation set**. Independent agreement corroborates both;
disagreement is the more interesting result.

Three properties of these corrections are worth knowing in advance, because each was
learned expensively. **A connector is defined by its geometry, not by any link id** — each
end is resolved onto the network, cutting a link where there is no node, because snapping
to the nearest node left connectors attached to nothing 280 m and 377 m away and the stage
counted them as successes. **A reversal moves no geometry and changes no published
attribute** — only the routing graph — so the correction stays answerable. **A junction
adds nothing at all**: no geometry, no feature, no output row; the target is cut and the
node merged. A connector cannot express that, because its two ends would coincide, and a
zero-length connector once reached a published dataset as a row with no country.

### Flat water: canals, lakes and reservoirs

**A canal is not a drainage feature.** Water enters it from feeders and leaves through
locks, weirs and overflows that the survey does not draw, and its surface is level by
construction. OS assigns each canal link a direction regardless, because direction here
means digitised order. Lakes are the same case: a mesh of links across a surface with no
gradient at all.

The scale of it, measured on the earlier network: **252 canal links totalling 812 km
arrive at a node with no outflow** — about 30% of all canal length in England and Wales —
along with 101 lake links. Canals are only 1,584 links out of 194,471; they are wildly
over-represented in the fault list, and that is not a coincidence.

**Canals are in.** They are subject to the reachability requirement like everything else
(D-011). Excluding them would be easier and it is the wrong call: many links OS types as
`canal` are canalised rivers — the Aire and Calder, the Calder and Hebble, the Wey, the
Itchen, the Fossdyke — which *are* the drainage and cannot be set aside without leaving a
hole where a river should be. Canals also cross watersheds and join basins, so a network
that omits them cannot be reconciled at the places where they are the only continuous line.

- **Do not require a canal to reach the sea down its own channel.** It reaches it through
  a structure — a lock, an overflow weir, a feeder — that the survey does not draw.
  Connect it to the receiving watercourse **where the structure actually is**, and record
  that as a curated judgement like any other. What you must not do is reverse canal links
  until the total improves.
- **This is cheaper than it sounds, and the shape of the work is known.** 2,706 km of
  canal sits in 538 components. 1,932 km is already in a component holding river, lake or
  tidal water and needs no new geometry at all. The other 774 km is in 289 canal-only
  components — and **every one of them has a non-canal watercourse within 2 km**:

  | nearest non-canal watercourse | components |
  |---|---:|
  | within 10 m — touching, merely unjoined | 163 |
  | 10–50 m | 65 |
  | 50–200 m | 33 |
  | 200 m – 2 km | 28 |

  So 163 are **junctions, not connectors** — no geometry is invented, a node is merged.
  Fewer than 30 need a link long enough to be worth arguing about. This is a bounded piece
  of work, not an open commitment.
- **A canal may legitimately have two outlets, and the one-sink rule does not apply to
  it.** Water leaves a summit pound in *both* directions, so a canal crossing a watershed
  drains two ways by design. That is the `mode: both` row of the table above, and it is the
  case it exists for. Do not "fix" a two-outlet canal into a one-outlet one.
- **Do not trust a direction fault on flat water at face value.** On level ground both
  directions are defensible from the geometry and neither is defensible from the terrain
  (below). But topology can still answer: root the component at its lowest node and orient
  the tree toward it, and a level canal gets a direction because *toward the outlet* is
  well defined even where the water has no slope. §6 has the evidence that the root can be
  trusted. Where that is not available either, adjudicate at the place, one at a time.
- **Reservoirs are the trap inside the trap.** A reservoir is a modern impoundment, so
  every link across it is a modern artefact — and a later stage will want to know that a
  valley lies underneath. Flag them now; the information is free at this point and
  expensive to recover later.

### Water bodies, where the survey routes through them or not at all

A fourth case, and it needs a second source. Where a watercourse meets a lake, reservoir
or broad, OS Open Rivers either draws a **schematic straight line** across it — some
2,300 km of the network is routed this way — or draws nothing, and the network is severed.

**A straight line through standing water is not a river course.** It is a routing device,
and where the water body is a modern impoundment the line runs where a valley used to be.
For Stage 1 that distinction does not matter — no historical claim is being made — but the
line must be **flagged as what it is**, so a later stage cannot mistake it for a channel.

Where no route exists at all, the defensible answer is the polygon's **medial axis**.
**OS OpenMap – Local** (Ordnance Survey, OGL) draws a watercourse as an *area* once it is
wide enough to show, and those polygons are the only open source of channel width in
Britain; their skeleton follows the channel more closely than OS Open Rivers, which is
generalised from larger-scale data. Width falls out as a by-product, which Stage 1 does
not need and later stages do.

Three cautions, all measured:

- **It is not a base network and must not be made one.** Its water has no topology
  whatever: 1.36 million lines in 892,000 components, only 4% of endpoints shared with
  another line, and **0.7% of its length in a component that reaches tidal water**. It
  supplies geometry; OS Open Rivers keeps supplying topology.
- **Width can measure the sea.** At estuary scale a "channel" is a bay, and a medial axis
  through one is meaningless. Exclude tidal water rather than discovering this in the
  output.
- **Skeletonise only where it earns its place** — where the survey gives no route, or
  where the schematic line is doing real routing work. Skeletonising every water body in
  the country is a large computation in exchange for very little.

### What a DEM can and cannot settle

Two jobs, and it is good at one of them.

**Basins: yes, and this is the real reason to acquire it.** §4.1 has the argument — without
a topographic delineation there is no way to tell a shared estuary from a shared catchment,
and the scope rule has nothing to test.

**Direction: a screen, never an authority.** Sampling the raw 50 m surface at both ends of
every in-scope link, against OS's stated direction:

| the DEM says | links | share |
|---|---|---|
| falls more than 4 m — clearly agrees | 54,747 | 44.9% |
| falls 0.5–4 m — agrees, weakly | 29,953 | 24.5% |
| within ±0.5 m — says nothing at all | 29,639 | 24.3% |
| rises 0.5–4 m — disagrees, weakly | 6,963 | 5.7% |
| **rises more than 4 m — clearly disagrees** | **757** | **0.6%** |

That last row is the useful one: **757 links, 589 km — a human-sized list**, worth
generating and adjudicating one by one.

But look where the DEM goes quiet. Terrain 50 posts every 50 m with an RMSE of about 4 m,
so a fall inside ±4 m is inside its own error bar. The share of each form that falls there:

| form | the DEM cannot adjudicate |
|---|---|
| inlandRiver | 46.6% |
| canal | 82.3% |
| tidalRiver | 89.1% |
| lake | 91.8% |

**It screens the uplands, where you least need it, and is silent on the levels, where you
most do.** Use it to rank candidates for a person to look at. Never let it flip a link on
its own, and never report a direction correction as made on terrain evidence when the
evidence was inside the error bar.

### A better DEM, per section, when you need to adjudicate one

Terrain 50 is the wrong instrument for the last mile. It is the right one for basins —
national, seamless, small enough to condition in one pass — but for settling *this* link
you want the best surface available at *that* place, fetched on demand. Both exist, both
are OGL, and both were tested against a live endpoint while this plan was written.

**England: EA LiDAR Composite DTM 1 m**, with a national WCS. Verified live: WCS 2.0.1,
axis labels `E`/`N`, EPSG:27700, GeoTIFF, covering 80000,4000–656000,665000. Ask it for an
80 m window at each end of a link and it answers in a second. Vertical error is around
±0.15 m against Terrain 50's ~4 m — confirm the current published figure when you write
the acquisition note.

It works. On six links where Terrain 50 was **completely mute** (|fall| ≤ 0.5 m over 1.5–4
km), the 1 m surface resolved four — including one canal falling 2.29 m *against* its
recorded direction, which Terrain 50 had scored as +0.30 m. There are 730 such links in
England in that length band alone: a real, worked, human-sized list.

**Wales: Welsh Government / NRW 1 m LiDAR (2020–23)**, OGL, but by a different route. There
is a WCS at DataMapWales and **it does not carry the DTM** — only noise-mapping coverages.
Use the tile catalogue instead: a WFS query by bounding box returns per-kilometre-square
features carrying a `dtm_link` to a GeoTIFF. Verified end to end — a 400 m box returned
square SH6055, and its tile is 1000×1000 at 1 m, 2.7 MB.

**Two traps, both hit while testing.**

- **The English service returns ZEROS over Wales, not nodata.** Asked for Snowdonia it
  answers 0.0 m across a full grid of valid-looking cells; the Welsh tile for the same
  point reads 579–1055 m. Nothing in the response says the data is absent. A sampler
  without a guard will compute confident nonsense for the whole of Wales and along the
  border, and it will not look like an error. **Test coverage explicitly; never infer it
  from nodata.**
- **A level canal is level at any resolution.** The Monmouthshire and Brecon fell 0.00 m
  over 3.91 km on the 1 m surface. Resolution is not the constraint there — the water
  genuinely has no gradient, and no DEM will ever settle it. Those links need a different
  kind of evidence, or an explicit exclusion.

**Sample a window, not a point.** A single cell lands on a bank, a bridge deck or a
building. Take a low percentile — the 10th worked — of an 80 m box, and treat a fall of a
few centimetres as no answer: the composite mixes flight epochs, and a river's surface
moves with its stage.

**One circularity to avoid.** Burning the network into the DEM is the standard first step
in any hydrological conditioning, and it is correct for delineating catchments — a 50 m
surface gives no gradient at all across embanked or levelled ground. But a burned DEM has
had the network's own direction stamped into it, so **checking direction against it proves
nothing**. Sample the unconditioned surface for that, and keep the two rasters distinct
and distinctly named.

**Order matters and is not obvious.** In the earlier work, corrections applied before the
features they referenced existed reported "no such edge" and did nothing — silently
except for a log line, and including the single largest defect in the country. Apply each
class where its targets exist, and **name every skip**.

**Validate every identifier against the database.** A mistyped id does nothing while the
stage reports the correction as loaded. This has happened twice, and once through a
column that nothing reads — so the wrong value was invisible. Make it a test.

---

## 6. The audit

Build this as a stage that runs with every build and fails loudly.

**Dead ends.** Nodes with inflows and no outflow, classified: at tidal water
(correct) or not (a defect). Break the defects down by the form of the water arriving —
inlandRiver, canal, lake, tidalRiver — because the classes have different causes and
different remedies, and a single total conceals that canals are ten times
over-represented. Report count, length above each, and the largest by catchment.

**Direction faults.** Nodes with one inflow and two outflows are the signature of a
tributary drawn flowing away from its parent — a class that a single earlier pass found
245 of.

**Touching but not joined.** Links whose endpoints coincide within a metre while sharing
no node.

**Cycles.** A closed loop with no exit strands everything above it, and is invisible in
any total. Detect them as components with **no sink at all** — as shipped, OS Open Rivers
has none of 10 km or more, so any that appear later were introduced by your own repairs.

**Sinks per component.** The most productive single number in this audit: a well-formed
river system has one. Report every component with more than one, ranked.

**Reachability.** The share of length from which the sea can be reached. This is the
headline number and the one to watch.

**Report per basin, and rank them.** A basin is the natural unit: it has one outlet,
so "what share of this basin can reach its own sea?" is a complete question with a number
for an answer. A national figure of 97% hides a basin at 40%, and the basin at 40% is the
entire finding. Rank by unreached length and work down the list.

**Report at the place, not only in the total.** Every serious defect in the earlier work
was invisible in the national figures — 481 km of holes arrived alongside a network that
had grown in both link count and length. Emit a coordinate for every finding.

### The component census, and what the lowest point is good for

Run this first, before any attempt to link anything. Take the network's **weakly connected
components** — sets of links connected regardless of direction — and count them. OS Open
Rivers gives **5,617**, and it is not one giant blob: the largest holds 4,126 km, only 2.7%
of the network, and 24 components hold a third of it. 1,065 are 10 km or more; 1,415 are
under 1 km. That census is the map of what linking has to resolve, and it is available on
day one.

**Then the tempting test, which does not pay.** For each component, find its lowest node
and check that the flow direction drains to it. It sounds like it should expose direction
errors wholesale. Measured, it does not:

| the component's lowest outlet sits | 1–10 km | ≥ 10 km |
|---|---:|---:|
| within 2 m of the component minimum | 92.2% | 90.4% |
| more than 5 m above it | 30 of 1,787 | 7 of 729 |

**Thirty-seven components nationally.** OS's flow direction is already globally consistent
with drainage to the lowest point; whatever is wrong with it is not wrong at that scale.

The reason is structural and worth understanding rather than rediscovering. Reversing one
link in the middle of a tree does not move the component's outlet — it creates a *new*
sink partway up, and leaves the real outlet exactly where it was. So the lowest-point test
is blind to precisely the fault that is common. **The productive signal is not "is the
outlet the lowest point?" but "how many sinks does this component have?"** — 158 components
of 10 km or more have more than one, and one has 48. That is the same audit at the
granularity where the defects actually live, and it needs no elevation at all.

**What the lowest point is genuinely for.** The 90% agreement above is not a null result;
it is a licence. It establishes that **a component's lowest node is a trustworthy root**,
and rooting is what solves the case no gradient can. Orient a component's spanning tree
toward its lowest node and every link gets a direction — including the level canal that
returned 0.00 m over 3.91 km on the 1 m surface, because *which way is toward the outlet*
is a question topology answers even where the water has no slope. Only 1,324 nodes in
~198,000 have more than one outflow, so components are overwhelmingly tree-like and the
rooting is well defined; treat the bifurcations as the exceptions they are, and never let
a rooted orientation silently overrule the survey where the survey and the gradient agree.

**Use Terrain 50 for this, not LiDAR.** The elevation range inside a component runs to a
median of 115 m for the large ones and 32 m for the fragments. A 4 m error is irrelevant
at that scale, and a national LiDAR pass would be a large expense for no gain. LiDAR earns
its place per section, where the differences are decimetres.

**One caveat on the figures.** They cover the components whose outlet could be sampled;
where a DEM is masked over the sea the outlet sits on nodata, which is itself confirmation
that the component reaches tidal water. Count that case, do not drop it silently.

### Calibration: what the first audit should say

Check the loader against known figures before trusting anything downstream. OS Open
Rivers **as shipped**, whole of Great Britain, before any repair:

| | links | length |
|---|---:|---:|
| inlandRiver | 156,808 | 138,402 km |
| lake | 24,490 | 5,864 km |
| tidalRiver | 11,589 | 5,738 km |
| canal | 1,584 | 2,722 km |
| **total** | **192,865** | |

with about 198,000 explicit nodes, and **three** links recorded as flowing against the
digitised line.

And the defect list Stage 1 exists to clear, on the orientation OS ships:

| | nodes |
|---|---:|
| inflow and no outflow, Great Britain | 6,197 |
| the same, in scope | 2,985 |
| of those, at tidal water — correct | 469 |
| **not at tidal water — the work** | **2,516** |

By the form arriving there: inlandRiver 2,323 links and 2,861 km, canal 635 and 1,535 km,
lake 261 and 94 km. **That canal figure is 56% of all canal length in Britain**, and it
corroborates §5 — read it as one structural fact about canals, not as 635 bugs.

The GB figures should match closely; if they do not, the loader is wrong and nothing
downstream is worth looking at. The in-scope figures depend on your own basin
delineation, so expect them to differ by a few per cent — and if they differ by more than
that, question the delineation before questioning the network.

---

## 7. The deliverable, and the conventions around it

Stage 1 is finished not when the network is good but when someone else can pick it up.
Four things the sections above leave implicit.

**What comes out.** A published directory, rebuilt from scratch by the same one command:

- **the network**, GeoPackage, EPSG:27700, links and nodes as separate layers. Every link
  carries the publisher id, the oriented `from_node`/`to_node`, name, length, form, its
  basin, whether it reaches tidal water, and an `origin` saying whether it is survey,
  connector or skeleton. A consumer must be able to tell what came from Ordnance Survey
  and what this project added, without reading the code.
- **the corrections**, as their own layer or file, so the difference between the survey and
  the published network is a thing you can open.
- **the audit**, machine-readable and human-readable, per basin and national.
- **the attribution**, carrying every source's required statement in full.

**Curated files are the human judgements, and they are the product.** One diffable file
per correction class under `data/curated/`, one row per judgement. Every row carries a
stable identifier for what it acts on, a `reason` in words, and **evidence** — a place, a
source, or a person and the date they looked. A correction without evidence is
indistinguishable from a guess a year later. Connectors are defined by their geometry so
they are GeoJSON; reversals, junctions and exclusions are CSV keyed on publisher ids.
Every identifier in every one of them is validated against the database by a test that
runs in the build, not by hand.

**Keep an append-only decision log.** Dated, numbered, one entry per design decision, with
the reasoning and not just the outcome — and never silently reverse one. It is the single
most useful artefact the predecessor produced, and the cheapest to keep.

**Provenance travels with the data.** Wherever a short attribution appears, it may never
attribute less than `conf/sources.yml` does.

**A release is archived and gets a DOI, automatically.** GitHub can be linked to Zenodo so
that every release is deposited and minted a DOI without anyone remembering to do it, which
is the only kind of archiving that survives contact with a busy month. Enable it before the
first release rather than after: the integration acts on releases made *while it is on*, so a
release published before it is enabled is not archived retrospectively.

Two properties of that route have to be designed around rather than discovered.

- **The hook archives the repository, not the release assets.** Zenodo takes the source
  zipball at the tag; files attached to a GitHub release are not included. This repository
  commits **nothing acquired, derived or built** — `data/`, `db/` and `published/` are all
  ignored — so a Zenodo record made this way would contain the code, the configuration and
  the curated judgements, and **no dataset at all**. That is a defensible thing to archive
  and it is not what a reader clicking a DOI will expect. Either the built outputs are
  uploaded to the deposition explicitly from the release workflow, or the record says in its
  description that it archives the method and points at where the data is. Deciding which is
  a Stage 2 matter; knowing that the default is the wrong one is a Stage 1 matter, because it
  is cheap now and embarrassing later.
- **Two DOIs, and they mean different things.** Zenodo mints a *concept* DOI that always
  resolves to the newest version, and a *version* DOI fixed to one deposit. A paper
  describing the project cites the concept DOI; **a result computed from a particular edition
  must cite that edition's version DOI**, or it becomes uncheckable the moment the next
  edition lands. Since [editions and epochs are separate axes](docs/epochs.md) and a release
  may carry several epochs, the version DOI is the only identifier that pins what was
  actually used.

### What this plan deliberately does not decide

Yours to choose: language and packaging, module layout, and how stages are invoked.
Nothing in §1–§6 depends on any of it.

The defaults assumed here, to be overturned only with a recorded reason: **Python**;
**DuckDB with its spatial extension**, with exactly one module owning the connection so
that moving to PostGIS stays cheap; and stages as subcommands of a single entry point.
Note that a read-only DuckDB connection blocks writers, so anything long-running that
holds one — a viewer, a served map — must be stopped before a build.

The four OS products are **open, and need no API key**. Do not build an authentication
path you will not use.

---

## 8. What the predecessor learned

A scoping exercise built this once, under the name *Premodern Rivers*. **That repository is
private and will stay private**, so nothing here may link to it or depend on reading it —
which is why the lessons below are stated in full rather than cited. Its code is not the
model to follow in any case; its reasoning is, and it is reproduced where it bears on this
stage.

**The lessons that bear on Stage 1**, stated here so they need no access to anything:

| lesson | what it cost |
|---|---|
| A cartographic product will not supply a topology it never had | four attempts to give one to an area-based water layer, all abandoned |
| A correction that references a feature by id does nothing, silently, when the id is wrong — while the stage reports it applied | twice in one day, once through a column nothing reads, so the error was invisible |
| Corrections applied before their targets exist are skipped silently | 11 of 25 did nothing, including the single largest defect in the country |
| Ask *which end touches the network* of **every** inflow, not the first that answers | a sink given an outflow pointing deeper into the same stranded region |
| A defect is invisible in national totals and obvious at the place | 481 km of holes arrived alongside a network that had grown in both count and length |
| A flow model reports a confident number over a network the water cannot leave | months of figures that had to be withdrawn |
| Two graphs over one geometry cannot be reconciled after the fact | the reason that pass stopped where it did |

**One architectural warning.** The predecessor's routing module reached ~1,600 lines and
was rewritten in place five times; its own handover records that it should be split before
anything more is added. Whatever you build here, keep the trace, the curated inputs and
the reporting as three separable things.

**Two performance findings**, each of which cost a day. Spatial self-joins over ~120,000
links are prohibitively slow — join on **rounded endpoint coordinates** instead and a
ten-minute query becomes seconds. And per-row inserts that parse geometry per row took ten
minutes for 122,000 rows where a single bulk insert took moments.

**On the database.** DuckDB with a spatial extension proved a good fit and is worth
keeping: one module owning the connection, and the option of moving to PostGIS left open.
Note that a read-only connection blocks writers, so any long-running viewer must be
stopped before a build.

*The predecessor repository is private. Its source is available on request, and should be
read for context rather than copied — the point of starting again is to leave its
accumulated assumptions behind.*

## 9. Definition of done

- One command, empty checkout to finished network, twice, identical output.
- The loader reproduces §6's calibration figures for Great Britain.
- The deliverable of §7 exists, and a stranger can tell survey from correction in it.
- The audit runs in the build and reports, **per basin and nationally**: reachable share,
  dead ends by class, direction faults, unjoined touching pairs, cycles.
- Basins delineated, scope decided on them, and the in-scope set written out for
  inspection — with the cross-border cases named individually.
- Every basin either reaches 100% reachable, or its shortfall is named with a reason.
  "Improved a lot" is not a reason, and neither is "it is only a canal" — canals are
  inside the requirement (D-011).
- Every curated correction you author is applied and verified, or rejected with a reason.
- Every identifier in `data/curated/` resolves against the database, enforced by a test.
- The audit's findings compared against the predecessor's 73 recorded corrections, and the
  agreements and disagreements written up.
- No dates, no historical claims, no flow, anywhere in the output.

---

## 10. What Stage 2 will need from you

Not to be built now, but cheap to allow for and expensive to retrofit:

- **Stable identifiers.** Later stages add courses and epochs. A stretch present in two
  published editions must carry the same id in both. Design the scheme once, here.

  **And one module composes every identifier this project mints.** Stability across editions
  is not enough on its own. A scheme is changed in one place and reaches only the code that
  asked for it, so an identifier built by hand goes on emitting the previous scheme
  indefinitely and nothing complains — the string is still well-formed, still unique, and
  still wrong.

  Where the identifier is a URI this is worse than an omission: **a URI that resolves to
  nothing invites a consumer to dereference it and conclude that the *thing* does not exist,
  rather than that the identifier is wrong.** The rule is therefore enforced by a test and not
  by this sentence, and the test should catch the *shape* of a hand-composed identifier rather
  than its meaning. **It has already been broken three times by being a sentence**, by two
  different mechanisms — wrong strings in two pipeline modules, and in the tracer's lifted
  code an absent owner, where the file looked *more* disciplined than it was and the eye
  stopped at the literals that were correctly placed. Reading is worst at absences. The test
  earned its keep in the hour it was written: it found `os:node:{id}` being looked up in a
  database now holding `os:node/`, which would have reported "not found" for every node that
  exists and read as a data problem rather than an identifier one.

  **And a derived identifier inherits every instability of what it was derived from.** A basin
  id that is a digest of its outlet node's id changes value when node ids change shape — not
  its spelling, its value — so a string held from before the change is unresolvable rather
  than merely differently spelt, and nothing about the new one says the old ever meant
  anything.
- **Room for a course that is not an OS link.** Later, traced geometry joins the network.
  It should not require a second table or a second graph — the earlier work held two
  graphs for one geometry and could not reconcile them.
- **Corrections addressable by id.** The tooling that lets a reader report a defect
  depends on every drawn feature carrying an id they can send back.
- **The sea is a test, not a definition.** It is an abstraction in this stage: §1's
  traversability test ends at tidal water, and "reaches the sea" is true by definition rather
  than by test. **This replaces the fixed-depth contour previously specified here, and it is
  a change of method rather than of intent.**

  **What was wrong with a stated contour.** A contour at a chosen depth is a *stipulation*, and
  the sea does not oblige it. At 10 m below Lowest Astronomical Tide the line hugs the shore in
  the Minch and stands 80 km out in the southern North Sea; it can fail to close where the
  survey has holes, and a contour must close while a least-cost path cannot cross a hole. The
  depth would have been chosen by us and then reported as if the sea had said it.

  **The construction, which measures the route instead of drawing it.**

  1. **A cost surface over the sea**, from bathymetry. A cell shallower than `sea.clearance_m`
     below Lowest Astronomical Tide is impassable; deeper cells cost less as they deepen. One
     stated parameter, carrying a number and no adjective. **Resample by average, not by
     maximum** — the clearance is a margin against a cell *averaging* over its footprint, which
     is true of average and false of max, so a reader who resamples the other way gets a number
     whose stated reasoning no longer holds. A parameter whose justification depends on a
     choice made elsewhere has to say so where the parameter is.
  2. **Every tidal terminus is a source** — the `terminus` layer, which this stage already
     publishes as first-class objects for exactly this join.
  3. **Least-cost paths run between termini, not out to open water.** This is the point the
     construction turns on. A path seaward would take each terminus to the nearest edge of the
     survey by the cheapest route, and nothing would converge: east-coast mouths would run east
     and west-coast mouths west, and no loop around Britain could emerge from it. **A coastal
     route exists only as a relation between the mouths**, so the mouths are what the paths
     connect.
  4. **Cost-allocation partitions the sea.** Every passable cell belongs to whichever terminus
     is cheapest to reach from it. Where two territories meet, the cheapest crossing gives the
     cost of the deep-water route between that pair of mouths — so the pairs worth considering
     are chosen by the bathymetry rather than by a distance rule we impose.
  5. **The sea network is a minimum spanning tree over the termini in that metric**, and each
     of its edges is the deepest available channel between its two mouths. Every terminus is
     connected, by the cheapest water, with no cycles and no arbitrary choices. This is what
     the previous text asked for as "the deepest available channel", delivered as a property
     of the construction rather than as a second mechanism.
  6. **The trunk is the segments that many of those routes share**, above `sea.trunk_share` of
     all termini. The loop around the coast is not drawn in advance and is not a parameter: it
     is what remains where the routes agree. If no continuous trunk emerges, that is a finding
     about the bathymetry, and it must be reported rather than repaired by lowering the share
     until a line appears.

  **What keeps this admissible in a stage that makes no historical claim.** The artefact is
  named by its parameter and not by its purpose: it is the connectivity structure of water
  deeper than a stated clearance. **The words "plausible" and "sailing" are excluded
  deliberately** — both import a vessel, a vessel imports a draught and a period, and a period
  is a date. A route optimised for a particular hull in a particular season remains out of
  scope. This distinction is the whole of what makes the object buildable now.

  **Two things travel with the bathymetry, whichever source is registered.** Research bathymetry
  carries `DO NOT USE FOR NAVIGATION`, and that is a constraint on *purpose* rather than on
  redistribution: a topological terminus is not navigation, but **nothing derived from this may
  be presented as a route a vessel could follow**, and the naming rule above is how that
  constraint is kept rather than merely acknowledged. And **continuous coverage beats
  resolution** — the higher-resolution national holdings are individual surveys with gaps
  between them, and an accumulation cannot flow across a hole.

  **One network, as everywhere else.** Sea segments are `link`s with a distinguishing `form`, in
  the same network as the rivers. They do not get a second geometry table and they do not get a
  routing graph of their own; the earlier work held two graphs for one geometry and could not
  reconcile them.

  **This changes what §1's headline number means, and both readings must be published.** Today
  reachability ends at tidal water and "reaches the sea" cannot fail. With the trunk attached it
  becomes a test that a terminus can fail. **Every figure measured before this change is
  measured against the old definition**, so the change is reported with both numbers side by
  side and never improved silently into the series. This is the difference between a project
  that improved and a project that changed what it was measuring: **reachability moving because
  the sea became a test it can fail is not progress and must never read as progress.** Remove
  this clause and the series acquires a discontinuity no reader can see, with the numbers on
  either side no longer comparable while still looking like a trend.

  **What it is for, measured rather than asserted.** **511 of the 1,281 outstanding in-scope
  dead ends — two in five — sit within 250 m of mean high water and more than 250 m from any
  `tidalRiver` link**: they arrive at the coast and stop, because the survey draws no tidal
  water there for them to join. They cluster on ria and cliff coasts — Cornwall, Devon,
  Pembrokeshire, Caernarfonshire — which is where the geography predicts rather than where a
  threshold happens to fall.

  *This paragraph said 245 of 968 until v0.1.0-alpha, which was the measurement taken when this
  section was written and was never retaken. Both numbers moved and the share moved with them,
  from a quarter to two fifths — so the case for the sea terminus is stronger than the sentence
  arguing for it claimed, and nobody would have noticed, because a stale figure that supports
  the conclusion it was written to support reads exactly like a current one. The denominators
  are not comparable: `audit.json` is the authority for the count, and this is measured against
  it and against Boundary-Line's `high_water`.*

  **What must fail loudly.** A terminus with no path to the trunk is a finding and is named, not
  dropped. A trunk that does not close is a finding and is reported as one. A path longer than
  `sea.max_path_km` is refused rather than drawn, because a least-cost path across an
  unsurveyed hole will otherwise produce a confident line through water nobody has measured.

- **Room for a measured width, which is an observation and not an attribute.** A later stage
  gets channel width for free from work it is doing anyway: a course traced from the six-inch
  is a *line*, and the 25-inch draws the same channel as two banks — so a machine can step
  along a well-placed centreline, cut across at right angles, and measure between the banks
  without anyone tracing the finer sheet. One traced line, two measurements, and the only open
  historical source of channel width there is.

  **What Stage 1 must leave room for is the shape of the result, not the measurement.** A
  width read off an 1890s sheet is not a property of a reach; it is **an observation of that
  reach at a date**, and it will disagree with a width read off a different sheet or a
  different survey — legitimately, because the channel changed. Storing it as a column on a
  link is the same error as storing a date as a year: it forces one answer where the evidence
  supports several, and the disagreement between two surveys is a finding rather than a
  conflict to resolve. Whatever carries attributes on a reach has to admit **more than one
  value, each with its own source and its own date bounds**, or this arrives later as a schema
  change rather than a row.

- **Fall per link, sampled from the UNCONDITIONED terrain.** A later stage models water
  power potential, which is flow times head — and the flow half is already planned while the
  head half is not. Recording the elevation of both ends of every link costs almost nothing
  at the point where §5 already samples terrain, and cannot be recovered cheaply afterwards
  without a second national pass.

  **It must come from the unconditioned surface, for the same reason §5 gives about flow
  direction:** a burned DEM has the network stamped into it, so a drop measured on it is
  partly an artefact of the burn. Keep the two rasters distinctly named and sample the raw
  one. Note also that a 50 m model does not resolve a mill's actual head — a weir and a leat
  make metres of fall over a few hundred — so what is being stored is a screening quantity,
  and the field should be named so that nobody later mistakes it for a site measurement.

- **Room for a raster-derived first pass at the ink.** Many earlier county sheets print
  watercourses in **blue**, so on those the channel can be separated from a georeferenced
  sheet by colour before anyone looks at it — a national mask of everything the surveyor drew
  as water, for the tracer to snap to and a person to adjudicate. Nothing to build now, and
  no Stage 1 stage should attempt it. What it implies here is only that a traced course must
  be able to record **how each vertex was placed** — by hand, by snapping, or by an automatic
  pass — because a course that cannot say which of the three it came from cannot be reviewed
  at the right level of suspicion. That is a property of the geometry model, and models are
  expensive to change later.

- **A reach that can be compared with a historic sheet, and a place to record the verdict.**
  Stage 2 will sweep every river course along its length against the earliest available
  six-inch edition — first edition where it exists, second where it does not — looking for
  departures of the printed channel from the modern line that no GB1900 label announces.
  The labels are a lower bound on what those sheets hold, so the sweep, not the labels, is
  the larger part of that stage.

  Two consequences for Stage 1, and neither is work to do now. The unit of that comparison is
  a **reach** rather than a link, so whatever aggregates links into named or traceable runs
  should be stable enough to hang a verdict on. And the comparison needs a threshold set
  **above OS Open Rivers' own generalisation** — so the audit should record what that
  generalisation actually is, since it is measurable here and nowhere else in the programme:
  a sweep tuned finer than the product's own smoothing reports the difference between two
  drawing conventions and calls it a change in the river.
