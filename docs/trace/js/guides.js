/**
 * Guide layers: the restricted set's waterways (purple) and Oksanen's pre-1348 navigable courses (teal),
 * drawn under the network, dashed, with a key. They are NOT part of the network and feed nothing.
 * Both stay on this machine: /api/guides answers only when the server was started with --lost
 * (or in full mode); otherwise it says `enabled: false` and this panel does not appear.
 *
 *   the restricted set (restricted, D-117): dashes, purple. Popup: name, class, opened / closed.
 *   Oksanen (CC BY 4.0, ADS): dots, teal. Popup: name and his evidence class (direct / indirect).
 *
 * A the restricted set date of 1600 is the earliest slice of his data, not an opening date: the waterway
 * was navigable by then.
 */

import { NET_HALO } from './network.js';

const MIN_ZOOM = 9;
const COLOURS = { restricted_set: '#7b2cbf', oksanen: '#0b8a8a' };
const swatch = (c, dash) => `<svg width="22" height="8" viewBox="0 0 22 8" aria-hidden="true">`
  + `<path d="M1 4H21" stroke="#fff" stroke-width="5"/>`
  + `<path d="M1 4H21" stroke="${c}" stroke-width="3" stroke-dasharray="${dash}"/></svg>`;

export async function initGuides({ map, events = null, record = null, say = () => {}, policy = () => ({}),
                                   canEdit = () => true, netAt = () => null, fetchImpl = null }) {
  const post = async (bbox, withLog = false) => {
    const body = { bbox };
    if (withLog && events) {
      body.events = (await events()).filter((e) => ['edit', 'trace', 'withdraw'].includes(e.act));
      body.policy = policy();
    }
    return (fetchImpl ?? fetch)('/api/guides', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then((r) => (r.ok ? r.json() : { enabled: false }));
  };
  const held = new Map();              // oks_id -> {geometry, name, adopted}
  const adoptedHere = new Set();
  let probe;
  try { probe = await post([-1, 52, -0.99, 52.01]); } catch { return null; }
  if (!probe?.enabled) return null;

  const on = { restricted_set: false, oksanen: false };
  let asked = 0;
  let popup = null;
  const box = document.createElement('div');
  box.className = 'maplibregl-ctrl maplibregl-ctrl-group';
  box.id = 'guidesctrl';
  box.style.cssText = 'margin-top:8px;padding:4px;font:12px/1.4 system-ui,sans-serif';
  box.innerHTML = `
    <button id="gsat" type="button" aria-pressed="false" style="width:100%;opacity:1;font-size:12px;white-space:nowrap"
      title="the restricted set's waterways, a guide only (restricted)">${swatch(COLOURS.restricted_set, '5 3')} the restricted set</button>
    <button id="gok" type="button" aria-pressed="false" style="width:100%;opacity:1;font-size:12px;white-space:nowrap"
      title="Oksanen's navigable courses before 1348, a guide only (CC BY 4.0)">${swatch(COLOURS.oksanen, '1 3.5')} Oksanen</button>
    <div id="gnote" hidden style="font-size:11px"></div>`;
  map.addControl({ onAdd: () => box, onRemove: () => box.remove() }, 'top-left');
  const note = box.querySelector('#gnote');

  function layers() {
    if (map.getSource('guides')) return;
    map.addSource('guides', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    const below = map.getLayer(NET_HALO) ? NET_HALO : undefined;
    for (const src of ['restricted_set', 'oksanen']) {
      map.addLayer({ id: `guides-${src}-case`, type: 'line', source: 'guides', filter: ['==', ['get', 'src'], src],
        layout: { 'line-cap': 'round' }, paint: { 'line-color': '#ffffff', 'line-width': 5, 'line-opacity': 0.8 } }, below);
      map.addLayer({ id: `guides-${src}`, type: 'line', source: 'guides', filter: ['==', ['get', 'src'], src],
        layout: { 'line-cap': src === 'oksanen' ? 'round' : 'butt' },
        paint: { 'line-color': src === 'oksanen' ? ['case', ['==', ['get', 'adopted'], true], '#868e96', COLOURS[src]] : COLOURS[src], 'line-width': 3,
                 'line-dasharray': src === 'oksanen' ? [0.3, 1.6] : [2, 1.2] } }, below);
    }
  }

  async function refresh() {
    if (!on.restricted_set && !on.oksanen) return;
    const mine = ++asked;
    layers();
    const source = map.getSource('guides');
    if (map.getZoom() < MIN_ZOOM) { source.setData({ type: 'FeatureCollection', features: [] }); note.hidden = false; note.textContent = 'Zoom in to see them.'; return; }
    const b = map.getBounds();
    const data = await post([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()], true);
    if (mine !== asked) return;
    for (const f of data.features ?? []) {
      const p = f.properties;
      if (p.oks_id) {
        p.adopted = Boolean(p.adopted) || adoptedHere.has(p.oks_id);
        held.set(p.oks_id, { geometry: f.geometry, name: p.name || '', adopted: p.adopted });
      }
    }
    source.setData({ type: 'FeatureCollection', features: data.features ?? [] });
    note.hidden = !data.tooBig;
    note.textContent = data.tooBig ? 'Zoom in to see them.' : '';
  }

  function apply() {
    for (const src of ['restricted_set', 'oksanen']) {
      for (const id of [`guides-${src}`, `guides-${src}-case`]) {
        if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', on[src] ? 'visible' : 'none');
      }
    }
    box.querySelector('#gsat').setAttribute('aria-pressed', String(on.restricted_set));
    box.querySelector('#gok').setAttribute('aria-pressed', String(on.oksanen));
    refresh();
  }
  box.querySelector('#gsat').addEventListener('click', () => { on.restricted_set = !on.restricted_set; apply(); });
  box.querySelector('#gok').addEventListener('click', () => { on.oksanen = !on.oksanen; apply(); });

  const words = (p) => (p.src === 'restricted_set'
    ? `the restricted set: ${p.name || 'unnamed'} (${p.cls}${p.opened ? `, ${p.opened === 1600 ? 'navigable by 1600' : `opened ${p.opened}`}` : ', undated'}${p.closed ? `, closed ${p.closed}` : ''})`
    : `Oksanen: ${p.name || 'unnamed'} (before 1348, ${p.cls} evidence${p.evidence ? ` ${p.evidence}` : ''})`
      + (p.adopted === true || p.adopted === 'true' ? ' (adopted: now a link of our network)'
        : record ? ' (click to adopt)' : ''));
  map.on('mousemove', (e) => {
    const ids = ['restricted_set', 'oksanen'].filter((s) => on[s] && map.getLayer(`guides-${s}`)).map((s) => `guides-${s}`);
    const f = ids.length ? map.queryRenderedFeatures([[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]], { layers: ids })[0] : null;
    if (!f) { popup?.remove(); return; }
    const el = document.createElement('div');
    el.textContent = words(f.properties);
    popup ??= new window.maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
  });
  /** The Oksanen line under this point, when his layer is on and no link of ours is there: a click on it adopts it. */
  const oksAt = (pt) => {
    if (!on.oksanen || !map.getLayer('guides-oksanen')) return null;
    const f = map.queryRenderedFeatures([[pt.x - 5, pt.y - 5], [pt.x + 5, pt.y + 5]], { layers: ['guides-oksanen'] })[0];
    return f?.properties?.oks_id && !netAt(pt) ? f : null;
  };

  map.on('click', async (e) => {
    const f = oksAt(e.point);
    if (!f || !record) return;
    const id = f.properties.oks_id;
    const mine = held.get(id);
    if (!mine) return;
    if (mine.adopted || adoptedHere.has(id)) { say('Already adopted.'); return; }
    if (!canEdit()) { say('Finish or abandon the line first.'); return; }
    adoptedHere.add(id);
    mine.adopted = true;
    try {
      const ev = await record({ op: 'adopt', ohm_id: id, geometry: mine.geometry, name: mine.name,
                                lon: e.lngLat.lng, lat: e.lngLat.lat });
      if (ev === null) { adoptedHere.delete(id); mine.adopted = false; return; }   // not signed in
    } catch (err) { adoptedHere.delete(id); mine.adopted = false; throw err; }
    adoptedHere.delete(id);
    await refresh();
  });

  map.on('moveend', refresh);
  return { refresh, under: (pt) => Boolean(oksAt(pt)) };
}
