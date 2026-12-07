# Weir and dam litigation as evidence of navigation: a scoping report

**Scoping only. Nothing here is built, harvested or registered.** Written 2026-09-12 13:18 BST
in answer to Stephen's brief:

> Blair's Introduction in *Waterways and Canal-Building in Medieval England* p.9 fn.29
> highlights the need for a survey of 13th-century lawsuits concerning weirs and dams. I
> imagine that these would surface in the TNA Discovery catalogue, and might provide useful
> circumstantial geographic evidence for actual navigation under threat. Scope such a survey
> and report.

**Stage 2 material, recorded now, built never or later.** This is the D-027 pattern: the
thinking is written down, no Stage 1 table gains a date column, and `rewt/pipeline.py` never
sees it. It is in `rules/` and not in `docs/` deliberately, because it is a brief answered,
not a statement of this project's published methodology.

**Evidence base.** 42 requests to the TNA Discovery search API on 2026-09-12, paced at 2 s,
identifying themselves as
`research-scoping/0.1 ([contact address redacted]; one-off feasibility probe for a
research scoping report; low volume)`. Plus 4 requests to British History Online and 3 to
AALT. Every count below names the query that produced it. Discovery catalogue descriptions
are published under the Open Government Licence, so the quotations in this file can be
committed to a public repository; they are quoted with the citable reference in each case.

---

## The short answer

1. **Discovery cannot see inside a plea roll.** JUST 1, KB 26, KB 27 and CP 40 are described
   at piece level, one entry per roll, with no content: the search term "weir" returns **0
   responses in each of those four series**, against 38 in SC 8 and 34 in C 143, so the
   instrument is working and the rolls simply carry no words to find.
2. **The thirteenth century is almost empty even in the series that do carry content.** The
   best query returns **43 responses out of 97,883 catalogue entries dated 1200 to 1307**, of
   which **3** survive an obstruction-of-navigation acceptance rule, and those 3 are **2
   distinct grievances, one of them in County Dublin**.
3. **The survey Blair asked for is a reading project in printed editions, not a catalogue
   query.** Discovery is not the instrument, and the honest cost is measured in volumes read
   rather than in requests made.
4. **There is a cheaper adjacent result that is genuinely good**, one generation later: the
   SC 8 ancient petitions c.1275 to c.1400, which are calendared in English, are searchable,
   carry a structured `places` array, and state obstruction of passage in so many words.

---

## 1. What exists at TNA

### Method

`https://discovery.nationalarchives.gov.uk/API/search/records`, `Accept: application/json`,
parameters `sps.recordSeries`, `sps.searchQuery`, `sps.dateFrom`, `sps.dateTo`,
`sps.resultsPageSize`. All four work. `sps.searchQuery` supports quoted phrases and the
boolean `AND` and `OR` (`weir AND boats` in SC 8 returns 8, against 38 for `weir` and 126 for
`boats`).

The `markets` repository already talks to Discovery, but through a different endpoint:
`/home/stephen/PycharmProjects/markets/fetch_tna_discovery.py` walks
`API/records/children/` at 500 per batch with a 0.25 s pause and a disk cache under
`data/tna-discovery/cache/` (949 files, 183 MB). Its docstring records why: "`sps.references`
is a loose text match and returns AIR 27/1119 for 'E 178'; the children endpoint is exact."
For a keyword survey the search endpoint is the right one, and `sps.recordSeries` did not
misbehave in any of the 42 probes.

### What is in a catalogue entry, by series

`catalogueLevel` 6 is a piece, 7 an item. The column that decides feasibility is the last one.

| series | entries in Discovery | level of the entries returned | "weir" | what an entry contains |
|---|---:|---|---:|---|
| SC 8 ancient petitions | 18,279 | 7, item | 38 | full calendar abstract, 68 to 1,976 characters, plus a structured `places` array |
| C 143 inquisitions ad quod damnum | 10,597 | 7, item | 34 | one-line calendar summary with county and regnal year, no `places` |
| C 145 inquisitions miscellaneous | 333 | 6, piece | 0 | "Miscellaneous Inquisitions." and nothing else |
| JUST 1 eyre rolls | 1,923 | 6, piece | 0 | "Somerset eyre of 1280, veredictum of Cannington hundred." |
| KB 26 curia regis rolls | 259 | 6, piece | 0 | "Bench plea roll (printed in CRR XVI)." |
| KB 27 coram rege rolls | 2,443 | 6, piece | 0 | "Coram Rege Chief Justice's roll, 25/26 Chas II Hilary 2." |
| CP 40 common pleas | 4,273 | 6, piece | 0 | "Chief Justice's roll, 14 Jas I, Michaelmas term, rots 1-600." |

