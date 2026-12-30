# Background

## The proof of concept

REWT follows a scoping exercise carried out in 2026 under the name **Premodern Rivers**. It
produced a working reconstruction, two datasets and a map.

It began as a commission of three or four days. Justin Colson ([Institute of Historical Research](https://www.history.ac.uk/){:target="_blank"})
wanted a GIS of rivers for a Domesday mapping project. The obvious way to build it was to take
[Oksanen's routes](evidence#before-1348) and splice them into the modern
[OS Open Rivers](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"} network.

It grew because of a cartographic decision. A national river map is enormous and unreadable
unless the smallest streams are dropped, and uninformative unless each line is drawn at a
width that means something. Flow therefore had to be computed, to clip the low-flow channels
and to give every line a width. That in turn needs a network the water can move through, and
the modern survey is not one: water cannot be followed from every stretch to the sea. A flow
model over a network the water cannot leave gives confident numbers about nothing.

So the three or four days became the finding that
[sets the order of everything since](methodology#the-finding-that-sets-the-order): repair the
modern network first.

The splice was dropped for a different reason. Where Oksanen's courses are derived from parish
boundaries they lie a median 236 m from the modern channel, so merging them would have
reconciled two orders of accuracy silently at every junction. The project therefore
[does not do what it was first asked to do](methodology#oksanens-courses-and-what-lies-behind-them).

The scoping work is not public. The regional source surveys it produced have been rewritten
for this project and are [the rebuilt landscapes](regions/).

## What it established

**The thing is buildable.** A national network can be assembled from open sources, modelled,
and published as a map that readers can interrogate.

**The modern survey is the problem.** Defect after defect proved to be a fault in the
network's topology, not historical uncertainty: rivers ending inland, whole basins draining
into nodes with no outflow, thousands of kilometres unreachable from the sea. None showed in
the national totals. All were obvious on the map.

**A plausible number is the dangerous kind.** A flow model reports a confident figure over a
network the water cannot leave, and nothing in the summary statistics says so.

**Corrections should arrive as records.** A tool was built so that a reader can click the
wrong line and say what is wrong with it, and the correction then carries identifiers instead
of a description of a place. It repeatedly found in minutes what analysis had missed for days.

## What carries over

The approach carries over, with some hand-made judgements and source declarations. The tools
for tracing and correction were rebuilt, not copied.

The pipeline's assumptions about the order of work do not. The scoping exercise grew twenty-three
stages whose sequence mattered and was largely undocumented, and several overwrote each
other. REWT therefore starts afresh instead of forking it, and makes reproducibility the first
phase of work.

## Naming

The earlier work is cited as *Premodern Rivers*; its releases keep their identifiers and
remain valid. REWT names what follows. The *Temporally* in it states an aim, a series of dated
networks, which is [proposed as later work](epochs) and has not been built.
