/**
 * The shell. Sign-in wall, event log, flush, export, status — and, once signed in, the
 * workbench: the whole viewport, a panel beside a map, the sheet over today's map.
 *
 * D-125: the workbench is ONE EDITOR OVER THE WHOLE NETWORK (network.js draws it, editor.js
 * holds the tools, review.js / ohm.js / reservoir.js are optional panels). Every recorded op
 * goes through `record(op)` below, becomes one event in the log, and is followed by a fresh
 * network layer and summary strip. The log is the record; the server writes nothing.
 */

import { BUILD, REPO, HOLD_BY_DEFAULT, MODE_KEY } from './config.js';
import * as gh from './gh.js';
import { ACTS, makeEvent, store, createSync, serialise, union } from './log.js';
import { createTracer, typingIn, SNAP_PX_DEFAULT } from './tracer.js';
import { traceAnnotation, boundFromSurveyYear, boundInWords, representativePoint } from './anno.js';
import { initNetwork, NET_FIRST, MIN_ZOOM } from './network.js';
import { createEditor } from './editor.js';
import { loadCounties, registerProtocol, compositeTileCached, countiesFor } from './composite.js';

const $ = (id) => document.getElementById(id);

let SESSION = null;   // { token, login, sync }
let MAP = null;
let NET = null;       // the whole network, drawn and hit-tested (network.js)
let EDITOR = null;    // the tools (editor.js)
let REVIEW = null;    // B2's review panel, if its module is there (review.js)
let GUIDES = null;    // the the restricted set and Oksanen guides (guides.js), if the server offers them
let OHM = null;       // B2's OHM layer, if its module is there (ohm.js)
let RESERVOIR = null; // B2's reservoir outlines, if its module is there (reservoir.js)
let TRACER = null;
let BACKDROPS = [];
let CURRENT = null;   // the backdrop being traced on
let POINTS = null;    // the infrastructure points and their tool (points.js)
let COUNTIES = null;  // Historic Counties polygons, for masking the first edition
let BASEMAP = null;   // today's map, drawn under every sheet (backdrops.json `basemap`)

const SNAP_KEY = 'rewt_tracer_snap_px';
const SNAPALL_KEY = 'rewt_tracer_snap_all';
const SMOOTH_KEY = 'rewt_tracer_smooth_ink';
const OHM_KEY = 'rewt_ohm_on';
const CHANGE_MS = 10000;  // how long "−118 km connected, +117 km cut off" stays up
const VIEW_KEY = 'rewt_net_view';
const POLICY_KEY = 'rewt_net_policy';

/* ── status: a count and a time, never a spinner ──────────────────────────── */

/**
 * The header carries only the two facts that must always be true: how much is held in
 * this browser, and when it last reached GitHub. A count and a time, never a spinner —
 * a contributor who does not trust the tool will re-do work, and an animation is not
 * evidence either way.
 *
 * Anything longer than a few words goes to #advice instead. The most important text this
 * tool will ever show is the explanation of why a token cannot see the repository, and a
 * paragraph wrapped through a status strip is a paragraph people stop reading.
 */
async function paint(msg, bad) {
  const held = await store.unsyncedCount().catch(() => 0);
  const last = SESSION?.sync?.lastPush;
  /* A REFUSAL ALWAYS GOES TO #advice, WHATEVER ITS LENGTH. The rule used to be by size —
     short messages to the header, long ones to the notice — and that made a short refusal
     invisible: "every event carries a reason in words" is 34 characters, so it went to the
     status strip and was overwritten by the next repaint. The contributor saw their skip
     simply not happen. Length is a property of the sentence; whether it is a refusal is a
     property of what happened, and only the second should decide where it is shown. */
  const bits = [];
  if (msg && !bad && msg.length <= 40) bits.push(msg);
  bits.push(`${held} held locally`);
  bits.push(last ? `last saved ${last.toLocaleTimeString()}` : 'not yet saved');
  if (!navigator.onLine) bits.push('offline');
  /* The mode is in the strip on EVERY repaint, not announced once at sign-in. A person
     who traced for an hour is not going to remember a sentence from the wall, and the
     one question hold mode has to answer at a glance is whether the last hour is on the
     internet or in this browser. */
  if (SESSION?.sync?.hold) bits.push('HELD — nothing published');
  const el = $('status');
  el.textContent = bits.join(' · ');
  el.classList.toggle('bad', Boolean(bad));
  if (bad || (msg && msg.length > 40)) advise(msg, bad);
  else advise(null);
}

function advise(msg, bad) {
  const el = $('advice');
  el.hidden = !msg;
  if (!msg) return;
  /* Linkify a bare URL so the token instructions are one click rather than a
     copy-and-paste from a status message. Nothing else in the string is interpreted. */
  el.innerHTML = escapeHtml(msg).replace(/(https:\/\/[^\s]+)/g,
    '<a href="$1" target="_blank" rel="noopener">$1</a>');
  el.classList.toggle('good', !bad);
}

/* ── refusals and notices ──────────────────────────────────────────────────────── */

/* TWO KINDS OF SENTENCE, SHOWN TWO WAYS. A refusal ("finish the line first") is a warning:
   something the person asked for did not happen, so it goes to #advice in the warning style
   and stays until they do something else (a mode change, a move of the map). A notice
   ("already removed", "adopted") is not a failure and must not look like one: it goes to the
   tool hint and clears itself (editor.js `tell`). */
let REFUSED = null;

function refuse(text) {
  REFUSED = text || null;
  paint(text, true);
}

function inform(text) {
  if (EDITOR) EDITOR.tell(text); else paint(text);
}

/** A refusal is withdrawn once the person has moved on; anything else in #advice stays. */
function clearRefusal() {
  if (!REFUSED) return;
  if ($('advice').textContent === REFUSED) paint(null);
  REFUSED = null;
}

async function paintLedger() {
  const rows = await store.all();
  $('rows').innerHTML = rows.slice(-40).reverse().map((e) => `
    <tr><td>${e.created.slice(11, 19)}</td><td>${e.act}</td>
        <td>${e.payload?.op ?? e.payload?.to ?? e.task_id ?? ''}</td><td>${escapeHtml(e.reason)}</td>
        <td>${e.synced ? '✓' : '—'}</td></tr>`).join('');
  $('ledger').hidden = rows.length === 0;
}

