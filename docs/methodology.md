# Methodology

## The finding that sets the order

A scoping exercise built this the obvious way: take the modern survey, filter out
channels known to be later, splice on attested medieval courses, model the flow. Each
stage layered on the last.

**Almost every serious defect it found was a fault in the modern survey's topology that
the later stages inherited and hid.** Rivers stopped inland. Basins drained into a node
with no outflow. Tributaries were drawn flowing away from the river they join. Thousands
of kilometres could never be reached from the sea. Flow arrived at a confluence and
vanished.

These are survey-topology problems, not reconstruction problems, and everything built
above them was unsound. The order below follows from that.

---

## 0 · A build that reproduces

One command takes an empty checkout to the published outputs, with the same result every
time. Inputs are immutable and checksummed, every stage is idempotent, no cached
intermediate is preferred to the configuration that produced it, and the audit runs as
part of the build.

This comes first because the scoping exercise could not make that claim. Its failures
were mundane and expensive: stages that silently overwrote each other, a cached
intermediate preferred to a corrected setting for a month, a mistyped identifier that did
nothing while the pipeline reported it as applied.

## 1 · Make the modern network traversable

**[OS Open Rivers](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"} does ship a topology**, some 197,000 explicit nodes, with flow direction
and names, and it is very nearly the only open British watercourse product that does.
It does not claim **traversability**: that from any stretch the water can be followed
downstream to the tide. It is a *generalised cartographic* derivative with a node
structure attached, not a hydrological model. Nothing in it guarantees that a chain of
links is unbroken or that every direction is right.

The first phase makes it traversable, staying as close to the survey as the evidence
allows. **This phase reconstructs nothing.** Its product is a functioning drainage
network, and keeping that boundary sharp lets it use anything that helps.

Three shapes of fault account for nearly all of it, and one question separates them:
*which end of the stranded channel touches the network?*

| finding | what it is | remedy |
|---|---|---|
| downstream end has inflows and **no outflow** | a real gap | a connector |
| **upstream** end touches a draining line | drawn backwards | reverse it: costs nothing |
| a reach two basins need in **opposite** directions | neither | make it two-way |
| the end sits *on* another channel, unjoined | no gap at all | a junction: add no geometry |

A wrong answer gives a fix that looks right nationally and is wrong at the place.
**Check at the place, never in the total.**

**A fault found at one place is repaired everywhere or not at all.** Each remedy above is
a general rule applied across the network, not a mend at the junction somebody happened to
look at. The rules are stated once, in order, with their reasoning and the rows they were
raised from, on [the rules page](rules). That page is generated from the file the build
reads, so it cannot claim a rule is applied when it is not.

> ### Why start from OS Open Rivers at all?
>
> Because the alternatives are worse. The choice was made on a comparison.
>
> **CEH's 1:50 000 Digital River Network** has no topology, *by its publisher's own
> statement*, and is available for educational use only. Neither problem is fixable.
>
> **OS OpenMap Local (water)** is open and has far better geometry: real polygons from
> which a true medial axis and channel width can be derived. But it has no topology;
> measured, only about **4% of its endpoints are shared** between adjacent features. Four
> attempts to give it one failed. Its role is to contribute *attributes*, width and better
> centrelines, to a structure that comes from elsewhere.
>
> **The un-generalised OS water network** (Features API) is the same data before
> generalisation, and the obvious answer but for its licence: Premium, and not
> redistributable. Nothing derived from it could be published, which disqualifies it for
> an open dataset however good it is.
>
> **A network derived from a terrain model.** Flow-routing over a digital elevation
> model produces a network that *cannot* have these defects: routing over a filled
> surface yields a directed forest, with no sinks and no cycles, by construction. It is
> tempting. But at 50 m resolution a cell spans roughly an eighth of a lowland meander
> wavelength, so the geometry is poorest where this project cares most (the Fens, the
> Levels, the Humberhead), and it carries no names, so nothing in it joins to a
> documentary attestation. It is admissible as a **check on connectivity** but not as the
> network: it can say whether water can get from one place to another, and cannot say by
> which line.
>
> So OS Open Rivers supplies the topology and the names, and other products contribute
> geometry and evidence to it. Asking a cartographic product to supply a topology it never
> had has been tried.

> ### What an unburned terrain run actually does
>
> This qualification decides how far a terrain check can be trusted.
>
> Any hydrological conditioning **burns the mapped network into the surface** before
> routing, deeply enough that the burned line wins against 50 m cells over embanked and
> levelled ground where the true gradient is below the vertical resolution. Wherever the
> survey draws a channel through a culvert or under a bridge, the burn cuts a trench and
> the water follows it. **The survey's line supplies the continuity there, not the
> terrain**, so a burned run is no use as independent evidence.
>
> Unburned, the two cases behave very differently on a bare-earth model:
>
> - **Bridges are not in it.** A deck is not ground, so a bridged valley stays continuous
>   and routes correctly.
> - **Embankments are ground, and they are in it.** A river culverted under a motorway or
>   a railway meets, in the model, an unbroken dam. Flow ponds behind it, and depression
>   *breaching* then carves a trench along the steepest descent, through the embankment at
>   whatever point is lowest, which may be hundreds of metres from the actual culvert. The
>   result is a **false continuation**, geometrically wrong and indistinguishable in the
>   output from a real one.
>
> So the terrain's verdict is sound on **connectivity** (*can the water get from here to
> the sea at all*) and unsound on **route** (*by which line*). This phase needs the
> connectivity answer, because a dead end is a connectivity failure. But the terrain may
> **flag and rank, never draw**. Any continuation it proposes is a place to look, not a
> line to adopt.
>
> Three cheap checks sharpen it, in rough order of value:
>
> 1. **Run it both ways and diff.** A discontinuity that appears in the *burned* run as
>    well is a real gap in the survey; one that appears only unburned is an embankment
>    artefact. That single comparison separates the two populations with no extra data.
> 2. **Record breach depth per carve.** A trench cut several metres through ground is
>    telling you it crossed an embankment; a shallow one is following a valley.
> 3. **Mask the embankments** using the open road and rail networks, a culvert candidate
>    is a road or railway crossing a modelled flow path. Most work, least certain, and it
>    should follow the first two.

