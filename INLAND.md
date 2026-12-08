# Current phase: make the inland network drain

> **Changed 7 December 2026 (D-114):** the aim is now the network as it stood before the
> canals. A plan for that is being drawn up; the work packages below are on hold, and
> places need not be judged by hand meanwhile.
>
> **Separate and under way (D-115):** tracing the valleys since drowned by reservoirs, at
> <https://docuracy.github.io/REWT/trace/#cls=reservoir>.
>
> **Also under way (D-114):** tracing past the gaps the canals' removal leaves, at
> <https://docuracy.github.io/REWT/trace/#cls=canal>. `tools/precanal/run.py` now reads
> both (D-121): a canal or reservoir trace whose ends reach the network becomes a link of
> origin `traced` in the pre-canal run, and a canal skip is applied or reported. The build
> reads neither.
>
> **The pre-canal run (D-121)** marks canals per stretch, from the evidence, saying which
> evidence decided each verdict, in an `open` mode (what the public task list is made
> from) and a `full` mode that adds the restricted set's data, whose results stay in `data/`.

Agreed 7 December 2026. **WP0, WP1 and WP2 are done. WP3 is under way.** `PLAN.md` remains the specification;
this file says what is being worked on now and what is not. Coastal connections follow later.

## Goal and definition of done

"Stranded" means in-scope network reaching neither tidal water nor the sea layer. It is **1,514 km** now,
down from 3,765 km: 36 judgements of places, and level canals made two-way (D-112). It
was 1,501 km leaving out the River Nith and River Earn estuary amalgams (R-02); D-120
split them into catchments that are out of scope, and added 14 km: four dead ends,
10 km, in network it brought into scope, and 3 km more behind existing ones. A further 2,559 km reaches the sea layer
only; that is coastal, and is reported but not
worked on. Every build writes these figures and the ranked queue to `published/audit/`
(`inland.json`, `inland_basins.csv`, `inland_queue.csv`).

The 4 September build had 3,894 km: 62 km of that was duplicated line (D-108) and 67 km is
the two excluded groups. Neither change is a repair.

- Stranded length is under 400 km.
- Every inland dead end stranding 5 km or more (81 today) is closed, or has a
  person-written reason in `data/curated/`.
- No in-scope basin has more than 25 km stranded (8 do today).

The thresholds are accepted, and are to be revisited after WP3.

## The edit loop (D-107)

- **Try a correction:** put it in a directory, in the format of `data/curated/`, and run
  `bin/rewt preview <dir>`. About 10 seconds; writes nothing.
- **Or use the judging page** (`tools/judge/README.md`), which does both from the map.
- **Apply it:** add it to `data/curated/` and `bin/rewt build`. About 4½ minutes
  (262 s measured): `basins` 130 s, `audit` 66 s, tests 33 s, the rest under 35 s. `terrain` (12½ minutes) is not rerun. If this is still too slow, the next target
  is splitting the scope decision out of `basins`.
- `sea` is **held** (`build.hold` in `conf/params.yml`) until WP7.
- `rewt check` passes; the estuary amalgams (R-02) were fixed by D-120.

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
| WP1 | **Yardstick** (D-110). | **Done** | |
| WP2 | **Judging page** (D-111): `tools/judge/`. | **Done** | |
| WP3 | **Largest dead ends by hand.** The 13 stranding 50 km or more, then the 74 stranding 10 km or more. Rebuild per batch: clearing an outlet exposes faults upstream. | Per-basin table, each place looked at on the map | 2–4 days |
| WP4 | **Canals** (1,101 km stranded). Junctions where components touch, connections at recorded structures, two-way level pounds (done, D-112); the 42 connectors across culverts. | Stranded canal km falls | 2–3 days |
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