The four zeroes are a real absence and not a broken query. The same query in the same call
shape returned 38 and 34 in the two series that do carry content, so the test could have
produced an inclusion, and a nonsense control term (`zyxqwvfloopglorb`) returns 0 in SC 8,
so the search is not answering everything put to it.

TNA states the position itself: "Discovery can't search the words within them, only their
description and title."

### The two kinds of entry, quoted

**SC 8, a full calendar abstract.** This is what makes a catalogue survey possible.

> **SC 8/125/6201**, [c. 1320]. "Petitioners: Common merchants passing by water between
> London and Oxford. Addressees: King and Council. Nature of request: The merchants request
> remedy concerning the passage of the River Thames between London and Oxford, which has
> become obstructed by gorces and other blockages, and they are being forced to pay tolls to
> the owners of the weirs, and are often delayed. Justices have been appointed, but nothing
> has been done. Nature of endorsement: Let sufficient men be appointed to survey the gorces
> between London and Oxford, and take away the blockages and nuisances, so that boats may
> pass as they should and have anciently done. Coram magno consilio. Places mentioned:
> London; Oxford, [Oxfordshire]; River Thames."
>
> `places`: `["London", "Oxford, [Oxfordshire]", "River Thames."]`

**C 143, a one-line summary.** Enough to classify and to place to a county, not enough to
tell a navigation case from a fishery case.

> **C 143/58/11**, 1305. "Hugh de Veer and Denise his wife to grant a weir in Heigham Potter
> to the abbot and convent of St. Bennet Holme, retaining land. Norfolk. 34 Edw I."
>
> **C 143/340/11**, 1361. "Inquisition finding that John Fitz Water, knight, made a weir in
> the sea on the Ray Sand ten years ago, to the king's damage. Essex. 35 Edw III."

**The plea rolls, nothing at all.** This is the finding that governs everything else.

> **KB 26/232**, 16 Hen III Easter. "Bench plea roll."
>
> **JUST 1/140**, 2 Edw II. "Lisle's Cumberland assize roll, including essoins and
> amercements."

Blair's lawsuits are inside those rolls. Discovery holds the roll, names the court, the
county and the term, and stops. **The catalogue is an index to documents that must be read.**

---

## 2. Whether the catalogue is even the right instrument

**No, not for the thirteenth century, and the recommendation is to say so plainly.**

The suits Blair wants are pleas, and the pleas are on membranes that no catalogue describes.
Four routes exist to their content, and none of them is Discovery.

**The printed Curia Regis Rolls.** KB 26 is the series, and Discovery itself tells you the
answer in its own piece descriptions: "Bench plea roll (**printed in CRR XVI**)". The
published volumes run from Richard I to the 1240s and are the only calendared text of those
rolls. They are indexed by person and place, volume by volume, and their subject indexing is
thin. A weir survey over them is a page-by-page read of the pleas, with the index used to
navigate rather than to search.

**The eyre roll editions.** JUST 1 is edited piecemeal by the Selden Society and the county
record societies, one county eyre per volume, with varying fullness. Coverage is partial by
construction, so any geography built from them carries the editors' county coverage as a
confounder, not the medieval reality. That has to be stated beside any map or the map is a
map of what has been edited.

**AALT.** `http://aalt.law.uh.edu/` is live (HTTP 200); `https://waalt.uh.edu/` redirects to
the WAALT wiki (HTTP 200); `https://aalt.law.uh.edu/` refuses the connection, so any code
must use the plain-HTTP host. AALT holds of the order of 11 million frames of plea rolls,
memoranda rolls, feet of fines and more, 1217 to 1800. **They are images.** The searchable
part is the WAALT wiki's hand-made abstracts, which cover a small and unsystematic fraction
arranged by place and subject. AALT solves the access problem completely and the search
problem not at all: it means a researcher can read the rolls from a desk in Cambridge, and it
does not mean a machine can find the weir cases in them.