### The sea is a test, not a definition

Every rule above ends with the water reaching the tide, and until now the tide was not
modelled. A river mouth terminated in a patch of nowhere, each basin in its own separate
patch, and **"reaches the sea" was true by definition, not by test.** An estuary is the
hardest case: the survey draws a river mouth as an **area** and offers the network no line
to end on. In the modern network as built in early September 2026, **511 of the
1,281 outstanding in-scope dead ends** sit within 250 m of mean high water and more than
250 m from any `tidalRiver` link: they arrive at the coast and stop, because there is
nothing there for them to join.

**The share has risen.** When the construction was first specified the measurement was 245
of 968. The denominators belong to different builds and are not comparable as counts, but
the proportions are: **a quarter has become two fifths.** So the case for giving the sea a
geometry is stronger than the sentence that used to argue it, which quoted the older pair.
A stale figure that supports its conclusion reads like a current one, and nothing about it
invites a check.

So the sea is being given a geometry, in this phase. **The trunk is not drawn. It is what
remains where the routes agree.**

1. **A cost surface over the sea**, from bathymetry: water shallower than a stated clearance
   is impassable, and deeper water costs less as it deepens. There is one parameter, a
   number with no adjective.
2. **Least-cost paths run between the river mouths**, not out to open water. The
   construction turns on this step. A path seaward would take each mouth to the nearest edge
   of the survey by the cheapest route and nothing would converge: east-coast mouths would
   run east and west-coast mouths west. **A coastal route exists only as a relation between
   the mouths**, so the paths connect the mouths.
3. **The cheapest crossings between mouths give a network over them.** Each edge is the
   deepest available channel between two river mouths, which is what "follow the deepest
   channel" means once you measure it instead of drawing it.
4. **The trunk is the segments that many of those routes share.** If no continuous trunk
   emerges, that is a finding about the bathymetry and is reported as one. The threshold is
   not lowered until a line appears.