const escapeHtml = (s) => String(s).replace(/[&<>"]/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/* ── hold or publish ──────────────────────────────────────────────────────── */

/* A stored value decides; ANYTHING ELSE resumes held. Not a `=== 'hold'` test, because
   that reads a corrupt or half-written value as consent to publish. Only the exact
   string 'publish' turns publishing on. */
function readMode(login) {
  try { return localStorage.getItem(MODE_KEY(login)) !== 'publish'; }
  catch { return HOLD_BY_DEFAULT; }   // storage refused: fail towards the hold
}

function writeMode(login, hold) {
  try { localStorage.setItem(MODE_KEY(login), hold ? 'hold' : 'publish'); }
  catch { /* a browser that refuses storage still gets the mode for this session */ }
}

/* The banner and the two buttons are one function, so a mode that changed cannot leave
   half the interface describing the other one. */
function paintMode() {
  const hold = Boolean(SESSION?.sync?.hold);
  $('modebox').hidden = false;
  $('modebox').className = hold ? 'held' : 'live';
  $('modebanner').hidden = !hold;
  $('modelive').hidden = hold;
  $('pushnow').hidden = hold;
  $('releasenow').hidden = !hold;
  /* The switch says where it goes FROM HERE, and is there in both modes. It used to live
     inside the held banner, so once somebody switched to publishing there was no way back
     to holding short of clearing site data. */
  $('modeswitch').textContent = hold ? 'Switch to publishing as I work' : 'Switch to holding';
  $('pathline').innerHTML = hold
    ? `Held in this browser. Nothing is published until you press
       <strong>Publish held work</strong>, and it then goes to
       <code>${REPO.owner}/${REPO.name}</code>, branch <code>${REPO.branch}</code>,
       at <code>${SESSION.sync.path()}</code>${REPO.private ? '' : ' — publicly and permanently'}.`
    : `Writing to <code>${REPO.owner}/${REPO.name}</code>,
       branch <code>${REPO.branch}</code>, at <code>${SESSION.sync.path()}</code>.`;
}

/* ── sign in ──────────────────────────────────────────────────────────────── */

function scopeLine() {
  return REPO.private
    ? `It needs the <code>repo</code> scope, which is broad: it grants read and write to
       <em>every</em> repository you can reach, public and private. Nothing narrower works
       while this repository is private, and we would rather say so than let you discover
       it.`
    : `It needs the <code>public_repo</code> scope, which grants read and write to public
       repositories only and <strong>no access to any private repository</strong> of yours
       or ours. It is still a classic token — a fine-grained one cannot write to a
       repository owned by another account, public or private.`;
}

async function signIn(token) {
  if (/^github_pat_/.test(token)) { await paint(gh.tokenAdvice(token), true); return; }
  try {
    await paint('checking…');
    const login = await gh.whoami(token);
    gh.storeToken(token);
    const batch = 'phase1';
    /* READ AFTER whoami, because the key is per-login and the login is what GitHub says
       it is rather than what was typed. An absent value is not "publish": see
       HOLD_BY_DEFAULT in config.js for why a missing choice resumes held. */
    const hold = readMode(login);
    const sync = createSync({
      token, login, batch, hold,
      onStatus: ({ msg, bad }) => paint(msg, bad).then(paintLedger),
    });
    SESSION = { token, login, sync };

    /* Recover anything this contributor did on another machine before anything is
       written, so a second device does not silently start from nothing. */
    const remote = await sync.pull();
    if (remote.length) {
      const local = await store.all();
      for (const ev of union(remote, local)) await store.put({ synced: true, ...ev });
    }

    $('wall').hidden = true;
    $('workbench').hidden = false;
    $('tracebox').hidden = false;
    $('netbox').hidden = false;
    /* The workbench takes the whole viewport, so the map container must have its size
       BEFORE the map is built: MapLibre measures once and a map made in a hidden box is a
       0×0 canvas until something calls resize(). */
    document.body.classList.add('working');
    $('mapwrap').hidden = false;
    /* The wall is a long page and somebody scrolled it to reach the button; the workbench
       starts at the top, or on a phone it opens half-way down the panel. */
    scrollTo(0, 0);
    paintMode();
    await startMap();
    $('signout').hidden = false;
    /* The path line is paintMode's, and used to be set here as well. Two writers to one
       element, the second winning, is how the banner would have gone up while the line
       beneath it still said the work was being written to the branch. */
    await paint(`signed in as ${login}` + (remote.length ? ` — recovered ${remote.length} events` : ''));
    await paintLedger();
  } catch (e) {
    await paint(e.message, true);
  }
}

/* ── the map ──────────────────────────────────────────────────────────────── */

/**
 * The backdrop a contributor can actually trace on — decided by asking, not by arithmetic.
 *
 * BOUNDS ARE A HINT AND NOT A CONTAINMENT TEST, and this function exists because the first
 * version forgot that. The catalogue's extents are derived from a listing at zoom 9, so a
 * box is snapped to about 78 km and several counties genuinely contain any given point.
 * Choosing the smallest box containing the centre picked **Bedfordshire for a point in
 * Ware, Hertfordshire** — whose tiles do not cover it, so the map drew nothing at all and
 * said nothing about why. That is rewt-fc's Northwich case arriving unprompted: picking the
 * first box there lands on `Shrop_Derby`, which draws one tile in fifty-seven.
 *
 * So the boxes only NOMINATE. The bucket decides: fetch the one tile covering the point
 * from each candidate in turn and take the first that answers. One request per candidate,
 * usually one candidate, and it is the difference between a sheet and a blank screen.
 */
function tileXY(lon, lat, z) {
  const n = 2 ** z;
  return {
    x: Math.floor(((lon + 180) / 360) * n),
    y: Math.floor((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2 * n),
  };
}

/* WITH A TIMEOUT, BECAUSE THIS IS ON THE STARTUP PATH. A bare `fetch` waits as long as the
   network takes, and this runs once per candidate county before the map is built — so a
   single stalled request left the tool showing "checking…" for ever, with no error, no map
   and nothing said. A probe that cannot answer promptly has answered: assume the layer
   does not serve here and let the picker offer the rest. */
const PROBE_MS = 4000;

async function servesTile(layer, lon, lat) {
  const z = Math.min(layer.zooms[1], 16);
  const { x, y } = tileXY(lon, lat, z);
  const url = layer.tiles.replace('{z}', z).replace('{x}', x).replace('{y}', y);
  try {
    const r = await fetch(url, { method: 'GET', cache: 'no-store',
                                 signal: AbortSignal.timeout(PROBE_MS) });
    return r.ok;
  } catch {
    return false;                       // offline, refused, or too slow to be waited on
  }
}

/** The composited sheet's probe: does any county mosaic cover the tile under this point?
 *  Asked of the county outlines the compositor itself uses (no request), so it cannot fail
 *  for a network reason and announce a blank map that is not blank. */
function compositeServes(layer, lon, lat) {
  const z = Math.min(layer.zooms?.[1] ?? 16, 15);
  const { x, y } = tileXY(lon, lat, z);
  try { return !COUNTIES || countiesFor(COUNTIES, z, x, y).length > 0; } catch { return true; }
}

function candidatesFor(lon, lat, group) {
  const area = (l) => (l.bounds[2] - l.bounds[0]) * (l.bounds[3] - l.bounds[1]);
  return BACKDROPS
    .filter((l) => l.group === group
      && lon >= l.bounds[0] && lon <= l.bounds[2] && lat >= l.bounds[1] && lat <= l.bounds[3])
    .sort((a, b) => area(a) - area(b));
}

/* Smallest boxes first, and only a few of them: the box is a hint, so the third-smallest
   candidate is already a guess about a guess, and the picker offers everything anyway. */
const MAX_PROBES = 4;

async function bestFor(lon, lat, group) {
  for (const l of candidatesFor(lon, lat, group).slice(0, MAX_PROBES)) {
    if (await servesTile(l, lon, lat)) return l;
  }
  return null;
}

async function backdropOptions(lon, lat) {
  const best = await bestFor(lon, lat, '25_inch');
  /* THE SIX-INCH FIRST, AND THIS ORDER WAS WRONG UNTIL IT WAS CORRECTED. An earlier version
     defaulted to the 25-inch on the grounds that it is finer. It is — but the work is on
     the six-inch: the task queue comes from GB1900's transcription of the six-inch second
     edition, and the seamless layers cover England and Wales where the 25-inch is county
     by county with gaps.

     The two sheets afford DIFFERENT OPERATIONS rather than the same one at two qualities.
     On the six-inch a watercourse is a single stroke, so the operation is to follow the ink
     and centring correctly refuses. On the 25-inch it is two banks, so a middle exists to
     be found and a width can be read. Defaulting to the 25-inch put contributors on the
     sheet where the ordinary operation does not apply. */
  /* EVERY GROUP, ENUMERATED FROM THE DATA. An earlier version listed the groups it knew
     by name — seamless, 25_inch, modern — so when the composited first edition arrived in
     a new group it was generated, shipped, and never offered, with nothing anywhere saying
     a layer had gone missing. A picker that names its own categories silently drops any
     category nobody remembered to add. */
  const known = ['seamless', 'composite'];
  /* Today's map is not a sheet: it is always underneath, and the opacity slider is how it
     is seen. Offering it in the picker as well would let it be chosen as the thing traced
     on, which it is not. Left out BY NAME, as the one deliberate exception below. */
  const sheets = BACKDROPS.filter((l) => !l.basemap);
  const order = [
    ...sheets.filter((l) => known.includes(l.group)),
    ...(best ? [best] : []),
    ...sheets.filter((l) => l.group === '25_inch' && l !== best),
    ...sheets.filter((l) => !known.includes(l.group) && l.group !== '25_inch'),
  ];
  /* Nothing may be dropped by the ordering: if a sheet exists it is offered. */
  for (const l of sheets) if (!order.includes(l)) order.push(l);
  $('backdrop').innerHTML = order.map((l) =>
    `<option value="${l.id}">${l.name}</option>`).join('');
  return order[0];
}

/**
 * Swap the sheet IN PLACE, between today's map below and everything drawn above it.
 *
 * This used to replace the whole style, which wiped every source on the map and needed the
 * tracer to re-add its layers afterwards. With today's map, the water's outline and the
 * recorded traces also on the map, a whole-style swap would have to rebuild all of them in
 * the right order; replacing the one source and layer keeps the order by construction.
 *
 * OPACITY IS A PROPERTY OF THE DISPLAY ONLY. The assists read the sheet's own tiles,
 * fetched by `ink.js`, never the map's canvas, so turning the sheet down to see today's
 * water changes nothing they measure.
 */
function applyBackdrop(layer) {
  CURRENT = layer;
  if (MAP.getLayer('sheet')) MAP.removeLayer('sheet');
  if (MAP.getSource('sheet')) MAP.removeSource('sheet');
  MAP.addSource('sheet', { type: 'raster', tiles: [layer.tiles], tileSize: 256,
                           maxzoom: layer.zooms[1], attribution: layer.attribution });
  MAP.addLayer({ id: 'sheet', type: 'raster', source: 'sheet',
                 paint: { 'raster-opacity': sheetOpacity() } }, NET_FIRST);
  TRACER?.refresh();
  paintWhen();
}

/* ── today's map under the sheet ─────────────────────────────────────────────── */

const OPACITY_KEY = 'rewt_tracer_sheet_opacity';
let FLICK_BACK = null;   // where `O` returns the slider to

const sheetOpacity = () => Number($('opacity').value) / 100;

function setOpacity(pct, { remember = true } = {}) {
  $('opacity').value = String(pct);
  $('opacityval').textContent = `${pct}%`;
  if (MAP?.getLayer('sheet')) MAP.setPaintProperty('sheet', 'raster-opacity', pct / 100);
  /* A zero is not remembered: coming back to a tool that shows no sheet reads as broken. */
  if (remember && pct > 0) { try { localStorage.setItem(OPACITY_KEY, String(pct)); } catch { /* */ } }
}

/** `F` flicks between the old sheet and today's map, and back to where the slider was. */
function flick() {
  const now = Number($('opacity').value);
  if (now > 0) { FLICK_BACK = now; setOpacity(0, { remember: false }); }
  else setOpacity(FLICK_BACK || 100);
}

function paintWhen() {
  const when = boundFromSurveyYear(CURRENT?.surveyYear);
  $('whenline').textContent = boundInWords(when);
  /* WHICH OPERATION FITS IS A PROPERTY OF THE REACH, NOT OF THE SHEET, and an earlier
     version of this function got that wrong: it disabled centring off the 25-inch, on my
     claim that a six-inch watercourse is a single stroke. It is not universally. OS
     switches from one line to two at a GROUND width, so a six-inch sheet carries both — a
     mill leat as a single stroke and a navigable river as a pair of banks, sometimes in
     one frame. `docs/evidence.md` records the Weaver at Northwich drawn as two banks on
     the six-inch. The gate would therefore have been wrong on every wide river, which is
     exactly where the navigation evidence lives.

     The per-vertex refusal below already decides this correctly and from the pixels — *that
     point is on ink, so the channel here is drawn as a single line* — so the sheet-level
     gate was a worse test layered on top of a working one. Removed. What the finer scale
     changes is how many channels fall on the two-bank side of the threshold, not whether
     the distinction exists. */
  const finer = (CURRENT?.group === '25_inch');
  $('centring').disabled = false;
  $('centring').parentElement.title =
    'Finds the middle where the surveyor drew two banks, and refuses where the channel is '
    + 'a single stroke. Which of those it is depends on the reach, not on the sheet.';
  $('sheetnote').textContent = finer
    ? '1:2,500 — more channels are drawn as two banks at this scale, so centring applies '
      + 'more often and a width can be read more often.'
    : 'Six-inch — a leat is a single stroke and a navigable river is a pair of banks, '
      + 'often on the same sheet. Centring finds the middle of the second and refuses on '
      + 'the first; it decides per vertex, from the ink.';
}

/* The map's centre and zoom in the address, as #map=zoom/lat/lon (the order OpenStreetMap
   uses), so a place can be sent as a link and found again exactly. It wins over the position
   remembered from the last session. */
function viewFromHash() {
  const m = /(?:^|[#&])map=(-?[\d.]+)\/(-?[\d.]+)\/(-?[\d.]+)/.exec(location.hash);
  if (!m) return null;
  const [zoom, lat, lon] = [Number(m[1]), Number(m[2]), Number(m[3])];
  return [zoom, lat, lon].every(Number.isFinite) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
    && zoom >= 0 && zoom <= 24 ? { lon, lat, zoom } : null;
}

function writeHash() {
  if (!MAP) return;
  const c = MAP.getCenter();
  const map = `map=${MAP.getZoom().toFixed(2)}/${c.lat.toFixed(5)}/${c.lng.toFixed(5)}`;
  const rest = location.hash.replace(/^#/, '').split('&').filter((x) => x && !x.startsWith('map='));
  history.replaceState(null, '', '#' + [...rest, map].join('&'));
}

async function startMap() {
  BACKDROPS = (await (await fetch('./backdrops.json', { cache: 'no-store' })).json()).layers;
  BASEMAP = BACKDROPS.find((l) => l.basemap) ?? null;
  /* The composited first edition. Registered once: MapLibre then treats `firsted://` as an
     ordinary raster source and nothing else in the style has to know it is assembled. */
  COUNTIES = await loadCounties();
  registerProtocol(maplibregl, { counties: COUNTIES });
  /* Where the last session left the map; else Ware, on the Lea (the calibration ground for
     the centring mode), at a zoom where the network is drawn. */
  const start = (() => {
    const h = viewFromHash();
    if (h) return h;
    try {
      const v = JSON.parse(localStorage.getItem(VIEW_KEY));
      if ([v.lon, v.lat, v.zoom].every(Number.isFinite)) return v;
    } catch { /* first visit, or a value that is not ours */ }
    return { lon: -0.0290, lat: 51.8080, zoom: 12 };
  })();
  const first = await backdropOptions(start.lon, start.lat);
  MAP = new maplibregl.Map({
    container: 'map', center: [start.lon, start.lat], zoom: start.zoom,
    style: { version: 8,
      sources: BASEMAP ? { basemap: { type: 'raster', tiles: [BASEMAP.tiles], tileSize: 256,
        maxzoom: BASEMAP.zooms[1], attribution: BASEMAP.attribution } } : {},
      layers: BASEMAP ? [{ id: 'basemap', type: 'raster', source: 'basemap' }] : [] },
    /* Never collapsed to an (i): the NLS permission line and OpenStreetMap's credit are
       conditions of showing the maps, and a credit behind a click is not shown. */
    attributionControl: false,
    /* The tracer reads tiles it fetches itself rather than the map's canvas, so the
       drawing buffer need not be preserved — which is a real per-frame cost avoided. */
    preserveDrawingBuffer: false,
  });
  MAP.addControl(new maplibregl.AttributionControl({ compact: false }), 'bottom-right');
  MAP.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-right');
  const attrib = MAP.getContainer().querySelector('.maplibregl-ctrl-bottom-right');
  if (attrib && window.ResizeObserver) {
    new ResizeObserver(() => document.documentElement.style.setProperty(
      '--attrib-h', `${attrib.querySelector('.maplibregl-ctrl-attrib')?.offsetHeight ?? 24}px`))
      .observe(attrib);
  }
  await new Promise((r) => MAP.on('load', r));
  try {
    const saved = Number(localStorage.getItem(OPACITY_KEY));
    setOpacity(saved > 0 && saved <= 100 ? saved : 80, { remember: false });
  } catch { setOpacity(80, { remember: false }); }
  NET = initNetwork({
    map: MAP,
    events: () => netEvents(),
    policy: () => ({ flagged: $('policy').value }),
    onSummary: paintSummary,
    onDetail: () => EDITOR?.paint(),
    say: (text) => { $('netnote').textContent = text ?? ''; },
  });
  applyBackdrop(first);
  /* The same affordance the viewer offers, and for the same reason: somebody reads out a
     coordinate and you need to get there. `window.rewt` also carries the tracer, so the
     experimental centring can be exercised from the console without clicking. */
  window.map = MAP;
  window.rewt = { get map() { return MAP; }, get tracer() { return TRACER; },
                  get net() { return NET; }, get editor() { return EDITOR; },
                  get backdrop() { return CURRENT; }, backdrops: () => BACKDROPS,
                  record: (op) => record(op), refresh: () => afterEdit() };

  TRACER = createTracer({
    map: MAP,
    backdrop: () => CURRENT,
    /* A composited sheet has no URL, so the reader is handed the compositor itself rather
       than a template. Cached, because this runs while a line is being dragged. */
    tileSource: () => (CURRENT?.composited
      ? (z, x, y) => compositeTileCached(z, x, y, { counties: COUNTIES })
      : null),
    snapTargets: () => NET.snapTargets(),
    snapPx: Number($('snappx').value),
    snapWhere: $('snapall').checked ? 'all' : 'ends',
    smoothInkM: $('smoothink').checked ? Number($('smoothm').value) || 0 : 0,
    splining: $('splining').checked,
    snapping: $('snapping').checked,
    centring: $('centring').checked,
    onChange: paintTrace,
  });

  EDITOR = createEditor({
    map: MAP, tracer: () => TRACER, net: NET,
    record, undoLast, say: refuse,
    piece: async (linkId) => {
      const r = await fetch('/api/piece', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ link_id: linkId, events: await netEvents(), policy: { flagged: $('policy').value } }) });
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    },
    chain: async (linkId) => {
      const r = await fetch('/api/chain', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ link_id: linkId, events: await netEvents(), policy: { flagged: $('policy').value } }) });
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    },
    within: async (ring) => {
      const r = await fetch('/api/within', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ring, events: await netEvents(), policy: { flagged: $('policy').value } }) });
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    },
    ohmShown: () => Boolean(OHM?.shown?.()),
    guideUnder: (pt) => Boolean(GUIDES?.under?.(pt)),
    points: () => POINTS,
    onMode: () => clearRefusal(),
  });

  /* B2's modules are optional at load: a missing or broken one must not take the editor
     with it. Each is handed the same few things (D-125): the map, the log, `record(op)`,
     and somewhere to say what it wants said.

     WHO MAY EDIT. A verdict or an adoption is refused only while a line is half drawn (it
     would be recorded in the middle of somebody else's op), NOT whenever a tool is on: the
     tools are modes Stephen works in for an hour, and a review button that does nothing in
     them is a broken button. A map click on an OHM line is the one case where a tool would
     also act on the same click, and editor.js gives that click to OHM; while Draw is on,
     though, a click is a point of the line, so OHM waits for the tracer, not only the draft. */
  const drafting = () => Boolean(EDITOR?.hasDraft());
  const shared = { map: MAP, events: () => store.all(), record,
                   say: (text, kind) => (kind === 'info' || /^Already adopted/.test(text ?? '')
                     ? inform(text) : refuse(text)),
                   canEdit: () => !drafting(), drafting,
                   policy: () => ({ flagged: $('policy').value }) };
  const optional = async (file, start) => {
    try { return start(await import(file)); }
    catch (e) { console.warn(`[tracer] ${file} not loaded: ${e.message}`); return null; }
  };
  /* Reservoir first: it listens for the list's selection, which a restored list makes at once. */
  RESERVOIR = await optional('./reservoir.js', (m) => m.initReservoir?.(shared));
  REVIEW = await optional('./review.js', (m) => m.initReview?.(shared));
  /* While Draw is on, a click on an OHM line is a point of the line being drawn (often along
     that very line); ohm.js's "finish first" would be a warning on every such click. */
  OHM = await optional('./ohm.js', (m) => m.initOhm?.({ ...shared, canEdit: () => !TRACER.active,
    say: (text, kind) => (TRACER.active && /^Finish or cancel/.test(text ?? '') ? null
      : shared.say(text, kind)) }));
  POINTS = await optional('./points.js', (m) => m.initPoints?.({ ...shared, say: (t, k) => shared.say(t, k) }));
  restoreOhm();
  GUIDES = await optional('./guides.js', (m) => m.initGuides?.({ ...shared, canEdit: () => !TRACER.active && !drafting(),
    netAt: (pt) => (pt ? NET.at(pt) : undefined) }));   // the restricted set and Oksanen guides: only if the server offers them

  MAP.on('moveend', () => clearRefusal());
  MAP.on('moveend', () => {
    const c = MAP.getCenter();
    try { localStorage.setItem(VIEW_KEY, JSON.stringify({ lon: c.lng, lat: c.lat, zoom: MAP.getZoom() })); }
    catch { /* */ }
    writeHash();
  });
  addEventListener('hashchange', () => {
    const v = viewFromHash();
    if (!v) return;
    const c = MAP.getCenter();
    if (Math.abs(c.lng - v.lon) > 1e-5 || Math.abs(c.lat - v.lat) > 1e-5 || Math.abs(MAP.getZoom() - v.zoom) > 0.01) {
      MAP.jumpTo({ center: [v.lon, v.lat], zoom: v.zoom });
    }
  });
  writeHash();
  NET.refresh();
  if (!(NET.shown && MAP.getZoom() >= MIN_ZOOM)) summarise();   // else the channels reply carries it
  countStanding().then(() => paintSummary(LAST_SUM));

  MAP.on('zoom', () => { $('zoompill').textContent = 'z' + MAP.getZoom().toFixed(1); });
  $('zoompill').textContent = 'z' + MAP.getZoom().toFixed(1);

  $('backdrop').onchange = async () => {
    const l = BACKDROPS.find((x) => x.id === $('backdrop').value);
    if (!l) return;
    applyBackdrop(l);
    /* A sheet that covers no ground here draws nothing and says nothing, which reads as a
       broken map rather than a wrong choice. Say it. NOT for a composited sheet: its tiles
       are `firsted://` URLs that `fetch` cannot open, so the probe always failed and the
       default sheet was announced as blank everywhere. It is asked through the compositor
       instead, which answers null only when no county mosaic covers the tile. */
    const c = MAP.getCenter();
    if (l.composited) {
      if (!compositeServes(l, c.lng, c.lat)) {
        refuse(`${l.name} has no county sheet over this ground — the map will be blank here.`);
      }
    } else if (l.traceable && !(await servesTile(l, c.lng, c.lat))) {
      refuse(`${l.name} has no sheet over this ground — the map will be blank here. `
        + 'County extents in the catalogue are approximate; the sheet itself is the test.');
    }
  };
}

