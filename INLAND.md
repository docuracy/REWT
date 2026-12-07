# Current phase: make the inland network drain

Agreed direction, 7 December 2026. **Not started.** `PLAN.md` remains the specification;
this file says what is being worked on now and what is not. Coastal connections follow later.

## Goal and definition of done

Measured on in-scope, non-retired links (127,121 links, 105,699 km) in the published build
of 4 September 2026. "Stranded" means reaching neither tidal water nor the sea layer:
**3,894 km** today. A further 2,890 km reaches the sea layer only; that is coastal, and is
reported but not worked on.

- Stranded length is under 400 km.
- Every inland dead end stranding 5 km or more (128 today) is closed, or has a
  person-written reason in `data/curated/`.
- No in-scope basin has more than 25 km stranded.

The thresholds are proposals, to be revisited after WP3. The River Nith and River Earn
basin groups are estuary amalgams and are left out of the count (R-02).

## Rebuild time

Latest recorded time per stage (`stage_run`), about 20 minutes in total:

| Stage | Seconds | Reruns after a curated edit today? |
|---|---:|---|
| terrain | 743 | no; only when its code, settings or inputs change |
| basins | 135 | no, but it should (see below) |
| sea | 103 | no |
| audit | 66 | yes |
| high_water | 61 | no |
| check (tests) | 21 | yes (time from a run that failed) |
| repair | 20 | yes |
| export | 12 | yes |
| crawl | 1 | yes |

- **Checking is not the main cost.** Audit and tests are under 1.5 minutes. Terrain is
  12 minutes, and it reruns whenever any module it imports changes, however unrelated.
- **Caching hole (from reading `rewt/pipeline.py`, not yet demonstrated).** A stage's
  fingerprint covers code, settings and upstream fingerprints, not the content of
  `data/curated/`. After an edit to those files `basins`, `sea`, `screen` and `census`
  are served from cache, so a new connector would have no `link_scope` row.
- The 4 September build ran `basins` after `repair`, so the baseline above is not affected.

## Dividing by basin

Not a unit for recalculation. 655 network edges cross from one basin to another, and
following them joins 212 basins (Thames, Trent, Great Ouse, Wye and others) into one
connected group holding 87,253 of the 115,379 edges that touch an in-scope basin. 52,001 of 194,930 edges have no
basin at one end and were left out, so the true grouping can only be as large or larger.
Some crossings may be artefacts of the terrain-derived boundaries; this was not checked.

It would also gain little: the reachability crawl takes about a second for the whole
country. **Basins remain the unit for dividing the human work** and for reporting.

## Work packages, in order

| # | Work | Done when | Size |
|---|---|---|---|
| WP0 | **Fast, correct edit loop.** (a) Demonstrate the caching hole, then hash `data/curated/` into the fingerprint. (b) A preview command that applies a candidate correction to the graph in memory, using the same code as `repair`, and reports km gained, without writing to the database. (c) Stop unrelated code changes rerunning `terrain`. (d) Hold `sea` at its last result during this phase, explicitly and visibly, and rebuild it in full at the end. | Preview answers in seconds and agrees with a full build on the same correction; a curated edit rebuilds scope | 1–2 days |
| WP1 | **Yardstick.** Audit reports stranded and sea-only length separately per basin, and ranks dead ends by stranded km. Explain the move from 93.80% (D-063) to 93.58%. | Reproduces the figures above | 0.5 day |
| WP2 | **Judging page.** Per dead end: network, Canal & River Trust structures, refused crossings, water polygons, modern backdrop and six-inch. Emits rows for `data/curated/`, previewed with WP0(b). | One defect goes from queue to applied correction and survives a rebuild | 2–3 days |
| WP3 | **Largest dead ends by hand.** The 13 stranding 50 km or more, then the 74 stranding 10 km or more. Rebuild per batch: clearing an outlet exposes faults upstream. | Per-basin table, each place looked at on the map | 2–4 days |
| WP4 | **Canals** (1,101 km stranded). Junctions where components touch, connections at recorded structures, two-way summit pounds (R-07). | Stranded canal km falls | 2–3 days |
| WP5 | **Water-body gaps** (R-08): medial-axis links only where the survey gives no route. | Lake-arriving dead ends fall | 2 days |
| WP6 | **General join rules** (R-04, R-05, R-06); re-examine the 16 connectors climbing over 2 m. | The examples in `rules/0001.md` resolve | 2 days |
| WP7 | **Close out.** Full rebuild including sea; every shortfall named. | `PLAN.md` §9 checklist | 1–2 days |

WP0 and WP1 need none of the decisions below.

## Reuse, do not rebuild

- **Six-inch first edition:** `beat/docs/js/seamless_lib.js`, served from
  `https://docuracy.github.io/beat/`, for England and Wales. NLS serves its own seamless
  layer for Scotland. This replaces `docs/trace/js/composite.js` and tracer Phase 5.
- **Editing patterns:** the op log and replay tests of beat's County Tracer. Borrow the
  patterns, not the editor, and not beat's data (CC BY-NC). `premodern-rivers` code and
  data stay excluded (`AGENTS.md`).
- NLS tiles are never committed or exported from here (D-043).

## Parked

Everything in `tools/router/` and `docs/router/`; R-01, R-03, R-13 and the full R-02 fix;
`rules/H3-002.md` (sea network only); `rules/WEIR-LITIGATION.md` (Stage 2); tooling aimed
at the the restricted set approach; tracer phases 2–7; viewer polish (R-10, R-11).

## Open decisions (recommendation first)

1. **Six-inch as evidence for a Stage 1 patch?** Yes, only to locate a present-day
   connection, sheet cited, no date. An old course that differs waits for Stage 2.
2. **Where the judging page lives:** local or behind the tracer sign-in (D-043).
3. **Thresholds above:** accept, revisit after WP3.
4. **Sessions:** one implementer and one independent reviewer.
