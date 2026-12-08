# tests

The build's own tests. `rewt check` runs them; so does `python -m pytest tests`.

They are not unit tests of the code's internals. Each one is here because something
specific went wrong, or because `PLAN.md` §9 says the deliverable is not done without
it. Where a test exists for a recorded reason, the docstring says which.

## What is checked, and where the requirement comes from

| file | what it holds the line on |
|---|---|
| `test_curated_identifiers.py` | **Every identifier in `data/curated/` resolves against the database.** PLAN.md §9, AGENTS.md. *A mistyped id does nothing while the stage reports success.* Also: no correction is skipped without a reason, and the validation really is part of the build. |
| `test_curated_files.py` | The curated files themselves: a `reason` in words and `evidence` on every row, no two judgements acting on one subject, connectors that are lines with length in EPSG:27700. |
| `test_licence.py` | **Licensing, which is not a formality.** Every source declares its licence and attribution; the exporter's gate refuses an encumbered source when handed one; no URL is a string literal in code; every `source_id` in the database is declared and open. |
| `test_determinism.py` | The identifier scheme survives a rebuild, the configuration fingerprint moves when the configuration does, stage fingerprints are stable and cover their upstream, ordering is declared. |
| `test_pipeline.py` | Order is enforced, not remembered: one producer per artefact, no undeclared reads, a valid topological order, a cycle is an error, every declared parameter and source exists. |
| `test_rasters.py` | **A derived raster holds at least one finite, in-range value.** WhiteboxTools' `FillBurn` returns 0 and writes an entirely NaN/3.3e38 grid when the streams it is given extend beyond the DEM. Nothing in the return code says so. And **the burn reaches the conditioned surface** (D-120): for months it was written to one raster while another was conditioned. |
| `test_stage1_scope.py` | **Stage 1 and nothing else.** No network table declares a date, an old course, an attestation or a flow. The one legitimate date is on a `correction`: the day a person looked, which is evidence. |
| `test_config.py` | The registry and the parameter file refuse what they are supposed to refuse — an undeclared source, a parameter with no value. |
| `test_published_output.py` | **The deliverable as a reader finds it.** PLAN.md §7. Reads `published/` only, so it holds no lock: every correction visible in the network, the audit's headline figures re-derived from the artefact that published them, and **every in-scope total published anywhere under `published/audit/` the same number** (D-079). |
| `test_basins_and_the_sea.py` | **A catchment may not contain the sea, and rivers sharing an estuary are separate basins** (D-080, D-120): the Solway's, the Humber's, the Tay's, the Severn's and the Thames's rivers, each found by name. Threshold-free, because the enclosure distribution is continuous from one 50 m cell upward and any km cut would be a preference. |
| `test_derived_distributions.py` | The **shape** of what was derived, not merely its validity: no single basin holds most of the country, the median basin is not a sliver, this project introduced no self-loop. |
| `test_docs_sources.py` | The public citations page, which must not drift from the manifest — and every count on it derived rather than typed. |
| `test_release_assets.py` | The release's own artefacts, including that each drift check **can actually fail**. A gate that has never been seen to fail is not known to be a gate. |
| `test_repository_is_publishable.py` | **This repository is intended to become public.** No credential in a tracked file, no build artefact tracked, the curated judgements tracked. |
| `test_team.py` | The role board: a claim is recorded with who and when, a held role is refused, and exactly one process wins a contested one. |
| `test_tracer.py` | The tracer mints no identifier in the browser, composes none outside its own module, and draws and names every vertex origin it emits. |
| `test_precanal.py` | **Traced courses count, and only when they reach the network** (D-121): on a fixture network, a trace becomes a link, one that stops short does nothing, "passes under" joins the cut points, "the canal was the channel" changes no verdict, the skip wording is the tracer's own; the open mode never reads restricted evidence and the public task list is made in it. |

## Failures that are expected, and what clears them

**A suite with a standing red test trains people to read a failure count as weather**,
and the difference between *red because the work is not done* and *red because something
broke* is invisible from the summary line. Raised by rewt-46, who nearly triaged one of
these before reading its docstring. So the standing ones are named here, and **a failure
not on this list is new**.

They are not marked `xfail`. The defects are real, they are in the published output, and
an expected-failure marker turns a red line into a green run with a footnote — which is
the same trade this repository refused when it chose to deselect rather than skip in CI.
The cost of a visible failure is that somebody asks about it; that is the point.

*None at present.* Replace this line with a table of `test | why it is red | what clears it`
when there is one.

Anything else red is transient or new. Transient failures are deliberately not listed:
they clear themselves, and a list that included them would be stale within the hour.

**The table is checked, and in both directions.** A row here is a claim that a test
fails, so `tests/conftest.py` fails the run when a listed test PASSES — the row is
then wrong, and a wrong row is worse than none, because it is what a reader consults
to decide whether a red line needs their attention. It does not make a red run green:
an expected failure still fails. The first thing it caught was a row of its own
section claiming `scottish_gov_lidar_dtm` was still unread, four commits after
`ecf5bdc` made the sweep a stage.

## Markers

- `db` — needs the build database. Run `pytest -m "not db"` to skip them all.
- `interim` — reads a derived raster under `data/interim/`, read-only.
- `published` — reads `published/` only, so it holds no database lock and can run while a build is in progress. Any session may run these; the `db` ones belong to whoever holds the database.

## Skips

**A test that cannot run says what is missing and why.** A silent skip is the failure
mode this repository has been bitten by twice, so there are none: an absent database,
an unbuilt raster and an unauthored curated file each skip by name.

One skip is a warning rather than a state: if the database cannot be opened because a
writer holds the lock, that is reported as a skip and not a failure. **A read-only
DuckDB connection blocks writers**, so a suite that failed the build in order to
report on it would be worse than useless. The `con` fixture prefers a connection the
process already holds — which is what `rewt check` gives it after a build — and opens
its own only when there is none.