function paintTrace(s) {
  EDITOR?.traceChanged(s);
  const n = s.vertices ?? 0;
  $('splining').checked = s.splining;          // `L` switches it from the keyboard
  $('finish').disabled = n < 2;
  $('undo').disabled = n < 1;
  $('abandon').disabled = n < 1;
  $('record').disabled = n < 2;
  /* The two notes are independent, and an early return used to swallow the second: with
     centring off this function returned before reaching paintSnap, so the livewire never
     said anything at all and looked switched off. Neither note may depend on the other's
     mode being on. */
  paintCentre(s);
  paintSnap(s);
  paintSpline(s);
  $('assistnote').hidden = !['centrenote', 'snapnote', 'splinenote']
    .some((id) => $(id).textContent.trim());
  /* A finished line is adopted into the network at once (Stephen, 9 Dec 2026: he expected
     it to be); Ctrl+Z withdraws it. */
  if (s.finished && !RECORDING) setTimeout(() => recordTrace(), 0);
}

let RECORDING = false;

/**
 * What the livewire did, said while tracing rather than only recorded.
 *
 * The same obligation as the centring note and for the same reason: a run of snapped
 * vertices looks more authoritative than a drawn line and is not — it is a cheapest path
 * through ink that describes roads, railways and parish boundaries as readily as rivers.
 * The corridor is what bounds how wrong it can be, so the corridor is what the contributor
 * is told about.
 */
