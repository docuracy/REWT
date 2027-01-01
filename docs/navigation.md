# Navigation

**Two things on one page: what makes a river navigable, and a notional route for sailing round the coast.** The first is an estimate for inland water, made from the network's own flows and falls and checked against what documents survive. The second is the sea half of a network whose other half is the [modern drainage](methodology), so that *port to port* is computable: down one river, along the coast and up another. Neither is a dated claim. The c.1550 network itself carries no navigability.

## Rivers: what navigable ones have in common

[Oksanen's heads of navigation](evidence#before-1348) (249 points) can be set against the network to ask what the rivers they mark have in common. 237 of the 249 fall within 500 m of a link. Taking the 125 non-tidal heads on directly evidenced courses, the head of navigation typically lies where:

- the catchment is about **195 km²** (the middle half runs from 52 to 925 km²), with a mean annual flow near **1.5 m³/s**;
- the **fall downstream** is about **0.4 m per km** over the next ten kilometres, against 3.5 m per km for the median non-tidal link and 1.2 m per km for links draining 50 km² or more;
- the distance to the tide matters little.

A logistic regression over the 34,077 links draining 5 km² or more, with navigated courses as the positive class, gives the same picture. Catchment area counts for navigability, fall counts against it, and distance to the tide adds almost nothing. Scored on rivers held out of the fit, it separates navigated from unnavigated links with an AUC of **0.97**. That figure is flattering: it mostly says that big, slow rivers were navigated and small, fast ones were not. The model does not know about weirs, mills, shoals or politics, and it is trained on a record of where navigation was *noticed*, not on where it happened.

The same model can be turned round to list reaches that look like navigated rivers but carry no evidence in Oksanen. There are 778 such links (1,127 km) on 37 rivers with at least 8 km of candidate reach. For 26 of those reaches a search was made for documentary evidence before 1550, ignoring weirs and bridges. It was a web search and not an archive search, so *none found* means only that.

| Reach | What was found |
| --- | --- |
| Great Ouse, Huntingdon to St Ives | Complaints of 1287 and 1370 that boats and ships could no longer pass, quoted on a secondary page whose sources are not given. Nothing above Huntingdon. |
| Derbyshire Derwent, Trent to Derby | A charter of 1204 said to grant navigation rights (the text found does not say the river was navigable), and a grant of 1378 to build a boat that has been criticised as evidence. Mills at Borrowash from 1268 are said to have ended it by about 1350. Contested. |
| Ure, Boroughbridge downward | Lead moved "by land and water" from Boroughbridge to York in 1365, on a local-history page that does not name the river. Nothing from Ripon. |
| Welland, Stamford to Spalding | A county record asserts that it was navigable to Stamford in the Middle Ages, with no date. The Act of 1571 says mills had stopped it. |
| Nene, Peterborough to Wansford | Wine sent from Peterborough to Cambridge by water in 1258, which shows only that Peterborough was on a water route. |
| Yorkshire Derwent, to Sutton | A commission of 1462 to mend the river from the Ouse to Sutton, from which navigability is inferred. |
| Mole, Leatherhead to the Thames | A manor said to have bought a boat of about 16 m in the late thirteenth century, from a Wikipedia footnote that has not been traced. |
| Teifi, Cardigan; Tywi, Carmarthen; Great Eau, Saltfleet | Medieval harbours at the mouths. Nothing found upstream. |
| Hampshire Avon, Salisbury to Christchurch | A commission of 1535 to clear weirs, whose purpose is inferred; an order of 1592 refers to boats. |
| Rye, Irwell, Thame, Medway above Maidstone | A single undated or generic statement each, none a dated record. |
| Soar, Nidd, Wey, Loddon, Dove, Till, Eden, Waveney, Stour (Suffolk), Tees above Yarm, Avon (Warwickshire), Mersey, Weaver | Nothing found before 1550. Several have an Act or a patent of the seventeenth or eighteenth century. |

**What to make of it.** The rivers that fit the profile and have no record are mostly rivers whose navigation was first improved by Act of Parliament in 1630 to 1730, which is a late date and not evidence that they could not carry a boat earlier. The profile finds the plausible reaches; it cannot say that they were used. The reaches with weak leads (the Ouse above Huntingdon, the Nene, the Welland, the Derwent) are the ones worth taking to the Patent and Close Rolls.


## The coast: a notional sailing route

**The coast is treated as a network of deep channels between river mouths, inside an outer bound that keeps land in sight.** It is the sea half of a network whose other half is the [modern drainage](methodology). It exists so that *port to port* is computable: down one river, along the coast and up another. It is drawn on the [map]({{ '/viewer/' | relative_url }}) under *Navigable waterways*, together with the river stretches that Oksanen records as navigable before 1348, so that river and coastal connections can be followed from the head of navigation to the outer bound. The river stretches are our own links that lie along his courses (solid where his evidence is direct, dashed where it is indirect), and not his lines. Sea channels and rivers are drawn in one colour and one width.

**It makes no historical claim.** It is geometry, depth and what can be seen from where. Hulls, seasons, weights and dates are [deferred](epochs), and nothing here requires knowing when. It is not a route that any vessel followed.

### The sailing zone

**The zone is the sea from which a sailor could see land, where the water is also deep enough to sail in.**

*How far can land be seen?* The Earth is round, so the sea hides the foot of a faraway hill and leaves only its top showing. Two things decide how far away land can be seen. The first is how high the lookout stands, because a lookout up a mast sees farther round the curve than one on deck. The second is how high the land is, because a tall hill sticks up farther above the curve than a flat shore. Add the two distances together and you have the farthest the land can be seen from.

Some examples, for a lookout 10 m up a mast (which sees to a horizon about {{ site.data.routing.horizon.observer_term_km }} km away):

- a low shore 5 m high can be seen from about 20 km;
- a hill 100 m high can be seen from about 50 km;
- a mountain 1,000 m high can be seen from about 130 km.

The sums use the usual formula for the distance to the horizon, {{ site.data.routing.horizon.constant_km_per_sqrt_m }} × √(height in metres) kilometres. That figure already allows for light bending a little round the curve, which makes things visible about 6% farther than plain geometry says. A lookout on deck, 2 m up, would see about {{ site.data.routing.horizon.deck_sees_less_km }} km less, so the choice of a masthead lookout is the one assumption on this page that starts to describe a ship.

*Drawing the zone.* Round every 500 m square of land we draw a circle. The circle is as wide as the land in that square can be seen from, so high ground gets a big circle and low ground a small one. Where the circles cover the sea, a ship could see land. Joined together, they make the zone. Each square is treated at its own height. An earlier version grouped heights into bands and gave every square in a band the range of the lowest, which understated how far some land could be seen, by up to about a third. The calculation is now exact, and a test checks it against drawing every circle one by one.

*What it leaves out.* If a nearer hill hides a farther one, the nearer hill is itself in sight, so hiding never removes a place from the zone, and the calculation doesn't need to deal with it. Fog, rain, haze and night do matter, and are ignored: this is where land could be seen in good weather and daylight.

*Deep enough.* Water counts only if it is at least `sea.clearance_m` deep (2 m below the lowest tide, read from the EMODnet sea-floor survey). That is a margin against errors in the survey. It is not the depth a ship needs, because a ship's depth needs a date.

There is no blind sailing. The zone's outer edge is the limit of sight of Britain's own land, and a crossing out of sight of land is not a passage this network can make, whoever in fact made it. The edge is drawn as a dashed line on the map, a single loop round Britain about 3,250 km long. It is best read as the **outer bound of the zone** and not as a track. Ireland and France are not used to keep the route in sight.

### The channels

**Inside the zone, each river mouth is joined to the sea by the cheapest path, and paths that can share a channel do.** A cell costs its length, more in shallow water (the cost is the ratio of a 50 m reference depth to the depth, up to ten times) and more near land. Paths are found together: after each pass, cells already used by many mouths become cheaper, and the paths are found again. This drives neighbouring mouths to share trunks, which is what a chart of deep channels looks like.

The resolution is 100 m in open water and 10 m inside tidal water, because most British river mouths are estuaries narrower than a coarse grid. The tidal-water polygons come from OS Open Map Local (OGL v3), and where they are cut by bridges, gaps of up to 40 m are closed.

In the national run:

- **All 892 outlets are accounted for.** 426 lie on water, 423 are within 100 m of it, 43 had to be joined across land and are drawn as dotted *snap* lines, and none is left unattached.
- **The independent paths summed to 30,540 km.** One shared tree is 6,225 km. The channel layer is 1,562 lines and 6,187 km, of which 131 are trunks carrying nine or more mouths, and the largest carries 76.
- **81% of the channel length is in water at least 2 m deep.**
- **No channel crosses land** by the script's own test. An independent test against the raw polygons found 5.2 km in 91 lines over ground that the bridge-gap closing treated as water, the worst 369 m.

**Where it is still wrong.** The 43 snap lines are 36 km in all, of which 33 km is over land: the longest, 14 km, crosses Holderness from the Hull. The outer bound makes an out-and-back spur into the Wash, where it meets its start cell. Open-water legs are straight and run at 45° angles, because the grid has not been smoothed. The discount that makes paths share is a chosen number, and the shape of the network depends on it. The tidal polygons are modern, so reclaimed estuaries such as the Wash, the Humber and the Somerset Levels differ from c.1550.

### Journey times

**Each segment is intended to carry a journey time.** [eRutter](https://docuracy.github.io/Historical_Sea_Routing/){:target="_blank"} gives times for historical passages, and its data is to be attached to segments of this network as metadata. That has not been done, and nothing here computes duration.

An earlier calibration used two passages from eRutter, London to Skagen and Falmouth to Bordeaux, each about a week's sailing in July. They agreed to 6% on a surface where land must stay in sight and 48% on one that allowed blind sailing. That is consistent with the sight rule and is not evidence for it, because eRutter says of itself that it is approximate, and two soft figures agreeing tests little.

### What is not published here

**No percentage of "sea that can see land".** Such a figure moves with the extent of the model, the resolution of its grid and the height of its observer with no change in the world.

**Nothing here is navigation.** The bathymetry beneath it is research data published `{{ site.data.routing.layer.use_constraint }}`, a constraint on purpose, not on redistribution. The channels are a topological network, not a chart.

---

*{{ site.data.routing.layer.attribution }} Tidal water: Contains OS data © Crown copyright and database right, [OGL v3](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/){:target="_blank"}. Catchment figures for the river profile are from this project's own network; the heads of navigation are from Oksanen's synthesis (CC BY 4.0).*

---

| | |
|---|---|
| [Methodology](methodology) | how the river network is made traversable, and why the sea is a test rather than a definition |
| [The rules](rules) | every general rule the build works to, in the order they apply |
| [Evidence](evidence) | what each source can and cannot say, and on what terms |