**This gives a test.** *No node has inflows and no outflow, except at the sea* becomes
*except where it joins the trunk*, which can be checked. A river that cannot reach the trunk
is a **finding** and is named; until now it was an assumption. It also makes port to port
computable, down one river, along the coast and up another. That is the journey the
[navigation evidence](evidence#navigation) is about, which no purely fluvial network can
express.

**The coastal half of that journey has its own page.** This section gives the sea a
geometry so that a river mouth has something to end on. The [routing surface](navigation#the-coast-a-notional-sailing-route)
decides which water a passage may cross at all, on sight of land. That is geometry, not
history, and anyone can re-derive it from a height and one formula.

**This changes what a published number means, so both readings go out together. They are
not two grades of one test.** In the modern network as built on 4 September 2026, **93.58%
of in-scope length reaches tidal water and 96.26% reaches the sea**. The second is larger
because **2,890 km drains to the coast without touching a watercourse the survey calls
tidal.** A mouth discharging through a sea wall is not a defect. The readings cross rather
than nest: 58 km reaches tidal water that the sea will not take, and **3,894 km reaches
neither, which is the defect and the work.**

**The warning that goes with this has inverted.** While the sea could only make
reachability harder, the risk was a number quietly worsening under a stricter test. Instead
the stranded total **fell, from 6,785 km to 3,894 km, and not one kilometre of it was
repaired.** Coastal drainage that always did reach the sea is now counted as reaching it.
**A number that improves because the counting changed is flattering, and so dangerous.**
Every figure measured before the change belongs to the old definition and is not comparable
with one measured after it.

**It carries no date, and the naming keeps it that way.** The artefact is named by its
parameter, not its purpose: it is the connectivity structure of water deeper than a stated
clearance. The words *plausible* and *sailing* are excluded deliberately. A vessel implies a
draught, a draught implies a period, and a period is a date. A route optimised for a
particular hull in a particular season is a historical claim and stays out of scope. It
would look much like this on a map, and building it under this name is the drift the
project is arranged to prevent.

**One sentence travels with the bathymetry.** Research bathymetry is published `DO NOT USE FOR
NAVIGATION`. The constraint is on purpose, not redistribution: the data are surveys of
varying age merged into a surface, not a charted product. A topological terminus is not
navigation. But **nothing built on it may be offered as a route a vessel could follow**, and
the naming rule above is how that is kept.

**Here continuous coverage beats resolution.** The national hydrographic holdings are far
finer but are published as thousands of individual surveys with gaps between them, and an
accumulation cannot flow across a hole. It is the same trade as [the Welsh leats](evidence#the-map-record):
the better-structured source answers a different question.

**Exit condition.** No node carries more than a nominal flow into nowhere; the unreached
residue is *explained* as well as counted; and the audit runs clean or every exception is
named with a reason.

## 2 · Recover the old courses

Only once the modern network is sound, because a traced course must attach to something.

**What has been done so far is the c.1550 network.** Canals and the larger reservoirs were
identified from open evidence (the survey's own names and forms of watercourse, the reservoir
inventory, public gazetteers) and taken out. What was left was tested as the modern network
was: can every stretch still reach the sea? Where it could not, a course was traced by hand
from historic maps, the artificial channel was kept to stand in for the lost river, or a
short join was made across a gap in the survey. In the network as built on 27 December 2026
every link reaches the sea. Traced lines, joins and lines the survey draws as canal are
marked as such.

**This removes later channels; it does not recover medieval ones.** The rest of this section
is the method for recovering old courses systematically. It has not been carried out.

**From the maps.** [Victorian six-inch sheets](https://maps.nls.uk/os/6inch-england-and-wales/){:target="_blank"} label some channels outright as
superseded, *Old Course*, *New Cut*, and [GB1900](https://maps.nls.uk/projects/gb1900/){:target="_blank"}, a volunteer transcription of every label on
them, has made those statements searchable.
Each is an assertion by the surveyor, not an inference. Trace them by eye, at the resolution the
sheet supports.

**From the sheets themselves, not only their labels.** A caption is the surveyor
volunteering an observation. Most abandoned courses never got one: *Old Course* is written
where somebody thought the fact worth recording, not wherever a river has moved. **The labels
are a lower bound on what the six-inch record holds**, the cheapest findings in it.

So the sheets should also be read *systematically*: **every river course inspected along its
whole length against the printed channel**, on the **first edition** where it exists and the
second where it does not, flagging every significant departure of the historic channel from
the modern line. That finds the courses no surveyor captioned and no volunteer transcribed,
which is most of them.

**Reading the ink by machine was considered and not done.** Where a sheet is printed with the water in blue, a mask by colour would lift the channels out. But the colouring is patchy from sheet to sheet and county to county, and without it a watercourse is almost indistinguishable from the roads and other lines around it, even to a human eye. So there is no national first pass by machine. A person placed every line in this release, looking at the sheet, and a person judges every place where the historic and modern channels part.

Two things bound the work. The modern network can be overlaid on the georeferenced sheet, so that a person looks first at the places where the two visibly part. And **the threshold for calling a difference real has to sit
above the modern product's own generalisation**: OS Open Rivers is a cartographic
derivative, and a sweep tuned finer than its own smoothing will report the difference between
two drawing conventions as a change in the river.

The work scales with the **length of the network**, not the number of labels, so it costs
far more than the labelled assertions above. It divides cleanly, one reach or one sheet at a
time, which makes it the most natural part of the programme to invite help with.

**From under the reservoirs.** Channels drowned since the mid-nineteenth century are
recoverable from sheets made before the dam: which often means the *first* series, not
the second, because much of Victorian water supply predates it.

**From the documentary record.** Drainage and navigation works were legal acts over
specific ground, and a scheme had to be described against what was already there: land
taken had to be identified, and a new cut located relative to the old channel. So the
records behind such works, deposited plans, awards, estate and enclosure maps, **sometimes** show the river as it ran before the work, and were drawn for a purpose that
required them to be accurate about it.

How often is not known, and should not be guessed. Survival is uneven, coverage is
patchy before the nineteenth century, and many plans show only the proposed works, not the
ground they replaced. The expectation is reasonable but unproven. The first task is to test
it on a sample, a scheme at a time, recording what the record yields.

**Exit condition.** Every *Old Course* and *New Cut* label adjudicated, traced, rejected
with a reason, or recorded as illegible, with provenance per vertex; every matched reservoir
either traced from a pre-dam sheet or recorded as having none; and every reach swept against
the earliest available edition, with each flagged departure traced, dismissed as
generalisation, or recorded as illegible. [How many that is](scale).

### Oksanen's courses, and what lies behind them

[Eljas Oksanen's GIS of pre-1348 inland navigation](https://doi.org/10.5284/1057497){:target="_blank"} gathers the evidence for rivers that carried boats in the Middle Ages: documents that mention shipping, archaeological finds, place-names that mark landing places, and courses preserved in parish boundaries. It is a synthesis, and it draws in turn on earlier scholarship, above all Max Satchell's GIS of the navigable waterways of England and Wales, the major work on the subject.

**What this project does with it.** Where nothing of ours lies on one of Oksanen's courses, the course is adopted into the network one at a time and credited (141 links in this release). Otherwise it is an index of where to look, and a check on whether a trace is corroborated.

**Why it is not simply merged in.** A course taken from a boundary sits a median 236 m from the modern channel, whereas a traced course sits where the ink is. Joining two lines of such different accuracy settles the mismatch silently, at every junction, where nobody is looking. Keeping the synthesis beside the network as a layer avoids that.

**Where better courses would come from.** The 236 m is the synthesis's own resolution. The boundary remembers where the river was. A sharper course would come from the material behind the synthesis, retraced onto the maps, not from resampling the synthesis. That is work for a later, dated network, and Satchell's GIS would guide it.

## 3 · Model the flow

Last, because it is cheap to re-run and meaningless on an unsound network. Each patch of
ground is assigned to the first channel its water would reach, using a terrain model ([OS Terrain 50](https://www.ordnancesurvey.co.uk/products/os-terrain-50){:target="_blank"})
into which the network has been cut. Modern mean rainfall, less an estimate of evaporation,
gives each link its own runoff, and that is added up down the network to the sea.

The result is a **mean annual flow** on every link, in cubic metres per second. It is what the
land would yield under modern rainfall with no pumping, abstraction or regulation, not a
reconstruction of the discharge of 1550. It is compared with modern gauges to see whether it is
plausible, and is not fitted to them. [The flow model](flow) explains the figures, and
[the limitations](limitations) say how well they compare.

### What the flow model is for, beyond drawing the river

**Power available at a site is flow times fall**, and the network holds both: a mean flow
for every link and a height at each end. So the same model could say **where water could be
made to work**, a different map from the river with a different audience. That map has not
been made.

Two questions follow, from different centuries. **Corn**: how much grinding capacity a
district could raise, set against how many people it had to feed, the constraint that put
mills on so many of the workable falls of medieval England. **Power for tools**: the
fall-and-flow that drove hammers, bellows, fulling stocks and finally machinery, where
hydrography becomes an industrial question.

**It is a potential surface, and must be published as one.** Three limits travel with it:

- **Potential is not attestation.** A reach with power is not a reach with a mill. The
  interesting output is the *disagreement*: power never taken up, and mills standing on
  less fall than the model expects, which usually means a leat is doing work the terrain
  model cannot see.
- **The flow rests on modern rainfall**, so the potential is best read as a comparison between
  places, not as a figure in kilowatts.
- **A 50 m terrain model does not see a mill's head.** A weir and a leat make several metres
  of fall over a few hundred, below what the national surface resolves. The product is a
  **screening** layer that says where to look, not a site assessment.

This also gives the labelled mill channels a use even if they are never dated: **some four
thousand labelled leats are a validation set** for a potential model, until the medieval mills dataset now being built replaces them. A model that puts
power where the surveyors found none, or none where they found a mill, has told you something.

### Three questions the same model answers, and why they must not be asked together

Flow, fall, known mill sites and population are four quantities. Fix any three and the fourth
becomes a prediction, which gives three different studies:

- **Where else were there mills?** Calibrate on the labelled mill sites against flow and fall,
  and the model proposes the sites the record has lost: a search list, not a claim.
- **Were the population estimates right?** Where mills *are* known, grinding capacity is a
  constraint on how many people a district could feed. A parish with far more milling than its
  estimated population needed is either mis-estimated or milling for somewhere else, and both
  are findings.
- **What population could this country support?** Set aside where people actually were and ask
  what the water alone would carry. That is a ceiling, not a history, and the version most
  easily misread.

**Each excludes the others in the same study.** Population cannot both calibrate the model and
be tested by it; a mill distribution cannot be both the training set and the validation set.
Running the loop once and quoting all three results produces figures that are internally
consistent and evidentially empty.

Two further cautions apply. The labelled mills are **c.1900 attestations**, so
calibrating a medieval model on them imports a Victorian distribution, shaped by four
centuries of consolidation onto the best sites and by the mills that steam had already
killed. And the model's fall comes from a national terrain surface that cannot see a weir and
a leat, so it under-reads the sites where a modest stream was engineered into a usable
head.

### The comparison a later, dated network would make possible

Water power and navigable water are usually studied apart, because no dataset has carried
both. The mills are the missing half. **No geolocated dataset of medieval mills exists yet**, and the author is building one from calendared sources, the printed calendars of medieval records, with each mill tied to the settlement it belonged to. The labelled mills of the six-inch sheets are of about 1900 and are a check on it, not a substitute. A routable network is the precondition: it can hold a modelled discharge and a fall
reach by reach, and the proposed [dated extension](epochs) could add
[navigability](evidence#navigation) to the same lines. The c.1550 network does not carry it.

That would allow a direct question. **Before coal, the determinant of a settlement's
success may have been the power available to it rather than the water route out of it**: grinding, fulling, forging and sawing were done by a place for itself, while navigation
mattered most once there was bulk to move and, above all, coal to bring in. Which of the two
better explains where places grew, and when the answer changes, is an empirical question that
needs a dataset. This project would not settle it, but it would put both variables on the
same lines.

---

## Principles

**Every line says where it came from**: the survey, a hand-traced line, or a join. No line in
the c.1550 network carries a date. When dates are added they will have [their own bounds and
certainty](epochs#how-a-date-is-recorded), kept apart from how sure we are of a modelled flow.

**Absence is drawn, not hidden.** Where the evidence runs out the map shows it. A channel
missing from the picture must never be readable as *no river here*.

**Nothing is deleted to correct it.** A superseded line is retired with its reason and
stays in the record. This is a research dataset; the audit trail is part of the product.

**Judgements live in diffable files.** A decision about a particular river belongs in a
committed text file with its evidence, not in code.

**A label is not a date.** The network is called c.1550 for the state of things it stands for.
Nothing in it is evidence for that year.

---

## Where this is worked out in detail

| | |
|---|---|
| [The rules](rules) | every general rule the build works to, in the order they apply, with what each one waits on |
| [The rebuilt landscapes](regions/) | the regions where the modern channel is worthless, and the sources that record what was there before |
| [The flow model](flow) | what the figures on each link mean, and which to trust |
| [Caveats and limitations](limitations) | what the network gets wrong and leaves out |
| [The scale of the work](scale) | how much is bounded, how much is not, and who does it |
| [Temporality](epochs) | the dated series proposed as later work, and how a date would be recorded |
| [Evidence](evidence) | what each source can and cannot say |
