# Temporality: the dated series, proposed

**Nothing on this page has been built.** What exists is a single network, [labelled
c.1550](limitations#c1550-is-a-label-not-a-date), which carries no dates. A series of dated
networks is what the project's name promises, and it is proposed here as later work.

**One dataset would bear on it directly.** the restricted canal dataset of the navigable waterways of
England and Wales exists, and extending this network into a dated, temporal model is a proposal
for later work. No data from it are included in the present network.

A series has to say which years it would draw, and why not all of them. The rest of this page is
that proposal and its reasoning.

## Why a continuum is not publishable

**Flow is modelled *on* the network.** The water balance is resolved over the network
itself, so changing which channels exist changes where the water goes — not merely which
lines are drawn. An epoch is therefore **a complete run of the pipeline, not a query over a
built one.**

So a series would mean building the network again for each year, with evidence for that year. It
would not mean slicing one finished network at any date a reader chose, and nothing here should be
read as promising that.

The cost per epoch, as measured in the [scoping exercise](background) and not yet re-earned
here: roughly half an hour of pipeline, **29 MB of vector tiles** and an **89 MB dataset**.
Seven epochs is around 200 MB of tiles in a repository served as static pages. That is the constraint, and it is why the answer is **a curated set of dates,
not a slider**.

## The phases of change

The proposed dates are chosen to sit **between** phases, so that each is a stable state
rather than a moment mid-transformation.

| phase | roughly | what changes |
|---|---|---|
| medieval mills, fisheries, monastic drainage | 11th–15th c. | leats, diversions, embankment; the Broads dug and flooded |
| late-medieval retreat | 14th–15th c. | works decay; some channels revert |
| statutory river improvement begins | 1539–1620s | the legislative record starts; navigation works |
| **the great drainage schemes** | **1626–1660s** | Vermuyden; the Great Level and Hatfield Chase rebuilt |
| river navigations | 1660–1760 | locks, cuts, made rivers |
| **the canal age** | **1760–1830** | wholly new channels on new lines |
| parliamentary enclosure and land drainage | 1760–1850 | field drainage; warping |
| Victorian water supply | 1850–1900 | reservoirs drown valleys |
| modern | 20th c. | pumping, flood relief channels |

## The proposed set

| year | what it would bracket |
|---|---|
{% for e in site.data.epochs -%}
| **{{ e.year }}** | {{ e.brackets }} |
{% endfor %}
{: .epoch-set}

**These are candidates, not holdings.** The project holds no evidence of the kind that would let
it draw a network at any of the earlier dates. Domesday Book, for instance, counts mills by
manor and [does not place them](evidence#the-map-record), and says nothing of where a channel ran.

<!-- TODO(owner): docs/_data/epochs.yml overstates the case for 1086 ("corroborated by independent evidence
     the project can hold: the coastline, and the mills"). This page no longer prints that column, but
     epochs.json still serves it and the viewer's epoch control shows it. Proposed wording for 1086 `why`:
     "the year of Domesday Book; a proposed date, for which the project holds no evidence of the river network" -->

**And two that are not in the list.** The **c.1550 network** is not one of these epochs: it
takes out canals and reservoirs and leaves the great drainage schemes largely as the modern
survey draws them, so it is a pre-canal network rather than a cross-section at any one date.
The **modern network** is the datum the whole series would be worked back from. It is not an
epoch in the sense used here — it makes no historical claim and needs no evidence beyond the survey — but it is
the cross-section every other one would be measured against, and it is dated by the issue of the
Ordnance Survey product it repairs rather than by a year in the past.

**If fewer are wanted, 1540 goes first.** It is the least distinct: little changed
hydrographically between 1500 and 1600 outside the navigations.

**1600 must never be dropped.** It is the last state before the Fens and Humberhead were
rebuilt, and the single most useful cross-section in the series.

## Why the datum is not 1348

An earlier reference year of 1348 was not a historical judgement. It was the terminus of
the navigation synthesis the work leaned on, which carries **no start date on any of its
652 records** — so 1348 was the one year at which every course it attests is attested *by*
the date being drawn. The datum was fixed by the weakest constraint in the evidence.

Once courses are traced from dated sources, each carries its own bounds and that constraint
disappears. 1348 keeps a role as a continuity date, but stops being the year the project is
organised around.

## What a map would do with this

**A stepped selector, not a slider.** A continuous control implies a precision the data does
not have. A control that moves between *published epochs* claims exactly what is true:
these are the dates that were built, and there is nothing in between. None has been built yet.

**And flow cannot be interpolated across epochs.** Each epoch's figures are modelled on its
own network, so the selector switches datasets rather than animating one. That should be
visible in the interface rather than buried in a note: a reader moving between two epochs
is looking at two separate models, and the difference between them is a **finding**, not a
transition.

## Editions and epochs are different axes

*Editions* are how complete the evidence is. *Epochs* are which date is drawn. They are
independent, and confusing them means either waiting for the research before publishing any
date, or publishing seven dates of a network that is not yet sound.

**No epoch is published now. Later editions, if the series is taken up, would add both evidence
and dates.**

| edition | what it adds | epochs it supports |
|---|---|---|
| **First** | the modern survey repaired into a working drainage network, and from it the c.1550 network with canals and reservoirs taken out where the water can do without them. | none: the modern network, and c.1550 as a label |
| **Second** *(proposed)* | old courses from map evidence: the labelled channels, and dates for the canals and drowned valleys the first edition takes out. [Bounded and countable](scale). | 1900, then 1830 and 1700 |
| **Third and after** *(proposed)* | documentary and cartographic research, released a course at a time. **Never completes.** | + 1600, then 1300 and 1086 |

**An epoch should be published when its evidence supports it and not before.** An empty
medieval map is worse than no medieval map, because it looks like a finding.

**The modern network is not a historical epoch at all**, and labelling it as one would be the
first misreading to invite. It is the modern survey repaired, so the honest date for it is the
survey's own issue and not a year in the past. The c.1550 network built from it is named for
what it takes out, not for any evidence of that year. 1900 is the earliest date the *map* record
reaches and the first cross-section that has to be reconstructed — which makes it second-edition
work, not first.

## What varies between epochs, and what must not

**Varying:** which channels exist; the flow modelled on them; the coastline, for which
transcribed Holocene sea-level curves exist; and which attestations are in force.

**Not varying: identity.** A stretch present in 1600 and in 1700 must carry the same
identifier in both. Epochs are cross-sections of *one* network, not seven networks —
anything else makes change between them impossible to measure, which is the main reason to
publish a series at all.

This is also what would make incremental release safe, and it has to be designed in rather than
discovered later:

- **Stable identifiers.** A course added in a later edition must not renumber the
  network. Identifier churn is what makes a dataset painful to track across versions.
- **Every line should carry its status**, so a reader can take the first edition and ask which
  parts later editions have superseded. Additions are marked as such, never substituted
  silently.
- **The audit should be published with the data** — dead ends, unreached length, flow
  anomalies — in the release notes of every edition, so improvement is visible and regression is caught
  by the reader as well as by the pipeline.

## How a date is recorded

An epoch is a year the project *draws*. It is not the same thing as what the project *knows*
about a stretch, and conflating the two is how the old 1348 datum came about. Dates on
evidence would therefore be recorded separately from the dates that get built, in the
**[Linked Places Format](https://github.com/LinkedPasts/linked-places-format){:target="_blank"}** `when` object: a set of `timespans`, each with an optional
`start` and an optional `end`, each of those being either `in` a year or bounded by
`earliest` and `latest`, with a `certainty` on the whole.

**Both bounds are optional, and that is the point.** Almost every source this project uses
knows one and not the other:

| what a source actually says | recorded as |
|---|---|
| a mill on a map surveyed in 1824 | `start: {latest: 1824}` |
| a channel labelled on a sheet surveyed in 1899 | `start: {latest: 1899}`, `end: {earliest: 1899}` |
| a reservoir completed in 1869 | `start: {in: 1869}` — and the drowned channel's `end: {in: 1869}` |
| a valley drawn as river on the 1st edition and water on the 2nd | `end: {earliest: 1854, latest: 1894}` |
| a declared year built that is visibly rounded | `start: {earliest: 1870, latest: 1880}`, `certainty: less-certain` |
| an attestation with no start date at all | `end` only, **`start` absent** |

The last row is the argument for the whole scheme. **A model that requires a start date
forces every source to invent the half it does not have** — which is precisely how a datum
can come to be fixed by the weakest constraint in the evidence. An absent `start` says
*nobody knows when this began*, which is true and is a publishable fact.

**It also puts a finding into the data instead of a footnote.** The whole point about the
pre-Ordnance-Survey mill mapping is that its year is the *map's* year and not the mill's — a
terminus ante quem. `start: {latest: 1824}` says that structurally. A `date` column says the
opposite and needs a paragraph to undo it.

**Unknown is not the same as unbounded.** A missing `start` because nobody knows is a
different statement from a channel deliberately modelled as having no beginning, and the two
must not be allowed to collapse into the same empty field. Where that distinction has to be
drawn, it is drawn explicitly.

**Two things this must not become.** It is not a licence to interpolate: a bound is a bound,
and a stretch with `start: {latest: 1600}` and nothing else must not be drawn at 1540 because
the arithmetic permits it. And **documentary uncertainty must not be blended with model
uncertainty** — how confident we are that a channel existed in 1700 is a different quantity
from how confident we are in a modelled flow along it, and one "confidence" number over both
is worse than neither.

> **On convergence.** The choice is deliberate rather than convenient. Linked Places is the
> interchange format for historical gazetteer work, and its current draft both relaxes the
> requirement for a `start` and carries `certainty` on the timespan — which is exactly what
> evidence of this kind needs. The [PLATO](https://github.com/docuracy/place-attestation-ontology){:target="_blank"} attestation ontology expresses the same
> information as a four-date model, `startEarliest` / `startLatest` / `endEarliest` /
> `endLatest`, aligned with PeriodO, and adds a precision term and an explicit flag for a
> bound that is *deliberately* open rather than unknown. The two are inter-convertible, and
> this project's aim is to be expressible in either rather than to invent a third thing. That
> matters more here than it might elsewhere, because a river reach carrying its own evidence
> **is** an attestation, and the modelling problem is one other people are already solving.

## How a release should be cited

**Deposit in a public archive is intended, after this site is published.** A deposit should hold
the network itself and not only the code that makes it, or say plainly what it contains.

**A result computed from a particular release should cite that release**, and not the project in
general. The figures move from one release to the next, and a citation that does not say which
one was used cannot be checked.

<!-- TODO(owner): when the archive deposit exists, give its DOI here. -->

## One consequence worth accepting

The c.1550 network is the modern survey with canals and reservoirs taken out, and some
readers will take it for a full reconstruction of 1550 whatever the documentation says. The
defence is that every stretch says where its line came from, the doubtful ones are flagged, and [the
limits](limitations) are on a page of their own.
