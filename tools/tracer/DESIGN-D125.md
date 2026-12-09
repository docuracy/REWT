# The network editor (D-125): design and interface contract

Stephen's brief, 9 Dec 2026 (the task-by-task tracer is superseded):

* The FULL modern network (OS Open Rivers, sea network excluded for now) is on the map all
  the time, not one task at a time. After every edit he must SEE the effect on connectedness
  (what still reaches an outlet, what is cut off). He works from the coast upstream.
* Same basemaps as now (`docs/trace/backdrops.json`, `composite.js`, `config.js`).
* Tools as in the sibling repo `../beat` tracer (READ ONLY there; port the semantics, never
  write to it): draw with the spline tracer (already ported), REALIGN an existing section,
  SPLIT a section, DELETE a section, AUTOJOIN at nodes.
* Aim: a c.1550 network (target "before the Exeter Canal", `precanal.built_before: 1564`).
* Sections the restricted set marks as canal are HIGHLIGHTED; each can be marked an ACCEPTABLE PROXY for
  a lost medieval channel. Reservoirs likewise (rarely accepted).
* OHM channels are a SEPARATE, hideable layer, UNLINKED to the network; clicking an OHM section
  ADOPTS it into our network.
* A LIST of unreviewed canal / reservoir features that can be stepped through.

Everything is local (`bin/trace`, 127.0.0.1). restricted-set-derived answers never leave this
machine (D-117, D-123). The event log (IndexedDB + export, `docs/trace/js/log.js`) is the
only record; the server writes nothing and replays the log it is sent. Run from repo root with
`.venv/bin/python`. DuckDB is single-writer: only `Network()` in `tools/precanal/run.py`
reads it, once, at server start.

## Event log additions (all are `act: "edit"` unless stated; common fields uuid/ts as now)

Existing, kept: `{act:'edit', link_ids:[...], to:'remove'|'restore'|'unset'}`; `act:'trace'`
(a drawn channel, CRS84 LineString + spline metadata), `act:'withdraw'`.

New `op` field on `act:'edit'` (events without `op` are the old form and mean `to`):

| op | fields | meaning |
|---|---|---|
| `split` | `link_id`, `lon`,`lat` | cut the link in two at the point nearest (lon,lat). The two children get ids `<link_id>~<uuid8>a` / `~b`. Deterministic on replay. |
| `realign` | `link_id`, `geometry` (CRS84 LineString), spline metadata | replace the link's geometry; id kept; ends autojoin. |
| `delete` | `link_ids` | = `to:'remove'` (alias; `unset` undoes). Works on split children and drawn/adopted links too. |
| `adopt` | `ohm_id`, `geometry`, `name` | add a link from an OHM section; ends autojoin. id `ohm~<ohm_id>`. |
| `review` | `feature_id`, `verdict:'proxy'\|'remove'\|'unset'` | decision on a canal/reservoir feature. `proxy` = keep its links as stand-in for a lost channel; `remove` = take them out; `unset` = back to unreviewed. |

Autojoin: an end of a drawn / realigned / adopted line within `trace_snap_m` of a network
node joins that node; within it of the MIDDLE of a kept link, that link is split there and the
end joins the new node (the existing `traces.py` rule, now applied to all four ops).

## Server API (`tools/tracer/serve.py`, POST JSON, same Origin/Host guard as now)

