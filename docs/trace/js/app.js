/**
 * The shell. Sign-in wall, event log, flush, export, status — and, once signed in, the
 * workbench: the whole viewport, a panel beside a map, the sheet over today's map.
 *
 * No map, and that is the design rather than an omission. This phase depends on nothing
 * outstanding — not the release asset, not the work queue, not the lifted modules — and
 * it proves the one thing everything else rests on: that an invited contributor can get
 * work out of a browser and into this repository, with the network off included.
 */

import { BUILD, REPO, HOLD_BY_DEFAULT, MODE_KEY } from './config.js';
import * as gh from './gh.js';
import { ACTS, makeEvent, store, createSync, serialise, union } from './log.js';
import { createTracer, typingIn, SNAP_PX_DEFAULT } from './tracer.js';
import { traceAnnotation, boundFromSurveyYear, boundInWords, representativePoint } from './anno.js';
import { parseSlice, loadQueue, describeTask } from './queue.js';
import { initChannels } from './channels.js';
import { loadCounties, registerProtocol, compositeTileCached, countiesFor } from './composite.js';

const $ = (id) => document.getElementById(id);

let SESSION = null;   // { token, login, sync }
let MAP = null;
let CHANNELS = null;   // every channel, shown and editable (channels.js)
let TRACER = null;
let BACKDROPS = [];
let CURRENT = null;   // the backdrop being traced on
let QUEUE = null;     // { spec, tasks, describe }
let COUNTIES = null;  // Historic Counties polygons, for masking the first edition
let AT = 0;           // index into QUEUE.tasks
let BASEMAP = null;   // today's map, drawn under every sheet (backdrops.json `basemap`)
let OUTLINE_ATTRIBUTION = null;   // the task file's own, for the water it outlines
let SAVED = [];       // recorded traces' geometries, from the store
let SNAP_CACHE = null;   // what a traced point may snap to; null until next asked

const SNAP_KEY = 'rewt_tracer_snap_px';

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

async function paintLedger() {
  const rows = await store.all();
  $('rows').innerHTML = rows.slice(-40).reverse().map((e) => `
    <tr><td>${e.created.slice(11, 19)}</td><td>${e.act}</td>
        <td>${e.task_id ?? ''}</td><td>${escapeHtml(e.reason)}</td>
        <td>${e.synced ? '✓' : '—'}</td></tr>`).join('');
  $('ledger').hidden = rows.length === 0;
  paintSaved(rows);
}

/**
 * EVERY TRACE HELD OR PUBLISHED FROM THIS BROWSER, ON THE MAP — the current place's drawn
 * strongly, the rest faintly.
 *
 * One place takes several traces (a reservoir is a main river and its side streams), and
 * a contributor who cannot see the ones already recorded either traces a stream twice or
 * has to remember which they did. Drawn from the store, the same rows as the ledger, so
 * what is on the map is what is in the log and nothing else. (A `withdraw` event has no
 * defined target yet, so nothing here pretends to honour one.)
 */