function paintCentre(s) {
  const note = $('centrenote');
  if (s.busy) { note.textContent = 'reading the sheet…'; note.className = ''; return; }
  const c = s.lastCentre;
  if (!s.centring) { note.textContent = ''; note.className = ''; return; }
  if (!c) {
    note.textContent = 'Centring is on. It measures the channel ACROSS the way you are '
      + 'going, so it needs a previous vertex to take a bearing from.';
    note.className = ''; return;
  }
  if (c.moved) {
    note.textContent = `Moved ${c.movedM.toFixed(1)} m to the middle. The channel is `
      + `${c.widthM.toFixed(1)} m wide here, measured across ${c.transectsAgreeing} transects.`;
    note.className = 'moved';
  } else {
    note.textContent = 'Left where you put it — ' + c.why;
    note.className = '';
  }
}

function paintSnap(s) {
  const el = $('snapnote');
  if (!s.snapping) { el.textContent = ''; return; }
  const k = s.lastSnap;
  if (!k) {
    el.textContent = 'Following the ink between your clicks, inside a corridor around the '
      + 'straight line — so it can only choose among ink you have already pointed at. '
      + 'Where the ink runs out or forks, click more often.';
    return;
  }
  el.textContent = k.snapped
    ? `Followed the ink: ${k.vertices} vertices from ${k.pixels} pixels, on a `
      + `${k.mode} sheet, inside a ${k.corridorM} m corridor.`
    : 'Straight line — ' + k.why;
}

