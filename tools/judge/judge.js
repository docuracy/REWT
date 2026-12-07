// The judging page. All names come from survey data, so text is set with textContent.
const $ = id => document.getElementById(id);
const BEAT = 'https://docuracy.github.io/beat/';
const empty = () => ({ type: 'FeatureCollection', features: [] });

const state = { queue: [], proposals: {}, done: new Set(), asProposed: false, current: null, points: [], picked: {}, ready: false, renders: 0 };
window.judge = state;                       // for the test harness

async function api(path, body) {
  const r = await fetch(path, body === undefined ? undefined :
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

// ------------------------------------------------------------------ basemaps
let seamless;
maplibregl.addProtocol('beatsix', async (params, abort) => {
  const [, z, x, y] = /^beatsix:\/\/(\d+)\/(\d+)\/(\d+)/.exec(params.url);
  try {
    seamless ||= import(BEAT + 'js/seamless_lib.js').then(async m => {
      const s = m.createSeamless({ dataBase: BEAT, minZoom: 13 });
      await s.ready;
      return s;
    });
    const data = await (await seamless).tile(+z, +x, +y, abort && abort.signal);
    if (data) return { data };
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    $('six-note').textContent = 'six-inch unavailable: ' + e.message;
  }
  const blank = new OffscreenCanvas(1, 1);
  blank.getContext('2d');
  return { data: await (await blank.convertToBlob()).arrayBuffer() };
});

const map = new maplibregl.Map({
  container: 'map', center: [-2.2, 52.8], zoom: 7, maxZoom: 19,
  doubleClickZoom: false,        // two ends of a short connector are not a double click
  style: {
    version: 8,
    sources: {
      osm: { type: 'raster', tileSize: 256, maxzoom: 19, tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], attribution: '© OpenStreetMap contributors' },
      six: { type: 'raster', tileSize: 256, minzoom: 13, maxzoom: 16, tiles: ['beatsix://{z}/{x}/{y}'], attribution: 'Six-inch: © National Library of Scotland; county lines © Historic County Borders Project' },
    },
    layers: [
      { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-saturation': -0.6 } },
      { id: 'six', type: 'raster', source: 'six', layout: { visibility: 'none' } },
    ],
  },
});
window.map = map;
map.addControl(new maplibregl.NavigationControl(), 'top-right');
map.addControl(new maplibregl.ScaleControl(), 'bottom-right');

function arrow() {
  const c = new OffscreenCanvas(18, 18), g = c.getContext('2d');
  g.fillStyle = '#111'; g.strokeStyle = '#fff'; g.lineWidth = 1.5;
  g.beginPath(); g.moveTo(4, 3); g.lineTo(15, 9); g.lineTo(4, 15); g.closePath(); g.stroke(); g.fill();
  return g.getImageData(0, 0, 18, 18);
}

const colour = ['match', ['get', 'state'], 'stranded', '#d7191c', 'saved', '#8e44ad', 'sea', '#1a9e8f', '#2166ac'];
map.on('load', async () => {
  map.addImage('arrow', arrow());
  for (const id of ['water', 'links', 'connectors', 'structures', 'draft', 'pending', 'here'])
    map.addSource(id, { type: 'geojson', data: empty() });
  map.addLayer({ id: 'water', type: 'fill', source: 'water', paint: { 'fill-color': '#4393c3', 'fill-opacity': 0.25 } });
  map.addLayer({ id: 'links', type: 'line', source: 'links', paint: { 'line-color': colour, 'line-width': 3 } });
  map.addLayer({ id: 'freed', type: 'line', source: 'links', filter: ['in', ['get', 'survey_id'], ['literal', []]], paint: { 'line-color': '#1fbf3f', 'line-width': 5 } });
  map.addLayer({ id: 'refused', type: 'line', source: 'connectors', filter: ['!', ['get', 'applied']], paint: { 'line-color': '#f28e00', 'line-width': 3, 'line-dasharray': [2, 1] } });
  map.addLayer({ id: 'arrows', type: 'symbol', source: 'links', minzoom: 12, filter: ['!=', ['get', 'mode'], 'both'], layout: { 'symbol-placement': 'line', 'symbol-spacing': 90, 'icon-image': 'arrow', 'icon-size': 0.7, 'icon-allow-overlap': true } });
  map.addLayer({ id: 'pending', type: 'line', source: 'pending', paint: { 'line-color': '#7b2cbf', 'line-width': 4 } });
  map.addLayer({ id: 'draft', type: 'line', source: 'draft', paint: { 'line-color': '#7b2cbf', 'line-width': 3, 'line-dasharray': [1, 1] } });
  map.addLayer({ id: 'draft-points', type: 'circle', source: 'draft', filter: ['==', ['geometry-type'], 'Point'], paint: { 'circle-radius': 5, 'circle-color': '#7b2cbf', 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5 } });
  map.addLayer({ id: 'structures', type: 'circle', source: 'structures', paint: { 'circle-radius': 5, 'circle-color': '#fff', 'circle-stroke-color': '#222', 'circle-stroke-width': 2 } });
  map.addLayer({ id: 'here', type: 'circle', source: 'here', paint: { 'circle-radius': 11, 'circle-color': 'transparent', 'circle-stroke-color': '#d7191c', 'circle-stroke-width': 3 } });

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false });
  map.on('mousemove', e => {
    const f = map.queryRenderedFeatures(e.point, { layers: ['structures', 'refused', 'links'] })[0];
    if (!f) return popup.remove();
    const p = f.properties;
    const text = f.layer.id === 'structures' ? `${p.kind}: ${p.description || ''}`
      : f.layer.id === 'refused' ? `refused: ${p.skip_reason}`
      : `${p.name || 'unnamed'} (${p.form || p.origin}), ${p.state === 'saved' ? 'will drain once applied' : p.state}` +
        (p.saved_turn ? ', turned by your saved judgement' : '') +
        (p.mode === 'both' ? ', level: water leaves either way' : '');
    popup.setLngLat(e.lngLat).setText(text).addTo(map);
  });
  map.on('click', onClick);

  const data = await api('api/queue');
  state.queue = data.queue;
  state.proposals = data.proposals;
  $('author').value = data.author;
  showQueue();
  showPending(data.pending);
  state.ready = true;
});

