/**
 * The pure parts of the network editor (docs/trace/js/network.js): the nearest point on a
 * line, which decides where a Split lands and which of several links under the cursor a
 * click means; and the colour tables, which the legend in index.html must repeat and in which
 * no two states may differ by hue alone. The map and the tools are exercised in a browser;
 * this is what needs no browser.
 */
import { readFileSync } from 'node:fs';
import { nearestOn, STATES, FLAGS, MIN_ZOOM, NET_FIRST, NET_HALO, PROXY, CASING, RAIL, CUTOFF_WEIGHT }
  from '/home/stephen/PycharmProjects/REWT/docs/trace/js/network.js';

const ROOT = '/home/stephen/PycharmProjects/REWT/docs/trace/';
const page = readFileSync(ROOT + 'index.html', 'utf8');
const ohm = readFileSync(ROOT + 'js/ohm.js', 'utf8');
const net = readFileSync(ROOT + 'js/network.js', 'utf8');

let fails = 0;
const check = (name, ok, extra = '') => {
  if (!ok) fails += 1;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : `  (${extra})`}`);
};
const near = (a, b, e) => Math.abs(a - b) <= e;

const line = [[-1, 52], [-0.99, 52], [-0.99, 52.01]];     // east then north
let r = nearestOn(line, [-0.995, 52.0005]);
check('a point beside a segment lands on it, at the foot of the perpendicular',
  near(r.ll[0], -0.995, 1e-9) && near(r.ll[1], 52, 1e-9), JSON.stringify(r));
check('and the distance is the offset in metres (0.0005 deg lat = 55 m)', near(r.d, 55.3, 0.5), r.d);

r = nearestOn(line, [-1.01, 51.99]);
check('beyond an end it clamps to the end, never extrapolates',
  r.ll[0] === -1 && r.ll[1] === 52, JSON.stringify(r));

r = nearestOn(line, [-0.9895, 52.005]);
check('the second segment is found, not only the first', near(r.ll[0], -0.99, 1e-9) && near(r.ll[1], 52.005, 1e-9),
  JSON.stringify(r));

check('a one-vertex line has no nearest point', nearestOn([[0, 0]], [0, 0]) === null);
check('a repeated vertex (zero-length segment) does not divide by zero',
  Number.isFinite(nearestOn([[0, 0], [0, 0], [0.001, 0]], [0.0005, 0.0001]).d));

check('every state the contract names has a colour',
  ['water', 'cutoff', 'removed', 'new', 'join'].every((k) => /^#/.test(STATES[k]?.color)));
check('both flags have a colour, and they differ', FLAGS.canal.color !== FLAGS.reservoir.color);
check('the network is drawn from zoom 5.5', MIN_ZOOM === 5.5);
check('the sheet slots in below an empty first layer, and the halo keeps its id above it',
  NET_FIRST === 'net-under' && NET_HALO === 'net-halo'
  && net.indexOf('id: NET_FIRST') > 0 && net.indexOf('id: NET_FIRST') < net.indexOf('id: NET_HALO'));

/* ── colour is never the only difference ───────────────────────────────────────
   Blue against purple and red against green are the pairs a colour-blind eye loses. */
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const lin = (v) => { const c = v / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const lum = (hex) => { const [r, g, b] = rgb(hex).map(lin); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
/* Deuteranopia, Machado et al. 2009 (severity 1.0), on linear RGB. */
const deut = (hex) => {
  const [r, g, b] = rgb(hex).map(lin);
  const m = [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]];
  const out = m.map((row) => Math.max(0, Math.min(1, row[0] * r + row[1] * g + row[2] * b)));
  return '#' + out.map((v) => Math.round(255 * (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055))
    .toString(16).padStart(2, '0')).join('');
};
check('cut off sits on a dark casing and connected on a light one (contrast > 10:1 between the casings)',
  contrast(CASING.connected, CASING.cutoff) > 10, contrast(CASING.connected, CASING.cutoff));
check('each casing contrasts with the line it carries (> 2.5:1)',
  contrast(CASING.connected, STATES.water.color) > 2.5 && contrast(CASING.cutoff, STATES.cutoff.color) > 2.5,
  `${contrast(CASING.connected, STATES.water.color)} ${contrast(CASING.cutoff, STATES.cutoff.color)}`);
check('to a deuteranope the casings still differ as much (> 10:1), whatever the two lines look like',
  contrast(deut(CASING.connected), deut(CASING.cutoff)) > 10,
  `${deut(STATES.water.color)} ${deut(STATES.cutoff.color)}`);
check('cut off is drawn heavier than connected, by a quarter or more', CUTOFF_WEIGHT >= 1.25, CUTOFF_WEIGHT);
check('removed is dashed and drawn-or-adopted is not: red and green differ by more than hue',
  /id: 'net-removed',[\s\S]{0,260}'line-dasharray'/.test(net)
  && !/id: 'net-line',[\s\S]{0,200}'line-dasharray'/.test(net));
check('edited-by-you is a pair of rails (a gap width), not a glow',
  /id: 'net-edited',[\s\S]{0,200}'line-gap-width'/.test(net));

/* ── the legend in index.html draws what network.js draws ─────────────────────── */
const legend = page.slice(page.indexOf('<div class="legend net">'), page.indexOf('<p id="netnote"'));
const inLegend = (c) => legend.toLowerCase().includes(`stroke="${c.toLowerCase()}"`);
for (const [k, s] of [...Object.entries(STATES), ...Object.entries(FLAGS)]) {
  check(`the legend has a swatch in the colour of '${k}' (${s.color}) and names it`,
    inLegend(s.color) && legend.includes(s.label), s.label);
}
check('the legend draws the stand-in gold, both casings and the rails',
  [PROXY, CASING.connected, CASING.cutoff, RAIL].every(inLegend));
check("the legend has the row 'canal, counted as removed'", legend.includes('canal, counted as removed'));
check('every legend swatch is a drawing (svg), so a dash can show', !/class="swatch"/.test(legend)
  && (legend.match(/<svg class="sw"/g) ?? []).length >= 11);
const ohmColours = [...ohm.matchAll(/const (COLOUR|ADOPTED) = '(#[0-9a-f]{6})'/g)].map((m) => m[2]);
check('the OHM colours in ohm.js are the ones in the legend', ohmColours.length === 2 && ohmColours.every(inLegend),
  ohmColours.join(' '));
check('OHM uses a colour no network state, flag or stand-in uses',
  ![...Object.values(STATES), ...Object.values(FLAGS)].map((s) => s.color).concat(PROXY).includes(ohmColours[0]));
check('OHM is drawn under the network: its layers are added below the halo',
  (ohm.match(/\}, below\);/g) ?? []).length === 3 && /const below = map\.getLayer\(NET_HALO\)/.test(ohm));

/* ── the ids the other modules fill ───────────────────────────────────────────── */
for (const id of ['netsum', 'changenote', 'keyhelp', 'toolhint', 'advice', 'selbox', 'toolbar',
  'tool-draw', 'tool-realign', 'tool-split', 'tool-putback', 'tool-standin', 'tool-remove', 'tool-delete']) {
  check(`index.html has #${id}, once`, page.split(`id="${id}"`).length === 2);
}
check('the key list is closed until asked for', /<div id="keyhelp"[^>]*\shidden>/.test(page));
for (const v of ['--card', '--ink', '--line', '--bad']) {
  check(`the page defines ${v}`, new RegExp(`${v}:#`).test(page));
}

process.exit(fails ? 1 : 0);