/**
 * What the curve is, said in the words that make its standing clear.
 *
 * **This note has to be careful, because the curve reads nothing.** It is a claim that the
 * channel bends smoothly, a better guess than the straight line it replaces and still a
 * guess. So it leads with how many points a person placed against how many are drawn.
 */
function paintSpline(s) {
  const el = $('splinenote');
  const added = (s.drawn ?? 0) - (s.vertices ?? 0);
  if (!s.splining) {
    el.textContent = s.vertices >= 3 ? 'Straight segments between your points (L for the curve).' : '';
    return;
  }
  if (s.vertices < 3) { el.textContent = ''; return; }
  const corners = s.corners ? `${s.corners} sharp corner${s.corners === 1 ? '' : 's'}. ` : '';
  el.textContent = corners + (added === 0
    ? `${s.drawn} points drawn; straight enough that the curve adds nothing.`
    : `${added} of the ${s.drawn} points drawn are curve. `
      + `It stays within ${s.splineDeviationM.toFixed(2)} m of what your points describe.`);
}

/* ── wiring ───────────────────────────────────────────────────────────────── */

function boot() {
  $('scopeline').innerHTML = scopeLine();
  $('act').innerHTML = ACTS.map((a) => `<option>${a}</option>`).join('');

  $('signin').onclick = () => signIn($('token').value.trim());
  $('token').onkeydown = (e) => { if (e.key === 'Enter') $('signin').click(); };

  $('signout').onclick = () => { gh.forgetToken(); location.reload(); };

  $('emit').onclick = async () => {
    if (!SESSION) return;
    try {
      const seq = (await store.all()).length;
      const ev = makeEvent({
        act: $('act').value,
        taskId: $('taskid').value.trim() || null,
        reason: $('reason').value.trim(),
        evidence: $('evidence').value.trim(),
        lon: Number($('lon').value),
        lat: Number($('lat').value),
      }, SESSION.login, seq);
      await store.put(ev);
      $('reason').value = '';
      SESSION.sync.touch();
      await paint('recorded');
      await paintLedger();
    } catch (e) {
      /* makeEvent throws on a missing reason, evidence or coordinate. Those are the
         repository's own requirements on a judgement, so the tool refuses rather than
         writing a row nobody can weigh later. */
      await paint(e.message, true);
    }
  };

  $('pushnow').onclick = () => SESSION && SESSION.sync.push(true);

  /* PUBLISHING IS THE IRREVERSIBLE ACT, so it is the one that asks. The confirm names the
     count and says where it goes, because "are you sure?" tells somebody nothing they
     did not already know. Not a `confirm()` on the map page — a browser dialog blocks the
     page and this one is raised while a trace may be half-drawn — so the button asks in
     place and the second press is the consent. */
  let armed = false;
  $('releasenow').onclick = async () => {
    if (!SESSION) return;
    const n = await store.unsyncedCount().catch(() => 0);
    if (!n) { await paint('nothing held to publish'); return; }
    if (!armed) {
      armed = true;
      $('releasenow').textContent = `Publish ${n} — to the repository`;
      $('releasenow').classList.add('arm');
      setTimeout(() => {
        armed = false;
        $('releasenow').textContent = 'Publish held work';
        $('releasenow').classList.remove('arm');
      }, 8000);
      return;
    }
    armed = false;
    $('releasenow').textContent = 'Publish held work';
    $('releasenow').classList.remove('arm');
    await SESSION.sync.release();
  };

  $('modeswitch').onclick = () => {
    if (!SESSION) return;
    /* Switching mode does NOT publish, and does not un-publish. It changes what happens
       next and nothing else — so a person who switches to publishing still has to press
       the button for the work already held, and a person who switches to holding has not
       recalled anything they already sent. Said in the status line because both of those
       are the opposite of what the word "mode" suggests. */
    const now = SESSION.sync.setHold(!SESSION.sync.hold);
    writeMode(SESSION.login, now);
    paintMode();
    paint(now ? 'held from now on — anything already published stays published'
              : 'publishing from now on — press Save now for the work already held');
  };

  /* Always available, and working signed out, offline, or refused by GitHub. The
     difference between an annoyance and a lost evening. */
  $('export').onclick = async () => {
    const text = serialise(await store.all());
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: 'application/x-ndjson' }));
    a.download = `rewt-tracer-${SESSION?.login ?? 'local'}.jsonl`;
    a.click();
  };

  addEventListener('online', () => SESSION && SESSION.sync.push(true));
  addEventListener('offline', () => paint('offline — work is held here'));

  /* In hold mode this must WARN rather than push, and the two are not interchangeable.
     `push` here is a convenience that saves an unsaved tail on the way out; in hold mode
     the same call would publish a third party's work at the exact moment they were least
     expecting it — closing the tab. So the tail is protected by telling them it is there,
     which is all the browser permits: `returnValue` raises the generic leave-site prompt
     and the string is not shown by any current browser. */
  addEventListener('beforeunload', (e) => {
    if (!SESSION) return;
    if (SESSION.sync.hold) {
      if (SESSION.sync.dirty) { e.preventDefault(); e.returnValue = ''; }
      return;
    }
    if (SESSION.sync.dirty) SESSION.sync.push(true);
  });

  $('undo').onclick = () => TRACER.undo();
  $('abandon').onclick = () => { TRACER.cancel(); TRACER.stop(); };
  $('finish').onclick = () => TRACER.stop();
  $('centring').onchange = (e) => TRACER.setCentring(e.target.checked);
  $('snapping').onchange = (e) => TRACER.setSnapping(e.target.checked);
  $('splining').onchange = (e) => TRACER.setSplining(e.target.checked);
  try {
    const px = localStorage.getItem(SNAP_KEY);
    if (px !== null) $('snappx').value = px;
  } catch { /* */ }
  try { $('snapall').checked = localStorage.getItem(SNAPALL_KEY) === '1'; } catch { /* */ }
  const applySmooth = () => TRACER?.setSmoothInk($('smoothink').checked ? Number($('smoothm').value) || 0 : 0);
  try {
    const sv = JSON.parse(localStorage.getItem(SMOOTH_KEY) || 'null');
    if (sv) { $('smoothink').checked = !!sv.on; if (sv.m) $('smoothm').value = sv.m; }
  } catch { /* */ }
  $('smoothink').onchange = $('smoothm').onchange = () => {
    applySmooth();
    try { localStorage.setItem(SMOOTH_KEY, JSON.stringify({ on: $('smoothink').checked, m: $('smoothm').value })); } catch { /* */ }
  };
  $('snapall').onchange = () => {
    TRACER?.setSnapWhere($('snapall').checked ? 'all' : 'ends');
    try { localStorage.setItem(SNAPALL_KEY, $('snapall').checked ? '1' : '0'); } catch { /* */ }
  };
  $('snappx').onchange = () => {
    const typed = $('snappx').value.trim();
    const px = Math.max(0, Math.min(60, typed === '' ? SNAP_PX_DEFAULT : Number(typed)));
    $('snappx').value = String(px);
    TRACER?.setSnapPx(px);
    try { localStorage.setItem(SNAP_KEY, String(px)); } catch { /* */ }
  };
  $('record').onclick = recordTrace;
  $('policy').onchange = () => {
    try { localStorage.setItem(POLICY_KEY, $('policy').value); } catch { /* */ }
    afterEdit({ change: { uuid: null, snap: linkStates() } });
  };
  try {
    const p = localStorage.getItem(POLICY_KEY);
    if (p === 'present' || p === 'removed') $('policy').value = p;
  } catch { /* */ }
  $('shownet').onchange = (e) => NET?.show(e.target.checked);
  $('opacity').oninput = () => setOpacity(Number($('opacity').value));
  /* `F` (sheet flick; `O` is the OHM layer's) only where it cannot be a letter somebody is typing; the tools' keys are the
     editor's (editor.js) and the keys that act while tracing are the tracer's own. */
  addEventListener('keydown', (e) => {
    if (!MAP || e.ctrlKey || e.metaKey || e.altKey || e.repeat || typingIn(e.target)) return;
    const key = e.key.toLowerCase();
    if (key === 'f') { e.preventDefault(); flick(); }
    if (key === 'o') setTimeout(saveOhm, 0);       // after ohm.js has switched it
  });
  /* The OHM button is ohm.js's, and (9 Dec) nothing there handled its click: it only
     reflected the O key. Here, whether it is on is read before and after the click; if no
     handler switched it, this one does, so a handler added in ohm.js later cannot make one
     click toggle twice. Then the choice is kept. */
  document.addEventListener('click', (e) => {
    if (!e.target?.closest?.('#ohmshow') || !OHM?.shown) return;
    const was = OHM.shown();
    setTimeout(() => {
      if (OHM.shown() === was) OHM.show(!was);
      saveOhm();
    }, 0);
  }, true);
  addEventListener('pagehide', saveOhm);

  const held = gh.readToken();
  if (held.token) signIn(held.token); else paint('sign in to begin');
}

