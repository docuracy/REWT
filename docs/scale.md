# The scale of the work

**What has been done, how much is left, and where help from volunteers or collaborators becomes
unavoidable.** The counts are measured. The hours are illustrative and only separate
*bounded* work from *open-ended* work.

---

## What has been done

**The c.1550 network is connected.** As built on 30 December 2026 it has 115,809 links and
93,811 km of channel, and every link has a route to one of 892 outlets. Getting there took
1,571 hand-traced links (1,400 km), 216 short joins across gaps in the survey, and keeping some
artificial channels as stand-ins.

**Connected is not the same as right.** The [limitations](limitations) list what is still wrong.
The rest of this page is about improving it. None of the counts below is
a count of work already in the network.

## What is bounded

### Repairing the modern network

| | |
|---|---|
| links in [OS Open Rivers](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"} (GB) | 192,865 |
| mapped length | ~152,000 km |
| separate connected components | 5,617 |
| nodes where water arrives and cannot leave | **2,516** |
| isolated canal systems needing attachment | 289 |
| links where terrain contradicts the stated flow direction | 757 |

**2,516 sounds like a research programme, but the defects cluster**: one
misdrawn junction strands everything above it. The scoping exercise cleared the bulk of
them with **73 hand-authored corrections**, roughly one judgement per thirty defects,
each checked at the place by one person in a few minutes.

**The modern network here has not repeated that ratio.** As built on 8 December 2026 it carries **1,600 corrections**, of which 1,556 were
made by rule and **44** by a person looking at the place, and it still has **1,038 dead ends**
in England and Wales. Those are faults of the *modern* network. The c.1550 network was then
worked through, by rule and by hand, until none was left.

<figure class="sheet-figure">
  <div class="frames">
    <img src="{{ '/assets/maps/network-as-assembled.jpg' | relative_url }}"
         alt="The Stage 1 viewer over the Trent, the east Midlands and the Fens: basins shaded by the share of their length that reaches tidal water, green where nearly all of it does and orange to red where little does, with corrections, reversals, retired lines, tidal termini and dead ends drawn over the network.">
  </div>
  <figcaption><strong>The work, at the places it is.</strong> The Trent, the east Midlands and
  the Fens. Basins are shaded by <strong>how much of their length reaches tidal water</strong>,
  green where nearly all of it does, orange and red where little does, and over them lie the
  things the repair has touched: channels this project added, directions it reversed, lines it
  retired rather than deleted, and, sized by the river draining into each, the <strong>dead
  ends still outstanding</strong>. The red basins in the north-west are canal country, where a single misdrawn
  junction strands everything above it; most of the rest is green while still carrying
  hundreds of defects, so a count of defects is the wrong unit and a count of
  judgements the right one. Read from the build of 1 September 2026, fingerprint
  <code>8c2a2095</code>, over OS Open Rivers 2026-04, when 93.29% of in-scope length reached
  tidal water and 1,290 dead ends were outstanding. <strong>Tidal water, not the sea:</strong>
  these are two different tests and this figure is the first. Neither can be read off
  the other. <span class="credit">Contains OS data © Crown copyright and database
  rights 2026. Base map © OpenStreetMap contributors.</span></figcaption>
</figure>

**The clustering has been checked.** Drawn over the build of
September 2026, the dead ends are unevenly spread: they pile into the canal country of
Cheshire and the west Midlands, and into the Fens, while Wales, the south-west peninsula and
the northern uplands are comparatively clean. The largest single one: in that build **456.7 km of the Manchester Ship Canal drained to one node with
no outflow**, at 378231 E, 398190 N. That is one defect and one repair.

**Verdict: in house.** Days of adjudication, not months. The crawl-from-the-sea method
generates the queue automatically and ranks it by how much water is at stake.

> The six figures in the table are measurements of *OS Open Rivers as shipped*, carried over from
> the scoping exercise. The issue they were taken from is not the issue this network is
> built from.

### Old courses the Victorian surveyors labelled

Volunteers have already transcribed **2.6 million labels** ([GB1900](https://maps.nls.uk/projects/gb1900/){:target="_blank"}) from the
[six-inch County Series second edition](https://maps.nls.uk/os/6inch-england-and-wales/){:target="_blank"}. Within them, in England and
Wales:

| label | labels | distinct places | what it is |
|---|---|---|---|
| **Old Course** | 139 | **126** | the surveyor stating which of two channels is superseded |
| **New Cut** | 224 | **209** | the same statement from the other side |
| Mill channels, *Mill Race*, *Mill Leat*, *Mill Pond* | 4,996 | **4,068** | a mill stood here, in or before c.1900; the label does not date it |

<figure class="sheet-figure">
  <div class="frames">
    <img src="{{ '/assets/maps/new-cut-little-wilbraham.jpg' | relative_url }}"
         alt="Six-inch first edition at Little Wilbraham, Cambridgeshire: a straightened blue channel lettered New Cut, with a sluice on it.">
  </div>
  <figcaption><strong>An assertion, not an inference.</strong> At Little Wilbraham the
  surveyor letters a straightened channel <em>New Cut</em> and draws a sluice on it. This
  says, without any dating of the ink, that the reach replaced something. Located from the
  GB1900 transcription of that label. <span class="credit">Reproduced with the permission of
  the National Library of Scotland.</span></figcaption>
</figure>

**Two columns, because a caption is not a channel.** The Ordnance Survey repeated a name
along the feature it named, so one abandoned river can carry *Old Course* three
or four times. The second
column collapses labels reading the same thing into one place where they are within a
kilometre of each other.

**The correction is small**, contrary to expectation. Repeated captions are set far apart: no two *Old Course* labels in England
and Wales are within 300 m of each other, and the median distance from one to the nearest
other label reading the same thing is 1.7 km. Collapsing at a kilometre takes 139 labels to
126 places, nine per cent. The label count and the work count are nearly the same.

The two captions describe the same event from either side and often sit on the same reach.
Taking *Old Course* and *New Cut* as one class and clustering on position alone gives
**361 labels at some 274 distinct places**. The total is 361, not the 363 the two rows above
add up to: each row is a pattern, two labels answer to both, and a union counts them once.
Each is a statement by someone who was there. At ten minutes to find the
sheet and trace the channel, that is **about six working days**.

**Not all of them are channels, and the queue needs a cleaning pass.** Read through, **nine
of the 274 name no watercourse at all**: they are the New River Company's built estate:
*NEW RIVER STREET*, *NEW RIVER WALK*, *New River Head*, a gate house, a pumping station, a
well, and three reservoirs. The pattern matches a proper noun, because the company carries
the river's name across everything it owns. A transcription records what the surveyor wrote,
not what the feature is.

A further ten or so letter **only a structure standing on the channel**: *New Cut Bridge*,
*Old River Farm*, *Old Eau Field*. Those are not contamination. A bridge named for a cut
locates a cut the surveyor did not letter. That is weaker evidence than a lettered channel
but better than nothing, so they belong in the queue marked as such.
The line between the two groups is a judgement in a handful of cases, so a person has to
make the pass.

**Verdict: in house, comfortably.** It would be the core of a second edition and is
finishable.

> **How these were counted.** From the **CC0 raw dump** of the GB1900 transcriptions, never
> from the published gazetteers, which are CC-BY-SA: share-alike would propagate into this
> project's own exports, and the abridgement drops every string occurring 300 or more times
> nationally, which is exactly the mill vocabulary. A pin's text is the
> reading most volunteers gave it. Extent is England and Wales by OS Boundary-Line country
> polygon, which matters: **1,888 of the 6,884 mill-channel labels in
> Great Britain fall in Scotland**: *lade* and *lead* are Scots, and they are two of the four
> commonest terms.
>
> That country split is a **proxy for the scope rule**, not the rule itself. Scope is
> decided on basins: a basin with any part in England or Wales is in scope entire, Scottish
> headwaters included, and only ground draining *solely* to Scotland is out. So these counts
> are a slight undercount, by whatever labels sit in the Scottish parts of the Tweed and
> Border Esk. The direction is known; the magnitude is not, because the labels have not
> been counted against the basins.

### Valleys drowned by reservoirs

**This strand is done.** The drowned valleys have been traced by hand from the pre-dam sheets, and the courses are in the c.1550 network. What follows is how the work was scoped, kept because the counts show why it needed the first edition and, for some, an earlier map.

A drowned channel is under water and its course is recoverable
from a map made before the dam. Much of Victorian water supply predates the second series,
so many need the **first** series, which comes county by county rather than as a single
national mosaic and is slower.

**This project cannot yet quote how many there are.** The c.1550 network dealt
with those in a national inventory of the larger ones and leaves the rest. The scoping exercise
reported 606 reservoirs marking 1,834 links by joining a *gazetteer* to the
network. The network alone cannot do it, because of a naming convention. Of 24,146 standing-water links, **18,104 carry no name at all**; of the 6,042 that
do, **68% carry a running-water name**, *Burn*, *Brook*, *River*, *Beck*, and under 5% a
standing-water one. **Not one contains the word "Reservoir".** A lake link is named for the
watercourse routed *through* the water body, not for the water body, so the missing
word says how OS names things, not what the network holds. The best
national inventory reaches about a quarter of the inherited figure (493 of the 24,146
standing-water links lie within 500 m of one of its entries), so the count stays inherited.

**The reservoirs are there, under the names of the valleys they drowned.** Kielder
Water is twelve lake links carrying *Belling Burn*, *Cranecleugh Burn*, *Hawkhirst Burn*,
*Little Whickhope Burn* and *Mounces Burn*; Ladybower carries *River Ashop* and *Ladybower
Brook*; Rutland Water is eight links, all unnamed. Where a lake link still carries a
watercourse name, the name of the drowned channel has survived the flooding. Three
reservoirs is not a sample; whether this holds nationally should be established
before anything leans on it.

**The list that would close that gap exists but is not published.** Every reservoir holding
more than 25,000 m³ above the surrounding land is on a statutory register kept by the
Environment Agency. It covers the tail a storage-weighted inventory omits, and it uses
a *raised water* test closer to "drowned a valley" than a volume threshold
is. It is not open data. The [guidance](https://www.gov.uk/guidance/reservoirs-owner-and-operator-requirements){:target="_blank"} says that to see it "you'll need to write, email
or call the Environment Agency and ask for a copy of the register". A copy released under
freedom of information in 2020 is republished by a third party with fields withheld for data
protection, and a five-year-old extract of a live statutory register is not something this
project will build on. A reader can act on a list known to be unpublished; an unexplained
absence gives them nothing.

**The dates can be looked up, for the large ones.** The [CEH inventory of UK
reservoirs](https://doi.org/10.5285/f5a7d56c-cea0-4f00-b159-c3788a3b2b38){:target="_blank"} holds 273 reservoirs, 233 of them in England and
Wales, and **252 carry a completion year**: 92%, each with its own quality flag and a
reference. Its threshold is stated: reservoirs over 1,600 Ml, plus
smaller ones inside a group with historic storage information, which puts the median entry
near 4 million m³. The big ones are dated; the tail, where the
small Victorian impoundments are, is not.

**Wikidata is not the place to look.** It was tested: of
1,125 items typed as reservoirs in the United Kingdom, 24 carry a construction date, and not
one of Kielder Water, Rutland Water, Ladybower, Haweswater, Lake Vyrnwy or Derwent does. The
dam records are no better: 101 items, 5 dated.

**The date picks the edition before anyone opens a sheet.** Set each
completion year against the County Series survey dates for the county the reservoir sits in,
and the 165 impounding reservoirs of England and Wales sort themselves:

| what the tracer will need | reservoirs |
|---|---|
| the second edition shows the valley | 95 |
| second edition, surveyed while the dam was building | 9 |
| **the first edition only** | **14** |
| **first edition, surveyed while the dam was building** | **26** |
| **earlier than both editions** | **19** |
| no completion date | 2 |

**Two in five need the first edition or earlier**, the expensive half of the work,
county by county. **19 predate both editions entirely**: the Ouse Washes 1652, Butterley
1794, Rudyard 1796, Chasewater 1797, Hollingworth Lake 1800, Bala 1804. Those need a
pre-Ordnance-Survey county map or have no map evidence at all. Knowing which before
the search starts saves a great deal of time.

**Fifteen of those are sitting in the network already.** Of the 19 impounding reservoirs
predating both editions, 16 have a standing-water link within 250 m; one of the 16 is Llyn
Tegid, which Telford's works *raised* in 1804 rather than created and where the Dee still
runs through, so fifteen is the real figure: Butterley 1794, Rudyard 1796, Chasewater 1797,
White Holme 1816, Killington 1819, Belmont 1826, Belvide 1833, Brent 1835, Entwistle 1838,
Chew Magna 1850, Rhodeswood 1855, Tittesworth 1858, Torside 1864, Cropston 1870, Vale House
1870. **None of those fifteen links carries a name**, the same
finding as the unnamed reservoirs. Here the network holds the water, no Ordnance Survey
edition shows the valley, and nothing in the data says the water is a reservoir.

**Wales is harder, and countable, because Wales publishes its register.** Natural Resources
Wales issues the Reservoirs Act register as open data: **400 reservoirs, 316 of them
impounding, 365 with a year built**. Its statutory threshold, 10,000 m³ held above the
adjoining ground, reaches far below the hydrological inventory's, and it shows: **366 of the
399 with a capacity are smaller than the inventory's own cut-off, and only 37 of the 400
appear in it at all**. Run the same edition comparison over the 316:

| what the tracer will need | Welsh impounding reservoirs |
|---|---|
| the second edition shows the valley | 142 |
| second edition, surveyed while the dam was building | 9 |
| the first edition only | 27 |
| first edition, surveyed while the dam was building | 18 |
| **earlier than both editions** | **87** |
| no year built | 33 |

**Eighty-seven predate both editions**, **more than a quarter** of the Welsh impoundments
that carry a year, against about one in eight in the inventory's England-and-Wales set. The
two counts are over different populations, the register reaching much smaller reservoirs than
the inventory does, so the proportion compares, not the totals. The reason
is the survey: **the Welsh county first editions were surveyed
late, mostly 1873–1888**, so a dam of the 1850s has no pre-flood Ordnance Survey sheet at
all. For those the recourse is the pre-Ordnance-Survey county maps, [the same shelf](evidence#maps-that-show-the-valley-before-the-dam) the mill
mapping was compiled from.

**Treat those years as declarations, not as dates.** A registered year is what the undertaker
wrote on a form at registration, with no source recorded, and the rounding shows it: **112 of
the 365 end in a zero**, against roughly a tenth expected by chance. A fifth to a quarter are
approximations. The two oldest, Llyn Frogwy at 1350 and Llyn Llwydiarth at 1500, are claims
on a regulatory return.

**Read the two middle rows as statements about counties, not sheets.** Checked sheet by sheet rather than by county span, the first edition turns out
to be the last survey before the dam for [every one of the largest
reservoirs](evidence#reach-for-the-first-edition-and-check-the-sheet-rather-than-the-edition).
There is no contradiction. The big reservoirs are mostly twentieth-century, so a Victorian
survey predates them; the reservoirs in the difficult rows are
the early ones, built while the county was being surveyed or before it was surveyed at all. **The rule to work by is the sheet's survey date against the
reservoir's, not the edition number.**

 The comparison
is per historic county and the survey spans are long: Yorkshire 1844–1893, Lancashire
1842–1893, and those two hold 73 of the 273 entries between them. *Surveyed while the dam was
building* means the county was being mapped across those years, not that the particular
parish sheet was: it narrows the search to one edition and a decade, and does not settle it.

**Verdict: in house, but the largest bounded item.** Several hundred hours. A candidate for
the first thing volunteers are invited to help with, because each unit of work is
self-contained: one reservoir, one pre-dam sheet, one traced valley.

---

## What is not bounded

### The mill channels

**Some 4,068 places in England and Wales are labelled as mill channels.** Each would need a judgement rather than a trace: a mill leat may be medieval, Victorian, or a nineteenth-century rebuild on a medieval line, and the map does not say which. Dating them one by one is not the aim. What the economic questions need is which settlements had mills, and the name of the settlement is enough for that (see [Evidence](evidence#mills)).

**The medieval mills dataset will guide this strand.** No geolocated dataset of medieval mills exists yet. The author is building one from calendared sources, the printed calendars of medieval records, with each mill tied to its settlement by name. When it is ready it will say which places had mills and when, and the labelled channels can then be read against it: a labelled leat at a settlement with a documented medieval mill is a candidate worth a person's attention, and the rest need not be.

**The obvious way to date the leats was tested and does not work.** The pre-Ordnance
Survey half of [Mills of Britain](https://maps.nls.uk/projects/mills-of-britain/){:target="_blank"} carries 17,120 records in
England and Wales, 10,371 of them water-powered, read off county maps, estate maps and the
Roy Military Survey. But its date field is the final survey or publication year of *the map the mill was read from*,
so there is no documentary, Domesday or archaeological date anywhere in it. Of the 4,068
mill-channel places, only 30.7% have one of its watermill sites within 250 m: the mills and the
labelled channels are not the same population.

**Verdict: guided by the medieval mills dataset.** The labelled channels are left as the survey draws them.

### The documentary and regional research

The [rebuilt landscapes](regions/), the Fens, the Humber, the Somerset Levels and the
rest, are where the modern channel is worthless and the answer is local. **[Internal Drainage
Districts](https://www.ada.org.uk/){:target="_blank"} cover 8.8% of England and hold 15.1% of its mapped watercourse, 12,010 km.** That
is the measurable extent.

Each region has its own literature, archives and specialists. Nobody can
work through all of them. The material (cartularies, drainage awards,
deposited plans, county archives) is best handled by someone who already knows the region,
who will be faster by an order of magnitude than a person learning it.

**Verdict: collaborators, region by region, indefinitely.**

### Courses recoverable only from another synthesis

[Oksanen's *Inland Navigation in England and Wales before 1348*](https://doi.org/10.5284/1057497){:target="_blank"} holds **652 records**, with a median
continuous part of 3.6 km: and where a course is derived from a parish boundary it sits a
median **236 m** from the modern channel.

**That 236 m is not error.** It is the historical signal: the boundary remembers where the
river was. It does mean the synthesis cannot be merged into a traced network without
reconciling two orders of accuracy at every junction, silently. A better
course comes from **the material behind it, retraced**, not from resampling the line, which puts it in
the open-ended category with everything else documentary.

---

## What this adds up to

| strand | count | who |
|---|---|---|
| the c.1550 network, connected | 115,809 links, every one with a route to the sea | done |
| modern network repair | first-stage figures (8 December 2026): 1,600 corrections, 1,038 dead ends; the c.1550 network has none | done in the c.1550 network |
| *Old Course* / *New Cut* traces | ~274 places | in house, ~6 days |
| reservoir valleys | traced | done |
| mill channels | ~4,068 places | guided by the medieval mills dataset, in preparation |
| regional documentary research | 12,010 km of drained landscape in England | collaborators, indefinitely |

**The first row is what is published.** It is useful on its own terms, with [its faults listed](limitations), so there is no need to
wait; the rest can be added a course at a time.

## Designing for contribution

If volunteers are to help, the tooling has to exist before they are asked. One of the two tools
needed exists, and **neither is open to contributors yet**:

- **A correction-request tool**, not yet rebuilt since the scoping exercise. A reader would
  select the stretch that is wrong and say what is wrong with it, and the report would carry the
  identifiers needed to act on it. Feedback against a *specific line* is worth far more than
  feedback about a map.
- **[A snap-to-ink tracer](tracer)**, which the project uses itself. A traced segment is fitted to
  the printed ink of a historic sheet rather than clicked freehand, so that two people tracing the
  same channel should produce substantially the same line. It records which vertices were placed by hand and which by
  the algorithm, and on which sheet, so a contributed trace carries its own provenance.
  It also lets the traced lines be [told apart from the
  rest](evidence#licensing-and-why-this-repository-is-structured-as-it-is).

**[GB1900](https://maps.nls.uk/projects/gb1900/){:target="_blank"} is the proof that this scale of volunteer work succeeds**: the public transcribed 2.6 million labels, which is why the assertions this project most needs are
already findable. The same constituency exists for river courses.
