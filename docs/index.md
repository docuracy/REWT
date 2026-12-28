# REWT

**Rivers of England and Wales, Temporally.**

A connected network of the rivers of England and Wales, as an approximation to how they stood
**before the canals and the reservoirs**, in which water can be followed from every stretch to
the sea, with an estimate of the mean flow in each.

## What it is

**A topological network derived primarily from modern water channels.** It starts from the
current Ordnance Survey rivers. Canals, other artificial channels and reservoirs are taken
out wherever they are not needed for every stretch to reach the sea. Where taking one out
would leave water with no way out, the channel is kept as a stand-in for a lost medieval one,
or a line is traced by hand from historic maps. A few gaps in the survey are joined.

**It is labelled c.1550, and that is a label rather than a date.** It names the state of
things before the canal and reservoir era. Almost no evidence from before 1565 is held, so
this is not a reconstruction of the rivers in a particular year.

**It is imperfect, and published anyway.** As far as we know there is nothing like it, open or
closed, for modelling how late medieval rivers flowed in the absence of pumping, abstraction
and the like. Its faults are listed in [caveats and limitations](limitations), which should be
read before the data is used. Three matter most:

- The Fens and the Levels have had their modern drains taken out and old courses traced in,
  but links still named as drains, sewers or dykes, and the low Gwent Levels, are low confidence.
- The effects of weirs, mills and water meadows are not modelled.
- Flow is estimated from modern rainfall (1961–1990), not the climate of the time.

## The network in figures

| | |
|---|---:|
| links | 115,887 |
| length | 93,854 km |
| outlets to the sea | 891 |
| links with no route to the sea | 11 (1.2 km), being looked at |
| hand-traced links | 1,512 (1,315 km) |
| joins across gaps in the survey | 217 (24 km) |
| links still drawn as canal | 264 (207 km) |
| links whose surveyed direction is reversed | 304 (156 km) |

<small>From the network as built on 27 December 2026.</small>

The hand-traced lines are licensed CC BY-NC 4.0; see [the flow files](flow#what-it-rests-on-and-the-credit-each-source-requires). The files will be deposited in an archive once the site is published.

## Why a network, and not a map of lines

Most historical river mapping draws lines. Here every channel is joined to the next, so
questions can be asked that lines cannot answer: how much land drains to this point, how much
water passes it, and how far the river falls. Those bear on milling, settlement and industry
as much as on rivers. [The methodology](methodology) explains how the network is made.

It is difficult because the rivers of lowland England are to a large extent the work of the
last four centuries. Channels have been straightened, embanked, cut anew and diverted, and in
the Fens and the Humberhead Levels very largely replaced. The modern survey is the least
reliable guide exactly where most has changed.

## The name

*Temporally* states an aim, not a feature. A series of dated networks is [proposed as later
work](epochs), and none has been built.

## Where to start

| | |
|---|---|
| [Caveats and limitations](limitations) | what it is, what is wrong with it, and why it is published |
| [The flow model](flow) | what each figure on a link means, and which to trust |
| [Aims](aims) | what this is for, and in what order the work is done |
| [Methodology](methodology) | how the network is built |
| [Evidence](evidence) | the sources, and what each can and cannot say |
| [The rebuilt landscapes](regions/) | the Fens, the Humber, Somerset and the rest, where the modern channel says least |
| [Temporality](epochs) | the dated series proposed as later work |
| [The scale of the work](scale) | what is done, and how much is left |
| [The tracer](tracer) | the tool used to draw channels from historic maps |
| [Sources](sources) | every dataset registered, its licence, and the credit it requires |
| [Background](background) | the proof of concept that came before |

[The map viewer]({{ '/viewer/' | relative_url }}){:target="_blank" rel="noopener"} shows the **modern** network that this one is built from, in an earlier
build. It does not show the c.1550 network or its flows.

---

*Stephen Gadd — [Faculty of History, University of Cambridge](https://www.hist.cam.ac.uk/people/dr-stephen-gadd); Technical Director, [World Historical Gazetteer (WHG)](https://whgazetteer.org/); [Institute of Historical Research, University of London](https://www.history.ac.uk/people/stephen-gadd); [Docuracy Ltd](https://docuracy.co.uk).*