/**
 * A finished trace becomes an annotation, and the annotation becomes one event.
 *
 * The four mandatory fields are enforced twice, in both modules, and that is deliberate
 * rather than redundant: `makeEvent` guards the log and `traceAnnotation` guards the
 * record, and a trace extracted into `data/curated/traces/` on its own has left the event
 * behind. Neither can rely on the other having looked.
 */
async function recordTrace() {
  if (RECORDING) return;
  RECORDING = true;
  try { await recordTraceNow(); } finally { RECORDING = false; }
}

async function recordTraceNow() {
  const r = TRACER.result();
  if (r.coordinates.length < 2) return;
  if (!SESSION) { await paint('sign in first', true); return; }
  const aim = EDITOR?.realignTarget();            // set only while Realign has a link chosen
  try {
    const point = representativePoint(r.coordinates);
    const what = aim ? `realigned by hand: ${aim.properties.name || 'unnamed channel'}`
                     : 'drawn by hand to complete the network';
    const reason = $('t_reason').value.trim() || what;
    const evidence = $('t_evidence').value.trim()
      || `traced over ${CURRENT?.name ?? 'no sheet'} at zoom ${Math.round(MAP.getZoom())}`;
    const annotation = traceAnnotation({
      /* The clicks travel with the curve. `traceAnnotation` REFUSES a course with
         interpolated vertices that does not carry them, so forgetting this is a thrown
         error rather than a quietly thinner record. */
      controlPoints: r.controlPoints,
      controlOrigin: r.controlOrigin,
      controlRecord: r.controlRecord,
      splineToleranceM: r.splineToleranceM,
      splineDeviationM: r.splineDeviationM,
      id: `urn:uuid:${crypto.randomUUID()}`,
      coordinates: r.coordinates,
      vertexOrigin: r.vertexOrigin,
      snapMode: r.snapMode,
      sheet: { id: CURRENT.id, label: CURRENT.name, url: 'https://maps.nls.uk/',
               attribution: CURRENT.attribution, zoom: Math.round(MAP.getZoom()),
               surveyYear: CURRENT.surveyYear },
      author: SESSION.login,
      dated: new Date().toISOString().slice(0, 10),
      reason, evidence,
      supersedes: [],
      note: $('t_note').value.trim() || null,
      name: $('t_name').value.trim() || aim?.properties.name || null,
      created: new Date().toISOString(),
      generator: { id: 'https://docuracy.github.io/REWT/trace/', type: 'Software',
                   'schema:softwareVersion': BUILD },
    });
    const seq = (await store.all()).length;
    const ev = makeEvent(aim ? {
      /* A realign is an edit of an existing link: same id, new geometry, spline metadata
         in the annotation beside it (D-125). */
      act: 'edit', reason, evidence, lon: point[0], lat: point[1],
      payload: { op: 'realign', link_id: aim.properties.link_id,
                 geometry: { type: 'LineString', coordinates: r.coordinates }, annotation },
    } : {
      act: 'trace', reason, evidence, lon: point[0], lat: point[1],
      payload: { annotation },
    }, SESSION.login, seq);
    const snap = linkStates();
    await store.put(ev);
    TRACER.cancel();
    EDITOR?.recorded();
    SESSION.sync.touch();
    await paint(aim ? 'realign recorded' : 'trace recorded');
    await paintLedger();
    await afterEdit({ change: { uuid: ev.uuid, snap } });
  } catch (e) {
    /* traceAnnotation refuses a missing reason, evidence, author or dated, and refuses a
       keyed URL. Those are the repository's requirements on a judgement; the tool says so
       rather than writing a row nobody can weigh later. */
    await paint(e.message, true);
  }
}

