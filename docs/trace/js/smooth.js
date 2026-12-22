/**
 * Taking the jitter out of a followed-ink run.
 *
 * On a channel drawn as two bank lines with a dotted line down the middle, the path through
 * the ink wanders a few metres either side of the course a person would draw. The vertices
 * the person clicked are deliberate and stay put; the run of vertices the ink-follow
 * placed between two of them is smoothed here.
 *
 * Method: resample the run every STEP_M along its length, low-pass it with a Gaussian of
 * `sigmaM` along the line (the ends held fixed by reflecting the run about them), then drop
 * vertices a straight line would pass within `tolM` of. Measured on 13 real traces
 * (Dec 2026) sigma 4 m moved no original vertex more than 2.4 m and kept ~25–30% of them.
 *
 * tools/tracer/netstate.py has the same method, applied to traces recorded without it
 * (body `ink_smoothed_m` is absent); keep the two in step (tests/test_ink_smooth.py).
 */
export const SMOOTH_DEFAULTS = { sigmaM: 4, tolM: 1.5 };
const STEP_M = 2;

/** `run` is [[lon, lat], …] including both anchors; returns the same, anchors untouched. */
export function smoothRun(run, { sigmaM = SMOOTH_DEFAULTS.sigmaM, tolM = SMOOTH_DEFAULTS.tolM } = {}) {
  if (!sigmaM || run.length < 4) return run.map((c) => c.slice());
  const lat0 = (run[0][1] + run[run.length - 1][1]) / 2 * Math.PI / 180;
  const kx = 111320 * Math.cos(lat0), ky = 110540;
  const p = run.map(([x, y]) => [(x - run[0][0]) * kx, (y - run[0][1]) * ky]);
  const s = [0];
  for (let i = 1; i < p.length; i++) s.push(s[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
  const total = s[s.length - 1];
  if (total < 3 * STEP_M) return run.map((c) => c.slice());
  const t = [];
  for (let v = 0; v < total; v += STEP_M) t.push(v);
  t.push(total);
  const at = (v) => {                      // linear interpolation along the run
    let j = 1; while (j < s.length - 1 && s[j] < v) j++;
    const f = s[j] === s[j - 1] ? 0 : (v - s[j - 1]) / (s[j] - s[j - 1]);
    return [p[j - 1][0] + f * (p[j][0] - p[j - 1][0]), p[j - 1][1] + f * (p[j][1] - p[j - 1][1])];
  };
  const q = t.map(at);
  const k = Math.max(1, Math.floor(3 * sigmaM / STEP_M));
  const w = []; let sum = 0;
  for (let i = -k; i <= k; i++) { const g = Math.exp(-0.5 * ((i * STEP_M) / sigmaM) ** 2); w.push(g); sum += g; }
  const n = q.length;
  const ref = (i, d) => (i < 0 ? 2 * q[0][d] - q[Math.min(-i, n - 1)][d]
    : i >= n ? 2 * q[n - 1][d] - q[Math.max(2 * (n - 1) - i, 0)][d] : q[i][d]);
  const o = q.map((_, i) => [0, 1].map((d) => {
    let a = 0; for (let m = -k; m <= k; m++) a += w[m + k] * ref(i + m, d); return a / sum;
  }));
  o[0] = q[0].slice(); o[n - 1] = q[n - 1].slice();
  const keep = new Uint8Array(n); keep[0] = keep[n - 1] = 1;
  const stack = [[0, n - 1]];
  while (stack.length) {                   // Ramer–Douglas–Peucker
    const [i0, i1] = stack.pop();
    const dx = o[i1][0] - o[i0][0], dy = o[i1][1] - o[i0][1], len = Math.hypot(dx, dy);
    let worst = -1, wd = tolM;
    for (let i = i0 + 1; i < i1; i++) {
      const d = len ? Math.abs(dx * (o[i][1] - o[i0][1]) - dy * (o[i][0] - o[i0][0])) / len
        : Math.hypot(o[i][0] - o[i0][0], o[i][1] - o[i0][1]);
      if (d > wd) { wd = d; worst = i; }
    }
    if (worst >= 0) { keep[worst] = 1; stack.push([i0, worst], [worst, i1]); }
  }
  const out = [];
  o.forEach((c, i) => { if (keep[i]) out.push([run[0][0] + c[0] / kx, run[0][1] + c[1] / ky]); });
  out[0] = run[0].slice(); out[out.length - 1] = run[run.length - 1].slice();
  return out;
}