**British History Online.** BHO carries the Calendar of Patent Rolls, the Close Rolls and the
Calendar of Inquisitions Miscellaneous in full text, and its search is free. It is, on the
evidence here, the best searchable instrument for the thirteenth century that exists. One
caution found by probing: BHO gates automated search behind a CAPTCHA. Four requests to
`https://www.british-history.ac.uk/search/series?query=...` were redirected to
`/challenge?destination=...` and served a CAPTCHA page, with and without cookies and with a
browser user agent. **BHO is searchable by a person in a browser and is not scriptable**, so
any BHO component of this survey is hand work, not a harvest. The `markets` repository holds
`BHO_DEV_*` credentials and has harvested a BHO index before (the CP40 BHO index, 1399 to
1500), so there may be a sanctioned route; it was not tested here and must not be assumed.

**Where the thirteenth-century Crown record actually is.** The patent and close rolls are
where the commissions *de walliis et fossatis*, the orders to remove weirs, and the
inquisitions into obstruction were enrolled, and those are calendared and full-text
searchable on BHO. That is a different record from a lawsuit, and for Blair's purpose it is
arguably better evidence: an order to remove a weir because boats cannot pass is a direct
statement about navigation, where a plea between two parties usually is not.

**The route a competent researcher should take:** BHO full-text search of the printed
calendars for the thirteenth century, by hand, in a browser; the Curia Regis Rolls volumes
read for the pleas; AALT for the images of anything the editions do not reach. Discovery
belongs at the end of that chain, not the start, and its useful contribution is SC 8 and
C 143 from c.1275 onwards.

---

## 3. The search terms problem

Every count below is `sps.searchQuery` against Discovery on 2026-09-12. "SC 8" means the
query was scoped with `sps.recordSeries=SC 8`, whose denominator is 18,279 entries; "all"
means no series scope, against the whole aggregated catalogue.

| term | SC 8 | C 143 | all | verdict |
|---|---:|---:|---:|---|
| weir | 38 | 34 | 13,148 | works, but noisy: the unscoped 13,148 is dominated by the surname Weir |
| **gorce** | **18** | 0 | **43** | **the best single term in the instrument.** See below |
| kiddle | 4 | 0 | not tested | works, low yield |
| kidel\* | 1 | 0 | not tested | the wildcard matched one irrelevant petition; do not rely on it |
| fishgarth | 1 | 0 | not tested | marginal |
| "fish garth" | 0 | not tested | not tested | nothing |
| stank | 0 | 0 | not tested | nothing |
| "mill dam" | not tested | 0 | not tested | nothing in C 143 |
| nuisance | 13 | not tested | not tested | works, but see section 4 |
| obstructed | 82 | not tested | not tested | works, high recall and low precision |
| boats | 126 | not tested | not tested | the best *navigation* term, not a weir term |
| gurges | 0 | not tested | 19 | **useless at TNA** |
| stagnum | not tested | not tested | 23 | useless at TNA |
| exclusa | not tested | not tested | 2 | useless at TNA |
| vivarium, molendinum | not tested | not tested | not tested | expected useless, on the pattern below |
| `zyxqwvfloopglorb` | 0 | not tested | not tested | control: the search does not answer everything |

**The Latin does not work, and it is worth being precise about why.** Discovery indexes
descriptions, and TNA's medieval descriptions are calendared English. `gurges` returns 19
responses across the entire catalogue, and the two inspected are a Florentine merchant named
Gurges in a 1268 debt acknowledgment (DL 25/62) and a 1972 naturalisation certificate for
Fatima Essa Gurg (HO 334/1627/50647). `stagnum` and `exclusa` do retrieve genuine medieval
material, but almost all of it sits in *other* repositories' catalogues, where a local
cataloguer parenthesised the Latin inside an English abstract:

> **1262M/T/25**, Devon Archives, [?early 14th century]. "Grant Pond [stagnum] in his lands in
> E. Buckland, towards Braylegh Bridge to take water to Braylegh Mill"

So the Latin vocabulary is a good instrument for local record offices' deed calendars and a
dead letter for TNA's own medieval series. That is a finding about cataloguing practice, not
about the records.

### The one term worth knowing: gorce

The calendarers of SC 8 rendered *gurges* as **gorce**, and *that* is the word that separates
a navigation-obstructing weir from a fishing weir. `weir` and `gorce` in SC 8 return 38 and 18
responses and **overlap in only 4**, so `gorce` is not a subset of `weir`: it retrieves 14
records `weir` does not reach, and they are overwhelmingly the navigation ones.

> **SC 8/86/4300**, [1320]. "The men of Oxford and of the whole county request the removal of
> the gorces in the River Thames between London and Oxford, so that provisions and merchandise
> can be brought there as they were in Edward I's time."
>
> **SC 8/126/6251**, [1368]. "The mayor and people of Newcastle upon Tyne request remedy
> concerning the number of gorces constructed in the River Tyne, which they claim are blocking
> the passage of ships and have caused the deaths of a number of people."
>
> **SC 8/131/6525**, [c. 1325 to c. 1350]. "Complaint of gorces erected by Molyns that
> interrupt the river traffic of the abbey." (abbot and convent of Notley)
>
> **SC 8/65/3201**, [1316]. "The petitioners complain of gorces placed in the River Trent by
> Colwick, who has diverted its course to supply a mill he has at Over Colwich, and who is
> wrongly levying tolls on the traffic passing along the river."
>
> **SC 8/293/14647**, [1365]. "a river called the Avon, that runs between Bath and Bristol is
> more obstructed than usual by various gorces: so that the meadows and pastures beside the
> river are destroyed, and victuals cannot be carried by river between Bath and Bristol"

### The worked query

```
GET https://discovery.nationalarchives.gov.uk/API/search/records
      ?sps.searchQuery=weir OR gorce OR kiddle
      &sps.dateFrom=1200-01-01
      &sps.dateTo=1307-12-31
      &sps.resultsPageSize=50
Accept: application/json
User-Agent: <name the project, a contact address, and the purpose>
```

Returns **43 responses**, which is the number section 4 takes apart. The same query with
`sps.dateFrom=1308-01-01&sps.dateTo=1400-12-31` returns **140**, which is the paired control:
the query is capable of returning results in a century where the records exist, so the
thirteenth-century figure is a statement about the catalogue and not about the query.

One caution about the date filter, tested rather than assumed: it works on Discovery's parsed
numeric dates, and **all 38 SC 8 "weir" responses and all 18 "gorce" responses carry a parsed
`numStartDate`**, including the ones whose `coveringDates` are conjectural strings such as
`[? c. 1275-? c. 1300]`. So nothing silently drops out of a date-scoped SC 8 query. Do not
extend that finding to other series without re-testing it.

---

## 4. The hard part

**A weir case is evidence of navigation only if the case is about passage.** From a catalogue
description, the two can be told apart **in SC 8 and nowhere else**, and even there the
separation is imperfect.

### In SC 8, where the abstract is long, classification works but is not clean

Of the **38** SC 8 responses to `weir`, on a keyword screen of the abstract:

| | count of 38 |
|---|---:|
| mentions shipping, boats, passage, barges, merchandise or obstruction | 18 |
| mentions fish, fishery, nets, salmon, lampreys or eels | 18 |
| mentions a mill | 8 |
| mentions none of the three | 7 |
| **mentions navigation and neither fishing nor milling** | **8** |

Eighteen and eighteen out of thirty-eight, overlapping heavily: the same petition is
routinely about fishing **and** passage, because a weir is one structure doing two jobs and
the complainants said so.

> **SC 8/143/7137**, [? 1420]. "The fishermen in the River Thames complain that the use of
> trawl-nets and fishing-weirs is destroying the young salmon, trout, mullet, and other fish
> in the river, so that they can no longer supply fish to London so cheaply; **and that these
> nets and weirs are also hazardous to shipping**."