/* ── the OHM layer, on or off as it was left ──────────────────────────────────────── */

function saveOhm() {
  if (!OHM?.shown) return;
  try { localStorage.setItem(OHM_KEY, OHM.shown() ? '1' : '0'); } catch { /* */ }
}

function restoreOhm() {
  try { if (localStorage.getItem(OHM_KEY) === '1') OHM?.show?.(true); } catch { /* */ }
}

/* ── recording an op, and seeing what it did ────────────────────────────────────── */

const NET_ACTS = ['edit', 'trace', 'withdraw'];
/** The log as the server wants it: only what changes the network. */
async function netEvents() {
  return (await store.all()).filter((e) => NET_ACTS.includes(e.act));
}

const km = (v) => Number(v ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 });

let LAST_SUM = null;   // the summary on screen, kept so an edit can say what it changed
let STANDING = null;   // the ops of yours in the log that still stand (not withdrawn)

/** Ops in the log that still stand: edits and traces nobody has withdrawn. This is what the
 *  person did; the server's `edits` counts the ops that changed something, and is kept in
 *  the title for whoever wants the difference. */
async function countStanding() {
  try {
    const all = await store.all();
    const gone = new Set(all.filter((e) => e.act === 'withdraw').map((e) => e.payload?.target));
    STANDING = all.filter((e) => (e.act === 'edit' || e.act === 'trace') && !gone.has(e.uuid)).length;
  } catch { STANDING = null; }
  return STANDING;
}

function paintSummary(s) {
  if (!s) return;
  LAST_SUM = s;
  /* `.more` is what the page drops where the toolbar is narrow (index.html). */
  $('netsum').innerHTML = `connected ${km(s.connected_km)} km · cut off ${km(s.cutoff_km)} km`
    + (STANDING === null ? '' : ` · your edits: ${km(STANDING)}`)
    + `<span class="more"> · ${km(s.outlets)} outlets</span>`;
  $('netsum').title = 'What reaches an outlet, after every edit. "Your edits": ops in your log '
    + `that still stand (not withdrawn). The server applied ${km(s.edits)} that changed `
    + `something${s.joins !== undefined ? `, and the rule made ${km(s.joins)} joins` : ''}.`;
  $('netsum').dataset.cutoff = String(s.cutoff_km ?? '');
  $('netsum').dataset.connected = String(s.connected_km ?? '');
  $('netsum').dataset.edits = String(STANDING ?? '');
  $('netsum').dataset.serverEdits = String(s.edits ?? '');
}

let SUM_SEQ = 0;
/** The cheap summary, asked after every edit and whenever the policy changes. */
async function summarise() {
  const mine = ++SUM_SEQ;
  try {
    const r = await fetch('/api/summary', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ events: await netEvents(), policy: { flagged: $('policy').value } }) });
    if (!r.ok) throw new Error(String(r.status));
    const data = await r.json();
    if (mine === SUM_SEQ) paintSummary(data.summary ?? data);
  } catch {
    if (mine === SUM_SEQ) $('netsum').textContent = 'no answer from the network server (start the page with bin/trace)';
  }
}

/**
 * After every recorded op: the layer, the strip, B2's panels, and what the op changed.
 *
 * ONE REQUEST FOR THE SUMMARY, NOT TWO: the /api/channels reply carries it, so the separate
 * /api/summary is asked only when the network layer is not asking (hidden, or zoomed out past
 * where it draws), or when the layer's answer was overtaken by a later one and never painted.
 * The review list is refreshed without its tab counts (three requests); a verdict asks for
 * those itself.
 */
async function afterEdit({ change = null } = {}) {
  const before = LAST_SUM;
  const snap = change ? linkStates() : null;
  const viaNet = Boolean(NET?.shown) && MAP.getZoom() >= MIN_ZOOM;
  await Promise.allSettled([NET?.refresh(), viaNet ? null : summarise(),
    REVIEW?.open ? REVIEW.refresh({ fly: false }) : null, OHM?.refresh?.(), countStanding()]);
  if (LAST_SUM === before) await summarise();      // the layer's answer was overtaken
  else paintSummary(LAST_SUM);                     // with the standing count now known
  EDITOR?.refreshed();
  if (change) showChange(before, change.snap ?? snap, change.uuid);
}

/** link_id -> 'water' | 'cutoff' | 'removed', for the links in view. A drawn line is 'new'
 *  to the server whatever it reaches; here it is what it does. */
function linkStates() {
  const m = new Map();
  for (const f of NET?.features() ?? []) {
    const p = f.properties;
    if (!p.link_id) continue;
    m.set(p.link_id, p.state === 'new' ? (p.connected ? 'water' : 'cutoff') : p.state);
  }
  return m;
}

const signed = (v) => `${v < 0 ? '\u2212' : '+'}${km(Math.abs(v))}`;

/**
 * What the last op did to connectedness, said beside the summary for a few seconds:
 * "−118 km connected, +117 km cut off". The figures are the summary's own difference (the
 * whole network, not just what is in view). The links whose state changed IN VIEW are
 * compared by id, announced as a document event `net:changed` {ids, cut} and to
 * `window.rewt.onChanged(ids)` if set, for a highlight; and if more was cut off than shows in
 * view, a "Go to it" asks the server where (/api/diff) and flies there.
 */
function showChange(before, snap, uuid) {
  const after = LAST_SUM;
  const el = $('changenote');
  if (!after || !before) return;
  const dc = (after.connected_km ?? 0) - (before.connected_km ?? 0);
  const dx = (after.cutoff_km ?? 0) - (before.cutoff_km ?? 0);
  const now = linkStates();
  const ids = [];
  const cut = [];
  let cutHereKm = 0;
  for (const [id, st] of now) {
    const was = snap?.get(id);
    if (was === st) continue;
    ids.push(id);
    if (st === 'cutoff') {
      cut.push(id);
      cutHereKm += Number(NET.link(id)?.properties.km ?? 0);
    }
  }
  document.dispatchEvent(new CustomEvent('net:changed', { detail: { ids, cut, dc, dx } }));
  try { window.rewt?.onChanged?.(ids); } catch (e) { console.warn('[tracer] onChanged', e); }
  const small = (v) => Math.abs(v) < 0.05;
  const text = small(dc) && small(dx) ? 'no change to what reaches an outlet'
    : [small(dc) ? null : `${signed(dc)} km connected`, small(dx) ? null : `${signed(dx)} km cut off`]
      .filter(Boolean).join(', ');
  if (!el) { inform(text); return; }
  clearTimeout(showChange.timer);
  el.replaceChildren(document.createTextNode(text));
  el.hidden = false;
  el.dataset.dc = String(dc);
  el.dataset.dx = String(dx);
  /* Some of what was cut off is not on the screen: offer to go there. */
  if (uuid && dx > 0.05 && cutHereKm < dx - 0.05) {
    const b = document.createElement('button');
    b.type = 'button';
    b.id = 'changego';
    b.className = 'ghost';
    b.textContent = 'Go to it';
    b.title = 'Fly to the water this edit cut off';
    b.onclick = () => goToCut(uuid);
    el.append(' ', b);
  }
  showChange.timer = setTimeout(() => { el.replaceChildren(); }, CHANGE_MS);
}