// --------------------------------------------------------------------- queue
const isDone = r => r.explained || state.done.has(r.node_id) || !!state.proposals[r.node_id]?.saved;

function showQueue() {
  const min = +$('min-km').value || 0;
  const rows = state.queue.filter(r => r.stranded_km >= min);
  $('count').textContent = `${rows.length} places`;
  $('queue').replaceChildren(...rows.map(r => {
    const li = document.createElement('li'), b = document.createElement('button');
    li.className = isDone(r) ? 'explained' : '';
    b.type = 'button';
    b.textContent = `${r.rank}. ${r.stranded_km.toFixed(0)} km  ${r.name || 'unnamed'} (${r.basin || 'no basin'})${r.refused ? ' ⚠' : ''}${r.culvert ? ' ⌓' : ''}${isDone(r) ? ' ✓ saved' : state.proposals[r.node_id] ? ' ✎' : ''}`;
    b.setAttribute('aria-current', r === state.current);
    b.onclick = () => choose(r);
    li.append(b);
    return li;
  }));
}
$('min-km').onchange = showQueue;

async function choose(row) {
  // What was written about one place must never be saved against another.
  if (state.current !== row) { $('reason').value = ''; $('evidence').value = ''; }
  state.current = row;
  clearDraft();
  showQueue();
  $('title').textContent = `${row.name || 'Unnamed'}: ${row.stranded_km.toFixed(1)} km stranded`;
  $('facts').textContent = `${row.basin || 'no basin'} · ${row.form} · ${row.easting.toFixed(0)} E ${row.northing.toFixed(0)} N · nearest draining water ${row.draining_m.toFixed(0)} m` +
    (row.draining_name ? ` (${row.draining_name})` : '') + (row.refused ? ` · refused connector: ${row.refused}` : '') +
    (row.culvert ? ` · ⌓ ${row.culvert}: a watercourse may simply pass under the canal here` : '');
  showProposal(row);
  document.querySelector('#queue [aria-current=true]')?.scrollIntoView({ block: 'nearest' });
  const here = [row.lon, row.lat];
  map.getSource('here').setData({ type: 'Point', coordinates: here });
  map.jumpTo({ center: here, zoom: 15 });
  const radius = Math.min(8000, Math.max(2500, row.draining_m * 1.5));
  try {
    const near = await api(`api/near?lon=${row.lon}&lat=${row.lat}&r=${radius}`);
    if (state.current !== row) return;
    for (const id of ['links', 'connectors', 'structures', 'water']) map.getSource(id).setData(near[id]);
    state.renders++;
  } catch (e) { $('result').textContent = e.message; }
}

// ----------------------------------------------------------------- proposals
// A proposal fills the form in. Nothing is saved until the person presses Save.
const suggested = (p, field) => [...new Set(p.items.map(i => i[field]))].join('\n\n');

