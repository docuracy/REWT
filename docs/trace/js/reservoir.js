/**
 * A reservoir under review (D-125): the outline of the drowned valley, drawn over the sheet
 * so you can see whether the first edition still shows a river running through it, and the
 * verdict controls. This replaces the old one-task-at-a-time reservoir mode, which drew the
 * same outline (`water-line`) and asked for a trace; here the question is whether the
 * reservoir's links stand in for a lost channel (Proxy, rare) or come out (Remove).
 *
 * The outline comes from /api/reservoir {feature_id}. The reply is read as: an `outline`
 * (CRS84 Polygon or MultiPolygon; a GeoJSON Feature, or `geometry` or `polygon`, is accepted
 * too) plus metadata, of which `name`, `area_ha` or `ha`, `completed` and `why` are shown if
 * present. The outline is a fill at low opacity (the sheet stays readable underneath) with a
 * dashed teal line and a white casing, and its bounding box is drawn as a thin frame so the
 * extent is visible however far the map is zoomed in.
 *
 * Neighbours: listens to document 'review:select' (review.js) and shows the outline of the
 * selected reservoir; any other kind, or no selection, clears it. A verdict given here is
 * recorded exactly as review.js records one, then announced as 'review:changed' (from:
 * 'reservoir') so the list refreshes.
 */

const SRC = 'reservoir-src';
const FRAME = 'reservoir-frame-src';
const TEAL = '#0b7285';

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/** The outline's geometry from whatever shape the reply took. */
export function outlineOf(reply) {
  const o = reply?.outline ?? reply?.geometry ?? reply?.polygon ?? null;
  if (!o) return null;
  const g = o.type === 'Feature' ? o.geometry : o;
  return g && (g.type === 'Polygon' || g.type === 'MultiPolygon') ? g : null;
}

export function boundsOf(geometry) {
  let w = 180; let s = 90; let e = -180; let n = -90;
  const walk = (c) => {
    if (typeof c[0] === 'number') {
      w = Math.min(w, c[0]); e = Math.max(e, c[0]); s = Math.min(s, c[1]); n = Math.max(n, c[1]);
    } else c.forEach(walk);
  };
  walk(geometry.coordinates);
  return [w, s, e, n];
}

