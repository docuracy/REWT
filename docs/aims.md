# Aims

## What this produces

A **routable river network for England and Wales as it stood before the canals and the
reservoirs**, labelled c.1550, with an estimate of the mean annual flow on every link. It is
derived primarily from modern water channels, and
[what that means for its accuracy](limitations) is set out on its own page.

Routable means that from any stretch you can follow the water downstream to the sea. The modern published network is not routable, and making it so was most of the work. Taking the canals out breaks it again, because a canal often carries water that a river carried before. Mending that with a traced line or a stand-in was the rest.

**A network that cannot be traversed cannot answer the questions rivers were used for.** Many are economic: what could be moved, from where, at what cost. This network carries no navigability and no dates; they could be added to it.

**A route is only half of what a river was for.** Flow times fall is power. Before steam, it ground corn, fulled cloth and drove hammers and bellows. [What the flow model could be used
for](methodology#what-the-flow-model-is-for-beyond-drawing-the-river) is set out with the method. It is a way of deciding where to look; it assesses no site.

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

**On that last point:** it is the reason the modern network is worth publishing at all. The open national product, [OS Open Rivers](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"}, has a topologically structured link-and-node network and is the base this project builds on, but Ordnance Survey's documentation says detailed analysis is *not supported* and directs such users to a licensed product. This project's measurements agree: the topology is there but the network cannot be traversed. The open datasets that *are* routable nationally are global and **derived from elevation**. [HydroRIVERS](https://www.hydrosheds.org/products/hydrorivers){:target="_blank"} is extracted from a 15-arc-second gridded surface. That is a model of where water would run, not a record of the channels that exist.

**The closed products are the other way round.** The Environment Agency's Detailed River
Network, its successor the OS MasterMap Water Network Layer, and the
[UKCEH Digital River Network](https://www.ceh.ac.uk/data/15000-watercourse-network){:target="_blank"} are all **derived from survey**, not from a terrain model: the EA network was captured from OS
MasterMap and built into a topologically correct network with automated rules and field
survey, and the UKCEH network was digitised from OS 1:50,000 mapping and then used to *define
the flow paths in* CEH's terrain model rather than being derived from it. So the gap this project fills is one of licensing. **Good routable survey-based hydrographies of England
and Wales exist. Their licences restrict re-use, derivation and publication, which is all this project does.**

**Every one of them maps the present.** So does the repaired modern network here: it is the modern survey made routable, and differs from a licensed product only in that anyone may build on it. What is new is the c.1550 network: the same rivers with the canals
and reservoirs taken out wherever the water can do without them. **As far as we know nothing else like it exists, open or closed, for modelling late medieval river flow without modern pumping, abstraction and regulation.** It is published for that reason
[while it is still imperfect](limitations#why-publish-it-like-this).

## In what order

These are kept separate, so that nothing waits for the research to finish.

| | |
|---|---|
| **The modern network** | the modern survey repaired into a working drainage network. Makes no historical claim; released already as early alpha versions. |
| **c.1550** | this network. Canals and reservoirs taken out wherever they are not needed for the water to reach the sea; some kept as stand-ins, and some lines traced by hand. 115,809 links, 93,811 km, all of them draining to the sea. Fen and Levels drainage not undone. |
| **Flow** | mean annual flow on every link of the c.1550 network, from drainage area and modern rainfall. [How, and how far to trust it](flow). |
| **Later, proposed** | a [dated series](epochs): the same network at several dates, each cross-section a separate build, released only when its evidence supports it. Not being built now. |

**Why c.1550.** It is the eve of the canals: work on the Exeter Canal, the first of the post-medieval canals
([Gadd (2019)](https://doi.org/10.1080/01440365.2019.1576348){:target="_blank"}), began in 1564, so a network labelled with an earlier date can have every canal taken out. It is a label for that state; almost no evidence from before 1565 is held. Canals
and the larger reservoirs can be identified nationally from open evidence. The great drainage schemes cannot be undone the same way: each region is its own problem, and they are [set out separately](regions/).

**A cross-section is published only when its evidence supports it.** An empty medieval map is worse than none, because it looks like a finding.

## What this is not

- **Not a claim to have found the medieval rivers.** It is mostly the modern survey with the
  later artificial channels removed, and [its limits](limitations) are part of the product.
- **Not a reconstruction of the flow of 1550.** The figures are the mean flow the land would
  yield under *modern* rainfall, with no pumping, abstraction or regulation, and no allowance
  for weirs, mills, water meadows or a different use of the land.
- **Not finished.** It is published so that it can be corrected.
