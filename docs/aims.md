# Aims

## What this produces

A **routable river network for England and Wales as it stood before the canals and the
reservoirs**, labelled c.1550, with an estimate of the mean annual flow on every link. It is
derived primarily from modern water channels, and
[what that means for its accuracy](limitations) is set out on its own page.

Routable means what it says: from any stretch you can follow the water downstream and reach
the sea. That is not true of the modern published network, and making it true was most of the
work. Taking the canals out breaks it again, because a canal often carries water that a river
carried before it. Mending that, with a traced line or with a stand-in, was the rest.

**A network that cannot be traversed cannot answer the questions rivers were used for.** Many
of those are economic: what could be moved, from where, and at what cost. This network carries
no navigability, and no dates. It is a base to which they could be added.

**A route is only half of what a river was for.** Flow times fall is power, and before steam
that is what a river did for the place beside it: grinding corn, fulling cloth, driving
hammers and bellows. [What the flow model could be used
for](methodology#what-the-flow-model-is-for-beyond-drawing-the-river) is set out with the
method. It is a way of deciding where to look, not an assessment of any site.

## Who it is for

- **Landscape and economic historians**, for whom river access is a variable that has
  never had a usable national dataset behind it.
- **Archaeologists and local historians**, who need to know where a river ran before it
  was canalised or drowned.
- **Historians of industry, technology and population**, for whom water power potential on
  a pre-industrial network is a way into milling capacity, settlement and
  industrialisation.
- **Anyone needing a routable hydrography of England and Wales**, historical interest or
  not. The repaired modern network is useful on its own terms, and we know of nothing open
  that does the job.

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
anyone may build on it. What is new is the c.1550 network: the same rivers with the canals
and reservoirs taken out wherever the water can do without them. **As far as we know there is
nothing else like it, open or closed, for modelling late medieval river flow without the
pumping, abstraction and regulation of the present.** That is the reason for publishing it
[while it is still imperfect](limitations#why-publish-it-like-this).

## In what order

These are kept separate, and confusing them would mean publishing nothing until the
research is finished — which is to say never.

| | |
|---|---|
| **The modern network** | the modern survey repaired into a working drainage network. Makes no historical claim; released already as early alpha versions. |
| **c.1550** | this network. Canals and reservoirs taken out wherever they are not needed for the water to reach the sea; some kept as stand-ins, and some lines traced by hand. 115,336 links, 94,779 km, all of them draining to the sea. Fen and Levels drainage not undone. |
| **Flow** | mean annual flow on every link of the c.1550 network, from drainage area and modern rainfall. [How, and how far to trust it](flow). |
| **Later, proposed** | a [dated series](epochs): the same network at several dates, each cross-section a separate build, released only when its evidence supports it. Not being built now. |

**Why c.1550.** It is the eve of the canals: work on the Exeter Canal, the first of them,
began in 1564, so a network labelled with an earlier date can have every canal taken out. It
is a label for that state of things: almost no evidence from before 1565 is held. Canals
and the larger reservoirs can be identified nationally from open evidence. The great
drainage schemes cannot be undone the same way — each region is its own problem — and
[are set out separately](regions/).

**A cross-section is published when its evidence supports it and not before.** An empty
medieval map is worse than no medieval map, because it looks like a finding.

## Publication

**A paper is intended to announce the c.1550 network.** Venue and collaborators are not yet
decided, and this page will name them when they are.

**And it is meant to bring people in.** [The scale of the work](scale) sets out which strands
can be finished in house and which cannot, and the ones that cannot — the mill channels, and
the regional documentary research — need people who already know a region or a record class
and will be faster at it by an order of magnitude than anyone learning it. Contribution is
wanted at both ends of that range: a reader who can correct one stretch of river matters as
much as a collaborator who can take on a county.

## What this is not

- **Not a claim to have found the medieval rivers.** It is mostly the modern survey with the
  later artificial channels removed, and [its limits](limitations) are part of the product.
- **Not a reconstruction of the flow of 1550.** The figures are the mean flow the land would
  yield under *modern* rainfall, with no pumping, abstraction or regulation, and no allowance
  for weirs, mills, water meadows or a different use of the land.
- **Not finished.** It is published so that it can be corrected.
