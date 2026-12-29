# After the review: picking up (22 Dec 2026)

Goal (D-126): an open, fully connected c.1550 England-and-Wales network, then a flow model. Read D-126 and D-127.

## Your decisions, before or while you finish the review
1. **The 65 suggested stand-ins** on the review lists (`auto` events, "suggested stand-in"): accept (Proxy), or Remove. Any verdict replaces the suggestion.
2. **Undetermined canal features** (kept, listed): each needs Proxy, Remove or Reviewed.
3. **Irwell piece, 432 km at Manchester**: cut off by Ship Canal and Bent Lanes Brook links you deleted. Restore, trace a connection, or accept.
4. **Three old canal verdicts that no longer resolve**: Market Weighton (x2), Exeter Canal, Gloucester and Sharpness (x2). Re-enter them.
5. **Licence of the 627 traced lines** (D-037, NLS terms): decide before release; the Pages `evidence.md` and the manifest must say the same thing.
6. **Unconnected queue** (new tab, D-128): 242 pieces, 298 km that OS Open Rivers never connected and the rules could not repair. Trace the gap, delete a made channel, or leave a real sink (Mossdale Beck and a few karst or kettle-hole cases). What you leave is `water = isolated` in the flow file and stays out of the flow model.
7. **The 130 rule joins and 15 coastal outlets** (`tools/precanal/joins-isolated.csv`, `outlets-isolated.csv`) are provisional: glance at any that look wrong and delete the row. Bulbourne/Gade (21 km) and the made channels (Hutchinson's Goit and others) were left to you.

## Then, in this order (repo root, `.venv/bin/python`)
1. Export your tracer log from the UI; fold it into `data/interim/precanal/traces/rewt-tracer-docuracy.jsonl` (the browser log has reset before; the server replays what it is sent).
2. `tools/tracer/infer_names.py` (names unnamed traced runs where the evidence is plain; deterministic, never overrides a hand name), then `tools/tracer/release.py standins` (suggestions are regenerated; judged features are skipped), then `release.py export`.
3. `tools/tracer/flow.py` writes `release/rewt-c1550-open-flow.gpkg` and `flow.json`; then `python -m tools.flowmodel.postprocess` splits links where OpenMap Local's tidal water begins (D-132) and, at a release, `--write-ledger LABEL` issues permanent ids. Then the flow model: `condition`, `catchments`, `model`, `landcover`, `tidal`, `model` (see D-130, D-131).
4. Read `flow.json`: `cut_off_to_review` should be 0 (849 km now) and `isolated` is what you chose to leave; `rooted_links_without_a_path`, `rooted_sinks_not_outlets` and `rooted_links_in_directed_cycles` should be 0 (one 581 m OS self-loop is known); check `flipped_against_os_km` (99.5 km now) and list those links.
5. `.venv/bin/python -m pytest -q` (about 7 minutes), then commit and push.

## For the flow model itself (not built; D-002 kept it out of Stage 1)
- 44 basin systems have several outlets (Humber, Severn/Wye/Avon, Thames): needs a per-basin terminal rule, or tidal links as a sink zone.
- 1,006 nodes divide the flow (braids, distributaries): needs a main-stem or split rule. Do not use `graph.length_above` for accumulation; it double-counts braids.
- Directions of traced lines, level canals and joins are assigned from the network, not surveyed (`direction_source`). The DEM is a screen only (D-007).
- Fens and Levels: no blanket treatment since D-134 (only drain/sewer/dyke names, the great Fen cuts and the low Gwent Levels are `managed`); Till, Tweed and Liddel Water drain through Scotland.
- 13,334 nodes have no elevation, and all nodes made by edits.
- Strahler or accumulation checks to add: total at the outlets equals network length; Severn, Thames, Trent and Great Ouse mouths carry their basins.

## Release housekeeping
- Release notes are not written. They may only acknowledge that the restricted canal dataset exists and propose a later temporal extension.
- `docs/trace/tasks/restricted/` must leave git history before the repository goes public (D-123); `docs/trace/js/queue.js:51` loads `restricted/severed.json` and must lose that class.
- Pages is off and its workflows are disabled; leave them until you say. The site was rewritten but not rendered (no Jekyll here). Open items from that rewrite: the "Temporally" name, the viewer's epoch selector, "1540 goes first" in `epochs.md`, OpenHistoricalMap credit (the 3 adopted lines are left out by default), `tracer.md` describing a public tracer, and old repair counts in `scale.md`.
- The tracer server runs in open mode on 8765 (`bin/trace`); `tests/editor_ux.py` has one known data-dependent failure.

## Option noted: OpenMap Local as a gap-filling source (22 Dec 2026)
OpenMap Local (1:10,000, OGL) has no topology, direction or reliable names, so it is not a base network, but it draws water continuously across many Open Rivers gaps. Fable's tier, not applied: bridge a gap where OpenMap Local `surface_water_line`/`surface_water_area` features form a continuous chain at 15 m (then 40 m, gap up to 500 m) tolerance. It linked 160 pieces (244 km) at 2/15 m and 28 (24 km) at 40 m, but can join unrelated ditches on flat land and passes near removed canals and reservoirs, so each join needs a person's glance. Consider it for the "Unconnected" queue after the review. Scripts: `/tmp/claude-1000/s/336678991875/scratchpad/iso/fable/` (not durable; the CSV is `pieces_classified.csv`).
