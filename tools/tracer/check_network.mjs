/**
 * The pure parts of the network editor (docs/trace/js/network.js): the nearest point on a
 * line, which decides where a Split lands and which of several links under the cursor a
 * click means; and the colour tables the legend in index.html repeats. The map and the tools
 * are exercised in a browser; this is what needs no browser.
 */
import { nearestOn, STATES, FLAGS, MIN_ZOOM, NET_FIRST }
  from '/home/stephen/PycharmProjects/REWT/docs/trace/js/network.js';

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
check('the network is drawn from zoom 5.5; the sheet slots in below its first layer',
  MIN_ZOOM === 5.5 && NET_FIRST === 'net-halo');

process.exit(fails ? 1 : 0);
