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

**What the result looks like.** Over England and Wales it lowers mean annual flow by about 3%. It matters
most where towns are: about 11% on the Thames and 21% on the Lea, and less in the wooded, rural basins of the
Medway, Arun and Wey (3 to 7%). These are the effects of the assumptions, not measurements. They are not
calibrated to any gauge, and the urban term is the more generous of the two guesses.

### The woodland assumption, stated plainly

Nobody measured the woodland of England and Wales in 1550. The layer needs two things it cannot look up:
how much woodland there was, and where it stood. Each is an assumption, and this is the reasoning.

**How much: 8% of the ground, with 6% and 10% as a low and a high case.** Today's figure, measured the same
way, is about 11%. The 8% comes from four estimates, none of them for 1550 itself:

| Date | Share of the ground | Whose figure |
|---|---|---|
| 1086 | about 15% of England | Domesday Book, as read by Oliver Rackham and repeated in the Forestry Commission's statistics |
| c.1350 | about 10% of England, or about 6% | the Forestry Commission's table gives 10%; a 1998 summary by Rackham is reported as giving 6% |
| 17th century | about 8% of England | the Forestry Commission's table |
| 1688 | 7.7% of England and Wales | Gregory King: 3 million acres of "woods and coppices" in 39 million, with a further 3 million of forests and parks, only partly wooded |
| 1905 | 5.2% of England, 4.2% of Wales | the first woodland census |

The two estimates before 1550 disagree, and the two after it agree at about 8%. So the central case is 8%,
and the low and high cases are the two readings of c.1350. An earlier version of this layer used 9%. That
is inside the range, but it leaned on the higher reading alone.

Writers of the time thought wood was running short. Parliament legislated to preserve woods in 1543 and to
keep ironworks from timber in 1559, and William Harrison complained of the loss in 1577. These tell us that
people were worried, and that woods near ironworks, towns and navigable water were under pressure. They do
not give an area, and an ironworks that coppiced its woods had a reason to keep them.

**Where: three steps, from the firmest to the weakest.**

1. *Ancient woodland was there.* Natural England and Natural Resources Wales each publish an inventory of
   ancient woodland: ground believed to have been wooded continuously since 1600. Ground wooded ever since
   1600 was almost certainly wooded fifty years earlier. This is 3.0% of England and Wales, and the layer
   keeps all of it, whatever grows there now.
2. *The rest has been lost, and is placed by two clues.* To reach 8% a further 5% of the ground has to be
   wooded, on land that is not woodland of that age now. The layer puts it where the place-names speak of
   wood and where ancient woods survive nearby, on the reasoning that lost woods stood in the same
   countrysides as the ones that remain. Half the weight goes to each clue. This step is a guess at a
   pattern. It cannot say that any one field was a wood.
3. *Today's other woodland is not counted as evidence.* Woodland that is not in an inventory grew up or was
   planted after 1600, or cannot be shown otherwise, and the largest blocks are twentieth-century conifer
   plantations on moor and heath. An earlier version let today's woodland steer half the placing, which put
   1550 woodland on Kielder Forest. It now steers none of it.

The place-name clue follows Oliver Rackham's method: the share of place-names that speak of woods or
clearings (wood, holt, -ley, -hurst, coed and the like) among all the names, smoothed over 6 km, on the
GB1900 transcription of the Ordnance Survey six-inch maps (CC0). It can say that the Weald and the Chilterns
are more wooded than the Fens. It cannot say how much wood there was, and it over-reads upland country where
*-ley* and *-royd* names mean clearings at the moorland edge.

**How well the names agree with the surviving woods.** Now that the inventories are held, this can be
measured. Across England and Wales, 74% of ancient woodland lies on the half of the land that the names rank
higher. The rank correlation is 0.52 between 10 km blocks and 0.26 between 500 m cells: the names find the
wooded districts but not the woods. The agreement also flatters the names, because the six-inch maps label
the woods themselves, so a wood standing in 1900 raises the rank where it stands.

**What changing the assumption does.** Very little to the national figure: the fall in mean flow is 2.8% at
6% woodland and 3.3% at 10%, against 3.0% at 8%, because the urban term is the larger one. The columns
`q_mean_landcover_wood_low_m3s` and `q_mean_landcover_wood_high_m3s` carry the two cases for every link.
Locally it matters more, and the *where* matters more than the *how much*. The Tyne's catchment is 20%
woodland today and under 6% in the scenario, because Kielder was moor. The Medway's goes from 19% to 24%.

**What would change it.** Three kinds of evidence would improve the placing, and none is used yet. The
woodland entries of Domesday Book, vill by vill, are published by Open Domesday, but the underlying data
carries a non-commercial share-alike licence, which this project does not mix with its own; they also
describe 1086, not 1550. The revised English inventory adds woods under two hectares, county by county, and
is not yet complete. County maps and estate surveys of the sixteenth and seventeenth centuries show woods
directly, but have not been gathered into a dataset anyone can use.

**What cannot be known from here.** How much of Wales was wooded before 1905: every early figure above is
for England, or for England and Wales together. Where the lost woods stood, wood by wood. How much of a
forest or park was trees and how much was open ground. Whether a wood was coppice or tall
trees, which use water differently. In Scotland no inventory is held, so the few Scottish
headwaters that drain into England keep today's woodland.

**Not checked.** Neither the woodland nor the urban effect has been compared with flows from before or after
the changes. Mean annual flow is the least affected quantity: floods and summer low flows would change more,
and are not modelled.

Using place names to estimate lost woodland is not new. Richard Blome, in *Britannia* (1673), wrote of Suffolk that its eastern parts, for five or six miles inland, were "generally heathy, sandy, full of little hills and springs, and very bleak, though heretofore it should seem to have been far more woody, as appears by the old Saxon names given to the Towns and places thereabouts", and he lists Holton, Walderswick, Hasilwood, Woodhall, Walton, Holt, Wald and Wowld, "being the same which wood in Saxon or old English". (Transcribed in the project's `markets` repository.) The land-cover layer here uses the same kind of evidence: it ranks areas by how wooded their names suggest they once were.

Sources for the figures: Forest Research, *Forestry Statistics 2021*, table 1.2; O. Rackham, "Trees and woodland in a cultural landscape: the history of woods in England" (1998), doi:10.1007/978-94-011-5324-9_14; Gregory King's estimate of 1688, as printed in W. H. R. Curtler, *A Short History of English Agriculture* (1909); Natural England, Ancient Woodland Inventory; Natural Resources Wales, Ancient Woodland Inventory 2021 (both under the Open Government Licence).