function showProposal(row) {
  const p = state.proposals[row.node_id];
  $('proposal').hidden = !p;
  if (!p) return;
  $('proposal-title').textContent = p.saved ? 'Already saved' : 'Proposed: check the map, then Save';
  $('proposal-text').textContent = `${p.by}: ${p.summary}`;
  if (p.saved) return;
  document.querySelector(`input[name=kind][value=${p.items[0].kind}]`).checked = true;
  clearDraft();
  state.asProposed = true;
  $('save').textContent = 'I have looked: save';
  $('hint').textContent = 'Filled in from the proposal. To judge it differently, press Clear or choose another answer.';
  $('reason').value = suggested(p, 'reason');
  $('evidence').value = suggested(p, 'evidence');
  const turn = p.items.filter(i => i.kind === 'reversal').map(i => i.publisher_id);
  map.setFilter('freed', ['in', ['get', 'publisher_id'], ['literal', turn]]);
  map.getSource('draft').setData({ type: 'FeatureCollection', features: p.items.filter(i => i.lonlat)
    .map(i => ({ type: 'Feature', geometry: { type: 'LineString', coordinates: i.lonlat }, properties: {} })) });
}

// What is sent when agreeing: only words the person changed replace the suggested ones.
function agreement() {
  const p = state.proposals[state.current.node_id];
  const changed = field => $(field).value === suggested(p, field) ? null : $(field).value;
  return { node_id: state.current.node_id, author: $('author').value, proposed: true,
    reason: changed('reason'), evidence: changed('evidence') };
}

// The person is judging for themselves: the suggested words are not theirs.
function ownJudgement() {
  if (state.asProposed) { $('reason').value = ''; $('evidence').value = ''; }
  clearDraft();
}

// ------------------------------------------------------------------- drawing
const kind = () => document.querySelector('input[name=kind]:checked').value;
const HINTS = {
  connector: 'Click where the water leaves, any bends, then where it arrives. Ends snap to the network.',
  reversal: 'Click the link that runs the wrong way. Arrows show the direction used now.',
  junction: 'Click the dead-end node, then the link it already touches.',
  dead_end: 'No geometry: give your reason and save.',
};

function clearDraft() {
  state.points = []; state.picked = {}; state.asProposed = false;
  $('save').textContent = 'Save';
  $('result').textContent = '';
  $('hint').textContent = HINTS[kind()];
  if (map.getSource('draft')) {
    map.getSource('draft').setData(empty());
    map.setFilter('freed', ['in', ['get', 'survey_id'], ['literal', []]]);
  }
}
$('clear').onclick = ownJudgement;
for (const radio of document.querySelectorAll('input[name=kind]')) radio.onchange = ownJudgement;
clearDraft();

function drawDraft() {
  const coords = state.points.map(p => [p.lon, p.lat]);
  const features = coords.map(c => ({ type: 'Feature', geometry: { type: 'Point', coordinates: c }, properties: {} }));
  if (coords.length > 1 && kind() === 'connector')
    features.push({ type: 'Feature', geometry: { type: 'LineString', coordinates: coords }, properties: {} });
  map.getSource('draft').setData({ type: 'FeatureCollection', features });
}

async function onClick(e) {
  const k = kind();
  // A stray click on the map must not throw a proposal away.
  if (!state.current || k === 'dead_end' || state.asProposed) return;
  const metresPerPixel = 156543 * Math.cos(e.lngLat.lat * Math.PI / 180) / 2 ** (map.getZoom() + 1);
  const within = Math.max(2, Math.min(300, 10 * metresPerPixel));
  try {
    const at = await api(`api/snap?lon=${e.lngLat.lng}&lat=${e.lngLat.lat}&within=${within}`);
    if (k === 'connector') {
      state.points.push(at);
      $('hint').textContent = `${state.points.length} point(s); the last is on ${at.on === 'nothing' ? 'open ground' : 'a ' + at.on}.`;
    } else if (k === 'reversal') {
      if (at.on !== 'link') throw new Error('click on a link, away from its ends');
      state.points = [at]; state.picked = { publisher_id: at.publisher_id };
      $('hint').textContent = `Reverse ${at.name || 'the unnamed link'}.`;
    } else if (!state.picked.node_publisher_id) {
      if (at.on !== 'node' || !at.node_publisher_id) throw new Error('click on a survey node first');
      state.points = [at]; state.picked = { node_publisher_id: at.node_publisher_id };
      $('hint').textContent = 'Now click the link it meets.';
    } else {
      if (at.on !== 'link') throw new Error('click on the link, away from its ends');
      state.points = [state.points[0], at]; state.picked.target_publisher_id = at.publisher_id;
      $('hint').textContent = `Join to ${at.name || 'the unnamed link'}.`;
    }
    drawDraft();
  } catch (err) { $('result').textContent = err.message; }
}

