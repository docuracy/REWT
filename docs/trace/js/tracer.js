/**
 * A georeferenced tracer for MapLibre — REWT.
 *
 * THE DRAWING MODEL IS THE ONE IN THE OWNER'S `beat` TRACER, copied from its
 * `docs/js/tracer/editor.js` (trace mode) and `edits.js` (the spline), December 2026, so
 * that the two tools draw alike and one pair of hands need learn only one:
 *
 *   click          place a point; the line is a spline through the points
 *   Ctrl/Cmd+click that point is a sharp corner
 *   Shift+click    that point is kept smooth however sharply the line turns
 *   Alt+click      no snapping: the point stays exactly where it was clicked
 *   L              spline <-> straight segments
 *   Enter, or a click on the last point      finish
 *   Backspace      drop the last point
 *   Esc            discard the unfinished line; again, stop tracing
 *
 * A turn of more than CORNER_DEG at a point is a corner without being asked. A point
 * clicked near a line or node the caller offers snaps onto it. Dragging always pans.
 *
 * REWT's two assists read the sheet and are layered on that model, off by default:
 * *follow the ink* replaces the segment into a new point by the path through the ink
 * (`livewire.js`), and *centring* moves a new point to the middle of a two-bank channel
 * (`ink.js`). Alt switches both off for the point, as it does snapping; Shift keeps the
 * segment into the point a spline rather than an ink path.
 *
 * The origin of every vertex — clicked, centred, snapped (followed the ink), shaped or
 * interpolated (curve) — is **visible while tracing** rather than only recorded in the
 * file: a provenance field that only a later reader sees does nothing for the person
 * deciding, in the moment, whether to trust the line.
 *
 * DESIGN CONSTRAINT, kept: this module knows nothing about rivers. It is given a map, a
 * way to find the current backdrop, things to snap to and a callback; it hands back
 * coordinates and provenance. What a trace MEANS belongs to the caller.
 */

import { smoothRun, SMOOTH_DEFAULTS } from './smooth.js';
import { loadPatch, patchPixel, patchLonLat, centreOnTransect, metresPerPixel } from './ink.js';
import { snapSegment, LIVEWIRE_DEFAULTS } from './livewire.js';
import { splineThrough, splineCorners, maxDeviationM, CORNER_DEG, SPLINE_DEFAULTS }
  from './spline.js';

const SRC = 'trace-src';
const SRC_CANDIDATE = 'trace-candidate-src';
const SRC_VERTEX = 'trace-vertex-src';
const SRC_POINT = 'trace-point-src';     // the clicked points: corner, smooth, snapped
const SRC_SNAP = 'trace-snap-src';       // the ring showing where the next click will land

export const SNAP_PX_DEFAULT = 12;
/* A click this close to the last point finishes the line (beat). */
const FINISH_PX = 6;

const emptyFC = () => ({ type: 'FeatureCollection', features: [] });
const point = (coordinates, properties = {}) => ({
  type: 'Feature', properties, geometry: { type: 'Point', coordinates } });
const line = (coordinates) => (coordinates.length >= 2
  ? { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates } }
  : emptyFC());

/* Typing in a field must not draw: the same test the page's other shortcuts use. */
export const typingIn = (t) => Boolean(t && (t.isContentEditable
  || /^(TEXTAREA|SELECT)$/.test(t.tagName)
  || (t.tagName === 'INPUT' && t.type !== 'range' && t.type !== 'checkbox')));

/**
 * THE FOUR VERTEX STATES, AS DATA RATHER THAN AS FOUR HAND-WRITTEN STYLE EXPRESSIONS.
 *
 * `r` is the marker's radius and `stroke` its width, so its outer edge is `r + stroke`
 * and the white casing must begin exactly there — flush, covering nothing. I got that
 * wrong by hand the first time a fourth state was added, giving `interpolated` a casing
 * at 2.2 against an outer edge of 3.6, so the ring sat INSIDE the marker it was meant to
 * protect. It would have rendered as a slightly muddier dot and nothing would have
 * complained. `check_spline.mjs` asserts the invariant now instead of me re-deriving it.
 *
 * Sizes ARE the hierarchy: a click is a judgement and is largest; an interpolated point
 * is nobody's decision and is smallest. Colour is checked separately, in the palette
 * audit, because "they look different to me" is not evidence.
 */
/**
 * The origin of every point on the curve: `interpolated` where the spline invented one,
 * and OTHERWISE WHATEVER THE PLACED POINT ALREADY WAS.
 *
 * Pure, and exported, so the mapping can be checked without a map. The temptation is to
 * call a control point `clicked` — it is a control point, after all — and that would
 * silently demote every centred and snapped vertex the moment splining was switched on,
 * rewriting the provenance of work the assists had done. The curve passing through a
 * centred vertex does not make it a click.
 */
