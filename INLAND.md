# Current phase: make the inland network drain

Agreed 7 December 2026. **WP0 is done; WP1 is next.** `PLAN.md` remains the specification;
this file says what is being worked on now and what is not. Coastal connections follow later.

## Goal and definition of done

"Stranded" means in-scope network reaching neither tidal water nor the sea layer. After
WP0 it is **3,832 km** (4,628 links) of 105,490 km. A further 2,876 km reaches the sea
layer only; that is coastal, and is reported but not worked on.

The 4 September build said 3,894 km. The difference is duplicated line removed (D-108),
not a repair: the same survey links are stranded.

- Stranded length is under 400 km.
- Every inland dead end stranding 5 km or more (128 in the 4 September build; WP1 recounts) is closed, or has a
  person-written reason in `data/curated/`.
- No in-scope basin has more than 25 km stranded.

The thresholds are accepted, and are to be revisited after WP3. The River Nith and River Earn
basin groups are estuary amalgams and are left out of the count (R-02).

## The edit loop (D-107)

- **Try a correction:** put it in a directory, in the format of `data/curated/`, and run
  `bin/rewt preview <dir>`. About 10 seconds; writes nothing.
- **Apply it:** add it to `data/curated/` and `bin/rewt build`. Estimated at about
  4½ minutes from stage times: `basins` 129 s, `audit` 66 s, tests 35 s, the rest under
  30 s. `terrain` (12½ minutes) is not rerun. If this is still too slow, the next target
  is splitting the scope decision out of `basins`.
- `sea` is **held** (`build.hold` in `conf/params.yml`) until WP7.
- `rewt check` fails on one test, the estuary amalgams (R-02), which is parked.

## Dividing by basin

Not a unit for recalculation. 655 network edges cross from one basin to another, and
following them joins 212 basins (Thames, Trent, Great Ouse, Wye and others) into one
connected group holding 87,253 of the 115,379 edges that touch an in-scope basin. 52,001 of 194,930 edges have no
basin at one end and were left out, so the true grouping can only be as large or larger.
Some crossings may be artefacts of the terrain-derived boundaries; this was not checked.

It would also gain little: the reachability crawl takes about a second for the whole
country. **Basins remain the unit for dividing the human work** and for reporting.

*(Edge counts in this section are from the 4 September build.)*

## Work packages, in order

| # | Work | Done when | Size |
|---|---|---|---|
| WP0 | **Fast, correct edit loop** (D-107, D-108, D-109). | **Done** | |
| WP1 | **Yardstick.** Audit reports stranded and sea-only length separately per basin, and ranks dead ends by stranded km. Explain the move from 93.80% (D-063) to 93.58%. | Reproduces the figures above | 0.5 day |
| WP2 | **Judging page.** Per dead end: network, Canal & River Trust structures, refused crossings, water polygons, modern backdrop and six-inch. Emits rows for `data/curated/`, previewed with WP0(b). | One defect goes from queue to applied correction and survives a rebuild | 2–3 days |
| WP3 | **Largest dead ends by hand.** The 13 stranding 50 km or more, then the 74 stranding 10 km or more. Rebuild per batch: clearing an outlet exposes faults upstream. | Per-basin table, each place looked at on the map | 2–4 days |
| WP4 | **Canals** (1,101 km stranded). Junctions where components touch, connections at recorded structures, two-way summit pounds (R-07). | Stranded canal km falls | 2–3 days |
| WP5 | **Water-body gaps** (R-08): medial-axis links only where the survey gives no route. | Lake-arriving dead ends fall | 2 days |
| WP6 | **General join rules** (R-04, R-05, R-06); re-examine the 16 connectors climbing over 2 m. | The examples in `rules/0001.md` resolve | 2 days |
| WP7 | **Close out.** Full rebuild including sea; every shortfall named. | `PLAN.md` §9 checklist | 1–2 days |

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

## Decided (7 December 2026)

1. **The six-inch map may be evidence for a Stage 1 patch**, only to locate a present-day
   connection, with the sheet cited and no date. An old course that differs waits for Stage 2.
2. **The judging page is local or behind the tracer sign-in** (D-043).
3. **The thresholds above stand** until reviewed after WP3.
4. **One implementer and one independent reviewer**, not the six roles of `TEAM.md`.