async function goToCut(uuid) {
  if (EDITOR?.hasDraft()) { refuse('Finish or abandon the line first: the map stays where the line is.'); return; }
  try {
    const r = await fetch('/api/diff', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ events: await netEvents(), policy: { flagged: $('policy').value },
                             without: [uuid] }) });
    if (!r.ok) throw new Error(String(r.status));
    const d = (await r.json()).cut;
    if (!d?.n_links) { inform('Nothing of that edit is cut off any more.'); return; }
    const [w, s, e, n] = d.bbox;
    MAP.fitBounds([[w, s], [e, n]], { padding: 80, maxZoom: 15, duration: 700 });
    document.dispatchEvent(new CustomEvent('net:changed', { detail: { ids: d.link_ids, cut: d.link_ids, went: true } }));
  } catch {
    refuse('No answer from the network server about where that was.');
  }
}

const OPS = {
  delete: (o) => `taken out by hand: ${o.name || 'unnamed channel'}`,
  infra: (o) => ({ add: 'placed', move: 'moved', remove: 'removed' }[o.to] ?? 'changed') + `: ${o.type || 'point'} ${o.name || o.infra_id}`,
  rename: (o) => `named by hand: ${o.new_name || '(no name)'}`,
  split: (o) => `split by hand: ${o.name || 'unnamed channel'}`,
  adopt: (o) => (String(o.ohm_id).startsWith('oks:') ? `adopted from Oksanen: ${o.name || o.ohm_id}`
    : `adopted from OpenHistoricalMap: ${o.name || o.ohm_id}`),
  review: (o) => ({ proxy: 'accepted as a stand-in for a lost channel',
                    remove: 'marked for removal', done: 'reviewed, left as it was', unset: 'review withdrawn' }[o.verdict]
                    ?? 'reviewed') + `: ${o.name || o.feature_id}`,
};

/**
 * THE ONE WAY AN OP BECOMES AN EVENT. The editor's tools and B2's panels all call this.
 * `op` is the payload of the contract's table (`op`, `link_id`, `lon`...), plus optional
 * `name` (for the reason in words), `reason`, `evidence`, and the place `lon`/`lat` (else
 * the middle of its geometry, else the map's centre). The old form `{ linkId, to }`
 * (restore, unset) is still accepted. Returns the event.
 */
async function record(op) {
  if (!SESSION) { await paint('sign in first', true); return null; }
  const { reason, evidence, lon, lat, name, linkId, act = 'edit', ...rest } = op;
  /* A split's point is part of the op itself (D-125: link_id, lon, lat), not only the
     event's place, so the server replays it from the payload. */
  const payload = linkId ? { link_ids: [linkId], to: rest.to }
    : rest.op === 'split' ? { ...rest, lon, lat } : rest;
  const geo = rest.geometry?.coordinates;
  const where = lon !== undefined ? [lon, lat]
    : geo?.length ? geo[Math.floor(geo.length / 2)]
    : [MAP.getCenter().lng, MAP.getCenter().lat];
  const plain = linkId ? ({ remove: 'taken out', restore: 'put back', unset: 'edit withdrawn' }[rest.to]
    + ` by hand: ${name || 'unnamed channel'}`) : (OPS[rest.op]?.({ ...rest, name }) ?? `edit: ${rest.op}`);
  try {
    const seq = (await store.all()).length;
    const ev = makeEvent({
      act, reason: reason || plain,
      evidence: evidence || `the network shown over ${CURRENT?.name ?? 'no sheet'}`,
      lon: where[0], lat: where[1], payload,
    }, SESSION.login, seq);
    const snap = linkStates();
    await store.put(ev);
    SESSION.sync.touch();
    await paint(plain);
    await paintLedger();
    await afterEdit({ change: { uuid: ev.uuid, snap } });
    return ev;
  } catch (e) {
    await paint(e.message, true);
    return null;
  }
}

/**
 * UNDO IS AN EVENT, NOT AN ERASURE: a `withdraw` naming the last op that is still standing.
 * The withdrawn event stays in the log (and is published with it, if the person publishes),
 * and the fold on both sides drops it. There is no redo; do the thing again.
 */
async function undoLast() {
  if (!SESSION) { await paint('sign in first', true); return; }
  const all = await store.all();
  const gone = new Set(all.filter((e) => e.act === 'withdraw').map((e) => e.payload?.target));
  const last = [...all].reverse().find((e) => ['edit', 'trace'].includes(e.act)
    && !gone.has(e.uuid) && e.author === SESSION.login);
  if (!last) { await paint('nothing of yours to undo'); return; }
  const seq = all.length;
  const snap = linkStates();
  const w = makeEvent({
    act: 'withdraw', reason: `undone: ${last.reason}`,
    evidence: `withdraws the event ${last.uuid}`,
    lon: last.lon, lat: last.lat, payload: { target: last.uuid },
  }, SESSION.login, seq);
  await store.put(w);
  SESSION.sync.touch();
  await paint(`undone: ${last.reason}`);
  await paintLedger();
  await afterEdit({ change: { uuid: w.uuid, snap } });
}

/**
 * THE BUILD STAMP, ACTUALLY CHECKED — which is what `config.js` has claimed since phase 1
 * and what nothing did until now.
 *
 * `?v=` on the script tag versions the ENTRY POINT only. Sibling modules are separate URLs
 * with no query, so they cache independently: this morning `app.js?v=0.4.0-p4` was running
 * against a `config.js` from `0.3.3-p3`, and the only reason anyone noticed was that the
 * console printed the older number. An import map fixes the caching and **breaks the
 * checks**, because import maps are a browser feature and node cannot resolve a bare
 * specifier — so the remedy disabled a guard, which is a worse trade than the problem.
 *
 * Detection is what was actually missing. If the modules disagree the page says so, loudly,
 * rather than behaving like a version nobody is looking at.
 */
function checkBuild() {
  const src = document.querySelector('script[type=module]')?.getAttribute('src') || '';
  const tag = (src.match(/[?&]v=([^&]+)/) || [])[1];
  if (tag && tag !== BUILD) {
    advise(`This page is serving mixed versions: the entry point is ${tag} and the modules `
      + `it loaded report ${BUILD}. Your browser is holding an old copy of part of the `
      + `tool. Reload with Ctrl+Shift+R before trusting anything it does.`, true);
    console.error(`[tracer] MIXED BUILD: entry ${tag}, modules ${BUILD}`);
  }
}

/* The build stamp, checked rather than recorded. Browsers go on serving a cached module,
   and a contributor then reports behaviour of code that is not deployed. */
console.info('[tracer] build ' + BUILD);

boot();
checkBuild();