export function curveOrigins(controlIndex, placed, splineOrigins) {
  return controlIndex.map((ci, i) => (ci >= 0
    ? (placed[ci] || 'clicked')
    /* The spline's own verdict on the points it added, not a constant. */
    : (splineOrigins?.[i] || 'interpolated')));
}

export const VERTEX_GEOMETRY = {
  clicked:      { r: 5,   stroke: 2   },
  centred:      { r: 5,   stroke: 2   },
  snapped:      { r: 2.5, stroke: 2   },
  shaped:       { r: 2.4, stroke: 1.5 },
  interpolated: { r: 2.2, stroke: 1.4 },
};

/** The casing radius for each state: flush with the marker's outer edge, by construction. */
export const casingRadius = (o) => VERTEX_GEOMETRY[o].r + VERTEX_GEOMETRY[o].stroke;

const byOrigin = (pick, fallback) => ['match', ['get', 'origin'],
  'interpolated', pick('interpolated'),
  'shaped', pick('shaped'),
  'snapped', pick('snapped'),
  'centred', pick('centred'),
  fallback];

/**
 * What a screen position snaps to: a node first, then the nearest point of a line, within
 * `px` pixels (beat's order). `targets` is `{ nodes: [lonlat], lines: [{coords, bbox}] }`;
 * `project` takes lon/lat to pixels; `box` is the lon/lat square `px` round the cursor,
 * so that only what could be near is projected. Returns `{ kind, ll }` or null.
 */
export function snapTarget(at, targets, { px, project, box }) {
  if (!px || !targets) return null;
  const [w, s, e, n] = box;
  let best = null, bd = px;
  for (const ll of targets.nodes) {
    if (ll[0] < w || ll[0] > e || ll[1] < s || ll[1] > n) continue;
    const q = project(ll), d = Math.hypot(q.x - at.x, q.y - at.y);
    if (d <= bd) { bd = d; best = { kind: 'node', ll: [ll[0], ll[1]] }; }
  }
  if (best) return best;
  for (const { coords, bbox } of targets.lines) {
    if (bbox[0] > e || bbox[2] < w || bbox[1] > n || bbox[3] < s) continue;
    let a = project(coords[0]);
    for (let i = 1; i < coords.length; i++) {
      const b = project(coords[i]);
      const vx = b.x - a.x, vy = b.y - a.y, l2 = vx * vx + vy * vy;
      const t = l2 ? Math.max(0, Math.min(1, ((at.x - a.x) * vx + (at.y - a.y) * vy) / l2)) : 0;
      const d = Math.hypot(at.x - a.x - t * vx, at.y - a.y - t * vy);
      if (d <= bd) {
        const p = coords[i - 1], q = coords[i];
        bd = d;
        best = { kind: 'edge', ll: [p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])] };
      }
      a = b;
    }
  }
  return best;
}

/**
 * The line the placed points describe. Each point is `{ ll, origin, flag, path }`: `flag`
 * is 'corner', 'smooth' or null; `path` is the ink-followed run INTO the point, which is
 * drawn as it is, so the spline is made separately either side of it.
 *
 * Returns the coordinates, the origin of each, `at` (the point index of each coordinate,
 * or -1), the corner indices and a function measuring how far the polyline is from the
 * curve. The preview and the record are both this one function.
 */
export function buildCourse(points, { splining = true,
  toleranceM = SPLINE_DEFAULTS.toleranceM } = {}) {
  const ctl = points.map((p) => p.ll);
  const marked = (f) => points.map((p, i) => (p.flag === f ? i : -1)).filter((i) => i >= 0);
  const corners = splining
    ? splineCorners(ctl, marked('corner'), CORNER_DEG, marked('smooth')) : [];
  const interiorMark = (i) => Boolean(i > 0 && i < points.length - 1 && points[i]?.flag);
  const coords = [], origins = [], at = [], runs = [];
  const add = (c, origin, i) => { coords.push(c); origins.push(origin); at.push(i); };

  let first = 0;
  for (let i = 1; i <= points.length; i++) {
    if (i < points.length && !points[i].path) continue;
    const run = points.slice(first, i);
    if (splining) {
      const control = ctl.slice(first, i);
      const opts = { toleranceM,
        corners: corners.map((c) => c - first).filter((c) => c > 0 && c < control.length - 1) };
      const r = splineThrough(control, opts);
      const o = curveOrigins(r.controlIndex, run.map((p) => p.origin), r.origins);
      let before = first;
      r.coords.forEach((c, k) => {
        const ci = r.controlIndex[k];
        if (ci >= 0) { before = first + ci; add(c, o[k], before); return; }
        /* Curve beside a point the person marked is curve they shaped. */
        add(c, interiorMark(before) || interiorMark(before + 1) ? 'shaped' : o[k], -1);
      });
      runs.push({ control, result: r, opts });
    } else {
      run.forEach((p, k) => add(p.ll, p.origin, first + k));
    }
    if (i < points.length) points[i].path.forEach((c) => add(c, 'snapped', -1));
    first = i;
  }
  return {
    coords, origins, at, corners,
    deviationM: () => Math.max(0, ...runs.map((r) => maxDeviationM(r.control, r.result, r.opts))),
  };
}

