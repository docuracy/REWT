# Caveats and limitations

**Read this before using the network.** The c.1550 network is published in an imperfect state, on purpose. This page says what it is, what is wrong with it, what it leaves out and why it is published.

## What it is

**A topological network of England and Wales, derived primarily from modern water channels.**
The channels are those of [OS Open Rivers](https://www.ordnancesurvey.co.uk/products/os-open-rivers){:target="_blank"}, the current Ordnance Survey product.
Canals, other artificial channels and reservoirs have been taken out wherever they are not
needed for the network to work. Here *work* means that water in every stretch can be followed downstream to the sea.

Three kinds of line in it are not the modern survey's rivers:

- **Stand-ins.** Some artificial channels are kept because the water has no other way out
  without them. Each stands in for a lost channel whose course is not known.
- **Hand-traced lines**, drawn from historic maps to carry the water where the survey's channels could not.
- **Joins**: short links added where the survey leaves a gap in what is one watercourse.

The hand-traced lines are released under CC BY-NC 4.0, which forbids commercial use; the rest of the network carries the open licences of its sources, and each link records which it is.

## "c.1550" is a label, not a date

It means *before the canals and the reservoirs*. Work on the Exeter Canal, the first of the
post-medieval canals ([Gadd (2019)](https://doi.org/10.1080/01440365.2019.1576348){:target="_blank"}), began in 1564, so the label names the state of things just before that.

**It is not a dated reconstruction.** Almost no evidence from before 1565 is held. The
network rests on a modern survey, on nineteenth-century maps and on judgements about which
channels are artificial. Nothing in it shows that a given channel was there in 1550 or rests on Domesday Book or any other medieval record. A river that moved
between 1550 and the modern survey is, unless someone noticed, drawn where it runs now.

## What the network gets wrong or leaves out

- **The Fens and the Levels were drained after 1550.** The modern drains there have been taken
  out by hand and old courses traced in their place, so the network is treated like any other
  land. Links still named as a drain, sewer or dyke, the great Fen cuts and the low Gwent
  Levels are marked `managed` and given low confidence. Where the old courses are not known the
  network is thinner than the land was wet. [The rebuilt landscapes](regions/) says what
  undoing them would take.
- **Weirs, mills and bridges are not modelled.** Nothing represents water held back, ponded or
  diverted by them, and nothing marks where they obstruct boats. The plan is to show them on
  the map, from a separate dataset of medieval features, following the completion of another
  project currently under way.
- **Water meadows are not modelled**, nor any other deliberate flooding or irrigation.
- **Not every reservoir has been considered.** Those examined came from a national inventory
  of the larger ones. Smaller reservoirs, and those finished before the first six-inch
  survey, may remain as the modern map draws them.
- **Some directions are assigned, not surveyed.** Traced lines, joins and level canals
  carry no direction of their own, so they were given the one that lets the water drain by the
  shortest channel to the sea. A few directions are taken from documents (`ruled`): the Don
  below Stainforth follows White's *History, Gazetteer and Directory of the West Riding of
  Yorkshire* (1837). Where a river divides, equal shares are a placeholder, and a hand-traced
  side branch gets a tenth of an equal share.
- **Some surveyed directions are reversed.** 299 links (151 km) run against the direction
  Ordnance Survey gives, because the water could not otherwise reach the sea or would have
  gone round in a loop. Each is flagged, with the reason.
- **Some links run uphill.** On 588 links (487 km) the downstream end is more than 2 m higher
  than the upstream end, by the heights held. Some of these are errors in the heights and
  some may be errors in the direction. The rise is recorded on the link.

## What the flow figures are, and are not

[The flow model](flow) explains each column. The limits are these.

- **They are mean annual flows**, computed from the area draining to a link and the rain that
  falls on it, less an estimate of evaporation. They say nothing about floods, droughts or
  seasons.
- **The rainfall is modern**: the 1961–1990 mean from the Met Office's HadUK-Grid. It is not
  the climate of c.1550.
- **Land use is not modelled.** No change in woodland, farming or towns is allowed for.
- **There is no abstraction, pumping or regulation**, by design. This is the flow the land
  would yield if none of them happened.
- **Where a channel divides, the water is split equally.** There are 446 such places. The equal split is a placeholder, and every link below one is flagged.
- **Tidal links carry fresh water only.** The model assumes permanent low water at every
  outlet: no tide comes in, and nothing backs up. An allowance for the tide could be added
  later.
- **Water that drains through Scotland should be ignored.** 584 links (501 km), including the
  Till and the Tweed, reach the sea by way of Scotland. They are flagged as excluded.
- **Some land drains past the network.** 3.7% of England and Wales (5,535 km²) reaches the sea
  beside no mapped channel, so its water is in no link.

## How well it agrees with modern gauges

River gauges of the National River Flow Archive measure today's abstracted, regulated and
altered rivers, which are not the rivers modelled here. They are used only to see whether
the figures are plausible. **Nothing has been calibrated to them.**

| check | result |
|---|---|
| Gauges with a catchment of 100 km² or more | 830 |
| of which within 400 m of a link that could be compared | 408 |
| Drainage area within 5% of the gauge's, taking the nearest link | **57%** |
| Drainage area within 20%, taking the nearest link | **61%** |
| Gauges with no recorded influence on their flow, used to compare flow | 27 |
| Modelled flow ÷ gauged flow, median of the 27 | **0.91** |
| Modelled flow within a factor of 1.5 of the gauged, of the 27 | 85% |
| Typical error in flow (median absolute log error) | 0.19 |
| The same error with the rainfall shuffled at random between links | 0.41 to 0.54 |

**The area result is poor.** At about two gauges in five the nearest link does not have the gauge's drainage area. Some of that is matching, since the nearest link can be a side channel; some may be the network. The two have not been separated.

**The flow result is encouraging but small.** It rests on 27 gauges, with the link chosen from those nearby as the closest in drainage area. It shows that the rainfall and evaporation estimates are reasonable where the basin is right. It does not show that the basin is right everywhere.

## The coast and the sea have moved

The network is drawn on the modern coast. Since about 1550 the sea has risen against the land along most of it, unevenly, because the land itself is moving. Britain is still recovering from the weight of the
last ice sheets: Scotland and the north-west of England are rising, and the south and east are sinking by
half a millimetre to a millimetre a year. Added to a rise in the sea of about 0.2 m, nearly all since 1900,
that puts high water in c.1550 about 0.45 m lower than today from the Humber round to Kent, 0.35 to 0.4 m
lower along the south coast and the Bristol Channel, 0.2 m lower on the Mersey and the Tyne, and slightly
*higher* than today in Morecambe Bay and Cumbria, where the land has outpaced the sea. The figures come from
tide gauges and dated shoreline deposits and are likely to be right within about 0.15 m; the
[tidal layer](flow) gives them link by link and says where they come from. They are changes in the sea against the land only. The sinking of drained marsh and fen and the higher tides made by embanking and dredging in some estuaries are not included, and can be larger locally.

Coasts have also retreated, most notably Holderness and parts of East Anglia, where whole settlements have
been lost. Estuaries, the Wash, the Humber, the Thames and the Severn levels were embanked and reclaimed,
which changed where the tide reached and how much water it moved. None of this is modelled in the network.
Mouths, tidal limits and the lengths of tidal reaches are today's, and a modern outlet may stand where there
was once dry land, or the reverse.

It matters for mills. A tide mill works on the head of water between its pond and the tide, and that head
moved with the sea level, as did the point up a river where the tide stopped. The [tidal layer](flow) says
how much water moved in a tidal reach, to an order of magnitude; it does not say whether any mill could run.

## Why publish it like this

**As far as we know, nothing like it exists**, under an open licence or a closed one: a
network for modelling how the rivers of late medieval England and Wales would have flowed
without pumping, abstraction and the rest of the modern management of water. Good networks of
the present exist, but they describe the present.

**An open, connected, documented network can be improved by other people.** One held back until the Fens are undone and every mill is placed would never be published. This one is released with its faults listed and, where possible, flagged on the links, so that users can leave out what they do not trust.

It suits national and regional questions and correction. It cannot settle where a particular river ran in a particular year.