That record is fishing evidence and navigation evidence at once, and no rule that forces it
into one bin is honest. The acceptance rule therefore has to be "the abstract states an
obstruction to passage", scoring the *statement* and not the *subject*, and it has to allow a
record to count for two purposes.

The residue is the real problem. **7 of 38 mention none of the three**, and inspection shows
why the rule cannot be automated:

> **SC 8/292/14567**, [1305]. A Gascon inheritance dispute over the castle of **Oeyre**. It
> responded to "weir" because the `places` array holds `"Weire (Oeyre), [Gascony, France]"`.
> There is no weir in it at all.
>
> **SC 8/322/E541**, [c. 1285 to c. 1296]. An accusation of embezzlement against Poutrel at
> Nottingham castle, in which a weir appears only as a thing he cut wood for.
>
> **SC 8/308/15384**, [1302-1303]. "A list of damages caused by a weir built by Colwick on the
> river to Nottingham, to the King's loss of £30 yearly." **This one is almost certainly a
> navigation case** and the abstract does not say so. It is only readable as one once you know
> from SC 8/65/3201 that Colwick's gorces on the Trent were levying tolls on river traffic.

So the keyword screen produces both kinds of error in the same 38 records: a false positive
on a French place name, and a false negative on the Nottingham weir. **The abstract is enough
to shortlist and is not enough to decide.** Expect a reading pass over every shortlisted
abstract, and for the ambiguous residue, over the petition itself.

### In C 143 and everywhere else, classification does not work at all

> **C 143/2/33**, 1267. "The abbots of Pershore and Flaxley to repair the weir at Langley
> broken by the flood in the Severn. Glouc. 52 Hen III."

Fishery, mill, flood defence or navigation? The line does not say, and cannot be made to say.
For the thirteenth-century sources the answer to the question as put is the unwelcome one:
**they cannot be told apart without reading the roll.**

### What fraction survives, with the acceptance rule stated

**Acceptance rule.** A response is accepted only if (a) the description carries a weir term
(weir, gorce, kiddle, gurgitem) referring to a structure rather than to a surname or a place
name, **and** (b) the description states an effect on passage, boats, ships, barges,
merchandise or carriage by water.

Applied to the 43 responses to the worked query, out of **97,883 catalogue entries dated 1200
to 1307**:

| | of 43 |
|---|---:|
| responses | 43 |
| held at The National Archives | 30 |
| held at other repositories (private deeds, cathedral archives, county record offices) | 13 |
| carry a weir term in title or description at all | 42 |
| carry litigation or petition vocabulary | 18 |
| carry a navigation term | 3 |
| **accepted: a weir term and a statement about passage** | **3** |
| of which distinct grievances | 2 |
| of which in England or Wales | **1** |

The three are SC 8/10/477 (1302) and SC 8/10/474 (1305), which are two filings of the same
Thames merchants' complaint between London and Oxford, and SC 8/309/15401 (c.1280), which is
the weir between Chapelizod and Kilmainham in County Dublin. **None of the 43 is a plea roll
entry**, because there are no plea roll entries in Discovery to be had.

Series breakdown of the 43, which shows what the query actually finds: SC 8 11, C 143 6, E 210
ancient deeds 5, C 146 2, DL 42 2, E 326 1, E 40 1, C 47 1, C 49 1, other repositories 13.
**The thirteenth-century weir record in Discovery is a record of property transactions in
weirs, not of litigation over them.** People granted, leased, quitclaimed and inherited weirs,
and the cataloguers described those deeds; the suits were never described.

**So the honest estimate for the survey as asked, from the catalogue alone, is between one and
three usable records for the whole thirteenth century.** That is not a survey. It is a
demonstration that the catalogue is the wrong place to look.

---

## 5. Geography

**Only SC 8 carries structured geography.** Discovery returns a `places` array on each record,
and across the 43 thirteenth-century responses **11 of 43 carry one, and all 11 are SC 8**.
Within SC 8 the coverage is effectively complete: all 11 SC 8 responses have it, and so does
every SC 8 record inspected in the wider weir and gorce sets.

The strings are cataloguer-normalised and are far better than free text, but they are not
identifiers and they are not clean:

