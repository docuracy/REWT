/**
 * Every channel on the map, and taking one out or putting one back (D-124).
 *
 * The lines come from the local server (tools/tracer/serve.py), which applies this page's
 * own log before answering, so a removal, a restoration or a trace shows its effect on
 * what is connected at once. A click records an `edit` event and nothing else; the log is
 * the record, and tools/precanal/run.py reads it.
 */

import { typingIn } from './tracer.js';

const MIN_ZOOM = 11.5;
const SOURCE = 'channels';
const STATES = {
  water: { label: 'connected', color: '#1971c2' },
  cutoff: { label: 'cut off', color: '#9c36b5' },
  removed: { label: 'taken out', color: '#e03131' },
  join: { label: 'stand-in join', color: '#2b8a3e' },
};

export function initChannels({ map, events, record, canEdit, say }) {
  let shown = false;
  let editing = false;
  let asked = 0;
  let popup = null;

  const box = document.createElement('div');
  box.className = 'maplibregl-ctrl maplibregl-ctrl-group';
  box.id = 'channelctrl';
  box.style.cssText = 'margin-top:52px;padding:4px;font:12px/1.4 system-ui,sans-serif;'
    + 'max-width:15em;color:#222';
  const button = (id, text, title, run) => {
    const b = document.createElement('button');
    b.id = id;
    b.type = 'button';
    b.textContent = text;
    b.title = title;
    b.style.cssText = 'width:100%;padding:0 8px;display:block;white-space:nowrap;color:#222;'
      + 'opacity:1;font-size:12px';
    b.setAttribute('aria-pressed', 'false');
    b.onclick = run;
    box.appendChild(b);
    return b;
  };
  const pressed = (b, on) => {
    b.style.fontWeight = on ? '700' : '';
    b.style.backgroundColor = on ? '#ffe8a3' : '';
  };
  const showButton = button('channelshow', 'All channels (C)',
    'Show every channel here, kept and taken out', () => show(!shown));
  const editButton = button('channeledit', 'Edit channels (E)',
    'Click a channel to take it out or put it back', () => edit(!editing));
  const note = document.createElement('div');
  note.id = 'channelnote';
  note.hidden = true;
  box.appendChild(note);
  map.addControl({ onAdd: () => box, onRemove: () => box.remove() }, 'top-left');

  const legend = () => Object.values(STATES)
    .map((s) => `<span style="color:${s.color}">&#9632;</span> ${s.label}`).join('<br>');

  function tell(text) {
    note.hidden = !shown;
    note.innerHTML = legend() + (text ? `<br><b>${text}</b>` : '')
      + (editing ? '<br>Click a line to take it out, or a red one to put it back.' : '');
  }

  function layers() {
    if (map.getSource(SOURCE)) return;
    map.addSource(SOURCE, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    const color = ['match', ['get', 'state'],
      ...Object.entries(STATES).flatMap(([k, s]) => [k, s.color]), '#000'];
    map.addLayer({ id: 'ch-line', type: 'line', source: SOURCE,
      filter: ['!=', ['get', 'state'], 'removed'],
      paint: { 'line-color': color, 'line-width': 2.5, 'line-opacity': 0.85 } });
    map.addLayer({ id: 'ch-removed', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'state'], 'removed'],
      paint: { 'line-color': color, 'line-width': 2.5, 'line-dasharray': [2, 1.5],
               'line-opacity': 0.85 } });
    map.addLayer({ id: 'ch-edited', type: 'line', source: SOURCE,
      filter: ['!=', ['coalesce', ['get', 'edited'], ''], ''],
      paint: { 'line-color': '#fab005', 'line-width': 8, 'line-opacity': 0.45 } });
  }

  async function refresh() {
    if (!shown) return;
    const mine = ++asked;
    layers();
    const source = map.getSource(SOURCE);
    if (map.getZoom() < MIN_ZOOM) {
      source.setData({ type: 'FeatureCollection', features: [] });
      tell('Zoom in to see them.');
      return;
    }
    const b = map.getBounds();
    try {
      const response = await fetch('/api/channels', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()],
          events: (await events()).filter((e) => ['edit', 'trace', 'withdraw'].includes(e.act)),
        }),
      });
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      if (mine !== asked) return;               // an older answer arriving late
      source.setData({ type: 'FeatureCollection', features: data.features });
      tell(data.tooBig ? 'Zoom in to see them.' : '');
    } catch (err) {
      tell('No answer. Start the page with bin/trace.');
    }
  }

  function show(on) {
    shown = on;
    showButton.setAttribute('aria-pressed', String(on));
    pressed(showButton, on);
    if (!on) edit(false);
    note.hidden = !on;
    if (map.getLayer('ch-line')) {
      for (const id of ['ch-line', 'ch-removed', 'ch-edited']) {
        map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
      }
    }
    if (on) { tell(''); refresh(); } else { popup?.remove(); }
  }

  function edit(on) {
    if (on && !canEdit()) {
      say('Finish or cancel the trace first.');
      return;
    }
    editing = on;
    editButton.setAttribute('aria-pressed', String(on));
    pressed(editButton, on);
    map.getCanvas().style.cursor = on ? 'pointer' : '';
    if (on && !shown) show(true);
    else tell('');
  }

  const under = (point) => (shown && map.getLayer('ch-line')
    ? map.queryRenderedFeatures([[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]],
        { layers: ['ch-line', 'ch-removed'] }).filter((f) => f.properties.link_id)
    : []);

  map.on('mousemove', (e) => {
    const f = under(e.point)[0];
    if (!f) { popup?.remove(); return; }
    const p = f.properties;
    const el = document.createElement('div');
    el.style.cssText = 'font:12px/1.35 system-ui,sans-serif;color:#222';
    el.textContent = `${p.name || 'unnamed channel'}: ${STATES[p.state].label}`
      + (p.why ? ` (${p.why})` : '');
    popup ??= new window.maplibregl.Popup({ closeButton: false, closeOnClick: false,
                                            offset: 10 });
    popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
  });

  map.on('click', async (e) => {
    if (!editing) return;
    const f = under(e.point)[0];
    if (!f) return;
    const p = f.properties;
    // A second click on an edited channel takes the edit back; otherwise flip its state.
    const to = p.edited ? 'unset' : (p.state === 'removed' ? 'restore' : 'remove');
    await record({ linkId: p.link_id, to, name: p.name, lon: e.lngLat.lng, lat: e.lngLat.lat });
    await refresh();
  });

  map.on('moveend', refresh);
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.repeat || typingIn(e.target)) return;
    if (e.key === 'c' || e.key === 'C') show(!shown);
    if (e.key === 'e' || e.key === 'E') edit(!editing);
    if (e.key === 'Escape' && editing) edit(false);
  });

  return { editing: () => editing, refresh, stop: () => edit(false) };
}
