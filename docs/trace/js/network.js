/**
 * The whole network, on the map all the time (D-125; replaces channels.js).
 *
 * The lines come from the local server (tools/tracer/serve.py), which replays this page's own
 * log before answering, so every recorded op shows its effect on connectedness at once. This
 * module draws them, answers "which link is under this point", and says what is cut off. It
 * records nothing: the editor (editor.js) turns clicks into events, the log is the record.
 *
 * Colours: connected blue, cut off purple, removed red dashed, new (drawn or adopted) green,
 * stand-in joins grey-green dotted. A link the restricted set marks as canal has an orange halo, a
 * reservoir a teal one; one accepted as a proxy for a lost channel has a gold dashed halo;
 * one the user has acted on has an amber glow.
 */

export const MIN_ZOOM = 5.5;             // the whole country is in view; below this nothing is asked
export const DETAIL_ZOOM = 10;           // about where the server draws every link (a box of 60 km)
export const NET_FIRST = 'net-halo';      // the lowest layer: the sheet is slotted in below it
const SOURCE = 'net';
const QUIET_MS = 160;                     // moveend bursts collapse into one request

export const STATES = {
  water: { label: 'reaches an outlet', color: '#1971c2' },
  cutoff: { label: 'cut off', color: '#9c36b5' },
  removed: { label: 'removed', color: '#e03131' },
  new: { label: 'drawn or adopted', color: '#2b8a3e' },
  join: { label: 'stand-in join', color: '#74a08a' },
};
export const FLAGS = {
  canal: { label: 'canal (the restricted set)', color: '#f08c00' },
  reservoir: { label: 'reservoir', color: '#12b886' },
};
const PROXY = '#fcc419';

const fc = (features = []) => ({ type: 'FeatureCollection', features });

/* ── geometry on a sphere small enough to be flat ─────────────────────────────── */

/** The nearest point of a CRS84 line to `ll`, as `{ ll, d }` (d in metres, locally flat). */
export function nearestOn(coords, ll) {
  const k = Math.cos((ll[1] * Math.PI) / 180);
  const mx = 111320 * k, my = 110540;
  let best = null;
  for (let i = 1; i < coords.length; i++) {
    const [ax, ay] = coords[i - 1], [bx, by] = coords[i];
    const vx = (bx - ax) * mx, vy = (by - ay) * my;
    const l2 = vx * vx + vy * vy;
    const t = l2 ? Math.max(0, Math.min(1,
      (((ll[0] - ax) * mx) * vx + ((ll[1] - ay) * my) * vy) / l2)) : 0;
    const x = ax + t * (bx - ax), y = ay + t * (by - ay);
    const d = Math.hypot((ll[0] - x) * mx, (ll[1] - y) * my);
    if (!best || d < best.d) best = { ll: [x, y], d };
  }
  return best;
}