Every request carries `events` (the page's whole log filtered to the acts above) and
`policy: {flagged: 'removed'|'present'}`; default `removed`: canal/reservoir-flagged links not
marked `proxy` count as removed for CONNECTEDNESS (they are still drawn, highlighted, and the
user can flip the policy). The server caches the replayed state by a stamp of the events+policy.

* `/api/channels` `{bbox:[w,s,e,n]}` -> GeoJSON FeatureCollection of every link in the box.
  Properties: `link_id, name, form, state` (`water` reaches an outlet | `cutoff` | `removed` |
  `join` | `new` drawn/adopted), `flag` (`''|'canal'|'reservoir'`), `feature_id` (or ''),
  `decision` (`''|'proxy'|'remove'`), `why`, `edited` (the user's own op on it, or ''),
  `km`. Plus top-level `summary` {outlets, connected_km, cutoff_km, edits}. Box > 60 km: an overview (important links, simplified; cut-off and edited always drawn), not `tooBig`.
* `/api/summary` `{}` -> the `summary` only (cheap; the page polls after each edit).
* `/api/review` `{kind:'canal'|'reservoir'|'cutoff'}` -> ordered list (downstream/coast first) of
  UNREVIEWED features: `feature_id, name, km, lon, lat, bbox, why, flag, state` (+ `n_links`).
  `cutoff` lists cut-off connected pieces so he can step to what an edit left stranded.
* `/api/ohm` `{bbox}` -> GeoJSON of OHM channels in the box (unlinked), props `ohm_id, name,
  adopted:bool`. OHM is CC BY-SA 2.0 data in the gitignored `data/` tree; never committed.
* `/api/reservoir` `{feature_id}` -> the water-body outline (CRS84 Polygon) and metadata.
* Replay must be fast: target <1.5 s per edit on the whole network (scipy connected
  components on the alive graph with outlets joined; do NOT re-run `decide()` per request).
  Measure and report the real figure.

## Pipeline

`tools/precanal/traces.py` / `run.py` read the same new ops so `bin/rewt precanal` and the
server give the same network for the same log (one shared function, not two copies). Tests
in `tests/test_precanal.py` (or a new `tests/test_netedit.py`).

## Frontend (`docs/trace/`)

* One page, one map, the whole network (zoom >= ~9.5 for lines; a low-zoom overview of cut-off
  pieces is welcome). Network layer replaces `channels.js` (rename `network.js`). Colours:
  connected blue, cut off purple, removed red dashed, new green, canal-flag orange outline,
  reservoir-flag teal outline, proxy = hatched/gold. Hover shows name/state/why.
* Tools (buttons + keys): Draw (T, existing spline tracer), Realign (R), Split (S), Delete (D),
  Adopt OHM (click an OHM line), Proxy/Remove on a flagged feature (P / X). Undo (Ctrl+Z)
  appends an `unset`/withdraw, never rewrites the log. Every recorded op refreshes the network
  layer and the summary strip ("connected 41,200 km - cut off 1,980 km").
* Review panel: kinds canal / reservoir / cut-off; Next/Previous; each item flies the map to the
  feature; verdict buttons Proxy / Remove / Skip.
* OHM layer: its own toggle, off by default, never feeds connectedness.
* Basemaps, the GitHub-PAT sign-in, export, hold/publish: unchanged.

## Ownership (parallel work; do not edit another owner's files)

* A (backend): `tools/tracer/serve.py`, `tools/tracer/netstate.py` (new), `tools/precanal/traces.py`,
  `tools/precanal/run.py`, tests.
* B1 (editor core): `docs/trace/index.html`, `js/app.js`, `js/network.js` (replaces channels.js),
  `js/tracer.js`, `js/spline.js`, `js/log.js`, `js/queue.js`, `js/config.js`, `tools/tracer/check_*.mjs`.
* B2 (review + OHM + reservoirs UI): NEW `js/review.js`, `js/ohm.js`, `js/reservoir.js`; B1 wires
  them: `initReview({map, events, record, say, canEdit}) -> {refresh()}`,
  `initOhm({map, events, record, say}) -> {show(on), refresh()}`; each adds its own MapLibre
  control top-left and uses the shared `record(op)` for events and `events()` for the log.
* C (data): NEW `tools/tracer/ohm.py` (`load() -> GeoDataFrame EPSG:27700: ohm_id,name,geometry`;
  England & Wales waterways only, from whatever OHM extract is already in `data/`; see memory
  `ohm-waterways-england-wales.md`) and `tools/tracer/reservoirs.py`
  (`features(net) -> list[dict(feature_id,name,polygon_27700,link_idx:np.ndarray)]`, the water
  bodies of `gen_reservoirs.py` plus the links through them), and the restricted set-canal features:
  `canal_features(net, key, v) -> list[dict(feature_id,name,link_idx,km)]` grouping flagged links
  into reviewable stretches (reuse `precanal/run.py` verdicts; do not change its rules).

No one commits; the lead commits. Nobody kills or restarts the user's server on port 8765, and
nobody uses `pkill -f`/`pgrep -f` patterns that can match their own shell. Tests use ports
>= 9000, never a real GitHub token, and abort every non-GET to api.github.com.

## Changes (agent A, backend)

* `act:'trace'` of ANY task id (or none) is now a link, id `tr~<uuid8>` (first 8 alphanumerics
  of the event uuid). Split children are `<id>~<uuid8>a|b` with the SPLITTING event's uuid8;
  adopt is `ohm~<ohm_id>`. A realigned link keeps its id.
* Op fields are read from `payload` first, else from the event itself. `geometry` may be a bare
  LineString, a Feature, or (trace) the annotation selector.
* An op naming a link that has since been split reaches its pieces (delete/restore/unset: all of
  them; realign: the piece nearest the new line). `review` is per feature, so it follows splits.
* Precedence for connectedness: the user's own remove/restore on a link, then the review verdict
  (`remove` / `proxy`), then `policy.flagged`. `restore` keeps a flagged link even under `removed`.
* `/api/channels` features carry one extra property, `connected` (bool): a drawn/adopted link has
  state `new` whether or not it reaches an outlet; this says whether it does. `join` features
  (the rule's short bridges, straight lines) have only `state:'join'`.
* Summary also has `joins` (count of rule bridges). `cutoff_km` counts only water that reached an
  outlet in today's network (plus new links), so OS streams that never drained do not count.
* `/api/review` accepts optional `limit` (default 500) and returns `{kind, total, items}`.
  `cutoff` items have `feature_id` `cut:<hash>`, `flag:''`; listing is coast-first (graph
  distance from the nearest outlet).
* `/api/ohm` returns `{type, features, available}`; if `ohm.py` fails: `available:false`,
  `features:[]`, `error`. `/api/reservoir` returns `{available, found, feature_id, name,
  geometry (CRS84 Polygon), n_links, km}`. Box limit is 60 km (`tooBig`).
* Reservoir links are flagged (`flag:'reservoir'`) and, under the default policy, count as removed
  for connectedness until a `proxy` verdict, as the brief says.
