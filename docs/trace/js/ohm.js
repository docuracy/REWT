/**
 * OpenHistoricalMap channels, as a layer of their own (D-125). Off by default. They are NOT
 * part of the network and never feed connectedness: they are drawn in a different colour,
 * dotted, with a legend line saying so. Clicking one ADOPTS it: an `edit` event with op
 * `adopt` carrying the OHM geometry, which the server turns into a link of ours. An adopted
 * section is then drawn grey and is not adoptable twice.
 *
 * The data is CC BY-SA 2.0 and stays on this machine (served by tools/tracer/serve.py from
 * the gitignored data/ tree). /api/ohm {bbox} -> GeoJSON, props ohm_id, name, adopted.
 *
 * The geometry recorded is the one fetched, held here by ohm_id: a rendered feature from
 * queryRenderedFeatures is clipped to its tile, and an adoption must carry the whole section.
 */

import { typingIn } from './tracer.js';

const SRC = 'ohm';
const MIN_ZOOM = 10;
const COLOUR = '#c2255c';
const ADOPTED = '#868e96';

export function initOhm({ map, events, record, say = () => {}, canEdit = () => true,
                          fetchImpl = null }) {
  let shown = false;
  let asked = 0;
  let popup = null;
  const held = new Map();              // ohm_id -> {geometry, name, adopted}
  const adoptedHere = new Set();       // adopted this page, until the server says so

  const box = document.createElement('div');
  box.className = 'maplibregl-ctrl maplibregl-ctrl-group';
  box.id = 'ohmctrl';
  box.style.cssText = 'margin-top:8px;padding:4px;font:12px/1.4 system-ui,sans-serif;'
    + 'max-width:15em;color:#222;background:#fff';
  box.innerHTML = `
    <button id="ohmshow" type="button" aria-pressed="false" style="width:100%;color:#222;
      opacity:1;font-size:12px;white-space:nowrap"
      title="OpenHistoricalMap channels, separate from our network (key O)">OHM channels (O)</button>
    <div id="ohmnote" hidden></div>`;
  const button = box.querySelector('#ohmshow');
  const note = box.querySelector('#ohmnote');
  map.addControl({ onAdd: () => box, onRemove: () => box.remove() }, 'top-left');

  function tell(text) {
    note.hidden = !shown;
    note.innerHTML = `<span style="color:${COLOUR}">&#9679;&#9679;&#9679;</span> OHM, not in our network<br>`
      + `<span style="color:${ADOPTED}">&#9679;&#9679;&#9679;</span> adopted<br>`
      + 'Click a dotted line to adopt it.'
      + (text ? `<br><b>${text}</b>` : '');
  }

  function layers() {
    if (map.getSource(SRC)) return;
    map.addSource(SRC, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: 'ohm-hit', type: 'line', source: SRC,
      paint: { 'line-width': 12, 'line-opacity': 0 } });
    map.addLayer({ id: 'ohm-line', type: 'line', source: SRC,
      layout: { 'line-cap': 'butt' },
      paint: { 'line-color': ['case', ['==', ['get', 'adopted'], true], ADOPTED, COLOUR],
               'line-width': 2.5, 'line-dasharray': [0.6, 1.6], 'line-opacity': 0.95 } });
  }

  const empty = () => ({ type: 'FeatureCollection', features: [] });

  async function refresh() {
    if (!shown) return;
    const mine = ++asked;
    layers();
    const source = map.getSource(SRC);
    if (map.getZoom() < MIN_ZOOM) { source.setData(empty()); tell('Zoom in to see them.'); return; }
    const b = map.getBounds();
    try {
      const log = (await events()).filter((e) => ['edit', 'trace', 'withdraw'].includes(e.act));
      const r = await (fetchImpl ?? fetch)('/api/ohm', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()],
                               events: log }),
      });
      if (!r.ok) throw new Error(String(r.status));
      const data = await r.json();
      if (mine !== asked) return;
      held.clear();
      const features = (data.features ?? []).map((f) => {
        const id = f.properties.ohm_id;
        const adopted = Boolean(f.properties.adopted) || adoptedHere.has(String(id));
        held.set(String(id), { geometry: f.geometry, name: f.properties.name || '', adopted });
        return { ...f, properties: { ...f.properties, adopted } };
      });
      source.setData({ type: 'FeatureCollection', features });
      tell(data.tooBig ? 'Zoom in to see them.' : '');
    } catch (err) {
      if (mine !== asked) return;
      tell('No answer. Start the page with bin/trace.');
    }
  }

  function show(on) {
    shown = Boolean(on);
    button.setAttribute('aria-pressed', String(shown));
    button.style.fontWeight = shown ? '700' : '';
    button.style.backgroundColor = shown ? '#ffe8a3' : '';
    note.hidden = !shown;
    if (map.getLayer('ohm-line')) {
      for (const id of ['ohm-line', 'ohm-hit']) {
        map.setLayoutProperty(id, 'visibility', shown ? 'visible' : 'none');
      }
    }
    if (shown) { tell(''); refresh(); } else popup?.remove();
  }

  const under = (point) => (shown && map.getLayer('ohm-hit')
    ? map.queryRenderedFeatures([[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]],
        { layers: ['ohm-hit'] }).filter((f) => f.properties.ohm_id !== undefined)
    : []);

  map.on('mousemove', (e) => {
    const f = under(e.point)[0];
    if (!f) { popup?.remove(); return; }
    const p = f.properties;
    const el = document.createElement('div');
    el.style.cssText = 'font:12px/1.35 system-ui,sans-serif;color:#222';
    el.textContent = `OHM: ${p.name || 'unnamed channel'}`
      + (held.get(String(p.ohm_id))?.adopted || p.adopted === true || p.adopted === 'true'
        ? ' (adopted)' : ' (not in our network; click to adopt)');
    popup ??= new window.maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
  });

  map.on('click', async (e) => {
    if (!shown) return;
    const f = under(e.point)[0];
    if (!f) return;
    const id = String(f.properties.ohm_id);
    const mine = held.get(id);
    if (!mine) return;
    if (mine.adopted || adoptedHere.has(id)) { say('Already adopted.'); return; }
    if (!canEdit()) { say('Finish or cancel the current tool first.'); return; }
    adoptedHere.add(id);               // before the await: a double click must not adopt twice
    mine.adopted = true;
    try {
      const ev = await record({ op: 'adopt', ohm_id: id, geometry: mine.geometry, name: mine.name,
                                lon: e.lngLat.lng, lat: e.lngLat.lat });
      if (ev === null) { adoptedHere.delete(id); mine.adopted = false; return; }  // not signed in
    } catch (err) {
      adoptedHere.delete(id);
      mine.adopted = false;
      throw err;
    }
    adoptedHere.delete(id);            // from here the server's answer is the truth
    await refresh();
  });

  map.on('moveend', refresh);
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || typingIn(e.target)) return;
    if (e.key === 'o' || e.key === 'O') show(!shown);
  });

  return { show, refresh, shown: () => shown };
}