function paintSaved(rows) {
  const here = QUEUE?.tasks?.[AT]?.id ?? null;
  const traces = rows.filter((e) => e.act === 'trace'
    && e.payload?.annotation?.target?.selector?.value?.type === 'LineString');
  const n = here ? traces.filter((e) => e.task_id === here).length : 0;
  $('heretraces').hidden = !here;
  $('heretraces').textContent = n === 0 ? 'Nothing recorded here yet.'
    : `${n} trace${n === 1 ? '' : 's'} recorded here, drawn in amber on the map.`;
  SAVED = traces.map((e) => e.payload.annotation.target.selector.value);
  SNAP_CACHE = null;
  const src = MAP?.getSource?.('saved-src');
  if (!src) return;
  src.setData({ type: 'FeatureCollection', features: traces.map((e) => ({
    type: 'Feature', properties: { here: e.task_id === here && here !== null },
    geometry: e.payload.annotation.target.selector.value })) });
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

/* ── the queue ────────────────────────────────────────────────────────────── */

async function startQueue() {
  const slice = parseSlice();
  try {
    QUEUE = await loadQueue(slice);
  } catch (e) {
    /* No queue is a working state, not a broken one: a contributor can trace a place they
       already know. Say which it is rather than leaving the panel blank. */
    QUEUE = null;
    SNAP_CACHE = null;
    if (MAP) { setWaterSource(null); setTaskOverlays([]); store.all().then(paintSaved).catch(() => {}); }
    for (const id of ['tasknav', 'taskcaptions', 'taskcaveat', 'taskblurb', 'quickskips', 'skipbar']) {
      $(id).hidden = true;
    }
    $('aboutlist').open = true;
    $('slicenote').textContent = 'No task list loaded — ' + e.message
      + '. You can still trace anywhere on the sheet.';
    $('queue').hidden = false;
    return;
  }
  for (const id of ['tasknav', 'taskcaptions', 'taskblurb', 'quickskips', 'skipbar']) {
    $(id).hidden = false;
  }
  AT = 0;
  if (MAP) {
    setWaterSource(QUEUE.doc._outline_attribution ?? null);
    setTaskOverlays(QUEUE.spec.overlays ?? []);
  }
  $('queue').hidden = false;
  $('taskblurb').textContent = QUEUE.spec.blurb;
  $('slicenote').textContent = QUEUE.describe;
  showTask();
}

function showTask() {
  if (!QUEUE || !QUEUE.tasks.length) return;
  const t = QUEUE.tasks[AT];
  const d = describeTask(t);
  $('taskpos').textContent = `${AT + 1} / ${QUEUE.tasks.length}`;
  $('fitplace').hidden = !t.bbox;
  $('taskcaptions').textContent = d.captions;
  $('taskcaveat').hidden = !d.caveat;
  if (d.caveat) $('taskcaveat').textContent = d.caveat;
  $('prevtask').disabled = AT === 0;
  $('nexttask').disabled = AT >= QUEUE.tasks.length - 1;
  $('t_task').value = t.id;
  for (const [id, value] of Object.entries(QUEUE.spec.prefill?.(t) ?? {})) $(id).value = value;
  $('quickskips').replaceChildren(...(QUEUE.spec.skips ?? []).map((reason) => {
    const b = document.createElement('button');
    b.className = 'ghost';
    b.textContent = `Skip: ${reason.toLowerCase()}`;
    b.onclick = () => { $('skipreason').value = reason; skipTask(); };
    return b;
  }));
  frame(t);
  coverPlace(t);
  TRACER?.cancel();
  store.all().then(paintSaved).catch(() => {});
}

/**
 * THE WHOLE OF THE PLACE, NOT A FIXED ZOOM. A drowned valley is the extent of today's
 * water, and zoom 15 shows a tenth of Rutland Water; a contributor who cannot see where
 * the water ends cannot tell when a stream is finished. So a task that carries its water's
 * outline opens fitted to it, with the outline drawn; one that does not (the lettered
 * places, which are points) opens at its own zoom as before.
 *
 * Padding leaves the outline clear of the sheet box and the trace toolbar, which sit on
 * the map; it shrinks on a small map rather than asking for more room than there is.
 */
function frame(t) {
  if (!MAP) return;
  SNAP_CACHE = null;
  for (const o of QUEUE?.spec?.overlays ?? []) {
    const g = t.layers?.[o.id];
    MAP.getSource(`task-${o.id}`)?.setData(g ? { type: 'Feature', properties: {}, geometry: g }
                                              : { type: 'FeatureCollection', features: [] });
  }
  MAP.getSource('water-src')?.setData(t.outline
    ? { type: 'Feature', properties: {}, geometry: t.outline }
    : { type: 'FeatureCollection', features: [] });
  if (!t.bbox) {
    MAP.jumpTo({ center: [t.lon, t.lat], zoom: t.zoom ?? 17.5 });
    return;
  }
  const { clientWidth: w, clientHeight: h } = MAP.getContainer();
  const pad = (px, share, of) => Math.min(px, Math.floor(of * share));
  MAP.fitBounds([[t.bbox[0], t.bbox[1]], [t.bbox[2], t.bbox[3]]], {
    padding: { top: pad(110, 0.22, h), bottom: pad(120, 0.22, h),
               left: pad(40, 0.08, w), right: pad(40, 0.08, w) },
    maxZoom: 16, duration: 0,
  });
}

/**
 * A SHEET THAT DRAWS NOTHING HERE IS SWAPPED FOR ONE THAT DOES, AND THE SWAP IS SAID.
 *
 * The default is chosen once, at start, and the lists run from Cornwall to Moray: the
 * composited first edition is England and Wales only, so a Scottish place opened on a
 * blank sheet with nothing to say why. Tried in the picker's own order, a few at a time,
 * historic sheets only; if none answers, the sheet is left alone and that is said too.
 */
let COVER_SEQ = 0;
async function coverPlace(t) {
  if (!CURRENT || !MAP) return;
  const seq = ++COVER_SEQ;
  const covers = async (l) => {
    if (l.composited) {
      const { x, y } = tileXY(t.lon, t.lat, 12);
      return countiesFor(COUNTIES ?? [], 12, x, y).length > 0;
    }
    return t.lon >= l.bounds[0] && t.lon <= l.bounds[2] && t.lat >= l.bounds[1]
      && t.lat <= l.bounds[3] && servesTile(l, t.lon, t.lat);
  };
  if (await covers(CURRENT)) return;
  const was = CURRENT.name;
  const edition = (/\b(1st|2nd|3rd)\b/.exec(was) || [])[1];
  const sameEdition = (l) => Number(Boolean(edition) && l.name.includes(edition));
  const tried = [...$('backdrop').options].map((o) => BACKDROPS.find((l) => l.id === o.value))
    .filter((l) => l && l.historic && l !== CURRENT
      && t.lon >= l.bounds[0] && t.lon <= l.bounds[2] && t.lat >= l.bounds[1] && t.lat <= l.bounds[3])
    /* The same edition first: a first-edition question answered on a second-edition sheet
       is a different question. Stable, so the picker's order holds within each. */
    .sort((a, b) => sameEdition(b) - sameEdition(a))
    .slice(0, MAX_PROBES + 2);
  for (const l of tried) {
    if (seq !== COVER_SEQ) return;              // the contributor has moved on
    if (await covers(l)) {
      if (seq !== COVER_SEQ) return;
      $('backdrop').value = l.id;
      applyBackdrop(l);
      await paint(`${was} has no sheet here, so this place is shown on ${l.name}.`);
      return;
    }
  }
  if (seq === COVER_SEQ) {
    await paint(`${was} has no sheet here, and none of the others tried does either. `
      + 'Choose another from the Sheet list, or skip and say so.', true);
  }
}

/** Taking a channel out, or putting one back, is an event like any other (D-124). */
async function recordEdit({ linkId, to, name, lon, lat }) {
  if (!SESSION) { await paint('sign in first', true); return; }
  const what = { remove: 'taken out', restore: 'put back', unset: 'edit withdrawn' }[to];
  const seq = (await store.all()).length;
  await store.put(makeEvent({
    act: 'edit', taskId: QUEUE?.tasks[AT]?.id ?? null,
    reason: `${what} by hand: ${name || 'unnamed channel'}`,
    evidence: `the channels shown over ${CURRENT?.name ?? 'no sheet'}`,
    lon, lat,
    payload: { link_ids: [linkId], to },
  }, SESSION.login, seq));
  SESSION.sync.touch();
  await paint(`${name || 'channel'}: ${what}`);
  await paintLedger();
}

/** A skip is an event with a reason and a place, exactly like a trace. */
async function skipTask() {
  if (!QUEUE || !SESSION) return;
  const t = QUEUE.tasks[AT];
  const reason = $('skipreason').value.trim();
  try {
    const seq = (await store.all()).length;
    await store.put(makeEvent({
      act: 'skip', taskId: t.id, reason,
      evidence: `${CURRENT?.name ?? 'no sheet'}; captions: ${t.captions.join('; ')}`,
      lon: t.lon, lat: t.lat,
      payload: { kind: t.kind, captions: t.captions },
    }, SESSION.login, seq));
    $('skipreason').value = '';
    SESSION.sync.touch();
    await paint('skip recorded');
    await paintLedger();
    if (AT < QUEUE.tasks.length - 1) { AT += 1; showTask(); }
  } catch (e) {
    /* makeEvent refuses a skip with no reason. *Name every skip* is not a courtesy: eleven
       of twenty-five corrections once did nothing silently in the predecessor. */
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
                 paint: { 'raster-opacity': sheetOpacity() } }, 'water-line');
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

/** `O` flicks between the old sheet and today's map, and back to where the slider was. */
function flick() {
  const now = Number($('opacity').value);
  if (now > 0) { FLICK_BACK = now; setOpacity(0, { remember: false }); }
  else setOpacity(FLICK_BACK || 100);
}

/**
 * Today's water, outlined. Its credit is the task file's own (`_outline_attribution`), so
 * the source is rebuilt when a different list is loaded: a credit for OS data on a map
 * showing none would be as wrong as the reverse. Always directly above the sheet.
 */
function setWaterSource(attribution) {
  if (MAP.getSource('water-src') && OUTLINE_ATTRIBUTION === attribution) return;
  OUTLINE_ATTRIBUTION = attribution;
  if (MAP.getLayer('water-line')) MAP.removeLayer('water-line');
  if (MAP.getSource('water-src')) MAP.removeSource('water-src');
  MAP.addSource('water-src', { type: 'geojson', data: { type: 'FeatureCollection', features: [] },
    ...(attribution ? { attribution } : {}) });
  /* Dashed and thin: it says where today's water is, and must not be mistaken for ink or
     cover what is to be traced under it. */
  MAP.addLayer({ id: 'water-line', type: 'line', source: 'water-src',
    paint: { 'line-color': '#1d4ed8', 'line-width': 1.6, 'line-dasharray': [3, 2],
             'line-opacity': 0.9 } }, MAP.getLayer('saved-casing') ? 'saved-casing' : undefined);
}

/**
 * WHAT A TASK LIST ASKS TO HAVE DRAWN, from its spec in queue.js: the severed water, the
 * canal taken out, the water that still connects. Each switchable, with a key, because the
 * answer often depends on seeing one without the others over the sheet. Rebuilt when the
 * list changes; directly above today's water outline, below the recorded traces.
 */
function setTaskOverlays(overlays) {
  for (const l of MAP.getStyle().layers.filter((x) => x.id.startsWith('task-'))) {
    MAP.removeLayer(l.id); MAP.removeSource(l.source);
  }
  const fc = { type: 'FeatureCollection', features: [] };
  for (const o of overlays) {
    MAP.addSource(`task-${o.id}`, { type: 'geojson', data: fc });
    MAP.addLayer({ id: `task-${o.id}`, type: o.type, source: `task-${o.id}`, paint: o.paint },
                 'saved-casing');
  }
  const key = $('overlaykey');
  key.hidden = !overlays.length;
  key.replaceChildren(...overlays.map((o) => {
    const label = document.createElement('label');
    label.className = 'check';
    const box = Object.assign(document.createElement('input'), { type: 'checkbox', checked: true });
    box.onchange = () => {
      MAP.setLayoutProperty(`task-${o.id}`, 'visibility', box.checked ? 'visible' : 'none');
      SNAP_CACHE = null;
    };
    const sw = document.createElement('i');
    sw.className = 'swatch';
    sw.style.cssText = o.swatch;
    label.append(box, sw, ' ' + o.label);
    return label;
  }));
}

/**
 * What a traced point may snap to: the current place's water layers that are marked `snap`
 * and switched on, and every recorded trace, so a side stream can join the river already
 * traced. Line ends and the cut points are nodes; the lines themselves are edges. Today's
 * water outline (a reservoir's shore) is not a course and is not offered.
 */
function snapTargets() {
  if (SNAP_CACHE) return SNAP_CACHE;
  const nodes = [];
  const lines = [];
  const add = (g) => {
    if (!g) return;
    if (g.type === 'Point') nodes.push(g.coordinates);
    else if (g.type === 'MultiPoint') nodes.push(...g.coordinates);
    else for (const coords of (g.type === 'LineString' ? [g.coordinates] : g.coordinates)) {
      if (coords.length < 2) continue;
      nodes.push(coords[0], coords[coords.length - 1]);
      const xs = coords.map((c) => c[0]);
      const ys = coords.map((c) => c[1]);
      lines.push({ coords, bbox: [Math.min(...xs), Math.min(...ys),
                                  Math.max(...xs), Math.max(...ys)] });
    }
  };
  const t = QUEUE?.tasks?.[AT];
  for (const o of QUEUE?.spec?.overlays ?? []) {
    if (o.snap && MAP.getLayoutProperty(`task-${o.id}`, 'visibility') !== 'none') {
      add(t?.layers?.[o.id]);
    }
  }
  SAVED.forEach(add);
  SNAP_CACHE = { nodes, lines };
  return SNAP_CACHE;
}

/* The water and the recorded traces, between the sheet and the trace being drawn. Added
   once; `applyBackdrop` slots each new sheet in below them. */
function addOverlays() {
  const fc = { type: 'FeatureCollection', features: [] };
  setWaterSource(null);
  MAP.addSource('saved-src', { type: 'geojson', data: fc });
  /* Amber on a dark casing, so it holds on paper and on today's map alike and is not the
     pink of the line being drawn. Elsewhere's traces are drawn but quieter. */
  MAP.addLayer({ id: 'saved-casing', type: 'line', source: 'saved-src',
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#1b1b1b', 'line-width': ['case', ['get', 'here'], 5.5, 3.5],
             'line-opacity': ['case', ['get', 'here'], 0.85, 0.45] } });
  MAP.addLayer({ id: 'saved-line', type: 'line', source: 'saved-src',
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#ffb000', 'line-width': ['case', ['get', 'here'], 3, 1.8],
             'line-opacity': ['case', ['get', 'here'], 1, 0.6] } });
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

