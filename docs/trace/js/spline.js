/* A curve through the clicks, for channels that bend.
 *
 * WHY THIS EXISTS, AND WHY IT IS NOT A WEAKENING OF THE EVIDENCE.
 * The obvious objection is that a spline invents geometry nobody looked at. It does. But
 * the polyline it replaces invents geometry too: a straight segment between two clicks
 * asserts the channel runs straight between them, which on a meander is simply false. So
 * the question is not evidence against inference, it is **which prior is less wrong**, and
 * for a watercourse a smooth curve beats a corner. Rivers do not have vertices.
 *
 * What follows from that is the whole design:
 *
 *   - The curve must PASS THROUGH the clicks. Those are the evidenced points — a person
 *     looked at each one — so an approximating spline (a B-spline) is disqualified no
 *     matter how smooth it is. Catmull-Rom interpolates, and is therefore the family.
 *   - CENTRIPETAL parameterisation (alpha = 0.5), not uniform. Uniform Catmull-Rom forms
 *     a LOOP when consecutive spans differ sharply in length — and two clicks a metre
 *     apart is not a contrived input, it is a contributor making a small correction. The
 *     measured case is in `check_spline.mjs`: clicks at 0, 150, 151 and 300 m give a
 *     self-intersecting curve under uniform and a clean one under centripetal, and a
 *     hairpin overshoots by 12.5 m under uniform against 2.9 m. A loop is not a river,
 *     and it reads as a rendering artefact rather than as the wrong claim it is.
 *
 *     **Centripetal is not uniformly tighter, and the honest statement is narrower than
 *     "it overshoots less".** On smooth, evenly-spaced bends it bulges slightly further
 *     from the control polygon than uniform does — measured, on three of six test inputs.
 *     What it buys is the absence of loops and cusps, which is a correctness property
 *     rather than a smaller number, and that is the trade being made.
 *   - The points it adds are marked `interpolated` and are NOT the same evidence as a
 *     click.
 *
 * THE CURVE IS THE ONE IN THE OWNER'S `beat` TRACER, copied from its
 * `docs/js/tracer/edits.js` (`splineCorners`, `smoothLine`; December 2026), so that the two
 * tools draw alike. Where the line turns by more than CORNER_DEG at a clicked point the
 * curve is broken there, and the pieces either side are smoothed separately and meet in a
 * sharp vertex. A click may also be forced to a corner, or forced smooth. Each piece ends
 * as beat's does, with its end point repeated. What differs from beat is only how finely
 * the curve is sampled (next paragraph; beat samples every 1.5 m).
 *
 * DENSIFY BY SAGITTA, NOT BY SPACING. Adding a point every N metres over-samples the
 * straight reaches and under-samples the bends the spline was added for — and it makes
 * the error a function of how the contributor clicked rather than a number anybody can
 * state. Subdividing until the chord is within `toleranceM` of the curve bounds the
 * deviation in metres, which is a claim that can go in the record and be checked. It is
 * Ramer-Douglas-Peucker run backwards, and shares its tolerance with the livewire's
 * `simplifyM` on purpose: densifying to a finer tolerance than the other assist simplifies
 * to would be two halves of one tool disagreeing about what a metre is worth.
 */

export const SPLINE_DEFAULTS = {
  alpha: 0.5,          // centripetal. 0 is uniform and cusps; 1 is chordal and slackens.
  toleranceM: 1.0,     // max distance from chord to curve. Matches LIVEWIRE simplifyM.
  minSpacingM: 1.0,    // never emit two points closer than this
  maxDepth: 8,         // 2^8 = 256 subdivisions per span is far past any real need
  maxPointsPerSpan: 64,
};

/* The turn, in degrees, above which a clicked point is a corner unless forced smooth. */
export const CORNER_DEG = 45;

/* METRES, LOCALLY. The tolerance is in metres, so the maths has to happen somewhere
   metres are constant. Web Mercator is not that place — it stretches by about 1.6 at
   these latitudes. An equirectangular frame at the first point, as in beat: conformal
   enough over a trace that angles are the screen's. */
function frame(control) {
  const [lon0, lat0] = control[0];
  const kx = 111320 * Math.cos(lat0 * Math.PI / 180), ky = 110574;
  return {
    toXY: ([lon, lat]) => [(lon - lon0) * kx, (lat - lat0) * ky],
    toLonLat: ([x, y]) => [lon0 + x / kx, lat0 + y / ky],
  };
}

const usable = (p) => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]);

/**
 * Indices of the control points (lon/lat) that are corners: turning by more than `deg`, or
 * in `forced`; never one in `smooth` unless it is also forced. The two ends are never
 * corners. (beat, `edits.js`.)
 */
