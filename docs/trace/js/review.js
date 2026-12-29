/**
 * The review list (D-125): canal, reservoir and cut-off features nobody has judged yet,
 * stepped through one at a time, largest first (or, with "Near the view", nearest first). Each
 * item flies the map to the feature and highlights exactly its links; the verdict buttons
 * record an `edit` event with op `review` (Stand-in keeps its links as a stand-in for a lost
 * channel, Remove takes them out, Skip only moves on).
 *
 * A cut-off piece is not a feature with a verdict: recording one would be a review event that
 * changes nothing. So the cut-off tab has no Stand-in or Remove; it offers "Go to the break"
 * (where the piece was cut from the network, from the server's `break`) and Next.
 *
 * The server owns the list (/api/review replays this page's log), so a recorded verdict
 * simply makes the feature drop out of it on the next refresh. Skip is the one thing the
 * server does not know: a skipped feature sinks to the end of THIS session's list, and is
 * back in its place on reload, because skipping is not a judgement and is not logged.
 *
 * What is open, which tab, which feature and the sort are kept in localStorage and restored
 * on reload WITHOUT flying: the map is already where it was left.
 *
 * Talks to its neighbours through document events, so nobody has to wire it to them:
 *   dispatches  'review:select'  {detail: {item|null, kind}}   (reservoir.js shows an outline)
 *   listens to  'review:changed' (a verdict recorded elsewhere)
 *               'reservoir:info' {detail: {feature_id, text}}  (folded into the item's text)
 */

import { typingIn } from './tracer.js';

const KINDS = [
  { id: 'canal', label: 'Canal' },
  { id: 'reservoir', label: 'Reservoir' },
  { id: 'cutoff', label: 'Cut off' },
  { id: 'isolated', label: 'Unconnected' },
  { id: 'loose', label: 'Loose ends' },
  { id: 'retrace', label: 'Retrace (OHM)' },
  { id: 'lost', label: 'Lost waterways' },
  { id: 'tasks', label: 'Tasks' },
  { id: 'infra', label: 'Crossings' },
  { id: 'names', label: 'Names' },
];
const ACTS = ['edit', 'trace', 'withdraw'];
const HILITE = 'review-hilite';             // the one frame round the item's extent
const LINKS = ['review-links-casing', 'review-links'];   // its links, drawn as the selection is
const NET_SOURCE = 'net';                   // network.js's source; its layers are not touched
const STATE_KEY = 'rewt_review_state';
const FRAME = '#868e96';                    // neutral: not a state colour, not a flag colour

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/* MapLibre's stylesheet makes every button in a control group a 29 px square with
   display:block (which also beats the `hidden` attribute); these undo that. */
const BTN = 'color:var(--ink,#222);background:var(--card,#fff);opacity:1;'
  + 'border:1px solid var(--rule,#adb5bd);border-radius:3px;white-space:nowrap;font-size:12px;'
  + 'padding:1px 5px;width:auto;height:auto;min-height:22px;line-height:1.3';
/** Shown or not, whatever a stylesheet says about buttons. */
const showIf = (el, on) => { el.hidden = !on; el.style.display = on ? '' : 'none'; };

