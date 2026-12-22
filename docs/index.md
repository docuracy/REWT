# REWT

**Rivers of England and Wales, Temporally.**

An openly licensed river network of England and Wales as it stood **about 1550**, before
the canals and the reservoirs, built so that the water in it can actually get to the sea.

It starts from the river as it is **today**. The base network is the current Ordnance
Survey product, reissued twice a year, and the first thing built from it is a modern
network in which water can be followed from any stretch to the tide. That carries no
historical claim whatever. The c.1550 network is then worked *backwards* from it: the
canals are taken out, the valleys drowned by reservoirs are traced from maps made before
the dams, and wherever that leaves water with no way out, the older course is traced from
the sheets or, where a canal took over a river's line, the canal's line is kept to stand in
for it, so that every stretch still reaches the sea.

**One simplification is deliberate.** The drainage of the Fens and the Levels is
mostly later than 1550 and is not yet undone: those channels stand as the modern survey
draws them, and [the rebuilt landscapes](regions/) explain why that is a separate and much
larger task.

**The first release is that one cross-section, and it uses open evidence only.** A dated
series of cross-sections, the network at several dates between Domesday and 1900, is what
the name promises and is [proposed as later work](epochs), not built now. Max the restricted set's
dataset of the navigable waterways of England and Wales exists, and extending this network
into a temporal model, in due course, is the proposal.

---

## What this is

Most historical river mapping draws lines. This draws a **network**: every channel joined
to the next, every stretch carrying a modelled flow, and the whole thing routable from
any headwater to the tide. That distinction turns out to matter more than it sounds, and
[the methodology](methodology) explains why.

A network rather than a set of lines is what makes the interesting questions askable at
all. A network the water can be followed through can carry a modelled flow and a fall on
every reach, and from those the questions become *where could water be made to work* and,
later, *what could be carried, from where, at what cost*. Those are questions about
milling, settlement and industrialisation rather than about rivers, and no open dataset has
been able to put them on the same lines.

It is assembled from open sources only — the modern [Ordnance Survey](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"}
network with its names and its forms of watercourse, the [UK reservoir
inventory](https://doi.org/10.5285/f5a7d56c-cea0-4f00-b159-c3788a3b2b38){:target="_blank"}, [GB1900](https://maps.nls.uk/projects/gb1900/){:target="_blank"} volunteer transcriptions of Victorian map labels,
[OpenHistoricalMap](https://www.openhistoricalmap.org/){:target="_blank"} where an element's licence allows, public gazetteers, and
[historic sheets](https://maps.nls.uk/os/6inch-england-and-wales/){:target="_blank"} traced by hand — with **every line carrying what it rests on**.
Where the evidence runs out, the map is meant to show that it has run out.

## Why it is difficult

The modern hydrographic network of lowland England is largely an artefact of the last
four centuries. Channels have been straightened, embanked, cut anew, diverted for mills
and navigation, and in the Fens and the Humberhead Levels very largely **replaced** — the
water sent an entirely different way. Recovering the older courses means treating the
modern survey as the *least* reliable evidence in exactly the places where most has
changed.

## Where to start

| | |
|---|---|
| [Aims](aims) | what this will produce, for whom, and in what order |
| [Methodology](methodology) | how the network is built, and why the order of work is the finding |
| [Evidence](evidence) | the sources, what each can and cannot say, and their licences |
| [The rebuilt landscapes](regions/) | the Fens, the Humber, Somerset and the rest — where the modern channel is worthless, and what records survive |
| [Temporality](epochs) | the dated series proposed as later work, and how a date would be recorded |
| [The scale of the work](scale) | how much can be done in house, and where volunteers become necessary |
| [The tracer](tracer) | the tool contributors will draw with, and why it is built that way |
| [Sources](sources) | every dataset used, its licence, and the credit it requires |
| [Background](background) | the proof-of-concept that preceded this, and what it established |

## Status

**What exists is recorded with the releases**, on [the repository](https://github.com/docuracy/REWT){:target="_blank"}, and not restated here — a
page that describes the state of a thing is wrong from the first time the thing changes, and
goes on looking authoritative while it is. The shape of the plan is in [the aims](aims): the
modern survey repaired into a network water can be followed through, which makes no
historical claim at all; then the c.1550 network built from it; and only after that, if it is
taken up, a dated series.

**The same applies to every figure on these pages.** Each is of the build it was taken from
and says so; the audit published with the data is the authority. A number written into a page
drifts, and drifting while looking authoritative is this project's own recurring failure — not
one to reproduce in its documentation.

It was built from a clean sheet after a scoping exercise that established the approach and,
more usefully, [what goes wrong](background).

---

*Stephen Gadd — [University of Cambridge](https://www.cam.ac.uk/); [Faculty of History, University of Cambridge](https://www.hist.cam.ac.uk/people/dr-stephen-gadd); Technical Director, [World Historical Gazetteer (WHG)](https://whgazetteer.org/); [Institute of Historical Research, University of London](https://www.history.ac.uk/people/stephen-gadd); [Docuracy Ltd](https://docuracy.co.uk).*