export function splineCorners(ctl, forced = [], deg = CORNER_DEG, smooth = []) {
  const out = new Set(forced.filter(i => i > 0 && i < ctl.length - 1)), no = new Set(smooth);
  if (ctl.length < 3) return [];
  const f = frame(ctl), P = ctl.map(f.toXY);
  for (let i = 1; i < P.length - 1; i++) {
    const u = [P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]];
    const v = [P[i + 1][0] - P[i][0], P[i + 1][1] - P[i][1]];
    const nu = Math.hypot(u[0], u[1]), nv = Math.hypot(v[0], v[1]);
    if (nu < 1e-6 || nv < 1e-6) continue;                 // a repeated point: no direction
    const c = Math.max(-1, Math.min(1, (u[0] * v[0] + u[1] * v[1]) / (nu * nv)));
    if (Math.acos(c) * 180 / Math.PI > deg && !no.has(i)) out.add(i);
  }
  return [...out].sort((a, b) => a - b);
}

const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

/* Barry-Goldman: the numerically honest way to evaluate a Catmull-Rom span at an
   arbitrary knot spacing. The matrix form assumes uniform knots and quietly gives the
   wrong curve when they are not, which is the whole point of using centripetal. */
function pointAt(p0, p1, p2, p3, t0, t1, t2, t3, t) {
  const lerp = (a, b, ta, tb) => {
    if (tb === ta) return a.slice();
    const w = (t - ta) / (tb - ta);
    return [a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w];
  };
  const A1 = lerp(p0, p1, t0, t1), A2 = lerp(p1, p2, t1, t2), A3 = lerp(p2, p3, t2, t3);
  const B1 = lerp(A1, A2, t0, t2), B2 = lerp(A2, A3, t1, t3);
  return lerp(B1, B2, t1, t2);
}

/* A repeated end point gives a zero knot interval; `lerp` above returns the point itself
   then, which is the limit beat's 1e-3 floor approximates. */
function knots(p0, p1, p2, p3, alpha) {
  const t0 = 0;
  const t1 = t0 + Math.pow(dist(p0, p1), alpha);
  const t2 = t1 + Math.pow(dist(p1, p2), alpha);
  const t3 = t2 + Math.pow(dist(p2, p3), alpha);
  return [t0, t1, t2, t3];
}

/* Distance from a point to the segment ab — the sagitta test's measuring stick. */
function offChord(p, a, b) {
  const vx = b[0] - a[0], vy = b[1] - a[1];
  const len2 = vx * vx + vy * vy;
  if (len2 === 0) return dist(p, a);
  let u = ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / len2;
  u = Math.max(0, Math.min(1, u));
  return Math.hypot(p[0] - (a[0] + u * vx), p[1] - (a[1] + u * vy));
}

/* Recursive bisection in PARAMETER space, with the test in GROUND space. Splitting the
   parameter evenly is not splitting the curve evenly, which is why the test has to be the
   measured deviation rather than a count of levels. */
function refine(out, ev, ta, tb, pa, pb, tol, depth, budget) {
  if (depth >= budget.maxDepth || budget.n >= budget.max) return;

  /* SAMPLED AT SEVERAL POINTS, NOT JUST THE MIDPOINT. Testing only the midpoint bounds
     the midpoint and not the span: on an asymmetric bend the curve can sit within
     tolerance halfway along and wander well outside it at the quarter points, and the
     subdivision stops satisfied. `maxDeviationM` caught this claiming 1.75 m against a
     1.0 m tolerance — the parameter repeated back as though it were a measurement, which
     is the exact failure this module's comment warns about two screens up. */
  let worst = 0;
  for (const u of [0.2, 0.4, 0.5, 0.6, 0.8]) {
    const d = offChord(ev(ta + (tb - ta) * u), pa, pb);
    if (d > worst) worst = d;
  }
  if (worst <= tol) return;

  const tm = (ta + tb) / 2;
  const pm = ev(tm);
  refine(out, ev, ta, tm, pa, pm, tol, depth + 1, budget);
  /* Checked again HERE, not only on entry: the left half may have spent the budget, and
     pushing regardless is how a cap that reads like a cap overruns it. */
  if (budget.n >= budget.max) return;
  out.push(pm); budget.n++;
  refine(out, ev, tm, tb, pm, pb, tol, depth + 1, budget);
}

/**
 * Every span p1->p2 of the course as a function of t in [0, 1], and the control indices it
 * joins. The course is cut at `corners` into pieces smoothed on their own; each piece is
 * extended by repeating its end points (beat's end condition), so a piece of two points is
 * a straight line.
 *
 * Unusable points and repeats of the point before are left out of the curve, and the
 * indices returned are those of `control` as given, so per-point flags stay aligned.
 */
