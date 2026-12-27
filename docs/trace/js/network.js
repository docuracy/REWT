/**
 * The whole network, on the map all the time (D-125; replaces channels.js).
 *
 * The lines come from the local server (tools/tracer/serve.py), which replays this page's own
 * log before answering, so every recorded op shows its effect on connectedness at once. This
 * module draws them, answers "which link is under this point", and says what is cut off. It
 * records nothing: the editor (editor.js) turns clicks into events, the log is the record.
 *
 * HOW A LINK IS DRAWN. No two things that must be told apart differ in hue alone, because
 * blue against purple and red against green are the two pairs a colour-blind eye loses:
 *
 *   reaches an outlet   blue on a WHITE casing
 *   cut off             magenta on a DARK casing, and a third heavier
 *   removed             red, DASHED
 *   drawn or adopted    green, solid, white casing
 *   stand-in join       grey-green dots
 *   canal / reservoir   an orange / teal band under the line (the rule's flag, the water body)
 *   accepted stand-in   gold dashes under the line, between two thin dark rails
 *   edited by you       a pair of dotted dark rails either side of the line; not another glow
 *
 * The casing is also what makes the network legible on the plain basemap at the scale of the
 * whole country, where a 1 px blue line among OSM's own blue rivers was not. The legend in
 * index.html repeats all of this as small drawings; tools/tracer/check_network.mjs holds the
 * two to the same colours.
 */

export const MIN_ZOOM = 5.5;             // the whole country is in view; below this nothing is asked
export const DETAIL_ZOOM = 10;           // about where the server draws every link (a box of 60 km)
/* The lowest layer, an empty one: the sheet is slotted in below it (app.js), and anything
   that must lie over the sheet but UNDER the network (the OHM layer, ohm.js) goes between it
   and NET_HALO. When the sheet was slotted in under the halo itself there was no such place. */
export const NET_FIRST = 'net-under';
export const DRAIN = '#e64980';
export const NET_HALO = 'net-halo';
const SOURCE = 'net';
const QUIET_MS = 160;                     // moveend bursts collapse into one request

export const STATES = {
  water: { label: 'reaches an outlet', color: '#1971c2' },
  cutoff: { label: 'cut off', color: '#be4bdb' },
  removed: { label: 'removed', color: '#e03131' },
  new: { label: 'drawn or adopted', color: '#2b8a3e' },
  join: { label: 'stand-in join', color: '#74a08a' },
};
export const FLAGS = {
  canal: { label: 'canal (flagged)', color: '#f08c00' },
  reservoir: { label: 'reservoir', color: '#099268' },
};
export const PROXY = '#fcc419';
/** Under a line that reaches an outlet, and under one that does not: the difference that
 *  survives when the hues do not. */