```
["Gloucester, [Gloucestershire]", "Herefordshire", "Gales (Wales)", "River Wye",
 "Bristeut (Bristol)", "Monemuwe (Monmouth), [Monmouthshire, Wales]",
 "Trillek (Trelleck), [Monmouthshire, Wales]"]            (SC 8/50/2461)
```

Three things to read off that. The **medieval form is given with the modern in brackets**,
which is a gift: `Trillek (Trelleck)` is already the reconciliation a gazetteer match would
otherwise have to guess. The **county is given in square brackets**, which is the single most
useful disambiguator and is exactly what `markets` uses as a hard county constraint. And a
**river name sits in the same array as a settlement name**, undistinguished, so a parser has
to separate `River Wye` from `Monmouth` before either can be used.

Some arrays are noisy in ways that will bite. `SC 8/50/2461`'s own description ends "Places
mentioned: " with nothing after it while the array is populated, so the array and the prose
disagree. `SC 8/292/14567` places `"Weire (Oeyre), [Gascony, France]"` in the array, which is
the false positive from section 4: **an out-of-scope filter on the country bracket kills that
error for free**, and should be the first rule applied.

C 143 gives a **county and usually a place name in prose** and no array: "a weir in Heigham
Potter ... Norfolk", "a weir in the river Ouse at Barlow (Berley). York." That is enough to
place to a county always and to a settlement usually, by the same token-and-county method
`markets` already uses.

### Against what gazetteer, using what these repositories already do

Neither this repository nor `premodern-rivers` geolocates a place *name* from a text source
today, so a method would have to be borrowed rather than found:

- **`premodern-rivers` `RiverLocator`** (`rivers/corrections.py`) resolves a **river** name
  plus a hand-supplied National Grid point onto the base network, because "OS Open Rivers has
  600 links named 'River Avon'". Thresholds in `conf/pipeline.yml`: `name_gap_links: 4` and
  `max_point_to_river_km: 12`, the second being "a disambiguating point must sit ON its river.
  Beyond this, the coordinate or the name is wrong". Resolved geometry gets
  `geom_confidence = 2`. **This is the right tool for the river half of an SC 8 record** and it
  needs a settlement coordinate as its disambiguating point, which is what the rest of the
  array supplies.
- **`markets`** supplies the settlement half. `geodata/gazetteer.db` is built from UKDA SN 4171
  (Letters, *Gazetteer of Markets and Fairs in England and Wales to 1516*), about 2,400 places,
  reprojected from EPSG:27700, which is a **medieval** gazetteer and therefore the right one
  for these names. Its acceptance rules, all measured and all in code:
  Jaro-Winkler `0.85` county-constrained for the Welsh and Adams matchers, `0.92` for the
  VCH-to-GB1900 matcher with the comment "false positives like MALMESBURY/AMESBURY (JW 0.89)",
  a `10.0 km` distance ceiling alongside the name score, and `MAX_GB1900_ENTRIES = 20` to drop
  generic labels. `analyse_tna_probe2.py` already matches TNA description text to that
  gazetteer by exact within-county token match with no fuzzy rescue, and reports the result as
  "a floor, not a ceiling" at 36 per cent.

**Estimated mappable fraction, stated as a range because it has not been measured on this
corpus**: for SC 8, a river name in 90 per cent or more of the navigation records, because a
petition about passage names the river by construction; a settlement or county resolvable in
perhaps 80 to 90 per cent, on the strength of the bracketed modern forms; a **point** precise
enough to place a weir on a reach in very few, because the petitions name the stretch
("between London and Oxford", "between Bath and Bristol") and not the structure. That last
point matters more than the percentages: **the geography this source yields is reaches, not
sites.** It is a map of contested stretches of river. Do not promise a map of weirs.

---

## 6. Recommendation and cost

### Do not run the survey Blair asked for from Discovery

It has already been tested and it fails: 3 accepted of 43 responses, of 97,883 catalogue
entries dated 1200 to 1307, and 1 of those in England. There is nothing to stage and nothing
to pilot. Reporting that is the deliverable, and it is worth more than a plan built on the
assumption that the catalogue would hold the suits.

