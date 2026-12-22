# Aims

## What this produces

A **routable river network for England and Wales as it stood about 1550**, before the
canals and the reservoirs, openly licensed, with the evidence for every line carried with
it.

Routable means what it says: from any stretch you can follow the water downstream and
reach the sea. That is not true of the modern published network, and making it true is
most of the work. It is no more true once the canals are taken out, because a canal often
carried water that a river had carried before it, and finding the older course is the
rest of the work.

**The name is a pun on *route*, and it is meant seriously.** A river network that cannot be
traversed cannot answer the questions rivers were used for, and those questions are largely
economic: what could be moved, from where, and at what cost. River improvement in the late
seventeenth century was undertaken above all to get **coal** to towns where hauling it
overland made it ruinously dear. So where a river ran, and when it could be worked, is an
input to the history of commerce and industrialisation, and not only to the history of
landscape. Navigability is a property of a *route*, and a network that can be routed is the
precondition for carrying it. Carrying it, dated, is [later work](epochs).

**And a route is only half of what a river was for.** A network the water can be followed
through can carry a modelled flow and a fall on every reach, and flow times fall is
**power**. Before steam that is what a river did for the place beside it: grinding corn,
fulling cloth, driving hammers, bellows, saws and eventually machinery. [What that model is
and is not](methodology#what-the-flow-model-is-for-beyond-drawing-the-river) is set out with
the method: it is a screening surface rather than a site assessment, and its most useful
output is where it *disagrees* with the mills that were actually built.

## Who it is for

- **Landscape and economic historians**, for whom river access is a variable that has
  never had a usable national dataset behind it.
- **Archaeologists and local historians**, who need to know where a river ran before it
  was canalised or drowned.
- **Historians of industry, technology and population**, for whom water power potential on
  a pre-industrial network is a way into milling capacity, settlement and
  industrialisation.
- **Anyone needing a routable hydrography of England and Wales**, historical interest or
  not. The repaired modern network is useful on its own terms, and there is currently
  nothing open that does the job.

**On that last point, because it is the reason the modern network is worth publishing at
all.** The open national product, [OS Open Rivers](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"}, ships a topologically structured
link-and-node network and is the base this project builds on — but Ordnance Survey's own
documentation says detailed analysis is *not supported* in it and directs anyone wanting that
to a licensed product. This project's measurements agree: the topology is there and the
traversability is not. The open datasets that *are* routable at national scale are global and
**derived from elevation** — [HydroRIVERS](https://www.hydrosheds.org/products/hydrorivers){:target="_blank"} is extracted from a 15-arc-second gridded
surface — which is a hydrological model of where water would run, not a record of the
channels that are there.

**The closed products are the other way round.** The Environment Agency's Detailed River
Network, its successor the OS MasterMap Water Network Layer, and the
[UKCEH Digital River Network](https://www.ceh.ac.uk/data/15000-watercourse-network){:target="_blank"} are all **derived from survey**, not from a terrain model: the EA network was captured from OS
MasterMap and built into a topologically correct network with automated rules and field
survey, and the UKCEH network was digitised from OS 1:50,000 mapping and then used to *define
the flow paths in* CEH's terrain model rather than being derived from it. So the gap this
project fills is not methodological. **Good routable survey-based hydrographies of England
and Wales exist. What their licences restrict is re-use, derivation and publication — which
is the whole of what this project does.**

**And every one of them is a map of the present.** So is the repaired modern network here:
the modern survey made routable, offering nothing a licensed product does not except that
anyone may build on it. What is new is the c.1550 network — the same rivers with the canals
and reservoirs taken out and the courses they displaced put back. **A snapshot of the
present is a thing you can already buy. A routable network of the past is not.**

## In what order

These are kept separate, and confusing them would mean publishing nothing until the
research is finished — which is to say never.

| | |
|---|---|
| **The modern network** | the modern survey repaired into a working drainage network. Makes no historical claim; released already as early alpha versions. |
| **c.1550** | the first historical release. Canals and reservoirs taken out; the courses they displaced traced from maps made before them, or the canal's line kept to stand in where it took over a river's bed. Open evidence only. Fen and Levels drainage not yet undone. |
| **Later, proposed** | a [dated series](epochs): the same network at several dates, each cross-section a separate build, released only when its evidence supports it. Not being built now. |

**Why c.1550.** It is the eve of the canals: work on the Exeter Canal, the first of them,
began in 1564, so a network drawn before that date can have every canal taken out. Canals
and reservoirs can be identified and removed nationally from open evidence. The great
drainage schemes cannot be undone the same way — each region is its own problem — and
[are set out separately](regions/).

**A cross-section is published when its evidence supports it and not before.** An empty
medieval map is worse than no medieval map, because it looks like a finding.

## Publication

**A paper will announce the c.1550 network**, once it is connected and reviewed. Venue
and collaborators are not yet decided, and this page will name them when they are rather
than before.

**And it is meant to bring people in.** [The scale of the work](scale) sets out which strands
can be finished in house and which cannot, and the ones that cannot — the mill channels, and
the regional documentary research — need people who already know a region or a record class
and will be faster at it by an order of magnitude than anyone learning it. Contribution is
wanted at both ends of that range: a reader who can correct one stretch of river matters as
much as a collaborator who can take on a county, and [the tooling](scale#designing-for-contribution)
is built so that either arrives attached to a specific line rather than as a remark about a
map.

## What this is not

- **Not a claim to have found the medieval rivers.** It is a reconstruction with its
  uncertainty attached, and the uncertainty is part of the product.
- **Not a flow reconstruction.** Where flow is modelled, it is a relative index of channel
  capacity under a *modern* rainfall baseline, and is published as one.
- **Not finished, and not intended to be.** The design assumes correction: readers can
  report an error against the specific line that is wrong, and later releases are meant
  to be fed by them.