function spansOf(control, { corners = [], alpha }) {
  const kept = [];                        // { ll, i, corner }
  (control || []).forEach((p, i) => {
    if (!usable(p)) return;
    const prev = kept[kept.length - 1];
    if (prev && prev.ll[0] === p[0] && prev.ll[1] === p[1]) {
      prev.corner ||= corners.includes(i);
      return;
    }
    kept.push({ ll: [p[0], p[1]], i, corner: corners.includes(i) });
  });
  if (kept.length < 2) return { kept, spans: [], f: null };

  const f = frame(kept.map(k => k.ll));
  const P = kept.map(k => f.toXY(k.ll));
  const spans = [];
  let first = 0;
  for (let last = 1; last < kept.length; last++) {
    if (!kept[last].corner && last < kept.length - 1) continue;
    const piece = P.slice(first, last + 1);
    const ext = [piece[0], ...piece, piece[piece.length - 1]];
    for (let j = 0; j + 3 < ext.length; j++) {
      const [p0, p1, p2, p3] = [ext[j], ext[j + 1], ext[j + 2], ext[j + 3]];
      const [t0, t1, t2, t3] = knots(p0, p1, p2, p3, alpha);
      spans.push({
        P0: p1, P3: p2, from: kept[first + j].i, to: kept[first + j + 1].i,
        ev: u => pointAt(p0, p1, p2, p3, t0, t1, t2, t3, t1 + (t2 - t1) * u),
        to_ll: kept[first + j + 1].ll,
      });
    }
    first = last;
  }
  return { kept, spans, f };
}

/**
 * A centripetal Catmull-Rom curve through `control`, broken at `opts.corners` (indices into
 * `control`), densified to a sagitta tolerance.
 *
 * Returns `{ coords, origins, controlIndex, spans }` where `origins[i]` is `'clicked'`
 * for a control point and `'interpolated'` for one this module invented, and
 * `controlIndex[i]` is the index in `control` for a clicked point or `-1` otherwise.
 *
 * Fewer than three control points is not a refusal and not an error — two points ARE a
 * straight line, and there is nothing to curve.
 */
export function splineThrough(control, opts = {}) {
  const o = { ...SPLINE_DEFAULTS, ...opts };
  const { kept, spans, f } = spansOf(control, o);
  if (kept.length < 3) {
    return {
      coords: kept.map(k => k.ll),
      origins: kept.map(() => 'clicked'),
      controlIndex: kept.map(k => k.i),
      spans: [],
      why: kept.length < 2 ? 'nothing to curve yet' : 'two points are a straight line',
    };
  }

  const coords = [kept[0].ll];
  const origins = ['clicked'];
  const controlIndex = [kept[0].i];
  const spanInfo = [];

  for (const sp of spans) {
    const interior = [];
    const budget = { n: 0, max: o.maxPointsPerSpan, maxDepth: o.maxDepth };
    refine(interior, sp.ev, 0, 1, sp.P0, sp.P3, o.toleranceM, 0, budget);

    let last = sp.P0, added = 0;
    for (const q of interior) {
      if (dist(q, last) < o.minSpacingM || dist(q, sp.P3) < o.minSpacingM) continue;
      coords.push(f.toLonLat(q));
      origins.push('interpolated');
      controlIndex.push(-1);
      last = q; added++;
    }
    coords.push(sp.to_ll);
    origins.push('clicked');
    controlIndex.push(sp.to);
    spanInfo.push({ from: sp.from, to: sp.to, added, chordM: dist(sp.P0, sp.P3) });
  }

  return { coords, origins, controlIndex, spans: spanInfo };
}

/**
 * The worst distance, in metres, between the returned polyline and the curve it samples.
 *
 * **This exists so the tolerance is a measurement and not a hope.** The subdivision stops
 * when a midpoint is within tolerance, which bounds that midpoint and not the whole span;
 * checking the claim needs an independent, much denser sampling. `opts` must be the ones
 * the result was made with (the corners above all).
 */
export function maxDeviationM(control, result, opts = {}) {
  const o = { ...SPLINE_DEFAULTS, ...opts };
  const { kept, spans, f } = spansOf(control, o);
  if (kept.length < 3) return 0;
  const poly = result.coords.map(f.toXY);
  let worst = 0, from = 0;
  for (const sp of spans) {
    /* Only this span's own stretch of the polyline: it runs from one control point to the
       next, and searching the whole line for every sample grows with the square of the
       trace. */
    let end = from + 1;
    while (end < poly.length - 1 && result.controlIndex[end] !== sp.to) end++;
    for (let k = 0; k <= 200; k++) {
      const q = sp.ev(k / 200);
      let near = Infinity;
      for (let j = from; j < end; j++) near = Math.min(near, offChord(q, poly[j], poly[j + 1]));
      worst = Math.max(worst, near);
    }
    from = end;
  }
  return worst;
}
