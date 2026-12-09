/**
 * A reservoir under review (D-125): the outline of the drowned valley, drawn over the sheet
 * so you can see whether the first edition still shows a river running through it. This
 * replaces the old one-task-at-a-time reservoir mode, which drew the same outline
 * (`water-line`) and asked for a trace; here the question is whether the reservoir's links
 * stand in for a lost channel (Stand-in, rare) or come out (Remove), and that is asked by the
 * review list's own buttons: ONE set of verdict buttons, not a second box saying the same.
 *
 * The outline comes from /api/reservoir {feature_id}. The reply is read as: an `outline`
 * (CRS84 Polygon or MultiPolygon; a GeoJSON Feature, or `geometry` or `polygon`, is accepted
 * too) plus metadata, of which `name`, `area_ha` or `ha`, `completed` and `why` are shown if
 * present. The outline is a fill at low opacity (the sheet stays readable underneath) with a
 * dashed teal line and a white casing. The extent frame is the review list's (one frame, in a
 * neutral colour), not drawn twice.
 *
 * Neighbours: listens to document 'review:select' (review.js) and shows the outline of the
 * selected reservoir; any other kind, or no selection, clears it. What it learns (area,
 * completion, links through it) is announced as 'reservoir:info' {feature_id, text}, and the
 * review list folds that into the item it is showing.
 */

const SRC = 'reservoir-src';
const TEAL = '#0b7285';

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

export function initReservoir({ map, events, fetchImpl = null }) {
  let shownId = null;
  let item = null;
  let asked = 0;

  function layers() {
    if (map.getSource(SRC)) return;
    const empty = { type: 'FeatureCollection', features: [] };
    map.addSource(SRC, { type: 'geojson', data: empty });
    map.addLayer({ id: 'reservoir-fill', type: 'fill', source: SRC,
      paint: { 'fill-color': TEAL, 'fill-opacity': 0.12 } });
    map.addLayer({ id: 'reservoir-casing', type: 'line', source: SRC,
      paint: { 'line-color': '#fff', 'line-width': 5, 'line-opacity': 0.8 } });
    map.addLayer({ id: 'reservoir-line', type: 'line', source: SRC,
      paint: { 'line-color': TEAL, 'line-width': 2.5, 'line-dasharray': [3, 2] } });
  }

  function draw(geometry) {
    layers();
    map.getSource(SRC).setData(geometry
      ? { type: 'Feature', properties: {}, geometry } : { type: 'FeatureCollection', features: [] });
  }

  const tell = (id, text) => document.dispatchEvent(new CustomEvent('reservoir:info',
    { detail: { feature_id: id, text } }));

  function clear() {
    asked++;
    shownId = null;
    item = null;
    if (map.getSource(SRC)) draw(null);
  }

  /** Show a reservoir by id or by the review item; fit the map to it when asked. */
  async function show(what, { fit = false } = {}) {
    const featureId = typeof what === 'string' ? what : what?.feature_id;
    if (!featureId) { clear(); return; }
    const mine = ++asked;
    shownId = featureId;
    item = typeof what === 'string' ? { feature_id: what } : what;
    tell(featureId, 'Fetching the outline...');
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
      const ha = reply.area_ha ?? reply.ha;
      if (reply.name && reply.name !== item.name) bits.push(reply.name);
      if (ha != null) bits.push(`${Number(ha).toLocaleString('en-GB', { maximumFractionDigits: 0 })} ha`);
      if (reply.completed) bits.push(`completed ${reply.completed}`);
      if (reply.n_links ?? item.n_links) bits.push(`${reply.n_links ?? item.n_links} links through it`);
      tell(featureId, (bits.length ? `${bits.join(', ')}. ` : '')
        + (g ? 'Dashed teal: the drowned valley.' : 'No outline held for it.')
        + (reply.why && reply.why !== item.why ? ` ${reply.why}` : ''));
      if (fit && g) {
        const [w, s, e, n] = boundsOf(g);
        map.fitBounds([[w, s], [e, n]], { padding: 80, maxZoom: 16, duration: 600 });
      }
    } catch (err) {
      if (mine !== asked) return;
      draw(null);
      tell(featureId, 'No outline: start the page with bin/trace.');
    }
  }

  document.addEventListener('review:select', (e) => {
    const { item: it, kind } = e.detail ?? {};
    if (kind === 'reservoir' && it) { if (it.feature_id !== shownId) show(it); } else clear();
  });

  return { show, clear, shown: () => shownId };
}