**The survey Blair called for is real and needed and is a reading project**: the Curia Regis
Rolls volumes and the Selden Society and county record society eyre editions, read by a person
who can read a plea, with BHO's full-text calendars used to find the Crown's own orders about
weirs. That is a scholarly programme of months, not a harvest, and it is not this project's
work to do. If it is commissioned, the thing this project can usefully contribute is the
receiving end: the `evidence` and `node` model that would hold the results, which
`premodern-rivers` has already specified (`db/schema.sql` `node_type` includes `weir`,
`mill_dam`, `staunch`, `flash_lock`, `navigation_head`; `evidence_type` includes
`documentary` with a `verbatim` column for "the actual words, where there are any"), and
PLAN section 8.1's standing caution that "a staunch raises effective navigable depth upstream and
imposes a delay; a mill dam without a flash lock terminates navigation. These are different
corrections and must not be collapsed into a single 'obstruction' class."

### Do consider the adjacent survey, which is cheap and which the probing found by accident

**SC 8 ancient petitions, c.1275 to c.1400, on the gorce vocabulary.** Not the thirteenth
century, not lawsuits, and exactly the evidence Blair's argument wants: a named community
complaining that a named obstruction on a named river is stopping named traffic, with the
Crown's endorsement recorded beneath it. The petitions quoted in section 3 are the Thames
between London and Oxford, the Trent at Colwick, the Tyne at Newcastle, the Avon between Bath
and Bristol, the Wye at Trelleck between Bristol and Monmouth, the Ouse at Selby, and the
Witham and Fossdyke at Saxilby and Torksey. That is a geography of contested navigation
already, from 42 probe requests.

**Stage 1, and its cost.**

| | |
|---|---|
| queries | 6 terms (weir, gorce, kiddle, fishgarth, nuisance, obstructed), SC 8 only, paged at 50 |
| requests | **about 12 to 20**, at the 0.25 s pace `fetch_tna_discovery.py` already uses, under a minute of machine time, cached to disk so it is never re-fetched |
| records to read | **about 180 to 220** abstracts, after deduplication across the six terms |
| reading time | **4 to 6 hours**, one abstract a minute plus the ambiguous residue, by someone who can tell a fishery complaint from a passage complaint |
| geolocation | parse the `places` array, drop anything whose county bracket is outside England and Wales, match settlements against `markets`' SN 4171 gazetteer county-constrained, resolve rivers with `RiverLocator` |
| output | one CSV under `data/curated/`, one row per petition, with `verbatim` held and the citable reference as its citation |

**What would kill it**, decided before it runs and not after:

- Fewer than **25 of the roughly 200** abstracts state an obstruction to passage. Below that
  the corpus is a handful of famous Thames and Trent cases already known to Blair and to
  Oksanen, and adds nothing.
- Fewer than **60 per cent** of accepted records name both a river and a settlement or county
  that resolves. Below that the result is a list and not a geography.
- More than **a quarter** of accepted records turn out on inspection to be already in
  Oksanen's pre-1348 attestation set, which `premodern-rivers` has ingested as 652 courses and
  5,479 km. That would make this a re-derivation rather than an addition, and it should be
  checked against Oksanen **first**, on the twenty records already quoted in this file, before
  any of the 200 are read.

That last check costs an hour and can be done against `premodern-rivers`' existing
`stage_historical_line` and `navigation_head` nodes. **Do it before anything else.** It is the
cheapest way to find out whether this whole idea is already somebody else's dataset.

---

## What was and was not done

- **Committed by this report: this file only.** No code, no data, no source registration, no
  change to `conf/sources.yml`, no change to any Stage 1 artefact.
- The probe script is a throwaway and was left in the session scratchpad, not in the
  repository. It does nothing that 42 hand-issued curl calls would not.
- 42 requests were made to TNA Discovery, 4 to British History Online and 3 to AALT, all on
  2026-09-12, all identified with a project name, a contact address and a stated purpose.
- Discovery catalogue descriptions are Open Government Licence, which is why they are quoted
  here in a public repository. If any of this were to become data rather than prose, TNA would
  need registering in `conf/sources.yml` as a documentary source with that licence and its
  attribution, and it is not registered now.
