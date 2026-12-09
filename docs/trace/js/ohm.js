/**
 * OpenHistoricalMap channels, as a layer of their own (D-125). Off by default. They are NOT
 * part of the network and never feed connectedness: they are drawn UNDER the network, dotted,
 * in a brown no network state uses, on a white casing so the dots show on the sheet; a legend
 * line says so. Clicking one ADOPTS it: an `edit` event with op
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
import { NET_HALO } from './network.js';

const SRC = 'ohm';
const MIN_ZOOM = 10;
const COLOUR = '#8a4b08';
const ADOPTED = '#868e96';
const swatch = (c) => `<svg width="22" height="8" viewBox="0 0 22 8" aria-hidden="true">`
  + `<path d="M1 4H21" stroke="#fff" stroke-width="5"/>`
  + `<path d="M1 4H21" stroke="${c}" stroke-width="3" stroke-dasharray="2 3.6"/></svg>`;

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
  // Colours, width and the pressed state are the page's (index.html), so the dark scheme holds.
  box.style.cssText = 'margin-top:8px;padding:4px;font:12px/1.4 system-ui,sans-serif';
  box.innerHTML = `
    <button id="ohmshow" type="button" aria-pressed="false" style="width:100%;
      opacity:1;font-size:12px;white-space:nowrap"
      title="OpenHistoricalMap channels, separate from our network (key O)">OHM channels (O)</button>
    <div id="ohmnote" hidden></div>`;
  const button = box.querySelector('#ohmshow');
  const note = box.querySelector('#ohmnote');
  map.addControl({ onAdd: () => box, onRemove: () => box.remove() }, 'top-left');

  function tell(text) {
    note.hidden = !shown;
    // One line: what the dots are and what a click does. A second only when there is news.
    note.innerHTML = `${swatch(COLOUR)} click to adopt &nbsp;${swatch(ADOPTED)} adopted`
      + (text ? `<br><b>${text}</b>` : '');
  }

  function layers() {
    if (map.getSource(SRC)) return;
    map.addSource(SRC, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    /* Under the network (above the sheet): an OHM line beside or beneath one of ours must
       never hide it, and an adopted one is from then on drawn by the network, in green. */
    const below = map.getLayer(NET_HALO) ? NET_HALO : undefined;
    map.addLayer({ id: 'ohm-hit', type: 'line', source: SRC,
      paint: { 'line-width': 12, 'line-opacity': 0 } }, below);
    map.addLayer({ id: 'ohm-case', type: 'line', source: SRC,
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': '#ffffff', 'line-width': 5.5, 'line-opacity': 0.85 } }, below);
    map.addLayer({ id: 'ohm-line', type: 'line', source: SRC,
      layout: { 'line-cap': 'butt' },
      paint: { 'line-color': ['case', ['==', ['get', 'adopted'], true], ADOPTED, COLOUR],
               'line-width': 3, 'line-dasharray': [0.7, 1.2] } }, below);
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
    note.hidden = !shown;
    if (map.getLayer('ohm-line')) {
      for (const id of ['ohm-line', 'ohm-case', 'ohm-hit']) {
        map.setLayoutProperty(id, 'visibility', shown ? 'visible' : 'none');
      }
    }
    if (shown) { tell(''); refresh(); } else { over = null; popup?.remove(); }
  }

  const under = (point) => (shown && map.getLayer('ohm-hit')
    ? map.queryRenderedFeatures([[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]],
        { layers: ['ohm-hit'] }).filter((f) => f.properties.ohm_id !== undefined)
    : []);

  /** What the popup says of a section. The held copy is asked first: it is set the moment a
   *  section is adopted, a rendered feature only when the server next answers. */
  const words = (p) => {
    const mine = held.get(String(p.ohm_id));
    const adopted = mine ? mine.adopted : (p.adopted === true || p.adopted === 'true');
    return `OHM: ${p.name || mine?.name || 'unnamed channel'}`
      + (adopted ? ' (adopted: now a link of our network)' : ' (not in our network; click to adopt)');
  };
  let over = null;                     // {ohm_id, name}: the section the popup is describing
  function tip(e) {
    const f = under(e.point)[0];
    if (!f) { over = null; popup?.remove(); return; }
    over = { ohm_id: f.properties.ohm_id, name: f.properties.name };
    const el = document.createElement('div');   // colours and type: .maplibregl-popup-content
    el.textContent = words(over);
    popup ??= new window.maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
  }
  /** Say it again where it stands: after an adoption the pointer has not moved, and a popup
   *  still offering "click to adopt" over a line just adopted is a lie until it does. */
  function retip() {
    if (!over || !popup?.isOpen()) return;
    const el = document.createElement('div');
    el.textContent = words(over);
    popup.setDOMContent(el);
  }
  map.on('mousemove', tip);
  map.on('mouseout', () => { over = null; popup?.remove(); });

  map.on('click', async (e) => {
    if (!shown) return;
    const f = under(e.point)[0];
    if (!f) return;
    const id = String(f.properties.ohm_id);
    const mine = held.get(id);
    if (!mine) return;
    if (mine.adopted || adoptedHere.has(id)) { say('Already adopted.'); return; }
    if (!canEdit()) { say('Finish or abandon the line first.'); return; }
    adoptedHere.add(id);               // before the await: a double click must not adopt twice
    mine.adopted = true;
    retip();
    try {
      const ev = await record({ op: 'adopt', ohm_id: id, geometry: mine.geometry, name: mine.name,
                                lon: e.lngLat.lng, lat: e.lngLat.lat });
      if (ev === null) { adoptedHere.delete(id); mine.adopted = false; retip(); return; }  // not signed in
    } catch (err) {
      adoptedHere.delete(id);
      mine.adopted = false;
      retip();
      throw err;
    }
    adoptedHere.delete(id);            // from here the server's answer is the truth
    await refresh();
    retip();
  });

  map.on('moveend', refresh);
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || typingIn(e.target)) return;
    if (e.key === 'o' || e.key === 'O') show(!shown);
  });

  return { show, refresh, shown: () => shown };
}
