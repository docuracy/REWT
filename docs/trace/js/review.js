/**
 * The review list (D-125): canal, reservoir and cut-off features nobody has judged yet,
 * stepped through one at a time, coast first (cut-off pieces: largest first). Each item flies the map to the feature; the
 * verdict buttons record an `edit` event with op `review` (Proxy keeps its links as a
 * stand-in for a lost channel, Remove takes them out, Skip only moves on).
 *
 * The server owns the list (/api/review replays this page's log), so a recorded verdict
 * simply makes the feature drop out of it on the next refresh. Skip is the one thing the
 * server does not know: a skipped feature sinks to the end of THIS session's list, and is
 * back in its place on reload, because skipping is not a judgement and is not logged.
 *
 * Talks to its neighbours through document events, so nobody has to wire it to them:
 *   dispatches  'review:select'  {detail: item|null, kind}   (reservoir.js shows an outline)
 *   listens to  'review:changed' (a verdict recorded elsewhere, e.g. reservoir.js)
 */

import { typingIn } from './tracer.js';

const KINDS = [
  { id: 'canal', label: 'Canal' },
  { id: 'reservoir', label: 'Reservoir' },
  { id: 'cutoff', label: 'Cut off' },
];
const ACTS = ['edit', 'trace', 'withdraw'];
const HILITE = 'review-hilite';

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export function initReview({ map, events, record, say = () => {}, canEdit = () => true,
                             policy = () => ({ flagged: 'removed' }), fetchImpl = null }) {
  let kind = 'canal';
  let items = [];
  let at = 0;
  let asked = 0;
  let open = false;
  const skipped = new Set();               // feature ids passed over this session
  const counts = {};

  const box = document.createElement('div');
  box.className = 'maplibregl-ctrl maplibregl-ctrl-group';
  box.id = 'reviewctrl';
  box.style.cssText = 'margin-top:8px;padding:4px;font:12px/1.4 system-ui,sans-serif;'
    + 'max-width:17em;color:#222;background:#fff';
  box.innerHTML = `
    <button id="reviewtoggle" type="button" aria-pressed="false" style="width:100%;color:#222;
      opacity:1;font-size:12px" title="List the canal, reservoir and cut-off features not yet
reviewed (key V)">Review list (V)</button>
    <div id="reviewbody" hidden>
      <div id="reviewtabs" style="display:flex;gap:2px;margin:4px 0"></div>
      <div id="reviewpos" style="font-weight:600"></div>
      <div id="reviewitem" style="margin:3px 0;min-height:3.6em"></div>
      <div style="display:flex;gap:2px">
        <button id="reviewprev" type="button" title="Previous ([)" style="flex:1;color:#222;opacity:1">&lsaquo;</button>
        <button id="reviewnext" type="button" title="Next (])" style="flex:1;color:#222;opacity:1">&rsaquo;</button>
      </div>
      <div style="display:flex;gap:2px;margin-top:3px">
        <button id="reviewproxy" type="button" title="Keep as an acceptable stand-in for a lost channel"
          style="flex:1;color:#222;opacity:1">Proxy</button>
        <button id="reviewremove" type="button" title="Take it out of the network"
          style="flex:1;color:#222;opacity:1">Remove</button>
        <button id="reviewskip" type="button" title="Not now: it goes to the end of the list"
          style="flex:1;color:#222;opacity:1">Skip</button>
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
    b.style.cssText = 'flex:1;padding:0 2px;font-size:11px;color:#222;opacity:1';
    b.onclick = () => setKind(k.id);
    tabs.appendChild(b);
  }

  function paintTabs() {
    for (const b of tabs.children) {
      const k = KINDS.find((x) => x.id === b.dataset.kind);
      const n = counts[k.id];
      b.textContent = `${k.label}${n === undefined ? '' : ` ${n}`}`;
      const on = k.id === kind;
      b.setAttribute('aria-pressed', String(on));
      b.style.fontWeight = on ? '700' : '';
      b.style.backgroundColor = on ? '#ffe8a3' : '';
    }
  }

  const current = () => items[at] ?? null;

  function paintItem() {
    const it = current();
    const n = items.length;
    const total = counts[kind];
    $('reviewpos').textContent = n ? `${at + 1} of ${n} unreviewed`
      + (total > n ? ` (first ${n} of ${total})` : '') : 'none unreviewed';
    $('reviewitem').innerHTML = it
      ? `<b>${esc(it.name || 'unnamed')}</b> ${it.km != null ? `${Number(it.km).toFixed(1)} km` : ''}`
        + `${it.n_links ? `, ${it.n_links} links` : ''}`
        + `<br>${esc(it.why || '')}${it.skipped ? '<br><i>skipped this session</i>' : ''}`
      : 'Nothing left here.';
    for (const id of ['reviewprev', 'reviewnext']) $(id).disabled = n < 2;
    for (const id of ['reviewproxy', 'reviewremove', 'reviewskip']) $(id).disabled = !it;
    $('reviewskip').disabled = n < 2 || !it;
    paintTabs();
  }

  function hilite(it) {
    if (!map.getSource(HILITE)) {
      map.addSource(HILITE, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
      map.addLayer({ id: HILITE, type: 'line', source: HILITE,
        paint: { 'line-color': '#f08c00', 'line-width': 3, 'line-dasharray': [1.5, 1.5] } });
    }
    const features = [];
    if (it?.bbox?.length === 4) {
      const [w, s, e, n] = it.bbox;
      features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString',
        coordinates: [[w, s], [e, s], [e, n], [w, n], [w, s]] } });
    }
    map.getSource(HILITE).setData({ type: 'FeatureCollection', features });
  }

  function select(fly = true) {
    const it = current();
    paintItem();
    if (open) hilite(it);
    document.dispatchEvent(new CustomEvent('review:select', { detail: { item: it, kind } }));
    if (!it || !fly) return;
    if (it.bbox?.length === 4) {
      const [w, s, e, n] = it.bbox;
      if (w === e && s === n) map.flyTo({ center: [it.lon, it.lat], zoom: 15 });
      else map.fitBounds([[w, s], [e, n]], { padding: 80, maxZoom: 16, duration: 600 });
    } else if (Number.isFinite(it.lon)) {
      map.flyTo({ center: [it.lon, it.lat], zoom: 15 });
    }
  }

  async function fetchList(k) {
    const log = (await events()).filter((e) => ACTS.includes(e.act));
    const r = await (fetchImpl ?? fetch)('/api/review', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: k, events: log, policy: policy() }),
    });
    if (!r.ok) throw new Error(String(r.status));
    const j = await r.json();
    const list = Array.isArray(j) ? j : (j.items ?? []);      // the contract says "a list"
    list.total = j.total ?? list.length;                      // the server may cap the list
    return list;
  }

  /** Reload the list. Keeps the same feature selected if it is still unreviewed. */
  async function refresh({ fly = false } = {}) {
    const mine = ++asked;
    const keep = current()?.feature_id;
    try {
      const list = await fetchList(kind);
      if (mine !== asked) return;
      const fresh = list.filter((x) => !skipped.has(x.feature_id));
      const sunk = list.filter((x) => skipped.has(x.feature_id)).map((x) => ({ ...x, skipped: true }));
      items = [...fresh, ...sunk];
      counts[kind] = list.total;
      const i = keep ? items.findIndex((x) => x.feature_id === keep) : -1;
      at = i >= 0 ? i : Math.min(at, Math.max(0, items.length - 1));
      select(open && (fly || i < 0));
    } catch (err) {
      if (mine !== asked) return;
      items = [];
      $('reviewpos').textContent = 'No answer. Start the page with bin/trace.';
      $('reviewitem').textContent = '';
    }
    refreshCounts(mine);
  }

  /** The other tabs' counts, so the tabs say how much is left; best effort, no fly. */
  async function refreshCounts(mine) {
    for (const k of KINDS) {
      if (k.id === kind) continue;
      try {
        const list = await fetchList(k.id);
        if (mine !== asked) return;
        counts[k.id] = list.total;
      } catch { /* leave the old figure */ }
    }
    paintTabs();
  }

  function setKind(k) {
    if (k === kind && open) return;
    kind = k;
    at = 0;
    items = [];
    paintItem();
    refresh({ fly: true });
  }

  function show(on) {
    open = on;
    $('reviewbody').hidden = !on;
    $('reviewtoggle').setAttribute('aria-pressed', String(on));
    $('reviewtoggle').style.backgroundColor = on ? '#ffe8a3' : '';
    if (on) refresh({ fly: true });
    else {
      if (map.getSource(HILITE)) hilite(null);
      document.dispatchEvent(new CustomEvent('review:select', { detail: { item: null, kind } }));
    }
  }

  const step = (d) => {
    if (items.length < 2) return;
    at = (at + d + items.length) % items.length;
    select(true);
  };

  async function verdict(v) {
    const it = current();
    if (!it) return;
    if (!canEdit()) { say('Finish or cancel the current tool first.'); return; }
    if (v === 'skip') {
      skipped.add(it.feature_id);
      // Sink it now; the server's order is otherwise kept.
      const sunk = { ...it, skipped: true };
      items = [...items.filter((x) => x !== it), sunk];
      if (at >= items.length || items[at] === sunk) at = 0;   // on to the next unreviewed
      select(true);
      return;
    }
    const ev = await record({ op: 'review', feature_id: it.feature_id, verdict: v, name: it.name,
                             lon: it.lon, lat: it.lat, kind });
    if (ev === null) return;                      // refused (not signed in): nothing changed
    document.dispatchEvent(new CustomEvent('review:changed', { detail: { feature_id: it.feature_id } }));
    await refresh({ fly: true });
  }

  $('reviewtoggle').onclick = () => show(!open);
  $('reviewprev').onclick = () => step(-1);
  $('reviewnext').onclick = () => step(1);
  $('reviewproxy').onclick = () => verdict('proxy');
  $('reviewremove').onclick = () => verdict('remove');
  $('reviewskip').onclick = () => verdict('skip');
  document.addEventListener('review:changed', (e) => {
    if (open && e.detail?.from === 'reservoir') refresh({ fly: true });
  });
  document.addEventListener('review:skip', (e) => {
    if (open && current()?.feature_id === e.detail?.feature_id) verdict('skip');
  });
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || typingIn(e.target)) return;
    if (e.key === 'v' || e.key === 'V') show(!open);
    else if (open && e.key === ']') step(1);
    else if (open && e.key === '[') step(-1);
  });
  paintTabs();

  return { refresh, show, select: (id) => {
    const i = items.findIndex((x) => x.feature_id === id);
    if (i >= 0) { at = i; select(true); }
  }, current };
}
