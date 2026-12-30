<img src="docs/assets/rewt-mark.svg" alt="" width="46" align="left" hspace="18">

# REWT

**Rivers of England and Wales, Temporally.**

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.22248272.svg)](https://doi.org/10.5281/zenodo.22248272)

<!-- THE REPOSITORY-ID BADGE POINTED AT THE WRONG RECORD, and the wrong record was the
     exact failure this project set out to avoid.

     `zenodo.org/badge/latestdoi/<repo id>` resolves to whatever the GitHub–Zenodo HOOK
     deposited, and the hook archives the source zipball and nothing else. This
     repository commits nothing acquired, derived or built, so that record holds the
     code and the curated judgements and NO RIVERS AT ALL. `.github/workflows/zenodo.yml`
     exists precisely because of this, and deposits the built network explicitly — but
     the badge went on pointing past it to the hook's record. At v0.1.0-alpha the hook
     minted 10.5281/zenodo.22238174 (one file) beside the real deposit's
     10.5281/zenodo.22238251 (seven), and the badge resolved to the former.

     So the badge now names the CONCEPT DOI of the explicit deposit directly. It always
     resolves to the newest edition, which is what a paper about the project cites; a
     result computed from a particular edition must cite that edition's VERSION DOI
     instead, or it becomes uncheckable the moment the next edition lands.

     AND THE CONCEPT ITSELF MOVED ONCE, which is the second half of the same lesson.
     The deposit script created a fresh deposition per release, so v0.1.0-alpha and
     v0.1.1-alpha got separate concept DOIs — …22238250 and …22248272 — and were two
     unrelated datasets rather than two versions of one. The badge named the first, so
     it would have gone on resolving to the first alpha for ever while claiming to
     resolve to the newest. Checking that the badge pointed at *a* concept DOI was not
     the same as checking it pointed at *the* one.

     The live lineage is …22248272, from v0.1.1-alpha onward, and every later release
     extends it with `actions/newversion`. …22238250 remains a permanent single-version
     concept holding v0.1.0-alpha alone; DOIs cannot be merged or withdrawn.

     It is a literal DOI rather than a repository id, so it needs editing if the concept
     ever changes — which is the cost of it pointing where it is supposed to. -->

A connected network of the rivers of England and Wales, as an approximation to how they stood
**before the canals and the reservoirs**, in which water can be followed from every stretch to the
sea, with an estimate of the mean annual flow in each. It is labelled **c.1550**, which is a label
rather than a date. [Release notes](RELEASE-NOTES.md) say what is in it and what is wrong with it.

**Working here?** Run `./bin/rewt` for the commands, and `./bin/rewt team claim` to take a
role — this
repository is worked by six parallel agents with hard directory ownership, and
[TEAM.md](TEAM.md) is how to start them. `AGENTS.md` is how to work; `PLAN.md` is what is
being built.

**How it is made.** It starts from OS Open Rivers (the April 2026 issue). Canals, other artificial
channels and reservoirs are taken out wherever they are not needed for every stretch to reach the sea;
some are kept as stand-ins for lost medieval channels, some lines are traced by hand from historic maps,
and gaps in the survey are joined. The flow on each link is estimated from its drainage area and
1961 to 1990 rainfall. Read the [aims](docs/aims.md), [methodology](docs/methodology.md),
[evidence and its licensing](docs/evidence.md) and the [limitations](docs/limitations.md).

---

## Where to start

**[RELEASE-NOTES.md](RELEASE-NOTES.md)** says what the release is, its files and its known limitations.
**[docs/flow.md](docs/flow.md)** describes every column and where the flow comes from.

**[DECISIONS.md](DECISIONS.md) — why the build is the way it is.** Every judgement that
could reasonably have gone the other way, with what it cost. Several entries record
mistakes rather than choices, because a decision log that only holds the good calls is
a sales document.

**[PLAN.md](PLAN.md)** is the original specification (a traversable modern network, the first stage).

## Running it

The c.1550 network is made by a chain of steps, run from the repository root with `.venv/bin/python`:
`tools/tracer/infer_names.py`, `tools/tracer/release.py export`, `tools/tracer/flow.py`,
`tools/flowmodel/postprocess` (with `--write-ledger LABEL` at a release), then the flow model
(`condition`, `catchments`, `model`, `landcover`, `tidal`, `model`).
[tools/tracer/AFTER-REVIEW.md](tools/tracer/AFTER-REVIEW.md) gives the order and the checks. The hand
edits live in the tracer's event log, which is the only record of them, and every build replays it.
`tools/site/build_map.py` makes the tiles for the site's map. Inputs are fetched and recorded, and the
OS Open Rivers input is pinned.

## Status

**An early release.** The c.1550 network is built: 115,806 links, 93,806 km, 892 outlets, and every link
has a route to the sea. Each link carries an estimated mean annual flow and a confidence. It is imperfect,
and its faults are listed in [caveats and limitations](docs/limitations.md), which should be read before
the data is used. Flow is a plausibility check against modern gauges, not a calibration: the gauges
measure today's regulated rivers.

**Not yet:** dated cross-sections (the name's "Temporally"), the effects of weirs, mills and water
meadows, and the climate and land use of the time. Every link has a permanent identifier (`rewt_id`)
recorded in `conf/link_ids.csv`.

**The network is frozen on the OS Open Rivers 2026-04 issue.** OS states that its identifiers are not
persistent between product versions, so stability is bought by refusing updates; no correction OS makes
reaches this network until the pin is moved deliberately.

## Repository conventions

Written down here because they are the ones easiest to get wrong, and each exists because
its absence cost something.

- **The build must reproduce.** One command from an empty checkout to the published
  outputs, same result every time. Immutable checksummed inputs; every stage idempotent;
  no cached intermediate preferred to the configuration that produced it.
- **Nothing licence-encumbered reaches a published artefact.** The exporter refuses to
  write a feature whose source is not openly licensed. That check is not a formality and
  must not be worked around.
- **Every source is declared before anything reads it**, with its licence and
  attribution. An unregistered source is a hard error.
- **Human judgements live in diffable files** under version control, each with its
  evidence and its reason — never hard-coded.
- **Nothing is deleted to correct it.** A superseded line is retired with its reason.
- **Fail loudly.** Unmatched inputs, topology errors and unresolved identifiers are
  reported, never silently repaired. The interesting findings live in those reports.

## Identifiers

**`rewt` is a registered CURIE prefix.** It is registered at the prefix.cc registry, which
records it as `rewt` → `https://w3id.org/rewt/`, and that namespace is
**[permanent and under this project's control](https://w3id.org/rewt/)** — maintained in
[perma-id/w3id.org](https://github.com/perma-id/w3id.org/tree/master/rewt), so the
identifiers survive any move of the hosting. Identifiers are minted as CURIEs —
`rewt:basin/4385554389` — and a registered prefix is what lets a consumer expand one
without having been told how by us.

**One colon, then slashes, and it is not cosmetic.** A CURIE expands by plain concatenation
of namespace and reference, so `rewt:basin/4385554389` becomes
`https://w3id.org/rewt/basin/4385554389`, which is the shape the namespace's rules are
written for. The build first minted
`rewt:basin:4385554389`, which expands to `https://w3id.org/rewt/basin:4385554389` — a
perfectly legal URI that resolves to nothing. Both are URIs; only one is the identifier, and
the failure would have been silent and total the moment anything was serialised as JSON-LD
([DECISIONS.md](DECISIONS.md) D-044).

**What resolves today** is the namespace itself and the documentation:

| | |
|---|---|
| `https://w3id.org/rewt/` | the documentation site |
| `https://w3id.org/rewt/docs/{path}` | a documentation page |

**What is reserved and deliberately not yet routed:** `link/`, `node/`, `basin/`, `course/`,
`correction/` and `context`. The scheme is settled and written into the namespace's own
configuration, but a rule is enabled only once it has a live target to reach. **A 303 into
nothing is a worse answer than a 404**, because it looks like it worked.

**Entities are grouped by type, never by edition.** The same stretch of river must carry one
identifier across every published edition, and partitioning by edition would mint a second
identifier for a reach the moment a later edition described it again. That the *publisher's*
own identifiers are not persistent between product versions is a separate and unresolved
problem — it is why the network is frozen on one issue, and it is recorded as D-045.

## Releases and citation

Editions are published as GitHub releases and deposited to
[Zenodo](https://zenodo.org), which mints a DOI for each. The deposit carries **the
built network as well as the source**, because a DOI that resolves to a river project
containing no rivers is worse than no DOI at all.

Zenodo mints two kinds. The **concept DOI** always resolves to the newest edition and
is what a paper about the project cites. **A result computed from a particular edition
must cite that edition's version DOI** — the concept DOI makes the figure uncheckable
the moment the next edition lands, and the figures do move between editions.

Release notes quote figures from the build's own checks (`flow.json`, `flowmodel.json`), never from
memory: a figure typed from memory is right once and wrong at the next edition.

## Licence

**Code: [MIT](LICENSE).**

Data is a separate question. Every source carries its own licence and attribution, some
of them incompatible with redistribution, and the MIT grant covers this repository's code
and nothing that flows through it.
[Sources](https://docuracy.github.io/REWT/sources) lists every dataset used and the credit
it requires; [Evidence](https://docuracy.github.io/REWT/evidence) sets out the reasoning.

Hand-traced lines were drawn by eye with reference to the Ordnance Survey six-inch first-edition maps, georeferenced by and shown courtesy of the [National Library of Scotland](https://maps.nls.uk/). No map image is included here, and the lines are this project's own work.

## Later work

The its owner navigable-waterways GIS (Max the restricted set) exists, and a future goal is to incorporate it, extending this network in due course into a temporal network model. Nothing from it is included here.

## Contact

Stephen Gadd — [Faculty of History, University of Cambridge](https://www.hist.cam.ac.uk/people/dr-stephen-gadd); Technical Director, [World Historical Gazetteer (WHG)](https://whgazetteer.org/); [Institute of Historical Research, University of London](https://www.history.ac.uk/people/stephen-gadd); [Docuracy Ltd](https://docuracy.co.uk).