async function startMap() {
  BACKDROPS = (await (await fetch('./backdrops.json', { cache: 'no-store' })).json()).layers;
  BASEMAP = BACKDROPS.find((l) => l.basemap) ?? null;
  /* The composited first edition. Registered once: MapLibre then treats `firsted://` as an
     ordinary raster source and nothing else in the style has to know it is assembled. */
  COUNTIES = await loadCounties();
  registerProtocol(maplibregl, { counties: COUNTIES });
  /* Ware, on the Lea — the calibration ground for the centring mode, and a place with a
     New Cut, a navigation and the New River within one screen. */
  const start = { lon: -0.0290, lat: 51.8080, zoom: 16 };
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
  addOverlays();
  applyBackdrop(first);
  /* The same affordance the viewer offers, and for the same reason: somebody reads out a
     coordinate and you need to get there. `window.rewt` also carries the tracer, so the
     experimental centring can be exercised from the console without clicking. */
  window.map = MAP;
  window.rewt = { get map() { return MAP; }, get tracer() { return TRACER; },
                  get backdrop() { return CURRENT; }, backdrops: () => BACKDROPS };

  TRACER = createTracer({
    map: MAP,
    backdrop: () => CURRENT,
    /* A composited sheet has no URL, so the reader is handed the compositor itself rather
       than a template. Cached, because this runs while a line is being dragged. */
    tileSource: () => (CURRENT?.composited
      ? (z, x, y) => compositeTileCached(z, x, y, { counties: COUNTIES })
      : null),
    snapTargets,
    snapPx: Number($('snappx').value),
    splining: $('splining').checked,
    snapping: $('snapping').checked,
    centring: $('centring').checked,
    onChange: paintTrace,
  });

  CHANNELS = initChannels({
    map: MAP,
    events: () => store.all(),
    record: recordEdit,
    canEdit: () => !TRACER.active,
    say: (text) => paint(text, true),
  });

  await startQueue();

  MAP.on('zoom', () => { $('zoompill').textContent = 'z' + MAP.getZoom().toFixed(1); });
  $('zoompill').textContent = 'z' + MAP.getZoom().toFixed(1);

  $('backdrop').onchange = async () => {
    const l = BACKDROPS.find((x) => x.id === $('backdrop').value);
    if (!l) return;
    applyBackdrop(l);
    /* A sheet that covers no ground here draws nothing and says nothing, which reads as a
       broken map rather than a wrong choice. Say it. */
    if (l.traceable && !(await servesTile(l, MAP.getCenter().lng, MAP.getCenter().lat))) {
      await paint(`${l.name} has no sheet over this ground — the map will be blank here. `
        + 'County extents in the catalogue are approximate; the sheet itself is the test.', true);
    }
  };
}