export function initReview({ map, events, record, say = () => {}, canEdit = () => true,
                             drafting = () => false,
                             policy = () => ({ flagged: 'removed' }), fetchImpl = null,
                             storage = globalThis.localStorage }) {
  let kind = 'canal';
  let items = [];
  let at = 0;
  let asked = 0;
  let open = false;
  let near = false;                        // nearest the view first, and Next walks to the nearest
  let want = null;                         // a feature id to land on at the next refresh (restore)
  const visited = [];                      // near mode: the walk so far, for Prev
  const skipped = new Set();               // feature ids passed over this session
  const counts = {};
  const extra = new Map();                 // feature id -> what reservoir.js knows of it

  const box = document.createElement('div');
  box.className = 'maplibregl-ctrl maplibregl-ctrl-group';
  box.id = 'reviewctrl';
  box.style.cssText = 'margin-top:8px;padding:4px;font:12px/1.4 system-ui,sans-serif;'
    + 'width:21em;max-width:calc(100vw - 2em);color:var(--ink,#222);background:var(--card,#fff)';
  box.innerHTML = `
    <button id="reviewtoggle" type="button" aria-pressed="false" style="${BTN};width:100%"
      title="List the canal, reservoir and cut-off features not yet reviewed (key V)">Review list (V)</button>
    <div id="reviewbody" hidden>
      <div id="reviewtabs" style="display:flex;flex-wrap:wrap;gap:2px;margin:4px 0"></div>
      <div style="display:flex;gap:4px;align-items:baseline">
        <div id="reviewpos" style="font-weight:600;flex:1 1 auto"></div>
        <button id="reviewnear" type="button" aria-pressed="false" style="${BTN};flex:0 0 auto"
          title="Sort nearest the view first; Next then goes to the nearest one not yet seen">Near the view</button>
      </div>
      <div id="reviewitem" style="margin:3px 0;min-height:3.6em"></div>
      <div style="display:flex;gap:2px">
        <button id="reviewprev" type="button" title="Previous ([)" style="${BTN};flex:1 1 0">&lsaquo; Prev [</button>
        <button id="reviewnext" type="button" title="Next (])" style="${BTN};flex:1 1 0">Next ] &rsaquo;</button>
      </div>
      <div id="reviewnaming" hidden style="display:none;margin-top:3px">
        <div style="display:flex;gap:2px">
          <input id="reviewname" type="text" autocomplete="off" placeholder="name for this trace"
            style="flex:1 1 auto;min-width:0;font:12px system-ui,sans-serif;padding:1px 4px">
          <button id="reviewnameok" type="button" style="${BTN}" title="Give the whole run this name (Enter)">Name it</button>
        </div>
        <div id="reviewhints" style="display:flex;flex-wrap:wrap;gap:2px;margin-top:2px"></div>
      </div>
      <div style="display:flex;gap:2px;margin-top:3px">
        <button id="reviewproxy" type="button" title="Keep as a stand-in for a lost channel"
          style="${BTN};flex:1 1 auto">Stand-in</button>
        <button id="reviewdone" type="button" title="Reviewed: leave it as it is (or as you have edited it) and take it off the list"
          style="${BTN};flex:1 1 auto">Reviewed</button>
        <button id="reviewremove" type="button" title="Take it out of the network"
          style="${BTN};flex:1 1 auto;color:var(--bad,#c92a2a);border-color:var(--bad,#c92a2a)">Remove</button>
        <button id="reviewbreak" type="button" hidden title="Fly to where this piece was cut from the network"
          style="${BTN};flex:1 1 auto;display:none">Go to the break</button>
        <button id="reviewskip" type="button" title="Not now: it goes to the end of the list"
          style="${BTN};flex:1 1 auto">Skip</button>
      </div>
    </div>`;
  const $ = (id) => box.querySelector('#' + id);
  map.addControl({ onAdd: () => box, onRemove: () => box.remove() }, 'top-left');

  const tabs = $('reviewtabs');
  for (const k of KINDS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.id = `reviewtab-${k.id}`;
    b.dataset.kind = k.id;
    b.style.cssText = `${BTN};flex:1 1 auto;font-size:11px`;
    b.onclick = () => setKind(k.id);
    tabs.appendChild(b);
  }

  /* ── kept between visits ───────────────────────────────────────────────────── */

  function save() {
    try {
      storage?.setItem(STATE_KEY, JSON.stringify({ open, kind, near,
        feature_id: current()?.feature_id ?? null }));
    } catch { /* storage refused: the panel still works for this visit */ }
  }

  function saved() {
    try {
      const v = JSON.parse(storage?.getItem(STATE_KEY) ?? 'null');
      return v && typeof v === 'object' ? v : null;
    } catch { return null; }
  }

  /* ── painting ──────────────────────────────────────────────────────────────── */

  function paintTabs() {
    for (const b of tabs.children) {
      const k = KINDS.find((x) => x.id === b.dataset.kind);
      const n = counts[k.id];
      b.textContent = `${k.label}${n === undefined ? '' : ` ${n}`}`;
      const on = k.id === kind;
      b.setAttribute('aria-pressed', String(on));
      b.style.fontWeight = on ? '700' : '';
      b.style.backgroundColor = on ? '#ffe8a3' : '';
      b.style.color = on ? '#222' : '';
    }
    $('reviewnear').setAttribute('aria-pressed', String(near));
    $('reviewnear').style.backgroundColor = near ? '#ffe8a3' : '';
    $('reviewnear').style.color = near ? '#222' : '';
  }

  const current = () => items[at] ?? null;
  const point = (k) => k === 'infra' || k === 'tasks' || k === 'lost' || k === 'names';

  function paintItem() {
    const it = current();
    const n = items.length;
    const total = counts[kind];
    $('reviewpos').textContent = n ? `${at + 1} of ${n} unreviewed`
      + (total > n ? ` (first ${n} of ${total})` : '') + (near ? ', nearest first' : '')
      : 'none unreviewed';
    const more = it ? extra.get(it.feature_id) : null;
    $('reviewitem').innerHTML = it
      ? `<b>${esc(it.name || 'unnamed')}</b> ${it.km != null ? `${Number(it.km).toFixed(1)} km` : ''}`
        + `${it.n_links ? `, ${it.n_links} links` : ''}`
        + `<br>${esc(it.why || '')}`
        + (more ? `<br><span id="reviewextra">${esc(more)}</span>` : '')
        + (it.skipped ? '<br><i>skipped this session</i>' : '')
      : 'Nothing left here.';
    const cut = kind === 'cutoff' || kind === 'isolated' || kind === 'loose' || kind === 'retrace' || kind === 'lost' || kind === 'tasks' || kind === 'infra' || kind === 'names';
    showIf($('reviewproxy'), !cut);
    showIf($('reviewdone'), !cut || kind === 'lost' || kind === 'tasks' || kind === 'infra' || kind === 'names');
    paintNaming(it);
    showIf($('reviewremove'), !cut);
    showIf($('reviewbreak'), cut);
    for (const id of ['reviewprev', 'reviewnext']) $(id).disabled = n < 2;
    for (const id of ['reviewproxy', 'reviewremove', 'reviewdone', 'reviewbreak']) $(id).disabled = !it;
    $('reviewbreak').disabled = !(it?.break || (point(kind) && Number.isFinite(it?.lon)));
    $('reviewbreak').textContent = point(kind) ? 'Go to it' : 'Go to the break';
    $('reviewskip').disabled = n < 2 || !it;
    paintTabs();
  }

  /** The item's links, exactly, in the selection's style (white casing, dark dashed core),
   *  as layers of our own over network.js's source; and one thin neutral frame round them. */
  let continued = {};                                  // names: feature id -> the river it now continues
  let lastName = '';                                   // the name just given, one click from the next item
  function paintNaming(it) {
    const on = kind === 'names';
    showIf($('reviewnaming'), on);
    if (!on) return;
    const hints = [...(lastName ? [lastName] : []), ...(it?.hints ?? [])].filter((h, i, a) => a.indexOf(h) === i);
    const row = $('reviewhints');
    row.textContent = '';
    for (const h of hints) {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = h; b.style.cssText = `${BTN};font-size:11px`;
      b.title = h === lastName ? 'The name you gave last' : 'Name of a link touching this trace: click to use';
      b.onclick = () => { $('reviewname').value = h; $('reviewname').focus(); };
      row.appendChild(b);
    }
    $('reviewname').disabled = $('reviewnameok').disabled = !it;
  }

  async function nameIt() {
    const it = current();
    const text = $('reviewname').value.trim().replace(/\s+/g, ' ');
    if (!it || kind !== 'names' || !text) return;
    if (!canEdit()) { say('Finish or abandon the line first.'); return; }
    const ev = await record({ op: 'rename', link_ids: it.link_ids, new_name: text, name: text, lon: it.lon, lat: it.lat });
    if (ev === null) return;
    lastName = text;
    paintNaming(current());
    $('reviewname').value = '';
    if (items.some((x) => x.feature_id === it.feature_id)) await refresh({ fly: true, counts: true });
    $('reviewname').focus();
  }

  function hilite(it) {
    if (!map.getSource(HILITE)) {
      map.addSource(HILITE, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
      map.addLayer({ id: HILITE, type: 'line', source: HILITE,
        paint: { 'line-color': FRAME, 'line-width': 1, 'line-dasharray': [3, 2], 'line-opacity': 0.9 } });
    }
    if (map.getSource(NET_SOURCE) && !map.getLayer(LINKS[0])) {
      const none = ['in', ['get', 'link_id'], ['literal', []]];
      map.addLayer({ id: LINKS[0], type: 'line', source: NET_SOURCE, filter: none,
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#ffffff', 'line-width': 7, 'line-opacity': 0.9, 'line-blur': 0.5 } });
      map.addLayer({ id: LINKS[1], type: 'line', source: NET_SOURCE, filter: none,
        paint: { 'line-color': '#111', 'line-width': 2.4, 'line-dasharray': [2, 1] } });
    }
    if (map.getLayer(LINKS[0])) {
      const f = ['in', ['get', 'link_id'], ['literal', it?.link_ids ?? []]];
      for (const id of LINKS) map.setFilter(id, f);
    }
    const features = [];
    if (it?.bbox?.length === 4) {
      const [w, s, e, n] = it.bbox;
      features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString',
        coordinates: [[w, s], [e, s], [e, n], [w, n], [w, s]] } });
    }
    if (it?.infra) {                                   // a crossing: a small cross on the point itself
      const d = 0.0004;
      for (const c of [[[it.lon - d, it.lat], [it.lon + d, it.lat]], [[it.lon, it.lat - d], [it.lon, it.lat + d]]]) {
        features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: c } });
      }
    }
    map.getSource(HILITE).setData({ type: 'FeatureCollection', features });
  }

  /** Flying away from a half-drawn line would leave it somewhere off the screen. */
  function mayFly() {
    if (!drafting()) return true;
    say('Finish or abandon the line first: the map stays where the line is.');
    return false;
  }

  function flyTo(it) {
    if (it.bbox?.length === 4) {
      // the box may arrive with its corners the wrong way round: a reversed one spans the world
      const [w, e] = [Math.min(it.bbox[0], it.bbox[2]), Math.max(it.bbox[0], it.bbox[2])];
      const [s, n] = [Math.min(it.bbox[1], it.bbox[3]), Math.max(it.bbox[1], it.bbox[3])];
      if (w === e && s === n) map.flyTo({ center: [it.lon, it.lat], zoom: 15 });
      else map.fitBounds([[w, s], [e, n]], { padding: 80, maxZoom: 16, duration: 600 });
    } else if (Number.isFinite(it.lon)) {
      map.flyTo({ center: [it.lon, it.lat], zoom: 15 });
    }
  }

  function select(fly = true) {
    const it = current();
    paintItem();
    if (open) hilite(it);
    save();
    document.dispatchEvent(new CustomEvent('review:select', { detail: { item: it, kind } }));
    if (!it || !fly) return;
    if (drafting()) return;                        // never carry the view off a half-drawn line
    flyTo(it);
  }

  /* ── the list ──────────────────────────────────────────────────────────────── */

  async function fetchList(k, limit) {
    const log = (await events()).filter((e) => ACTS.includes(e.act));
    const r = await (fetchImpl ?? fetch)('/api/review', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: k, events: log, policy: policy(),
                             ...(limit !== undefined ? { limit } : {}) }),
    });
    if (!r.ok) throw new Error(String(r.status));
    const j = await r.json();
    const list = Array.isArray(j) ? j : (j.items ?? []);      // the contract says "a list"
    list.total = j.total ?? list.length;
    list.continued = j.continued ?? {};                       // names: chains that now continue a named river                      // the server may cap the list
    return list;
  }

  /** Metres-ish distance from the view's centre, for sorting only. */
  function fromHere(it, c = map.getCenter()) {
    const k = Math.cos((c.lat * Math.PI) / 180);
    return Math.hypot((it.lon - c.lng) * k, it.lat - c.lat);
  }

  function order(list) {
    const fresh = list.filter((x) => !skipped.has(x.feature_id));
    const sunk = list.filter((x) => skipped.has(x.feature_id)).map((x) => ({ ...x, skipped: true }));
    if (near) {
      const c = map.getCenter();
      fresh.sort((a, b) => fromHere(a, c) - fromHere(b, c));
    }
    return [...fresh, ...sunk];
  }

  /** Reload the list. Keeps the same feature selected if it is still unreviewed; flies only
   *  when asked (an edit made elsewhere must never carry the view away). `counts`: also ask
   *  the other tabs how many are left, which is three requests, so only when it can change
   *  what they say (a verdict, opening the panel, another tab). */
  async function refresh({ fly = false, counts: recount = false } = {}) {
    const mine = ++asked;
    const keep = want ?? current()?.feature_id;
    try {
      const list = await fetchList(kind);
      if (mine !== asked) return;
      items = order(list);
      counts[kind] = list.total;
      continued = list.continued ?? {};
      const i = keep ? items.findIndex((x) => x.feature_id === keep) : -1;
      const restoring = want !== null;
      want = null;
      at = i >= 0 ? i : Math.min(at, Math.max(0, items.length - 1));
      /* The item on screen may have left the list (an edit of yours settled it). The list then shows the next one,
         which is somewhere else: go there, and say so, or a "Reviewed" would land on an item you are not looking at. */
      const replaced = Boolean(keep) && i < 0 && items.length > 0;
      select(open && (fly || replaced) && !restoring);
      const was = keep && continued[keep];
      if (replaced && open) say?.(was ? `Not marked reviewed: your edit made that river continue ${was} (it meets only that river), so it will be named ${was}. Moved on to the next one. Rename it by hand if that is wrong.`
        : 'That item is settled by your edit; moved on to the next one.', 'info');
    } catch (err) {
      if (mine !== asked) return;
      items = [];
      $('reviewpos').textContent = 'No answer. Start the page with bin/trace.';
      $('reviewitem').textContent = '';
    }
    if (recount) refreshCounts(mine);
  }

  /** The other tabs' counts, so the tabs say how much is left; best effort, no fly. */
  async function refreshCounts(mine) {
    for (const k of KINDS) {
      if (k.id === kind) continue;
      try {
        const list = await fetchList(k.id, 0);
        if (mine !== asked) return;
        counts[k.id] = list.total;
      } catch { /* leave the old figure */ }
    }
    paintTabs();
  }

  function setKind(k) {
    if (k === kind && open) return;
    if (open && !mayFly()) return;
    kind = k;
    at = 0;
    items = [];
    visited.length = 0;
    paintItem();
    save();
    refresh({ fly: true, counts: true });
  }

  function show(on, { fly = true } = {}) {
    if (on && fly && !mayFly()) return;
    open = on;
    $('reviewbody').hidden = !on;
    $('reviewtoggle').setAttribute('aria-pressed', String(on));
    $('reviewtoggle').style.backgroundColor = on ? '#ffe8a3' : '';
    $('reviewtoggle').style.color = on ? '#222' : '';
    save();
    if (on) refresh({ fly, counts: true });
    else {
      if (map.getSource(HILITE)) hilite(null);
      document.dispatchEvent(new CustomEvent('review:select', { detail: { item: null, kind } }));
    }
  }

  function step(d) {
    if (items.length < 2) return;
    if (!mayFly()) return;
    if (near) {
      const it = current();
      if (d < 0) {
        const back = visited.pop();
        const i = back ? items.findIndex((x) => x.feature_id === back) : -1;
        at = i >= 0 ? i : (at - 1 + items.length) % items.length;
      } else {
        /* Next near here: the nearest not yet seen on this walk, from the item on screen. */
        if (it) visited.push(it.feature_id);
        const seen = new Set(visited);
        const from = it ? { lng: it.lon, lat: it.lat } : map.getCenter();
        let best = -1;
        let bd = Infinity;
        items.forEach((x, i) => {
          if (seen.has(x.feature_id) || x.skipped) return;
          const dd = fromHere(x, from);
          if (dd < bd) { bd = dd; best = i; }
        });
        if (best < 0) { visited.length = 0; best = (at + 1) % items.length; }
        at = best;
      }
    } else {
      at = (at + d + items.length) % items.length;
    }
    select(true);
  }

  function setNear(on) {
    near = Boolean(on);
    visited.length = 0;
    const keep = current()?.feature_id;
    items = order(items.map(({ skipped: s, ...x }) => x));
    const i = keep ? items.findIndex((x) => x.feature_id === keep) : -1;
    at = near ? 0 : Math.max(0, i);
    select(near);                                 // nearest first: go to it; else stay put
  }

  async function verdict(v) {
    const it = current();
    if (!it) return;
    if (v === 'skip') {
      if (!mayFly()) return;
      skipped.add(it.feature_id);
      // Sink it now; the server's order is otherwise kept.
      const sunk = { ...it, skipped: true };
      items = [...items.filter((x) => x !== it), sunk];
      if (at >= items.length || items[at] === sunk) at = 0;   // on to the next unreviewed
      select(true);
      return;
    }
    if (kind === 'cutoff' || kind === 'isolated' || kind === 'loose' || kind === 'retrace' || ((kind === 'lost' || kind === 'tasks' || kind === 'infra' || kind === 'names') && v !== 'done')) return;   // a piece has no verdict (see the header); a lost waterway may be marked reviewed
    if (!canEdit()) { say('Finish or abandon the line first.'); return; }
    if (point(kind) && Number.isFinite(it.lon) && !map.getBounds().contains([it.lon, it.lat])) {
      say('That item is not in view. Press "Go to it" and look at it before marking it reviewed.');
      return;
    }
    const ev = await record({ op: 'review', feature_id: it.feature_id, verdict: v, name: it.name,
                             link_ids: (it.link_ids ?? []).slice(0, 3),
                             lon: it.lon, lat: it.lat, kind });
    if (ev === null) return;                      // refused (not signed in): nothing changed
    document.dispatchEvent(new CustomEvent('review:changed', { detail: { feature_id: it.feature_id } }));
    /* The page's record() refreshes an open list after every edit; refresh here only if
       nobody did (the list still holds what was just judged). Counts change: ask once. */
    if (items.some((x) => x.feature_id === it.feature_id)) await refresh({ fly: true, counts: true });
    else { select(true); refreshCounts(asked); }
  }

  function goBreak() {
    const it = current();
    const b = it?.break ?? (point(kind) && Number.isFinite(it?.lon) ? { lon: it.lon, lat: it.lat } : null);
    if (!b || !mayFly()) return;
    map.flyTo({ center: [b.lon, b.lat], zoom: Math.max(map.getZoom(), 15) });
  }

  $('reviewtoggle').onclick = () => show(!open);
  $('reviewprev').onclick = () => step(-1);
  $('reviewnext').onclick = () => step(1);
  $('reviewproxy').onclick = () => verdict('proxy');
  $('reviewremove').onclick = () => verdict('remove');
  $('reviewdone').onclick = () => verdict('done');
  $('reviewskip').onclick = () => verdict('skip');
  $('reviewbreak').onclick = goBreak;
  $('reviewnameok').onclick = nameIt;
  $('reviewname').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); nameIt(); } });
  $('reviewnear').onclick = () => setNear(!near);
  document.addEventListener('review:changed', (e) => {
    if (open && e.detail?.from === 'reservoir') refresh({ fly: true, counts: true });
  });
  document.addEventListener('review:skip', (e) => {
    if (open && current()?.feature_id === e.detail?.feature_id) verdict('skip');
  });
  document.addEventListener('reservoir:info', (e) => {
    const { feature_id: id, text } = e.detail ?? {};
    if (!id) return;
    extra.set(id, text ?? '');
    if (current()?.feature_id === id) paintItem();
  });
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || typingIn(e.target)) return;
    if (e.key === 'v' || e.key === 'V') show(!open);
    else if (open && e.key === ']') step(1);
    else if (open && e.key === '[') step(-1);
  });
  paintTabs();

  /* Back where the last visit left it, without moving the map. */
  const was = saved();
  if (was) {
    if (KINDS.some((k) => k.id === was.kind)) kind = was.kind;
    near = Boolean(was.near);
    if (was.feature_id) want = String(was.feature_id);
    paintTabs();
    if (was.open) show(true, { fly: false });
  }

  return { refresh, show, select: (id) => {
    const i = items.findIndex((x) => x.feature_id === id);
    if (i >= 0) { at = i; select(true); }
  }, current, get open() { return open; }, get kind() { return kind; }, get near() { return near; } };
}
