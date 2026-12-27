## An optional layer: less town, a different woodland

The flow figures above use rainfall and a standard estimate of evaporation, and nothing else about the
ground. A second set of columns asks what would change if the land were covered as it may have been before
the canals: no towns, and woodland in other places. **It is off by default.** The main flow column,
`q_mean_m3s`, is never altered; the new columns sit beside it and say so in their names.

**What it does.** For every 50 m cell it takes today's woodland and building footprints from OpenMap Local
(Open Government Licence) and changes the runoff in two ways. Woodland loses more water to evaporation, so
a cell that is more wooded than today runs off less (50 mm a year for each whole cell of extra woodland, with
a range of 0 to 150 shown in two further columns). Built-up ground sheds water that trees and fields would
hold, so taking the towns away lowers runoff (impervious ground is taken to be 2.5 times the building
footprint, and to lose 0.7 of the cell's evaporation to runoff). The changes are added up the network in the
same way as the rain.

**What the result looks like.** Over England and Wales it lowers mean annual flow by about 3% (2.5% to 3.4%
across the woodland range). It matters most where towns are: about 11% on the Thames and 21% on the Lea, and
much less in the wooded, rural basins of the Medway, Arun and Wey (3 to 7%). These are the effects of the
assumptions, not measurements. They are not calibrated to any gauge, and the urban term is the more
generous of the two guesses.

**Where c.1550 woodland comes from: it does not.** Nothing held says how much of England and Wales was wooded
then, or where. The layer therefore takes a national share as a stated assumption (9% of the ground, a
figure of the order of 8 to 10% from the literature, against about 11% today) and places it by two
clues: where woodland is today, and a place-name rank. The rank follows Oliver Rackham's method: the share of
place-names that speak of woods or clearings (wood, holt, -ley, -hurst, coed and the like) among all the
names, smoothed over 6 km, on the GB1900 transcription of the Ordnance Survey six-inch maps (CC0). It can say
that the Weald and the Chilterns are more wooded than the Fens. It cannot say how much wood there was, and the
names are read from maps of c.1900. It also over-reads upland country where *-ley* and *-royd* names mean
clearings in moorland edge, so some Pennine ground ranks high. Changing the national share moves every
figure; the rest of the model does not depend on it.

**Not checked.** The usual test for such a rank is against the ancient-woodland inventories, which this project
does not hold, so no agreement figure is claimed for it. Neither the woodland nor the urban effect has been
compared with flows from before or after the changes. Mean annual flow is the least affected quantity: floods
and summer low flows would change more, and are not modelled.