export function initNetwork({ map, events, policy, onSummary, onDetail, say }) {
  let shown = true;
  let asked = 0;
  let timer = null;
  let abort = null;
  let list = [];                // every link feature in the last answer
  const byId = new Map();
  let selected = null;          // a link_id
  let popup = null;
  let overview = false;         // the last answer was the large-scale one: some links left out, lines simplified
  let quiet = false;            // a popup is wanted only while nothing is being drawn

  function layers() {
    if (map.getSource(SOURCE)) return;
    map.addSource(SOURCE, { type: 'geojson', data: fc() });
    const width = ['interpolate', ['linear'], ['zoom'], 5.5, 0.8, 8, 1.1, 10, 1.4, 12, 2.4, 16, 4];
    const color = ['match', ['get', 'state'],
      ...Object.entries(STATES).flatMap(([k, s]) => [k, s.color]), '#000'];
    const flagged = ['!=', ['coalesce', ['get', 'flag'], ''], ''];
    const proxy = ['==', ['coalesce', ['get', 'decision'], ''], 'proxy'];
    map.addLayer({ id: NET_FIRST, type: 'line', source: SOURCE, filter: flagged,
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': ['match', ['get', 'flag'],
                ...Object.entries(FLAGS).flatMap(([k, s]) => [k, s.color]), '#f08c00'],
               'line-width': ['interpolate', ['linear'], ['zoom'], 5.5, 2.5, 9, 5, 12, 8, 16, 12],
               'line-opacity': 0.5 } });
    map.addLayer({ id: 'net-proxy', type: 'line', source: SOURCE, filter: proxy,
      layout: { 'line-cap': 'butt' },
      paint: { 'line-color': PROXY, 'line-width': ['interpolate', ['linear'], ['zoom'], 5.5, 3, 9, 6, 12, 10, 16, 14],
               'line-dasharray': [1, 1.2], 'line-opacity': 0.95 } });
    map.addLayer({ id: 'net-edited', type: 'line', source: SOURCE,
      filter: ['!=', ['coalesce', ['get', 'edited'], ''], ''],
      paint: { 'line-color': '#fab005', 'line-width': 9, 'line-opacity': 0.4 } });
    map.addLayer({ id: 'net-line', type: 'line', source: SOURCE,
      filter: ['all', ['!=', ['get', 'state'], 'removed'], ['!=', ['get', 'state'], 'join']],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': color, 'line-width': width, 'line-opacity': 0.9 } });
    map.addLayer({ id: 'net-join', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'state'], 'join'],
      paint: { 'line-color': STATES.join.color, 'line-width': 2, 'line-dasharray': [0.5, 2],
               'line-opacity': 0.9 } });
    map.addLayer({ id: 'net-removed', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'state'], 'removed'],
      paint: { 'line-color': STATES.removed.color, 'line-width': width,
               'line-dasharray': [2, 1.5], 'line-opacity': 0.85 } });
    map.addLayer({ id: 'net-sel', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'link_id'], ''],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': '#ffffff', 'line-width': 7, 'line-opacity': 0.95,
               'line-blur': 0.5 } });
    map.addLayer({ id: 'net-sel-core', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'link_id'], ''],
      paint: { 'line-color': '#111', 'line-width': 2.4, 'line-dasharray': [2, 1] } });
  }
  layers();
  const ALL = ['net-line', 'net-removed', 'net-join', 'net-halo', 'net-proxy', 'net-edited',
    'net-sel', 'net-sel-core'];
  const HIT = ['net-line', 'net-removed'];

  async function refresh() {
    clearTimeout(timer);
    const mine = ++asked;
    abort?.abort();
    if (!shown) return;
    if (map.getZoom() < MIN_ZOOM) {
      list = []; byId.clear();
      map.getSource(SOURCE).setData(fc());
      say?.(`Zoom in to see the network (it is drawn from zoom ${MIN_ZOOM}).`);
      overview = false;
      return;
    }
    const b = map.getBounds();
    abort = new AbortController();
    try {
      const response = await fetch('/api/channels', {
        method: 'POST', signal: abort.signal,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()],
          events: await events(), policy: policy(),
        }),
      });
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      if (mine !== asked) return;                   // an older answer arriving late
      if (data.tooBig) {
        list = []; byId.clear();
        map.getSource(SOURCE).setData(fc());
        say?.('Too much in view: zoom in a little.');
        return;
      }
      const was = overview;
      overview = Boolean(data.overview);
      if (overview !== was) onDetail?.(!overview);
      list = data.features ?? [];
      byId.clear();
      for (const f of list) if (f.properties.link_id) byId.set(f.properties.link_id, f);
      map.getSource(SOURCE).setData(fc(list));
      if (data.summary) onSummary?.(data.summary);
      say?.(overview
        ? 'Whole-country view: the larger rivers and everything cut off, simplified. Zoom in to about z10 to see and edit every link.'
        : '');
    } catch (err) {
      if (err?.name === 'AbortError') return;
      say?.('No answer from the network server. Start the page with bin/trace.');
    }
  }

  const later = () => { clearTimeout(timer); timer = setTimeout(refresh, QUIET_MS); };
  map.on('moveend', later);

  /** What a point may snap to: the ends of every link that is not removed, and the links. */
  function snapTargets() {
    const nodes = [], lines = [];
    for (const f of list) {
      const p = f.properties;
      if (!p.link_id || p.state === 'removed') continue;
      const c = f.geometry.coordinates;
      if (c.length < 2) continue;
      nodes.push(c[0], c[c.length - 1]);
      const xs = c.map((q) => q[0]), ys = c.map((q) => q[1]);
      lines.push({ coords: c, bbox: [Math.min(...xs), Math.min(...ys),
                                     Math.max(...xs), Math.max(...ys)] });
    }
    return { nodes, lines };
  }

  /** The link under a screen point (the full feature, from the last answer), or null. */
  function at(point, { removed = true } = {}) {
    if (!shown) return null;
    const hits = map.queryRenderedFeatures(
      [[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]],
      { layers: removed ? HIT : ['net-line'] }).filter((f) => f.properties.link_id);
    if (!hits.length) return null;
    // Several may be in reach: take the one nearest the cursor, not the first drawn.
    const ll = map.unproject(point);
    let best = null;
    for (const h of hits) {
      const full = byId.get(h.properties.link_id) ?? h;
      const d = nearestOn(full.geometry.coordinates, [ll.lng, ll.lat])?.d ?? Infinity;
      if (!best || d < best.d) best = { f: full, d };
    }
    return best.f;
  }

  function select(id) {
    selected = id || null;
    for (const layer of ['net-sel', 'net-sel-core']) {
      map.setFilter(layer, ['==', ['get', 'link_id'], selected ?? '']);
    }
  }

  function describe(p) {
    const bits = [`${p.name || 'unnamed channel'}: ${STATES[p.state]?.label ?? p.state}`];
    if (p.flag) bits.push(FLAGS[p.flag]?.label ?? p.flag);
    if (p.decision) bits.push(p.decision === 'proxy' ? 'accepted as a stand-in' : 'marked for removal');
    if (p.why) bits.push(p.why);
    if (p.km) bits.push(`${Number(p.km).toFixed(2)} km`);
    return bits.join(' - ');
  }

  map.on('mousemove', (e) => {
    const f = quiet ? null : at(e.point);
    if (!f) { popup?.remove(); return; }
    const el = document.createElement('div');
    el.style.cssText = 'font:12px/1.35 system-ui,sans-serif;color:#222;max-width:20em';
    el.textContent = describe(f.properties);
    popup ??= new window.maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
  });

  function show(on) {
    shown = on;
    for (const id of ALL) if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
    if (on) refresh(); else popup?.remove();
  }

  return {
    refresh, show, select, at, snapTargets, describe,
    get shown() { return shown; },
    /** False while the large-scale picture is up: minor links are left out and lines are
     *  simplified, so tools that need the real geometry wait for DETAIL_ZOOM. */
    get detailed() { return !overview; },
    get selected() { return selected; },
    link: (id) => byId.get(id) ?? null,
    features: () => list,
    /** Pointer popups are for looking; while a line is being drawn they are in the way. */
    quiet: (on) => { quiet = Boolean(on); if (quiet) popup?.remove(); },
  };
}