export const CASING = { connected: '#ffffff', cutoff: '#2b0a3d' };
export const RAIL = '#1b1b1b';            // the rails of a stand-in and of an edited link
/** How much heavier a cut-off link is drawn than a connected one. */
export const CUTOFF_WEIGHT = 1.35;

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
    const cut = ['==', ['get', 'state'], 'cutoff'];
    const zoomed = (stops, f = (v) => v) => ['interpolate', ['linear'], ['zoom'],
      ...stops.flatMap(([z, v]) => [z, f(v, z)])];
    /* Floors raised (it was 0.8 px at z5.5): at the scale of the whole country the line has to
       be seen at all, on a basemap that draws its own rivers in much the same blue. */
    const W = [[5.5, 1.3], [8, 1.6], [10, 1.8], [12, 2.5], [16, 4]];
    const width = zoomed(W, (v) => ['case', cut, +(v * CUTOFF_WEIGHT).toFixed(2), v]);
    /* How far a casing stands out beyond its line, both sides together: less where the whole
       country is in view, or a district of cut-off streams closes up into one dark blot. */
    const OUT = { 5.5: 1.2, 8: 1.5, 10: 2, 12: 2.2, 16: 2.4 };
    const casing = zoomed(W, (v, z) => ['case', cut,
      +(v * CUTOFF_WEIGHT + OUT[z] * 1.2).toFixed(2), +(v + OUT[z]).toFixed(2)]);
    /* The bands and rails are narrow where the whole country is in view, so that they mark
       a canal without burying the rivers beside it, and wide where one is being judged. */
    const BAND = [[5.5, 4], [8, 4.8], [10, 6.5], [12, 9], [16, 13]];
    const color = ['match', ['get', 'state'],
      ...Object.entries(STATES).flatMap(([k, s]) => [k, s.color]), '#000'];
    const flagged = ['!=', ['coalesce', ['get', 'flag'], ''], ''];
    const proxy = ['==', ['coalesce', ['get', 'decision'], ''], 'proxy'];
    const edited = ['!=', ['coalesce', ['get', 'edited'], ''], ''];
    const drawn = ['all', ['!=', ['get', 'state'], 'removed'], ['!=', ['get', 'state'], 'join']];
    const round = { 'line-cap': 'round', 'line-join': 'round' };
    map.addLayer({ id: NET_FIRST, type: 'line', source: SOURCE, filter: ['==', ['get', 'link_id'], ''],
      paint: { 'line-opacity': 0 } });
    map.addLayer({ id: NET_HALO, type: 'line', source: SOURCE, filter: flagged, layout: round,
      paint: { 'line-color': ['match', ['get', 'flag'],
                ...Object.entries(FLAGS).flatMap(([k, s]) => [k, s.color]), FLAGS.canal.color],
               'line-width': zoomed(BAND), 'line-opacity': 0.62 } });
    map.addLayer({ id: 'net-proxy', type: 'line', source: SOURCE, filter: proxy,
      layout: { 'line-cap': 'butt' },
      paint: { 'line-color': PROXY, 'line-width': zoomed(BAND, (v) => v + 1),
               'line-dasharray': [1, 1], 'line-opacity': 0.95 } });
    map.addLayer({ id: 'net-proxy-rail', type: 'line', source: SOURCE, filter: proxy,
      paint: { 'line-color': RAIL, 'line-width': zoomed([[5.5, 0.6], [10, 1], [16, 1.4]]),
               'line-gap-width': zoomed(BAND, (v) => v + 1), 'line-opacity': 0.9 } });
    map.addLayer({ id: 'net-case', type: 'line', source: SOURCE, filter: drawn, layout: round,
      paint: { 'line-color': ['case', cut, CASING.cutoff, CASING.connected],
               'line-width': casing, 'line-opacity': ['case', cut, 0.95, 0.9] } });
    map.addLayer({ id: 'net-removed-case', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'state'], 'removed'], layout: round,
      paint: { 'line-color': CASING.connected, 'line-width': zoomed(W, (v, z) => +(v + OUT[z] * 0.8).toFixed(2)),
               'line-opacity': 0.75 } });
    /* Edited by you: rails, not a glow. A white pair under a dotted dark pair, so they show on
       the pale basemap and on the sheet's ink alike. */
    const railGap = zoomed(W, (v) => v + 5);
    map.addLayer({ id: 'net-edited-bg', type: 'line', source: SOURCE, filter: edited,
      paint: { 'line-color': '#ffffff', 'line-width': 2.8, 'line-gap-width': railGap,
               'line-opacity': 0.85 } });
    map.addLayer({ id: 'net-edited', type: 'line', source: SOURCE, filter: edited,
      paint: { 'line-color': RAIL, 'line-width': 1.5, 'line-gap-width': railGap,
               'line-dasharray': [1, 1.6] } });
    map.addLayer({ id: 'net-line', type: 'line', source: SOURCE, filter: drawn, layout: round,
      paint: { 'line-color': color, 'line-width': width, 'line-opacity': 1 } });
    /* A hint for removal: a channel that reaches an outlet and has drain, sewer, dyke or dike in its name
       (Hobhole Drain, Sixteen Foot Drain...) is drawn pink over the blue. A hint only: nothing is decided
       by it. Where the server holds evidence that it is early (a the restricted set line dated before 1600, or
       one of Oksanen's pre-1348 courses; only with --lost) it stands on a wider casing in that source's
       colour, a hint to keep and look. */
    const dn = ['downcase', ['to-string', ['coalesce', ['get', 'name'], '']]];
    const named = ['any', ...['drain', 'sewer', 'dyke', 'dike'].map((w) => ['in', w, dn])];
    const hintF = ['all', ['==', ['get', 'state'], 'water'], named];
    for (const [src, col] of [['restricted_set', '#7b2cbf'], ['oksanen', '#0b8a8a']]) {
      map.addLayer({ id: `net-early-${src}`, type: 'line', source: SOURCE, layout: round,
        filter: ['all', hintF, ['==', ['coalesce', ['get', 'early'], ''], src]],
        paint: { 'line-color': col, 'line-width': zoomed(W, (v) => v + 5), 'line-opacity': 0.9 } });
    }
    map.addLayer({ id: 'net-drain', type: 'line', source: SOURCE, layout: round, filter: hintF,
      paint: { 'line-color': DRAIN, 'line-width': width, 'line-opacity': 1 } });
    map.addLayer({ id: 'net-join', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'state'], 'join'],
      paint: { 'line-color': STATES.join.color, 'line-width': 2, 'line-dasharray': [0.5, 2],
               'line-opacity': 0.9 } });
    map.addLayer({ id: 'net-removed', type: 'line', source: SOURCE,
      filter: ['==', ['get', 'state'], 'removed'],
      paint: { 'line-color': STATES.removed.color, 'line-width': width,
               'line-dasharray': [2, 1.5], 'line-opacity': 0.95 } });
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
  const ALL = ['net-line', 'net-removed', 'net-join', NET_HALO, 'net-proxy', 'net-proxy-rail',
    'net-case', 'net-removed-case', 'net-edited-bg', 'net-edited', 'net-sel', 'net-sel-core'];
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
  function at(point, { removed = true, prefer = '' } = {}) {
    if (!shown) return null;
    const hits = map.queryRenderedFeatures(
      [[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]],
      { layers: removed ? HIT : ['net-line'] }).filter((f) => f.properties.link_id);
    if (!hits.length) return null;
    // A removed link can lie exactly under a live one (a canal and its twin): a tool that acts on
    // live water must not land on the removed twin, nor Put back on the live one.
    const gone = (h) => (byId.get(h.properties.link_id) ?? h).properties.state === 'removed';
    const wanted = prefer ? hits.filter((h) => gone(h) === (prefer === 'removed')) : [];
    if (wanted.length) hits.splice(0, hits.length, ...wanted);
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
    if (selected) popup?.remove();          // what it is is now in the selection box
    for (const layer of ['net-sel', 'net-sel-core']) {
      map.setFilter(layer, ['==', ['get', 'link_id'], selected ?? '']);
    }
  }

  function describe(p) {
    const bits = [`${p.name || 'unnamed channel'}: ${STATES[p.state]?.label ?? p.state}`];
    if (p.flag) bits.push(FLAGS[p.flag]?.label ?? p.flag);
    if (p.decision) bits.push(p.decision === 'proxy' ? 'accepted as a stand-in' : p.decision === 'done' ? 'reviewed, left as it was' : 'marked for removal');
    if (p.why) bits.push(p.why);
    if (p.km) bits.push(`${Number(p.km).toFixed(2)} km`);
    return bits.join(' - ');
  }

  map.on('mousemove', (e) => {
    const f = quiet ? null : at(e.point);
    /* Not for the selected link: the selection box already says all of it, and a popup
       saying it again sat on the very line being looked at. */
    if (!f || (selected && f.properties.link_id === selected)) { popup?.remove(); return; }
    const el = document.createElement('div');
    el.style.cssText = 'max-width:20em';      // colours and type: .maplibregl-popup-content
    el.textContent = describe(f.properties);
    popup ??= new window.maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
  });

  /* The pointer has left the map (for the toolbar, the panel): a popup left behind would
     describe a link nobody is pointing at. */
  map.on('mouseout', () => popup?.remove());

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
