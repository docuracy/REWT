/* The site's map: the c.1550 network, every stretch drawn by its estimated mean annual flow.
 *
 * Width and colour both carry flow. Width is what a reader reads first (a big river is a fat line,
 * as on any hydrological map) and colour repeats it, so the picture still works for a reader who
 * cannot tell two blues apart, and a thin line is not mistaken for a dry one. Both are drawn on a
 * logarithmic-ish ramp, because flow spans four orders of magnitude (a field drain to the Severn).
 *
 * Data: data/rewt-c1550-flow.pmtiles (tools/site/build_map.py), three layers by flow: major (from
 * zoom 3), middle (5), small (9). Nothing is thinned: a stretch not yet drawn is in a later layer.
 */
'use strict';

const TILES = 'data/rewt-c1550-flow.pmtiles';
const LAYERS = ['small', 'middle', 'major'];            // drawn in this order, big rivers on top

/* flow (m3/s) -> colour, and -> line width in pixels at zoom 8; both read by the legend too */
const RAMP = [[0, '#c9ddec'], [0.05, '#a3c8e2'], [0.3, '#6fb0d8'], [1, '#3f8fc6'], [5, '#1f66ad'],
              [20, '#0b3f86'], [100, '#071f5a'], [1000, '#2a0a5e'], [10000, '#4a0a4a']];
const WIDTH = [[0, 0.5], [0.05, 0.8], [0.3, 1.2], [1, 1.9], [5, 3.2], [20, 5.2], [100, 8.5], [1000, 10], [10000, 13]];
const ZSCALE = [[4, 0.3], [6, 0.55], [8, 0.9], [12, 2.0], [15, 3.2]];  // zoom -> multiplier on WIDTH

/* Which flow is drawn. Two switches:
 *   land  (default on)  the land use of c.1550: less town, a different woodland (`q`); off: today's (`q0`)
 *   tides (default off) on tidal reaches, the peak flow on the ebb of an average tide, tide and river
 *                       together and added up down the network (`qt`)
 */
const mode = { land: true, tides: false };
const flat = (stops) => stops.flat();
const num = (f) => ['to-number', ['get', f], 0];
function flowExpr() {
  const base = num(mode.land ? 'q' : 'q0');
  return mode.tides ? ['case', ['==', ['get', 'tidal'], 1], num('qt'), base] : base;
}

function widthExpr() {
  const q = flowExpr();
  return ['interpolate', ['linear'], ['zoom'],
    ...ZSCALE.flatMap(([z, m]) => [z, ['interpolate', ['linear'], q, ...flat(WIDTH.map(([v, w]) => [v, w * m]))]])];
}
const colourExpr = () => ['interpolate', ['linear'], flowExpr(), ...flat(RAMP)];
let marked = false;
const lineColour = () => (marked
  ? ['match', ['get', 'kind'], ['traced', 'join', 'adopted'], '#e8590c', colourExpr()] : colourExpr());

/* The background is OpenStreetMap's raster tiles, faded by a "veil" of the page colour that the Fade switch raises
 * or lowers. If those tiles are not available (a preflight request fails or times out, or the map reports tile
 * errors before any has loaded) the project's own fallback basemap, docuracy/britain-basemap, is swapped in: a
 * vector map of Great Britain built from OpenStreetMap (ODbL) and served from that repository's GitHub Pages. */
const BASEMAP_STYLE = 'https://docuracy.github.io/britain-basemap/style.json';
const VEIL = 'veil';
const VEIL_OPACITY = 0.55;
const OSM_PROBE = 'https://tile.openstreetmap.org/0/0/0.png';