// --------------------------------------------------------------- the decision
const request = () => ({
  kind: kind(), reason: $('reason').value, evidence: $('evidence').value, author: $('author').value,
  name: state.current && (state.current.name || state.current.basin),
  node_id: state.current && state.current.node_id,
  lonlat: state.points.map(p => [p.lon, p.lat]),
  ...state.picked,
});

async function act(label, fn) {
  $('result').textContent = label;
  for (const b of document.querySelectorAll('button')) b.disabled = true;
  try { $('result').textContent = await fn(); }
  catch (e) { $('result').textContent = e.message; }
  finally { for (const b of document.querySelectorAll('button')) b.disabled = false; }
}

$('preview').onclick = () => act('Working through the repair…', async () => {
  const r = await api('api/preview', state.asProposed ? { ...agreement(), kind: kind() } : request());
  map.setFilter('freed', ['in', ['get', 'survey_id'], ['literal', r.freed]]);
  return [`Pending and this: ${r.gained_km.toFixed(1)} km freed, ${r.lost_km.toFixed(1)} km newly stranded.`, ...r.warnings].join('\n');
});

function showPending(items) {
  $('pending-n').textContent = items.length;
  $('pending').replaceChildren(...items.map(i => {
    const li = document.createElement('li'), x = document.createElement('button');
    li.textContent = `${i.file.split('.')[0]}: ${i.what}. ${i.reason} `;
    x.type = 'button';
    x.textContent = 'Remove';
    x.onclick = () => act('Removing…', async () => {
      const r = await api('api/remove', { file: i.file, index: i.index });
      state.proposals = r.proposals;
      state.done.clear();
      showPending(r.pending);
      showQueue();
      if (state.current) await choose(state.current);
      return 'Removed.';
    });
    li.append(x);
    return li;
  }));
  map.getSource('pending').setData({ type: 'FeatureCollection', features: items.filter(i => i.lonlat)
    .map(i => ({ type: 'Feature', geometry: { type: 'LineString', coordinates: i.lonlat }, properties: {} })) });
}

// After saving, say what was saved and move to the next place not yet judged.
async function advance() {
  const saved = state.current;
  state.done.add(saved.node_id);
  const min = +$('min-km').value || 0;
  const rows = state.queue.filter(r => r.stranded_km >= min);
  const at = rows.indexOf(saved);
  const next = [...rows.slice(at + 1), ...rows.slice(0, at)].find(r => !isDone(r));
  if (next) await choose(next); else { clearDraft(); showQueue(); }
  return `✓ Saved no. ${saved.rank}, ${saved.name || 'unnamed'}. Not applied yet.` +
    (next ? `\nNow showing no. ${next.rank}.` : '');
}

$('save').onclick = () => act('Checking that the build would apply it…', async () => {
  const proposed = state.asProposed;
  const r = await api(proposed ? 'api/accept' : 'api/save', proposed ? agreement() : request());
  if (r.proposals) state.proposals = r.proposals;
  showPending(r.pending);
  return advance();
});
$('apply').onclick = () => act('Applying…', async () => {
  const r = await api('api/apply', {});
  showPending([]);
  return 'Added to data/curated: ' + Object.entries(r.applied).map(([f, n]) => `${n} to ${f}`).join(', ') + '.\nRun bin/rewt build.';
});
$('discard').onclick = () => {
  if (!$('pending').children.length) return;
  if ($('discard').dataset.sure) return act('Discarding…', async () => { showPending((await api('api/discard', {})).pending); state.done.clear(); state.proposals = (await api('api/queue')).proposals; showQueue(); delete $('discard').dataset.sure; $('discard').textContent = 'Discard all'; return 'Discarded.'; });
  $('discard').dataset.sure = '1';
  $('discard').textContent = 'Click again to discard';
  setTimeout(() => { delete $('discard').dataset.sure; $('discard').textContent = 'Discard all'; }, 4000);
};

$('six').oninput = () => {
  const v = +$('six').value;
  map.setLayoutProperty('six', 'visibility', v ? 'visible' : 'none');
  map.setPaintProperty('six', 'raster-opacity', v);
  $('six-note').textContent = v && map.getZoom() < 13 ? 'zoom in to see it' : '';
};