export function createTracer({ map, backdrop, tileSource, snapTargets, onChange,
  centring = false, snapping = false, splining = true, snapPx = SNAP_PX_DEFAULT,
  snapWhere = 'ends', smoothInkM = SMOOTH_DEFAULTS.sigmaM }) {
  const state = {
    active: false,
    smoothInkM,                   // metres of smoothing on followed-ink runs; 0 is off
    /* SNAPPING TO INK IS A SEPARATE SWITCH FROM TRACING: the ink runs out, forks, or is
       crossed by a road, and there the only honest line is the one a person draws. */
    snapping,
    centring,
    /* Spline or straight segments, as beat's `L`. The curve reads nothing from the sheet:
       it is drawn on the argument that a straight segment between two clicks is ALSO an
       invention, one that round a bend is simply false. */
    splining,
    snapPx,                       // snapping to the caller's lines and nodes; 0 is off
    /* WHERE SNAPPING APPLIES. 'ends' (default): only the first point snaps when clicked, and the
       last when the line is finished. A line drawn to replace a channel runs close to the old
       links, and a middle vertex pulled onto their sparse nodes is a kink; the network joins
       only at the ends anyway. 'all' is every click (beat's behaviour). Alt-click never snaps. */
    snapWhere: snapWhere === 'all' ? 'all' : 'ends',
    /* SHARED WITH THE LIVEWIRE'S `simplifyM` ON PURPOSE. */
    splineToleranceM: SPLINE_DEFAULTS.toleranceM,
    points: [],                   // { ll, origin, flag, nosnap, snap, path, inkMode }
    done: false,                  // finished and waiting to be recorded
    hover: null,                  // the point a click would add, for the preview
    snapMark: null,
    lastSnap: null,               // what the livewire last said
    lastCentre: null,
    snapAt: 0,
    patch: null,
    patchKey: null,
    busy: false,
  };

  /* Adding a source before the style is ready throws. Try and retry on `styledata` rather
     than testing `isStyleLoaded()`, which stays false while ANY source is resolving — a
     single unrelated source that never resolves would disable the tracer permanently on a
     map that is otherwise perfectly usable. */
  let pending = false;
  function retryLater() {
    if (pending) return;
    pending = true;
    map.once('styledata', () => { pending = false; if (ensureLayers()) redraw(); else retryLater(); });
  }

  function ensureLayers() {
    if (map.getLayer('trace-snap')) return true;
    try {
      for (const id of [SRC, SRC_CANDIDATE, SRC_VERTEX, SRC_POINT, SRC_SNAP]) {
        if (!map.getSource(id)) map.addSource(id, { type: 'geojson', data: emptyFC() });
      }
      map.addLayer({ id: 'trace-line', type: 'line', source: SRC,
        paint: { 'line-color': '#ff3b6b', 'line-width': 3, 'line-opacity': 0.95 } });
      map.addLayer({ id: 'trace-candidate', type: 'line', source: SRC_CANDIDATE,
        /* Dashed, because it is not committed. */
        paint: { 'line-color': '#ff3b6b', 'line-width': 2, 'line-dasharray': [2, 2], 'line-opacity': 0.8 } });
      /* A CASING, BECAUSE THE GROUND IS THE COMPETITOR AND NOT THE OTHER MARKERS.
         The three origin colours separate from each other well past threshold — but they
         are drawn ON a historic sheet, which is 20–30% ink, and a marker landing on a
         hachure, a parish boundary or a block of stipple is competing with that. Measured
         against ink sampled from real NLS six-inch tiles rather than guessed at
         (rewt-fc's `GROUNDS`, tools/palette_audit.py):

             on the worst real ink, worst vision type
               clicked   dE  1.9 on #878070 (protan)   <- BELOW the just-noticeable difference
               centred   dE 31.1
               snapped   dE 23.3

         The worst case falls on the marker that matters MOST — the person's own
         judgement, the only thing the display obligation exists to distinguish — while
         the two machine-placed states are safe. The wrong way round, and mechanically so:
         `clicked` is the one marker drawn SOLID in its own colour, so it is wholly against
         the ground, where the other two are white-filled and carry their own pale
         interior. A white casing gives all three that interior. Measured after:

               clicked 30.8   centred 26.9   snapped 39.3   (against the casing)
               casing vs the four sampled inks   33.5 / 43.0 / 51.3 / 55.7
               casing vs paper                    4.4   <- correctly invisible where
                                                            nothing is wrong

         Both of those lines are constraints, in opposite directions. The ring is 2 px, so
         its OUTER edge is casing-against-ink and not marker-against-casing: it has to
         clear the ink on its own account rather than merely give the marker something to
         sit on. It does, by 33.5 at worst — better than any of the three markers managed
         unaided. So do not thin the ring or tint it toward the paper to soften it. And do
         not "fix" the 4.4: a ring that showed on blank paper would be decoration, since
         the markers already clear paper at 21.3 and up.

         The same move as the viewer's line casings, for the same reason. Ring geometry is
         flush with the marker and does not overlap it: marker 5+2 px, casing 7..9;
         snapped marker 2.5+2, casing 4.5..6.5. */
      map.addLayer({ id: 'trace-vertex-casing', type: 'circle', source: SRC_VERTEX,
        paint: {
          'circle-color': 'rgba(0,0,0,0)',
          'circle-radius': byOrigin(casingRadius, casingRadius('clicked')),
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 2,
          'circle-stroke-opacity': 0.95,
        } });
      map.addLayer({ id: 'trace-vertices', type: 'circle', source: SRC_VERTEX,
        paint: {
          /* ── MEASURED FOR COLOUR VISION, NOT CHOSEN BY EYE ─────────────────────────
             The whole display obligation is carried by these three, so "they look
             different to me" is not evidence. Run through `tools/palette_audit.py`
             (rewt-fc's, which found the viewer's `form` theme collapsing to one colour),
             CIEDE2000 separation under normal, protan, deutan and tritan vision:

                clicked vs centred   worst 34.4 (protan)
                clicked vs snapped   worst 35.8 (normal)
                centred vs snapped   worst 16.4 (deutan)   <- the tightest pair

             All clear the tool's threshold of 15. Marker against marker is only the easy
             half, though, and measuring it alone is what let the ink failure through —
             see the casing above, and `against_ground` for the half that decides it. The tightest pair is the one that
             matters least — both are machine-placed — while **a person's vertex against a
             machine's, which is the distinction the design rests on, is the widest.**
             Shape carries it too: clicked is solid and 5 px, the others hollow, snapped
             2.5 px. Colour alone would still be a single point of failure.

             THE DISPLAY OBLIGATION, not decoration. A vertex a person put down and one an
             algorithm moved are different evidence, and the person most likely to
             over-trust the second is the contributor, in the moment, with the line in
             front of them. Clicked reads solid; centred reads hollow. */
          'circle-color': ['case', ['==', ['get', 'origin'], 'clicked'], '#ff3b6b', '#ffffff'],
          /* THE FOURTH STATE WAS NOT A FREE CHOICE. Six colours picked by eye all failed
             the threshold against one of the three already here — the space is crowded —
             so it was searched rather than guessed: of 968 colours clearing dE 15 against
             clicked, centred, snapped AND the white casing, this dark neutral measures
             30.5 at worst (clicked 32.4, centred 44.9, snapped 30.5, casing 73.4).

             DARK, YET THE LEAST ASSERTIVE OF THE FOUR. Weight here is carried by SIZE and
             not by washing the colour out — a faint marker would be an unreadable one on a
             sheet that is a fifth ink, which is the mistake the casing exists to undo. So
             it reads as least by being smallest: 2.2 px against snapped's 2.5 and a
             click's 5. */
          'circle-stroke-color': ['match', ['get', 'origin'],
            'centred', '#00b4d8',
            'snapped', '#7a5cff',
            'interpolated', '#2b2b33',
            /* Searched, not chosen: of 604 colours clearing dE 15 against all four
               existing markers and the casing, this measures 26.6 at worst. Deliberately
               the click's own family and deliberately darker — a shaped point is curve
               beside a point a person marked, so it belongs with the human end and
               below it. */
            'shaped', '#880000',
            '#ff3b6b'],
          'circle-stroke-width': byOrigin(o => VERTEX_GEOMETRY[o].stroke, VERTEX_GEOMETRY.clicked.stroke),
          /* A snapped vertex is one of dozens in a run and was nobody's decision; a clicked
             one is a judgement. Drawing them the same size would give the run a visual
             weight it has not earned. */
          'circle-radius': byOrigin(o => VERTEX_GEOMETRY[o].r, VERTEX_GEOMETRY.clicked.r),
        } });
      /* beat's marks, over the origin dots: amber a corner, blue a point forced smooth,
         a ring a point that snapped to a line or node. */
      map.addLayer({ id: 'trace-points', type: 'circle', source: SRC_POINT,
        filter: ['any', ['get', 'corner'], ['get', 'smooth']],
        paint: { 'circle-radius': 5.5, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2,
                 'circle-color': ['case', ['get', 'corner'], '#ffb300', '#2f80ff'] } });
      map.addLayer({ id: 'trace-points-snapped', type: 'circle', source: SRC_POINT,
        filter: ['get', 'snapped'],
        paint: { 'circle-radius': 9, 'circle-color': 'rgba(0,0,0,0)',
                 'circle-stroke-color': '#1b1b1b', 'circle-stroke-width': 1.5 } });
      /* Where the next click lands: white a node, amber a line, as in beat. */
      map.addLayer({ id: 'trace-snap', type: 'circle', source: SRC_SNAP,
        paint: { 'circle-radius': 10, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-width': 3,
                 'circle-stroke-color': ['match', ['get', 'kind'], 'node', '#ffffff', '#ffb300'] } });
      return true;
    } catch {
      retryLater();
      return false;
    }
  }

  const course = (points) => buildCourse(points,
    { splining: state.splining, toleranceM: state.splineToleranceM });

  /* Recomputed from scratch, the whole curve rather than the last span: an interpolating
     spline's shape near a point depends on its NEIGHBOURS. While the cursor is over the
     map the curve runs through it too, so what is shown is what a click would make; the
     part beyond the last placed point is dashed. */
  function redraw() {
    if (!map.getLayer('trace-snap')) return;
    const n = state.points.length;
    const c = course(state.hover ? [...state.points, state.hover] : state.points);
    const cut = state.hover ? c.at.indexOf(n - 1) + 1 : c.coords.length;
    map.getSource(SRC).setData(line(c.coords.slice(0, cut)));
    map.getSource(SRC_CANDIDATE).setData(state.hover ? line(c.coords.slice(cut - 1)) : emptyFC());
    map.getSource(SRC_VERTEX).setData({ type: 'FeatureCollection',
      features: c.coords.slice(0, cut).map((co, i) => point(co, { origin: c.origins[i] || 'clicked' })) });
    const corners = new Set(c.corners);
    map.getSource(SRC_POINT).setData({ type: 'FeatureCollection',
      features: state.points.map((p, i) => point(p.ll, {
        corner: corners.has(i), smooth: p.flag === 'smooth', snapped: Boolean(p.snap) })) });
    map.getSource(SRC_SNAP).setData(state.active && state.snapMark
      ? point(state.snapMark.ll, { kind: state.snapMark.kind }) : emptyFC());
  }

  function summary() {
    const c = course(state.points);
    return {
      active: state.active,
      centring: state.centring,
      snapping: state.snapping,
      splining: state.splining,
      lastSnap: state.lastSnap,
      lastCentre: state.lastCentre,
      busy: state.busy,
      /* TWO COUNTS, NOT ONE. `vertices` is what the person placed and `drawn` is what the
         line holds; reporting only the second would let a curve that quietly quadrupled
         the geometry read as a productive afternoon. */
      vertices: state.points.length,
      drawn: c.coords.length,
      corners: c.corners.length,
      splineDeviationM: state.splining ? c.deviationM() : 0,
    };
  }

  /* Something placed or switched changed: redraw and tell the caller. Moving the cursor
     only redraws. */
  function changed(extra) { redraw(); onChange?.({ ...summary(), ...extra }); }

  /* ── the sheet under the cursor ────────────────────────────────────────────────── */

  /**
   * The sheet's own best resolution, ALWAYS — never the screen's.
   *
   * The lifted module said this and the first REWT version did not do it: it took
   * `min(max, max(14, round(mapZoom)))`, which caps at the layer's maximum but otherwise
   * follows the map. So a contributor at map zoom 16.4 read the six-inch at z16, where
   * 1.48 m per pixel blurs a bank line into the paper and **every vertex is refused with
   * "no bank on both sides"** — measured: 0 of 5 on a real trace at z16, against 2 of 5
   * at z17 on the same trace and the same code.
   *
   * The reader is not looking at what the person is looking at. It is looking at the ink,
   * and the ink was engraved for one scale; there is no version of this where reading a
   * downsampled copy is better. Zoom is a property of the view and irrelevant here.
   */
  function traceZoom(source) {
    return Number(source?.zooms?.[1]) || 18;
  }

  /**
   * The sheet under a SEGMENT, not under a point.
   *
   * The first version centred the patch on the new click with a fixed 140 px radius — about
   * 103 m at z17 — so the moment two clicks were further apart than that, the PREVIOUS
   * vertex fell outside the patch, the path search rejected it as out of bounds, and the
   * segment silently fell back to a straight line. Silently is the word that matters: the
   * livewire worked perfectly when handed a patch that contained both ends, so the bug
   * looked like the algorithm failing when it was the window being too small to see the
   * question.
   *
   * So the patch is centred on the MIDPOINT and sized to hold both ends, the corridor
   * around them, and a margin. A segment too long for a sensible patch is refused by
   * `snapSegment` with a reason, which is the honest answer to a click 400 m from the last.
   */
  async function patchFor(from, to) {
    const source = backdrop();
    if (!source?.tiles || !source.traceable) return null;
    const zoom = traceZoom(source);
    const mid = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2];
    const mPerPx = metresPerPixel(mid[1], zoom);
    const spanPx = Math.hypot(
      (to[0] - from[0]) * Math.cos(mid[1] * Math.PI / 180) * 111320 / mPerPx,
      (to[1] - from[1]) * 110540 / mPerPx);
    /* half the span, plus the corridor, plus a margin for the transects and the search */
    const radiusPx = Math.ceil(spanPx / 2 + (LIVEWIRE_DEFAULTS.corridorM / mPerPx) + 60);
    const key = `${source.id}|${zoom}|${Math.round(mid[0] * 4000)}|${Math.round(mid[1] * 4000)}|${radiusPx}`;
    if (state.patchKey === key && state.patch) return state.patch;
    const tile = tileSource?.() ?? null;
    state.patch = await loadPatch({
      ...(tile ? { tile } : { template: source.tiles }),
      zoom, lon: mid[0], lat: mid[1], radiusPx,
    });
    state.patchKey = state.patch ? key : null;
    return state.patch;
  }

  /* ── placing a point ───────────────────────────────────────────────────────────── */

  /* THE ASSISTS FETCH TILES, SO A CLICK MAY TAKE A MOMENT. Everything that changes the
     draft goes through one queue, so that points land in the order they were clicked and
     Enter or Backspace act on what the person saw themselves do. Abandoning starts a new
     epoch, which drops whatever was still on its way. */
  let epoch = 0;
  let chain = Promise.resolve();
  let queued = 0;
  function enqueue(job) {
    const mine = epoch;
    queued += 1;
    chain = chain.then(() => (mine === epoch ? job() : null))
      .catch((e) => console.error('[tracer]', e))
      .finally(() => { queued -= 1; });
  }

  function push(p) {
    const prev = state.points[state.points.length - 1];
    if (prev && prev.ll[0] === p.ll[0] && prev.ll[1] === p.ll[1]) return;
    state.points.push(p);
    state.done = false;
    state.hover = null;
    changed();
  }

  /**
   * Place a point, choosing the assist from what the surveyor drew.
   *
   * THE TWO ASSISTS ARE FOR DIFFERENT REACHES AND THE SAME TEST CHOOSES BETWEEN THEM.
   * Where a channel is drawn as two banks there is a middle to find, and following ink
   * would ride whichever bank is nearer. Where it is a single stroke there is no middle,
   * and following the ink IS the channel. `centreOnTransect` distinguishes those from the
   * pixels — it refuses with *that point is on ink* on a single-stroke reach — so its
   * answer selects the operation.
   *
   * Neither runs for the first point or an Alt-click. A point that snapped to the
   * caller's lines is not moved by centring.
   */
  async function place(p) {
    const prev = state.points[state.points.length - 1];
    state.lastCentre = null;
    state.lastSnap = null;
    if (p.nosnap && state.centring) {
      state.lastCentre = { moved: false, why: 'Alt was held, so it is exactly where you clicked' };
    }
    if (!prev || p.nosnap || !(state.centring || state.snapping)) { push(p); return; }

    const mine = epoch;
    state.busy = true;
    changed();
    try {
      const patch = await patchFor(prev.ll, p.ll);
      if (mine !== epoch) return;
      if (!patch) {
        state.lastCentre = { moved: false, why: 'no readable sheet here' };
        push(p);
        return;
      }
      let centre = null;
      if (state.centring && !p.snap) {
        const to = patchPixel(patch, p.ll[0], p.ll[1]);
        const from = patchPixel(patch, prev.ll[0], prev.ll[1]);
        centre = centreOnTransect(patch, to.x, to.y, from.x, from.y,
          { mPerPx: metresPerPixel(p.ll[1], patch.zoom) });
        state.lastCentre = centre;
        if (centre.code === 'moved') {
          const ll = patchLonLat(patch, centre.x, centre.y);
          push({ ...p, ll: [ll.lon, ll.lat], origin: 'centred' });
          return;
        }
        if (centre.code === 'central') { push(p); return; }
      }
      /* The ink is followed when centring is OFF, or when centring reports `on-ink`, the
         pixels saying the channel here is one stroke. Any other refusal means neither
         assist fits: on a two-bank reach the livewire would ride a bank, which is the
         offset this design exists to avoid. Shift asks for the curve instead. */
      const inkIsTheChannel = !state.centring || centre?.code === 'on-ink';
      if (state.snapping && inkIsTheChannel && p.flag !== 'smooth') {
        const snap = snapSegment(patch, prev.ll, p.ll);
        state.lastSnap = snap;
        if (snap.snapped && snap.coordinates.length > 2) {
          /* The run the ink-follow placed is smoothed here, so the line drawn is the line
             recorded; the clicked points either side stay where they were put. */
          const run = state.smoothInkM ? smoothRun(snap.coordinates, { sigmaM: state.smoothInkM }) : snap.coordinates;
          push({ ...p, path: run.slice(1, -1), inkMode: snap.mode });
          return;
        }
      }
      push(p);
    } finally {
      state.busy = false;
      if (mine === epoch) changed();
    }
  }

  function finish() {
    if (state.points.length < 2) return;
    const end = state.points[state.points.length - 1];
    if (state.snapWhere === 'ends' && !end.nosnap && !end.snap) {
      const snap = snapAt(map.project(end.ll));
      if (snap) { end.ll = snap.ll; end.snap = snap.kind; }
    }
    state.done = true;
    state.hover = null;
    changed({ finished: true });
  }

  /* ── interaction ───────────────────────────────────────────────────────────────── */

  function snapAt(pt) {
    if (!state.snapPx) return null;
    const a = map.unproject([pt.x - state.snapPx, pt.y + state.snapPx]);
    const b = map.unproject([pt.x + state.snapPx, pt.y - state.snapPx]);
    return snapTarget(pt, snapTargets?.(), {
      px: state.snapPx, project: (ll) => map.project(ll),
      box: [a.lng, a.lat, b.lng, b.lat] });
  }

  /** Would the next click snap? Always in 'all'; in 'ends' only the first point. */
  const snapsNext = () => state.snapWhere === 'all' || state.points.length === 0;

  let pointer = null;     // { point, ll, alt, shift }: the cursor, while over the map

  /* The preview. THE LIVEWIRE IS THROTTLED AND SYNCHRONOUS-OR-NOTHING: it is a Dijkstra
     over a corridor, and it only previews from a patch already in hand, since a preview
     that awaited a tile fetch would lag the cursor by a network round trip. */
  function hover() {
    if (!state.active || !pointer) return;
    const snap = pointer.alt || !snapsNext() ? null : snapAt(pointer.point);
    const ll = snap ? snap.ll : pointer.ll;
    const prev = state.points[state.points.length - 1];
    state.snapMark = snap;
    state.hover = null;
    if (prev && !state.done) {
      state.hover = { ll, origin: 'clicked', flag: null, path: null };
      if (state.snapping && state.patch && !state.busy && !pointer.alt && !pointer.shift) {
        const now = Date.now();
        if (now - state.snapAt < 55) return;
        state.snapAt = now;
        const ink = snapSegment(state.patch, prev.ll, ll);
        if (ink.snapped && ink.coordinates.length > 2) state.hover.path = ink.coordinates.slice(1, -1);
      }
    }
    redraw();
  }

  function onMouseMove(e) {
    pointer = { point: e.point, ll: [e.lngLat.lng, e.lngLat.lat],
                alt: Boolean(e.originalEvent?.altKey), shift: Boolean(e.originalEvent?.shiftKey) };
    hover();
  }

  function onMouseOut() {
    pointer = null;
    state.hover = null;
    state.snapMark = null;
    redraw();
  }

  /* Per point (beat): Ctrl or Cmd forces a corner, Shift forces smooth, Alt means no
     snapping; Alt combines with either. */
  function onClick(e) {
    const k = e.originalEvent || {};
    const nosnap = Boolean(k.altKey);
    const flag = k.ctrlKey || k.metaKey ? 'corner' : k.shiftKey ? 'smooth' : null;
    const at = e.point;
    enqueue(() => {
      const n = state.points.length;
      const snap = nosnap || !snapsNext() ? null : snapAt(at);
      const ll = snap ? snap.ll : [e.lngLat.lng, e.lngLat.lat];
      if (n >= 2) {
        const last = map.project(state.points[n - 1].ll);
        if (Math.hypot(last.x - at.x, last.y - at.y) < FINISH_PX) { finish(); return null; }
      }
      return place({ ll, origin: 'clicked', flag, nosnap, snap: snap?.kind ?? null, path: null });
    });
  }

  function onKey(e) {
    if (e.key === 'Alt' || e.key === 'Shift') {
      if (pointer) { pointer[e.key.toLowerCase()] = e.type === 'keydown'; hover(); }
      return;
    }
    if (e.type !== 'keydown' || typingIn(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape') {
      if (state.points.length || queued) cancel(); else stop();
    } else if (e.key === 'Enter') {
      /* The first Enter finishes and must not also press whatever button has focus; once
         finished, Enter is the page's again (it records). */
      if (!state.done && (state.points.length >= 2 || queued)) e.preventDefault();
      enqueue(finish);
    } else if (e.key === 'Backspace') {
      e.preventDefault();
      enqueue(undo);
    } else if (e.key === 'l' || e.key === 'L') {
      setSplining(!state.splining);
    }
  }

  /* One Backspace undoes ONE CLICK, and with it the ink run that led to it. */
  function undo() {
    if (!state.points.length) return;
    state.points.pop();
    state.done = false;
    state.hover = null;
    state.lastCentre = null;
    state.lastSnap = null;
    changed();
  }

  function cancel() {
    epoch += 1;
    state.points = [];
    state.done = false;
    state.hover = null;
    state.busy = false;
    state.lastCentre = null;
    state.lastSnap = null;
    changed();
  }

  /* Drag stays pan. Shift+click and Ctrl+click are points, so the map's box zoom and
     rotation, which would take them, are off while tracing (beat). */
  const mapGestures = (on) => {
    for (const g of [map.boxZoom, map.dragRotate, map.doubleClickZoom]) {
      if (on) g.enable(); else g.disable();
    }
    map.getCanvas().style.cursor = on ? '' : 'crosshair';
  };

  function start() {
    ensureLayers();
    if (!state.active) {
      state.active = true;
      state.done = false;
      mapGestures(false);
      map.on('mousemove', onMouseMove);
      map.on('mouseout', onMouseOut);
      map.on('click', onClick);
      window.addEventListener('keydown', onKey);
      window.addEventListener('keyup', onKey);
    }
    changed();
  }

  function stop() {
    if (state.active) {
      state.active = false;
      map.off('mousemove', onMouseMove);
      map.off('mouseout', onMouseOut);
      map.off('click', onClick);
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('keyup', onKey);
      mapGestures(true);
    }
    pointer = null;
    state.hover = null;
    state.snapMark = null;
    changed();
  }

  /* Changing an assist must not disturb what is already drawn: the points placed so far
     keep their own provenance. Spline or straight applies to the whole line, as in beat. */
  function setSnapping(on) { state.snapping = Boolean(on); state.hover = null; changed(); }
  function setSplining(on) { state.splining = Boolean(on); changed(); }
  function setCentring(on) {
    state.centring = Boolean(on);
    state.patch = null; state.patchKey = null;
    changed();
  }
  function setSmoothInk(m) { state.smoothInkM = Number(m) > 0 ? Number(m) : 0; }
  function setSnapWhere(w) { state.snapWhere = w === 'all' ? 'all' : 'ends'; state.hover = null; changed(); }
  function setSnapPx(px) {
    state.snapPx = Number.isFinite(px) ? Math.max(0, Math.min(60, px)) : SNAP_PX_DEFAULT;
  }

  /* A style change wipes every source and layer on the map, so a backdrop switch can
     destroy the trace layers while leaving `state` intact. The caller calls this after
     switching and the course in progress reappears. */
  function refresh() { if (ensureLayers()) redraw(); else retryLater(); }

  return {
    start, stop, undo, cancel, setCentring, setSnapping, setSplining, setSnapPx, setSnapWhere, setSmoothInk, refresh,
    get active() { return state.active; },
    get centring() { return state.centring; },
    get snapping() { return state.snapping; },
    get splining() { return state.splining; },
    result: () => {
      const pts = state.points;
      const c = course(pts);
      const curved = state.splining && pts.length > 2;
      const where = (test) => pts.map((p, i) => (test(p, i) ? i : -1)).filter((i) => i >= 0);
      const interior = (i) => i > 0 && i < pts.length - 1;
      return {
        /* THE CURVE IS WHAT IS RECORDED, and the clicks are recorded beside it: D-035
           settled that a published geometry has to be readable without our code. */
        coordinates: c.coords.slice(),
        vertexOrigin: c.origins.slice(),
        splining: state.splining,
        controlPoints: pts.map((p) => p.ll),
        controlOrigin: pts.map((p) => p.origin),
        /* What was asked of each click, under beat's names where beat has one. */
        controlRecord: {
          spline: curved ? 'centripetal-catmull-rom' : 'straight',
          ...(curved ? { corners: c.corners, corner_deg: CORNER_DEG } : {}),
          sharp_points: where((p, i) => p.flag === 'corner' && interior(i)),
          smooth_points: where((p, i) => p.flag === 'smooth' && interior(i)),
          nosnap_points: where((p) => p.nosnap),
          snapped_to: pts.map((p) => p.snap),
          ink_segments: where((p) => p.path),
        },
        inkSmoothedM: pts.some((p) => p.path) ? state.smoothInkM : null,
        /* The tolerance ASKED FOR and the deviation MEASURED, because they are different
           claims and only the second is evidence. */
        splineToleranceM: curved ? state.splineToleranceM : null,
        splineDeviationM: curved ? c.deviationM() : null,
        /* WHAT THE ANNOTATION IS ENTITLED TO SAY. Only a run the livewire produced earns
           `monochrome` or `coloured`; centring measures a width across the channel and
           does not follow ink along it, so it leaves `hand` truthful. */
        snapMode: pts.find((p) => p.path)?.inkMode ?? 'hand',
      };
    },
  };
}
