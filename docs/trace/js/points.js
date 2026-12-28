/**
 * points.js: the Points tool. Bridges, fords, ferries, weirs and mills (the infrastructure layer, D-133) as points
 * on the map, and a way to ADD one, MOVE one, or REMOVE one. Each is an `edit` event with `op: 'infra'`
 * {infra_id, to: add | move | remove, lon, lat, type, name, earliest, latest}; the server replays them
 * (netstate.py) and `tools/infrastructure/build.py` applies them when the layer is rebuilt.
 *
 * Neighbours: editor.js owns the mode (`point`, key G) and passes the map click to `click(lngLat)`; review.js's
 * Crossings tab selects an item, and `select(id)` here picks it up so Move is one click away.
 */

const SRC = 'infra-pts';
const COLOURS = { bridge: '#1f6fb2', ford: '#2a9d8f', ferry: '#8a5cc2', weir: '#c77d12', watermill: '#b5382c' };
const TYPES = ['bridge', 'ford', 'ferry', 'weir', 'watermill'];
const MIN_ZOOM = 11;

export function initPoints({ map, events, record, say, policy }) {
  let shown = true;
  let pts = [];                         // features in view
  let sel = null;                       // the selected feature
  let moving = false;                   // the next click is where it goes
  let active = false;                   // the Points tool is on
  let adding = null;                    // [lon, lat] while the add form is open

  const el = document.createElement('div');
  el.id = 'pointbox';
  el.className = 'float';
  el.hidden = true;
  el.style.cssText = 'position:absolute;left:12px;bottom:60px;z-index:5;max-width:300px;padding:8px 10px;'
    + 'background:#fffef8;border:1px solid #888;border-radius:6px;font:13px system-ui,sans-serif;box-shadow:0 2px 8px #0003';
  (document.getElementById('map')?.parentElement ?? document.body).appendChild(el);

  function ensure() {
    if (map.getSource(SRC)) return;
    map.addSource(SRC, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: SRC, type: 'circle', source: SRC, minzoom: MIN_ZOOM, paint: {
      'circle-radius': ['case', ['get', 'sel'], 9, 5],
      'circle-color': ['match', ['get', 'type'], ...Object.entries(COLOURS).flat(), '#555'],
      'circle-opacity': ['case', ['get', 'pre1550'], 0.95, 0.45],
      'circle-stroke-width': ['case', ['get', 'sel'], 3, ['get', 'flag'], 2, 1],
      'circle-stroke-color': ['case', ['get', 'sel'], '#000', ['get', 'flag'], '#e00', '#fff'] } });
  }

  function paint() {
    ensure();
    map.getSource(SRC).setData({ type: 'FeatureCollection', features: pts.map((f) => (
      { ...f, properties: { ...f.properties, sel: sel?.properties.id === f.properties.id } })) });
    map.setLayoutProperty(SRC, 'visibility', shown ? 'visible' : 'none');
  }

  let ticket = 0;
  async function load() {
    const mine = ++ticket;                 // a slower, older answer must not overwrite a newer one
    if (!shown || map.getZoom() < MIN_ZOOM) { pts = []; paint(); return; }
    const b = map.getBounds();
    try {
      const r = await fetch('/api/infra', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()],
                               events: await events(), policy: policy() }) });
      if (!r.ok) return;
      const j = await r.json();
      if (mine !== ticket) return;
      if (!j.available) { shown = false; return; }
      pts = j.features;
      if (sel) sel = pts.find((f) => f.properties.id === sel.properties.id) ?? sel;
      paint();
    } catch (err) { console.warn('[points] load failed', err); }
  }
  document.addEventListener('review:select', async (e) => {      // the Crossings tab picked one: select it here too
    const it = e.detail?.item;
    if (e.detail?.kind !== 'infra' || !it) return;
    const id = String(it.feature_id).replace(/^infra:/, '');
    setTimeout(async () => { await load(); select(id); }, 900);   // after the map has flown there
  });
  map.on('moveend', load);
  map.once('idle', load);

  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const years = (p) => (p.earliest || p.latest ? `${p.earliest ?? '?'}–${p.latest ?? '?'}` : 'undated');

  function panel() {
    if (adding) {
      el.hidden = false;
      el.innerHTML = `<b>Add a point</b> at ${adding[1].toFixed(5)}, ${adding[0].toFixed(5)}<br>`
        + `<select id="pt_type">${TYPES.map((t) => `<option>${t}</option>`).join('')}</select> `
        + `<input id="pt_name" placeholder="name" size="22"><br>`
        + `earliest <input id="pt_lo" size="5" inputmode="numeric"> latest <input id="pt_hi" size="5" inputmode="numeric"> `
        + `<small>(latest = a year it is known to have stood by)</small><br>`
        + `<input id="pt_why" placeholder="why / evidence" size="34"><br>`
        + `<button id="pt_ok">Add</button> <button id="pt_no">Cancel</button>`;
      el.querySelector('#pt_ok').onclick = commitAdd;
      el.querySelector('#pt_no').onclick = () => { adding = null; panel(); };
      el.querySelector('#pt_name').focus();
    } else if (sel) {
      const p = sel.properties;
      el.hidden = false;
      el.innerHTML = `<b>${esc(p.type)}</b> ${esc(p.name || '(unnamed)')}<br><small>${years(p)} · ${esc(p.sources)}`
        + `${p.moved ? ' · moved by you' : ''}${p.flag ? ' · no watercourse near' : ''}</small><br>`
        + `<button id="pt_move">${moving ? 'Click the new position…' : 'Move'}</button> `
        + `<button id="pt_rm">Remove</button> <button id="pt_x">Close</button>`;
      el.querySelector('#pt_move').onclick = () => { moving = !moving; say?.(moving ? 'Click where it belongs.' : '', 'info'); panel(); };
      el.querySelector('#pt_rm').onclick = remove;
      el.querySelector('#pt_x').onclick = () => { select(null); };
    } else {
      el.hidden = !active;
      el.innerHTML = active ? 'Points: click a point to select it; click empty map to add one. '
        + '<small>Esc leaves the tool.</small>' : '';
    }
  }

  function select(idOrNull) {
    sel = idOrNull ? (pts.find((f) => f.properties.id === idOrNull) ?? null) : null;
    moving = false; adding = null;
    paint(); panel();
  }

  async function commitAdd() {
    const v = (id) => el.querySelector(id).value.trim();
    const num = (s) => (s === '' ? null : Number.parseInt(s, 10));
    const lo = num(v('#pt_lo')), hi = num(v('#pt_hi'));
    if ((lo !== null && Number.isNaN(lo)) || (hi !== null && Number.isNaN(hi))) { say('Years must be numbers.'); return; }
    const id = 'T' + crypto.randomUUID().slice(0, 8).toUpperCase();
    const [lon, lat] = adding;
    const name = v('#pt_name');
    await record({ op: 'infra', infra_id: id, to: 'add', type: v('#pt_type'), infra_name: name, earliest: lo, latest: hi, lon, lat,
                   reason: v('#pt_why') || `${v('#pt_type')} placed by hand${name ? ': ' + name : ''}`,
                   evidence: v('#pt_why') || 'placed on the map by the owner' });
    adding = null; await load(); select(id);
  }

  async function remove() {
    if (!sel) return;
    const p = sel.properties;
    await record({ op: 'infra', infra_id: p.id, to: 'remove', lon: sel.geometry.coordinates[0], lat: sel.geometry.coordinates[1],
                   reason: `${p.type} removed from the infrastructure layer by hand: ${p.name || p.id}`,
                   evidence: 'removed on the map by the owner' });
    sel = null; await load(); panel();
  }

  /** The editor hands a map click here while the Points tool is on. */
  async function click(ll, point) {
    if (adding) return;                                   // finish or cancel the form first
    if (moving && sel) {
      const p = sel.properties;
      await record({ op: 'infra', infra_id: p.id, to: 'move', lon: ll.lng, lat: ll.lat,
                     reason: `${p.type} moved by hand: ${p.name || p.id}`, evidence: 'placed on the map by the owner' });
      moving = false; await load(); select(p.id);
      return;
    }
    const hit = map.getLayer(SRC) ? map.queryRenderedFeatures(
      [[point.x - 10, point.y - 10], [point.x + 10, point.y + 10]], { layers: [SRC] })[0] : null;
    if (hit) { select(hit.properties.id); return; }
    if (map.getZoom() < MIN_ZOOM) { say('Zoom in to about z11 to add points.'); return; }
    sel = null; adding = [ll.lng, ll.lat]; paint(); panel();
  }

  return {
    click, select, load, reload: load,
    mode(on) { active = on; if (!on) { sel = null; moving = false; adding = null; paint(); } panel(); },
    get shown() { return shown; },
    show(v) { shown = v; load(); },
    /** The review list picked a crossing: show it and offer to move it. */
    focus(id) { select(id); },
  };
}