function paintTrace(s) {
  if (s.active) CHANNELS?.stop();               // a click is a point on the line, not an edit
  const n = s.vertices ?? 0;
  $('starttrace').textContent = s.active ? 'Tracing — click along the channel' : 'Start tracing';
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
  /* AFTER the keystroke, not during it. Focusing Record inside the Enter's own keydown let
     the same key press activate the button, so one Enter finished AND recorded — the
     second Enter this focus exists for never got the chance to be a decision. */
  if (s.finished) setTimeout(() => $('record').focus(), 0);
}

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

  $('starttrace').onclick = () => { TRACER.cancel(); TRACER.start(); };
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
  $('snappx').onchange = () => {
    const typed = $('snappx').value.trim();
    const px = Math.max(0, Math.min(60, typed === '' ? SNAP_PX_DEFAULT : Number(typed)));
    $('snappx').value = String(px);
    TRACER?.setSnapPx(px);
    try { localStorage.setItem(SNAP_KEY, String(px)); } catch { /* */ }
  };
  $('record').onclick = recordTrace;
  $('prevtask').onclick = () => { if (AT > 0) { AT -= 1; showTask(); } };
  $('nexttask').onclick = () => { if (QUEUE && AT < QUEUE.tasks.length - 1) { AT += 1; showTask(); } };
  $('skip').onclick = skipTask;
  $('skipreason').onkeydown = (e) => { if (e.key === 'Enter') skipTask(); };
  $('fitplace').onclick = () => { if (QUEUE) frame(QUEUE.tasks[AT]); };
  $('opacity').oninput = () => setOpacity(Number($('opacity').value));
  /* `O` and `T` (beat's key for starting a trace), only where they cannot be a letter
     somebody is typing. The keys that act while tracing are the tracer's own. */
  addEventListener('keydown', (e) => {
    if (!MAP || e.ctrlKey || e.metaKey || e.altKey || e.repeat || typingIn(e.target)) return;
    const key = e.key.toLowerCase();
    if (key === 'o') { e.preventDefault(); flick(); }
    /* Not over a line already drawn: `T` must never throw one away. */
    if (key === 't' && TRACER && !TRACER.active && $('record').disabled && $('undo').disabled) {
      e.preventDefault();
      TRACER.start();
    }
  });
  addEventListener('hashchange', () => startQueue());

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
  const r = TRACER.result();
  if (r.coordinates.length < 2) return;
  try {
    const point = representativePoint(r.coordinates);
    const replaces = $('t_replaces').value.trim();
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
      reason: $('t_reason').value.trim(),
      evidence: $('t_evidence').value.trim(),
      supersedes: replaces ? [replaces] : [],
      note: $('t_note').value.trim() || null,
      name: $('t_name').value.trim() || null,
      created: new Date().toISOString(),
      generator: { id: 'https://docuracy.github.io/REWT/trace/', type: 'Software',
                   'schema:softwareVersion': BUILD },
    });
    const seq = (await store.all()).length;
    const ev = makeEvent({
      act: 'trace',
      taskId: $('t_task').value.trim() || null,
      reason: $('t_reason').value.trim(),
      evidence: $('t_evidence').value.trim(),
      lon: point[0], lat: point[1],
      payload: { annotation },
    }, SESSION.login, seq);
    await store.put(ev);
    CHANNELS?.refresh();                        // show what the trace connects
    TRACER.cancel();
    SESSION.sync.touch();
    /* Move on, because the unit of work is a place and the contributor has finished this
       one. Their slice is a view, so nothing about the queue position is recorded. */
    if (QUEUE && !QUEUE.spec.stay && AT < QUEUE.tasks.length - 1) { AT += 1; showTask(); }
    await paint('trace recorded');
    await paintLedger();
  } catch (e) {
    /* traceAnnotation refuses a missing reason, evidence, author or dated, and refuses a
       keyed URL. Those are the repository's requirements on a judgement; the tool says so
       rather than writing a row nobody can weigh later. */
    await paint(e.message, true);
  }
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