function buildStyle() {
  return {
    version: 8,
    sources: {
      osm: { type: 'raster', tileSize: 256, maxzoom: 17,
             tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
             attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors' },
      net: { type: 'vector', url: 'pmtiles://' + TILES, maxzoom: 12,
             attribution: 'Network: REWT c.1550, derived from OS Open Rivers © Crown copyright and database right, <a href="https://www.ordnancesurvey.co.uk/business-government/licensing-agreements/open-government-licence" target="_blank" rel="noopener">OGL v3</a>' },
    },
    layers: [
      { id: 'bg', type: 'background', paint: { 'background-color': '#f4f1e8' } },
      { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-saturation': -0.3 } },
      { id: VEIL, type: 'background', paint: { 'background-color': '#f4f1e8', 'background-opacity': VEIL_OPACITY } },
      ...LAYERS.map((l) => ({ id: l, type: 'line', source: 'net', 'source-layer': l,
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': lineColour(), 'line-width': widthExpr(), 'line-opacity': 0.95 } })),
    ],
  };
}

let usingFallback = false;
async function useFallbackBasemap(map) {
  if (usingFallback) return;
  usingFallback = true;
  try {
    const base = await (await fetch(BASEMAP_STYLE)).json();
    if (map.getLayer('osm')) map.removeLayer('osm');
    if (map.getSource('osm')) map.removeSource('osm');
    map.setGlyphs(base.glyphs);
    for (const [id, src] of Object.entries(base.sources)) if (!map.getSource(id)) map.addSource(id, src);
    for (const l of base.layers) if (l.type !== 'background') map.addLayer(l, VEIL);
    console.info('OpenStreetMap tiles unavailable: using the britain-basemap fallback');
  } catch (e) {
    console.warn('fallback basemap not loaded; plain background', e);
  }
}

/* Is OSM's tile server reachable? Resolves false after a failed load or three seconds. */
function osmReachable() {
  return new Promise((resolve) => {
    const img = new Image();
    const done = (ok) => { img.onload = img.onerror = null; resolve(ok); };
    img.onload = () => done(true); img.onerror = () => done(false);
    setTimeout(() => done(false), 3000);
    img.src = OSM_PROBE + '?probe=' + Date.now();
  });
}

function fmtQ(v) {
  v = +v;
  if (v >= 10) return v.toFixed(0);
  if (v >= 1) return v.toFixed(1);
  if (v >= 0.1) return v.toFixed(2);
  return v.toFixed(3);
}
const KIND = { os: 'Ordnance Survey line', traced: 'traced by hand from historic maps',
               join: 'a short join across a gap in the survey', adopted: 'adopted from Oksanen (2019), CC BY 4.0' };

function legend() {
  const el = document.getElementById('legend');
  const steps = [[10000, '10,000'], [1000, '1,000'], [100, '100 and over'], [20, '20'], [5, '5'], [1, '1'], [0.3, '0.3'], [0.05, '0.05'], [0.01, 'under 0.05']];
  const w = (v) => { let lo = WIDTH[0], hi = WIDTH.at(-1);
    for (let i = 0; i < WIDTH.length - 1; i++) if (v >= WIDTH[i][0] && v <= WIDTH[i + 1][0]) { lo = WIDTH[i]; hi = WIDTH[i + 1]; break; }
    return v >= hi[0] ? hi[1] : lo[1] + (hi[1] - lo[1]) * (v - lo[0]) / (hi[0] - lo[0]); };
  const c = (v) => { let out = RAMP[0][1]; for (const [x, col] of RAMP) if (v >= x) out = col; return out; };
  el.innerHTML = '<div class="unit">Flow, m³/s (mean annual)</div>' + steps.map(([v, t]) =>
    `<div class="step${v >= 1000 ? ' tideonly' : ''}"><span class="sw"><i style="height:${Math.max(1.5, w(v) * 1.1)}px;background:${c(v)}"></i></span><span class="lab">${t}</span></div>`).join('');
}

function start() {
  const style = buildStyle();
  legend();
  const pm = new pmtiles.Protocol();
  maplibregl.addProtocol('pmtiles', pm.tile);
  const status = document.getElementById('status');
  const map = new maplibregl.Map({ container: 'map', style, hash: true,
    center: [-1.6, 52.9], zoom: 5.6, minZoom: 4, maxZoom: 17, attributionControl: { compact: true } });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-right');

  let osmErrors = 0, osmLoaded = false;
  map.on('data', (e) => { if (e.sourceId === 'osm' && e.tile) osmLoaded = true; });
  map.on('error', (e) => { if (e.sourceId === 'osm' && !osmLoaded && ++osmErrors >= 3) useFallbackBasemap(map); });
  osmReachable().then((ok) => { if (ok) return;
    if (map.loaded()) useFallbackBasemap(map); else map.once('load', () => useFallbackBasemap(map)); });

  // An absent file is said out loud, not drawn as an empty map.
  new pmtiles.PMTiles(TILES).getHeader().then(
    () => { status.textContent = '115,810 links, 93,812 km. Zoom in: small streams appear as you go.'; },
    () => { const f = document.getElementById('fallback'); f.hidden = false;
      f.innerHTML = '<h2>The network data is not on this copy of the site</h2><p>The map reads <code>data/rewt-c1550-flow.pmtiles</code>, which is published with each release. It is missing here.</p>';
      status.textContent = ''; });

  // The notional sailing route round Britain, and a curve from each river outlet out to it (route.geojson).
  // Navigable waterways: the sea channels and outer bound (route.geojson) with the river stretches
  // Oksanen (2019) records as navigable before 1348 (navigable.geojson), all in one colour so they join.
  const ROUTE_LAYERS = ['nav-indirect', 'nav-direct', 'route-snap', 'route-channels', 'route-line'];
  map.on('load', () => {
    const hidden = { visibility: 'none', 'line-cap': 'round', 'line-join': 'round' };
    map.addSource('route', { type: 'geojson', data: 'route.geojson' });
    map.addSource('navigable', { type: 'geojson', data: 'navigable.geojson',
      attribution: 'Navigable stretches: Oksanen (2019), <a href="https://doi.org/10.5284/1057497" target="_blank" rel="noopener">CC BY 4.0</a>' });
    const line = (id, src, kind, extra) => map.addLayer({ id, type: 'line', source: src, layout: hidden,
      filter: ['==', [src === 'route' ? 'get' : 'get', src === 'route' ? 'kind' : 'class'], kind], paint: extra });
    line('nav-indirect', 'navigable', 'indirect', { 'line-color': '#c8781f', 'line-width': 2.2, 'line-opacity': 0.55, 'line-dasharray': [2, 1.5] });
    line('nav-direct', 'navigable', 'direct', { 'line-color': '#c8781f', 'line-width': 2.2, 'line-opacity': 0.95 });
    line('route-snap', 'route', 'snap', { 'line-color': '#c8781f', 'line-width': 1.2, 'line-dasharray': [1, 2], 'line-opacity': 0.8 });
    line('route-channels', 'route', 'channel', { 'line-color': '#c8781f', 'line-width': 2.2, 'line-opacity': 0.95 });
    line('route-line', 'route', 'route', { 'line-color': '#7a3a10', 'line-width': 1.4, 'line-dasharray': [3, 2] });
  });
  const set = (id, fn) => document.getElementById(id).addEventListener('change', (e) => fn(e.target.checked));
  const repaint = () => LAYERS.forEach((l) => {
    map.setPaintProperty(l, 'line-color', lineColour());
    map.setPaintProperty(l, 'line-width', widthExpr());
  });
  set('shade', (on) => map.setPaintProperty(VEIL, 'background-opacity', on ? VEIL_OPACITY : 0));
  set('land', (on) => { mode.land = on; repaint(); });
  set('tides', (on) => { mode.tides = on; repaint(); document.getElementById('legend').classList.toggle('tides', on); });
  set('mark', (on) => { marked = on; repaint(); });
  set('route', (on) => ROUTE_LAYERS.forEach((l) => map.setLayoutProperty(l, 'visibility', on ? 'visible' : 'none')));

  const popup = new maplibregl.Popup({ closeButton: true, maxWidth: '300px' });
  map.on('click', (e) => {
    const box = [[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]];
    const f = map.queryRenderedFeatures(box, { layers: LAYERS })
      .sort((a, b) => (+b.properties.q) - (+a.properties.q))[0];
    if (!f) { popup.remove(); return; }
    const p = f.properties;
    const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
    popup.setLngLat(e.lngLat).setHTML(
      `<b>${p.name ? esc(p.name) : 'unnamed stretch'}</b><br>` +
      `Mean annual flow: <b>${fmtQ(mode.land ? p.q : p.q0)} m³/s</b> (${mode.land ? 'c.1550 land use' : "today's land use"})${+p.scotland ? ', at least: the basin drains through Scotland' : ''}<br>` +
      `${+p.tidal ? `Peak ebb of an average tide, river and tide together: <b>${fmtQ(p.qt)} m³/s</b><br>` : ''}` +
      `Catchment above its foot: ${(+p.area).toLocaleString('en-GB', { maximumSignificantDigits: 3 })} km²<br>` +
      `${KIND[p.kind] || p.kind}${+p.tidal ? '; tidal reach' : ''}`).addTo(map);
  });
  map.on('mousemove', (e) => { map.getCanvas().style.cursor = map.queryRenderedFeatures(e.point, { layers: LAYERS }).length ? 'pointer' : ''; });
}
start();