export function initReservoir({ map, events, record, say = () => {}, canEdit = () => true,
                                fetchImpl = null }) {
  let shownId = null;
  let item = null;
  let asked = 0;

  const box = document.createElement('div');
  box.className = 'maplibregl-ctrl maplibregl-ctrl-group';
  box.id = 'reservoirctrl';
  box.hidden = true;
  box.style.cssText = 'margin-top:8px;padding:4px;font:12px/1.4 system-ui,sans-serif;'
    + 'max-width:17em;color:#222;background:#fff';
  box.innerHTML = `
    <div id="reservoirinfo"></div>
    <div style="display:flex;gap:2px;margin-top:3px">
      <button id="reservoirproxy" type="button" style="flex:1;color:#222;opacity:1"
        title="Rare: accept this reservoir's links as a stand-in for a lost channel">Accept as proxy</button>
      <button id="reservoirremove" type="button" style="flex:1;color:#222;opacity:1"
        title="Take the reservoir's links out of the network">Remove</button>
      <button id="reservoirskip" type="button" style="flex:1;color:#222;opacity:1"
        title="Leave it for later">Skip</button>
    </div>`;
  const $ = (id) => box.querySelector('#' + id);
  map.addControl({ onAdd: () => box, onRemove: () => box.remove() }, 'top-left');

  function layers() {
    if (map.getSource(SRC)) return;
    const empty = { type: 'FeatureCollection', features: [] };
    map.addSource(SRC, { type: 'geojson', data: empty });
    map.addSource(FRAME, { type: 'geojson', data: empty });
    map.addLayer({ id: 'reservoir-fill', type: 'fill', source: SRC,
      paint: { 'fill-color': TEAL, 'fill-opacity': 0.12 } });
    map.addLayer({ id: 'reservoir-frame', type: 'line', source: FRAME,
      paint: { 'line-color': TEAL, 'line-width': 1, 'line-opacity': 0.8 } });
    map.addLayer({ id: 'reservoir-casing', type: 'line', source: SRC,
      paint: { 'line-color': '#fff', 'line-width': 5, 'line-opacity': 0.8 } });
    map.addLayer({ id: 'reservoir-line', type: 'line', source: SRC,
      paint: { 'line-color': TEAL, 'line-width': 2.5, 'line-dasharray': [3, 2] } });
  }

  function draw(geometry) {
    layers();
    map.getSource(SRC).setData(geometry
      ? { type: 'Feature', properties: {}, geometry } : { type: 'FeatureCollection', features: [] });
    let frame = { type: 'FeatureCollection', features: [] };
    if (geometry) {
      const [w, s, e, n] = boundsOf(geometry);
      frame = { type: 'Feature', properties: {}, geometry: { type: 'LineString',
        coordinates: [[w, s], [e, s], [e, n], [w, n], [w, s]] } };
    }
    map.getSource(FRAME).setData(frame);
  }

  function clear() {
    asked++;
    shownId = null;
    item = null;
    box.hidden = true;
    if (map.getSource(SRC)) draw(null);
  }

  /** Show a reservoir by id or by the review item; fit the map to it when asked. */
  async function show(what, { fit = false } = {}) {
    const featureId = typeof what === 'string' ? what : what?.feature_id;
    if (!featureId) { clear(); return; }
    const mine = ++asked;
    shownId = featureId;
    item = typeof what === 'string' ? { feature_id: what } : what;
    box.hidden = false;
    $('reservoirinfo').innerHTML = `<b>${esc(item.name || 'reservoir')}</b><br>Fetching outline...`;
    try {
      const log = (await events()).filter((e) => ['edit', 'trace', 'withdraw'].includes(e.act));
      const r = await (fetchImpl ?? fetch)('/api/reservoir', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ feature_id: featureId, events: log }),
      });
      if (!r.ok) throw new Error(String(r.status));
      const reply = await r.json();
      if (mine !== asked) return;
      const g = outlineOf(reply);
      draw(g);
      const bits = [];
      const name = reply.name || item.name || 'reservoir';
      const ha = reply.area_ha ?? reply.ha;
      if (ha != null) bits.push(`${Number(ha).toLocaleString('en-GB', { maximumFractionDigits: 0 })} ha`);
      if (reply.completed) bits.push(`completed ${esc(reply.completed)}`);
      if (reply.n_links ?? item.n_links) bits.push(`${reply.n_links ?? item.n_links} links through it`);
      $('reservoirinfo').innerHTML = `<b>${esc(name)}</b>${bits.length ? `<br>${bits.join(', ')}` : ''}`
        + `<br>${g ? 'Dashed teal: the drowned valley; thin frame: its extent.' : 'No outline held for it.'}`
        + (reply.why || item.why ? `<br>${esc(reply.why || item.why)}` : '');
      if (fit && g) {
        const [w, s, e, n] = boundsOf(g);
        map.fitBounds([[w, s], [e, n]], { padding: 80, maxZoom: 16, duration: 600 });
      }
    } catch (err) {
      if (mine !== asked) return;
      draw(null);
      $('reservoirinfo').innerHTML = `<b>${esc(item.name || 'reservoir')}</b><br>No outline: start the page with bin/trace.`;
    }
  }

  async function verdict(v) {
    if (!shownId) return;
    if (v === 'skip') { document.dispatchEvent(new CustomEvent('review:skip', { detail: { feature_id: shownId } })); return; }
    if (!canEdit()) { say('Finish or cancel the current tool first.'); return; }
    const c = map.getCenter();
    const ev = await record({ op: 'review', feature_id: shownId, verdict: v, name: item?.name,
                             lon: item?.lon ?? c.lng, lat: item?.lat ?? c.lat, kind: 'reservoir' });
    if (ev === null) return;
    document.dispatchEvent(new CustomEvent('review:changed',
      { detail: { feature_id: shownId, from: 'reservoir' } }));
    // Stay on the outline until the list moves us on (it clears us if it is empty).
  }
  $('reservoirproxy').onclick = () => verdict('proxy');
  $('reservoirremove').onclick = () => verdict('remove');
  $('reservoirskip').onclick = () => verdict('skip');

  document.addEventListener('review:select', (e) => {
    const { item: it, kind } = e.detail ?? {};
    if (kind === 'reservoir' && it) show(it); else clear();
  });

  return { show, clear, shown: () => shownId };
}
