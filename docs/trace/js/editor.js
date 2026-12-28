/**
 * The tools that edit the network (D-125): Draw, Realign, Split, Delete, and the verdict keys
 * on a flagged link. Ported from the sibling repository's tracer (`beat`), as far as they
 * apply to a line network:
 *
 *   T  Draw      the spline tracer; one Enter finishes AND records (Ctrl+Z withdraws it);
 *                the tool stays on
 *   R  Realign   click a link, then draw where it really runs; Enter finishes and records,
 *                which replaces its geometry (the id is kept), and the tool stays on for
 *                the next. beat's
 *                Realign removes "the line between the trace's two ends"; here the link is
 *                named first, because a link is the unit the log can refer to.
 *   S  Split     click a link: it is cut in two at the point nearest the click
 *   D  Delete    click a link to take it out; click a removed one to put it back
 *   P / X / U    on a flagged (canal or reservoir) link under the pointer, or selected:
 *                Stand-in for a lost channel / Remove / back to unreviewed
 *   N            show or hide the network
 *   Ctrl+Z       withdraw the last recorded op (a `withdraw` event; nothing is erased)
 *   Esc          leave the tool (after the tracer's own two Escapes)
 *   ?            every key, in an overlay (#keyhelp)
 *
 * With no tool on, a click selects a link and says what it is. Joining at nodes is the
 * server's: an end within `trace_snap_m` of a node or a link joins it. This module records
 * nothing itself; it calls `record(op)` (app.js) and the log is the record.
 *
 * An OpenHistoricalMap line under the pointer, while that layer is shown, CLAIMS THE CLICK:
 * ohm.js adopts it and the tool here does nothing, so one click is never two edits.
 *
 * A half-drawn line pins the map: keys that would fly it somewhere else (V, [, ], O, N, the
 * review list's own buttons) are refused while the draft has points.
 *
 * `say(text)` is for refusals (shown as a warning); `tell(text)` (returned) is a notice in
 * the tool hint, cleared after a few seconds, on a mode change and when the map moves.
 */

import { typingIn } from './tracer.js';
import { nearestOn } from './network.js';

const TOOLS = {
  draw: { key: 't', hint: 'Draw: click along the channel; Enter (or a click on the last point) '
    + 'finishes and records it at once; Ctrl+Z withdraws it. Only the first and last points snap '
    + 'to the network (Alt-click: not even those).' },
  realign: { key: 'r', hint: 'Realign: click the link that is in the wrong place, then draw where '
    + 'it really runs; Enter finishes and records the new course (Ctrl+Z withdraws it).' },
  split: { key: 's', hint: 'Split: click a link where it should be cut in two.' },
  putback: { key: 'b', hint: 'Put back: click a removed link to restore it (a link you removed yourself '
    + 'is simply un-removed).' },
  standin: { key: 'i', hint: 'Stand-in: click a canal or reservoir link to accept its whole stretch as '
    + 'a stand-in for a lost channel.' },
  remove: { key: 'k', hint: 'Remove: click a link to take it out; on a canal or reservoir the whole '
    + 'stretch goes.' },
  rename: { key: 'm', hint: 'Rename: click a link (a drawn line: the whole line), type its name, '
    + 'press Enter.' },
  wipe: { key: 'w', hint: 'Wipe: click a link of water cut off from the sea to take out it AND every link '
    + 'connected to it that is still in the network (one edit; Ctrl+Z withdraws it). Refused on water that reaches the sea.' },
  area: { key: 'a', hint: 'Area: click the corners of a polygon; Enter (or a click on the first corner) takes out every '
    + 'link lying mostly inside it, in one edit (Ctrl+Z withdraws it); Backspace drops a corner; Esc cancels. '
    + 'Links with early evidence stay in.' },
  point: { key: 'g', hint: 'Points: click a bridge, ford, ferry, weir or mill to select it (then Move or Remove); click empty map to add one.' },
  delete: { key: 'd', hint: 'Delete: click a link to take it out; click a removed one to put it back.' },
};

/** Every key, for the `?` overlay. One list, so the overlay cannot disagree with itself. */
export const KEYS = [
  ['Tools', [
    ['T', 'Draw a channel (Enter finishes and records it)'],
    ['R', 'Realign: click a link, then draw where it really runs'],
    ['S', 'Split a link where you click'],
    ['D', 'Delete: click a link to take it out, a removed one to put it back'],
    ['W', 'Wipe: a link of cut-off water, and all the water connected to it'],
    ['A', 'Area: draw a polygon (Enter finishes); every link mostly inside it is removed'],
    ['G', 'Points: select a bridge, ford, ferry, weir or mill, then Move or Remove; click empty map to add one'],
    ['B', 'Put back: click a removed link'],
    ['I', 'Stand-in: click a canal or reservoir link'],
    ['K', 'Remove: click a link (a canal or reservoir: its whole stretch)'],
    ['M', 'Rename: click a link (a drawn line: the whole line) and type its name'],
    ['Esc', 'Leave the tool; close a selection or this overlay'],
  ]],
  ['On the link under the pointer (or selected)', [
    ['P', 'Stand-in for a lost channel'],
    ['X', 'Remove'],
    ['E', 'Reviewed: leave it as it is and take it off the list'],
    ['U', 'Back to unreviewed'],
  ]],
  ['Drawing', [
    ['click', 'a point; click the last point to finish'],
    ['Enter', 'finish AND record (one press)'],
    ['Ctrl+click', 'a sharp corner'],
    ['Shift+click', 'keep smooth'],
    ['Alt+click', 'no snap (by default only the first and last points snap)'],
    ['L', 'spline or straight'],
    ['Backspace', 'drop the last point'],
    ['Esc', 'discard the line; again to stop drawing'],
  ]],
  ['Map and panels', [
    ['V', 'Review list open or closed'],
    ['[ ]', 'Previous / next in the review list'],
    ['O', 'OpenHistoricalMap channels on or off (click one to adopt it)'],
    ['N', 'Show or hide the network'],
    ['F', 'Flick between the old sheet and today\'s map'],
  ]],
  ['Always', [
    ['Ctrl+Z', 'Withdraw the last op you recorded (or drop a point while drawing)'],
    ['?', 'This list'],
  ]],
];

const NOTICE_MS = 5000;

export function createEditor({ map, tracer, net, record, say, undoLast, ohmShown = () => false,
                               onMode = () => {}, piece = null, chain = null, within = null, guideUnder = () => false, points = () => null }) {
  const $ = (id) => document.getElementById(id);
  let mode = null;
  let target = null;        // Realign: the link being redrawn (a feature)
  let switching = false;
  let hovered = null;       // the link under the pointer
  let pointer = null;       // where the pointer last was over the map (a screen point)
  let notice = null;        // a passing notice, shown in the tool hint
  let noticeTimer = null;

  const hasDraft = () => Boolean(tracer()?.active && tracer().result().controlPoints.length > 0);

  /** A notice that is not a refusal: in the tool hint, gone after a few seconds. */
  function tell(text, ms = NOTICE_MS) {
    clearTimeout(noticeTimer);
    notice = text || null;
    if (notice) noticeTimer = setTimeout(() => { notice = null; paint(); }, ms);
    paint();
  }

  function paint() {
    for (const [name, t] of Object.entries(TOOLS)) {
      const b = $(`tool-${name}`);
      if (!b) continue;
      b.setAttribute('aria-pressed', String(mode === name));
      b.classList.toggle('on', mode === name);
      b.title = `${t.hint} (${t.key.toUpperCase()})`;
    }
    const hint = $('toolhint');
    if (hint && notice) {
      hint.textContent = notice;
      hint.dataset.notice = 'true';
    } else if (hint) {
      delete hint.dataset.notice;
      hint.textContent = !mode ? 'No tool on: click a link to see what it is and what can be said of it.'
        : mode === 'realign' && target
          ? `Realign ${target.properties.name || 'the link'}: now draw where it really runs. `
            + 'Enter finishes and records it (Ctrl+Z withdraws); Esc to choose another link.'
          : TOOLS[mode].hint;
      if (mode && !net.detailed) {
        hint.textContent += ' (The whole-country view is up: zoom in to about z10 to use this tool; '
          + 'selecting, Stand-in, Remove on a canal and Put back work here.)';
      }
    }
    $('assistnote')?.toggleAttribute('hidden', mode !== 'draw' && !(mode === 'realign' && target));
    for (const id of ['finish', 'abandon', 'undo']) {
      $(id)?.toggleAttribute('hidden', !(mode === 'draw' || (mode === 'realign' && target)));
    }
    /* Finishing records (app.js paintTrace), so a Record button is a second way to do what
       already happened. Hidden, whatever the markup says. */
    $('record')?.toggleAttribute('hidden', true);
    if ($('undo')) $('undo').textContent = 'Drop point';
  }

  function setMode(next) {
    if (next === mode) next = null;
    if (next === 'draw' && !net.detailed) {
      say('Zoom in to about z10 to draw: the whole-country view leaves out the small channels.');
      return false;
    }
    if (hasDraft()) { say('Finish or abandon the line first.'); return false; }
    clearTimeout(noticeTimer);
    notice = null;
    switching = true;
    try {
      if (tracer().active) { tracer().cancel(); tracer().stop(); }
      mode = next;
      points()?.mode(mode === 'point');
      clearArea();
      target = null;
      net.select(null);
      selection(null);
      if (mode === 'draw') tracer().start();
      net.quiet(mode === 'draw');
      map.getCanvas().style.cursor = mode && mode !== 'draw'
        ? 'pointer' : '';
    } finally { switching = false; }
    paint();
    onMode(mode);
    return true;
  }

  /** The tracer says it started, stopped or changed (app.js forwards it). */
  function traceChanged(s) {
    if (switching) return;
    if (!s.active && mode === 'draw') { mode = null; net.quiet(false); paint(); }
    if (!s.active && mode === 'realign' && target) {
      target = null; net.select(null); net.quiet(false);
      map.getCanvas().style.cursor = 'pointer';
      paint();
    }
  }

  /** A trace or realign was recorded: Draw carries on; Realign goes back to choosing a link. */
  function recorded() {
    if (mode === 'realign') {
      switching = true;
      try { tracer().cancel(); tracer().stop(); } finally { switching = false; }
      target = null;
      net.select(null);
      net.quiet(false);
      map.getCanvas().style.cursor = 'pointer';
      paint();
    }
  }

  /* ── a selected link, and what may be said of it ─────────────────────────────── */

  function selection(f, { rename = false } = {}) {
    const box = $('selbox');
    if (!box) return;
    box.replaceChildren();
    box.hidden = !f;
    if (!f) return;
    const p = f.properties;
    const line = document.createElement('div');
    line.textContent = net.describe(p);
    box.appendChild(line);
    const row = document.createElement('div');
    row.className = 'bar';
    const add = (text, run, title) => {
      const b = document.createElement('button');
      b.textContent = text; b.title = title ?? ''; b.className = 'ghost';
      b.onclick = run;
      row.appendChild(b);
    };
    if (p.flag && p.feature_id) {
      add('Stand-in (P)', () => verdict(f, 'proxy'), 'Keep as a stand-in for a lost channel');
      add('Remove (X)', () => verdict(f, 'remove'), 'Take it out of the network');
      add('Reviewed', () => verdict(f, 'done'), 'Leave it as it is and take it off the review list');
      if (p.decision) add('Unreview (U)', () => verdict(f, 'unset'), 'Back to unreviewed');
    }
    add(p.state === 'removed' ? 'Put back' : 'Delete link', () => deleteLink(f));
    add('Rename (M)', () => selection(f, { rename: true }), 'Give this link, or this drawn line, a name');
    add('Close', () => { net.select(null); selection(null); });
    box.appendChild(row);
    if (rename) {
      const form = document.createElement('div');
      form.className = 'bar';
      const input = document.createElement('input');
      input.type = 'text'; input.id = 'renameinput'; input.value = p.name || '';
      input.placeholder = 'name'; input.maxLength = 120; input.setAttribute('aria-label', 'Name');
      input.style.cssText = 'flex:1;min-width:9rem';
      const save = document.createElement('button');
      save.textContent = 'Save name'; save.className = 'ghost';
      const go = () => renameLink(f, input.value);
      save.onclick = go;
      input.onkeydown = (ev) => {
        ev.stopPropagation();                         // letters here are letters, not tools
        if (ev.key === 'Enter') go();
        else if (ev.key === 'Escape') selection(f);
      };
      form.append(input, save);
      box.appendChild(form);
      setTimeout(() => { input.focus(); input.select(); }, 0);
    }
  }

  /** The id that stands for the whole of a drawn or adopted line: its parts, after splits, are
   *  its children, and the server names every one. Any other link is named alone. */
  const wholeLine = (id) => /^(tr|ohm)~[^~]+/.exec(id)?.[0] ?? id;

  async function renameLink(f, text) {
    const p = f.properties, name = text.trim().slice(0, 120);
    if (name === (p.name || '')) { net.select(null); selection(null); return; }
    const [lon, lat] = middle(f);
    await record({ op: 'rename', link_ids: [wholeLine(p.link_id)], new_name: name, name, lon, lat });
    net.select(null); selection(null);
  }

  const here = (f, e) => {
    const near = f && e ? nearestOn(f.geometry.coordinates, [e.lngLat.lng, e.lngLat.lat]) : null;
    return near ? near.ll : null;
  };
  const middle = (f) => {
    const c = f.geometry.coordinates;
    return c[Math.floor(c.length / 2)];
  };

  async function verdict(f, v) {
    const p = f.properties;
    if (!p.flag || !p.feature_id) { say('That link is not a canal or reservoir to review.'); return; }
    const [lon, lat] = middle(f);
    await record({ op: 'review', feature_id: p.feature_id, verdict: v, name: p.name, flag: p.flag,
                   link_ids: [p.link_id], lon, lat });
    net.select(null); selection(null);
  }

  async function deleteLink(f, e) {
    const p = f.properties;
    const [lon, lat] = here(f, e) ?? middle(f);
    if (p.state === 'removed') {
      // Taking back one's own removal withdraws it; undoing the rule's is a restoration.
      await record({ linkId: p.link_id, to: p.edited ? 'unset' : 'restore', name: p.name, lon, lat });
    } else {
      await record({ op: 'delete', link_ids: [p.link_id], to: 'remove', name: p.name, lon, lat });
    }
    net.select(null); selection(null);
  }

  /** Wipe: this link and the rest of its cut-off water, in one recorded edit. */
  async function wipe(f, e) {
    const p = f.properties;
    if (p.state === 'removed') { tell('Already removed.'); return; }
    if (!piece) { say('Wipe needs the network server.'); return; }
    let j;
    try { j = await piece(p.link_id); } catch { say('No answer from the network server.'); return; }
    if (j.connected) { say('That link reaches the sea. Wipe takes out water cut off from it, not a river system.'); return; }
    if (!j.link_ids?.length) { tell('Nothing left there to wipe.'); return; }
    const [lon, lat] = here(f, e) ?? middle(f);
    await record({ op: 'delete', link_ids: j.link_ids, to: 'remove',
                   name: `${j.link_ids.length} links, ${j.km} km of cut-off water`, lon, lat });
    net.select(null); selection(null);
    tell(`Wiped ${j.link_ids.length} links (${j.km} km)`
      + (j.kept_drawn ? `; ${j.kept_drawn} drawn line${j.kept_drawn > 1 ? 's' : ''} kept` : '') + '.');
  }

  /** Remove, for a drain, sewer or dyke: the whole connected run of such channels in one recorded edit,
   *  except those with early evidence, which are left for a look. Shift-click takes the one link. */
  const HINT = /drain|sewer|dyke|dike/i;
  async function removeRun(f, e) {
    const p = f.properties;
    if (!chain || e.originalEvent?.shiftKey || !HINT.test(p.name ?? '')) return false;
    let j;
    try { j = await chain(p.link_id); } catch { return false; }
    if (!j.link_ids?.length || j.link_ids.length < 2) return false;
    const [lon, lat] = here(f, e) ?? middle(f);
    await record({ op: 'delete', link_ids: j.link_ids, to: 'remove',
                   name: `${j.link_ids.length} links, ${j.km} km of drains, sewers and dykes`, lon, lat });
    net.select(null); selection(null);
    tell(`Removed a run of ${j.link_ids.length} links (${j.km} km)`
      + (j.kept_early ? `; ${j.kept_early} with early evidence left in` : '') + '. Shift-click removes one link.');
    return true;
  }

  /* ── Area: remove every link mostly inside a drawn polygon ───────────────────── */

  let ring = [];            // [lon, lat] corners of the polygon being drawn
  const AREA = 'area-draft';
  function paintArea(cursor = null) {
    const pts = cursor ? [...ring, cursor] : ring;
    const fc = { type: 'FeatureCollection', features: [] };
    if (pts.length > 1) {
      fc.features.push({ type: 'Feature', properties: {}, geometry: pts.length > 2
        ? { type: 'Polygon', coordinates: [[...pts, pts[0]]] } : { type: 'LineString', coordinates: pts } });
    }
    for (const c of ring) fc.features.push({ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: c } });
    if (!map.getSource(AREA)) {
      map.addSource(AREA, { type: 'geojson', data: fc });
      map.addLayer({ id: `${AREA}-fill`, type: 'fill', source: AREA, filter: ['==', '$type', 'Polygon'],
        paint: { 'fill-color': '#d9480f', 'fill-opacity': 0.15 } });
      map.addLayer({ id: `${AREA}-line`, type: 'line', source: AREA, filter: ['in', '$type', 'Polygon', 'LineString'],
        paint: { 'line-color': '#d9480f', 'line-width': 2, 'line-dasharray': [2, 1] } });
      map.addLayer({ id: `${AREA}-pt`, type: 'circle', source: AREA, filter: ['==', '$type', 'Point'],
        paint: { 'circle-radius': 4, 'circle-color': '#fff', 'circle-stroke-color': '#d9480f', 'circle-stroke-width': 2 } });
    } else map.getSource(AREA).setData(fc);
  }
  function clearArea() { ring = []; if (map.getSource(AREA)) paintArea(); }

  async function finishArea() {
    if (ring.length < 3) { say('A polygon needs at least three corners.'); return; }
    if (!within) { say('Area needs the network server.'); return; }
    let j;
    try { j = await within(ring); } catch { say('No answer from the network server.'); return; }
    const [lon, lat] = ring[0];
    const kept = j.kept_early ? `; ${j.kept_early} with early evidence left in` : '';
    if (!j.link_ids?.length) { tell(`Nothing to remove inside that polygon${kept}.`); clearArea(); return; }
    await record({ op: 'delete', link_ids: j.link_ids, to: 'remove',
                   name: `${j.link_ids.length} links, ${j.km} km inside a drawn area`, lon, lat });
    clearArea();
    tell(`Removed ${j.link_ids.length} links (${j.km} km)${kept}. Ctrl+Z withdraws it.`, 9000);
  }

  /* ── clicks ──────────────────────────────────────────────────────────────────── */

  /** An OHM line under this point, while the OHM layer is shown: that click is ohm.js's. */
  function ohmUnder(point) {
    if (!ohmShown()) return false;
    const layers = ['ohm-line', 'ohm-hit'].filter((id) => map.getLayer(id)
      && map.getLayoutProperty(id, 'visibility') !== 'none');
    if (!layers.length) return false;
    return map.queryRenderedFeatures([[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]],
      { layers }).length > 0;
  }

  map.on('click', async (e) => {
    if (tracer().active) return;                    // a click is a point on the line
    if (mode === 'point') { await points()?.click(e.lngLat, e.point); return; }
    if (mode === 'area') {
      const first = ring.length >= 3 && map.project(ring[0]).dist(e.point) < 10;
      if (first) await finishArea();
      else { ring.push([e.lngLat.lng, e.lngLat.lat]); paintArea(); }
      return;
    }
    if (ohmUnder(e.point)) return;                  // an OHM line claims it: adopt, nothing else
    if (guideUnder(e.point)) return;                // so does an Oksanen line (guides.js) with no link of ours there
    const f = net.at(e.point, { removed: mode !== 'realign',
      prefer: ['wipe', 'remove', 'standin', 'split'].includes(mode) ? 'live' : mode === 'putback' ? 'removed' : '' });
    if (!f) { if (!mode) { net.select(null); selection(null); } return; }
    const p = f.properties;
    const needsDetail = ['split', 'delete', 'realign', 'wipe'].includes(mode)
      || (mode === 'remove' && !(p.flag && p.feature_id && p.decision !== 'remove'));
    if (needsDetail && !net.detailed) {
      say('Zoom in to about z10 to use this tool: the whole-country view is simplified.');
      return;
    }
    if (mode === 'rename') {
      net.select(p.link_id);
      selection(f, { rename: true });
    } else if (mode === 'split') {
      if (p.state === 'removed') { say('That link is removed; put it back first.'); return; }
      const ll = here(f, e);
      await record({ op: 'split', link_id: p.link_id, lon: ll[0], lat: ll[1], name: p.name });
    } else if (mode === 'wipe') {
      await wipe(f, e);
    } else if (mode === 'delete') {
      await deleteLink(f, e);
    } else if (mode === 'putback') {
      if (p.state !== 'removed') { tell('That link is already in the network.'); return; }
      await deleteLink(f, e);
    } else if (mode === 'standin') {
      if (!p.flag || !p.feature_id) { say('That is not a canal or reservoir link.'); return; }
      await verdict(f, 'proxy');
    } else if (mode === 'remove') {
      if (p.flag && p.feature_id && p.decision !== 'remove') await verdict(f, 'remove');
      else if (p.state === 'removed') tell('Already removed.');
      else if (!(await removeRun(f, e))) await deleteLink(f, e);
    } else if (mode === 'realign') {
      target = f;
      net.select(p.link_id);
      net.quiet(true);
      paint();
      setTimeout(() => { if (mode === 'realign' && target) tracer().start(); }, 0);
    } else {
      net.select(p.link_id);
      selection(f);
    }
  });

  map.on('mousemove', (e) => {
    pointer = e.point;
    if (mode === 'area' && ring.length) paintArea([e.lngLat.lng, e.lngLat.lat]);
    hovered = tracer().active ? null : net.at(e.point);
  });
  map.getCanvasContainer?.().addEventListener('mouseleave', () => { pointer = null; hovered = null; });
  map.on('moveend', () => { if (notice) { clearTimeout(noticeTimer); notice = null; paint(); } });

  /** The network was redrawn after an edit: what is said about a link (the hover popup, the
   *  selection box, the link P/X would act on) must be about the link as it now is. The popup
   *  is network.js's, so it is asked again the way it was asked first: a pointer move. */
  function refreshed() {
    if (net.selected) {
      const f = net.link(net.selected);
      if (f) selection(f); else { net.select(null); selection(null); }
    }
    if (pointer && !tracer().active) {
      map.fire('mousemove', { point: pointer, lngLat: map.unproject(pointer), originalEvent: null });
    }
  }

  /* ── the key overlay ─────────────────────────────────────────────────────────── */

  function fillKeys() {
    const el = $('keyhelp');
    if (!el || el.dataset.filled) return el;
    const esc = (t) => String(t).replace(/[&<>"]/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
    /* h3 + dl: the page's stylesheet lays #keyhelp out in those (index.html). */
    el.innerHTML = KEYS.map(([group, rows]) => `<h3>${esc(group)}</h3><dl>`
        + rows.map(([k, what]) => `<dt><kbd>${esc(k)}</kbd></dt><dd>${esc(what)}</dd>`).join('')
        + '</dl>').join('')
      + '<p class="note" style="margin-top:.4rem">? or Esc closes this.</p>';
    el.dataset.filled = 'true';
    el.onclick = (e) => { if (e.target === el) el.hidden = true; };
    return el;
  }

  function keyHelp(on) {
    const el = fillKeys();
    if (!el) return false;
    el.hidden = on === undefined ? !el.hidden : !on;
    return true;
  }
  fillKeys();

  /* ── keys ────────────────────────────────────────────────────────────────────── */

  /* Capture, so that the decision is made on what the tracer's own Escape had not yet done. */
  addEventListener('keydown', (e) => {
    if (typingIn(e.target)) return;
    if (e.key === 'Escape' && $('keyhelp') && !$('keyhelp').hidden) {
      $('keyhelp').hidden = true; e.stopImmediatePropagation(); return;
    }
    /* A half-drawn line pins the map. These keys belong to other modules (review.js, ohm.js,
       and N here); refused before they see them, so none of them can fly the map away or hide
       what the line is being drawn against. */
    if (!e.ctrlKey && !e.metaKey && !e.altKey && ['v', 'n', 'o', '[', ']'].includes(e.key.toLowerCase())
        && hasDraft()) {
      e.stopImmediatePropagation();
      e.preventDefault();
      if (!e.repeat) say('Finish or abandon the line first (Enter records it, Esc discards it).');
      return;
    }
    if (e.key !== 'Escape' || tracer().active) return;
    if (mode === 'area' && ring.length) { clearArea(); return; }
    if (mode) setMode(null);
    else if (net.selected) { net.select(null); selection(null); }
  }, true);

  addEventListener('keydown', async (e) => {
    if (typingIn(e.target) || e.altKey || e.repeat) return;
    const key = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && key === 'z' && !e.shiftKey) {
      e.preventDefault();
      if (hasDraft()) tracer().undo(); else await undoLast();
      return;
    }
    if (e.ctrlKey || e.metaKey) return;
    if (mode === 'area') {
      if (e.key === 'Enter') { e.preventDefault(); await finishArea(); return; }
      if (e.key === 'Backspace') { e.preventDefault(); ring.pop(); paintArea(); return; }
    }
    const tool = Object.entries(TOOLS).find(([, t]) => t.key === key)?.[0];
    if (tool) {
      /* Not while a line is being drawn: `d` or `s` must never throw one away. */
      e.preventDefault();
      setMode(tool);
      return;
    }
    if (key === 'n') { net.show(!net.shown); return; }
    if (e.key === '?') { e.preventDefault(); keyHelp(); return; }
    if (['p', 'x', 'u', 'e'].includes(key) && !tracer().active) {
      const f = (hovered?.properties.flag ? hovered : null)
        ?? (net.selected ? net.link(net.selected) : null);
      if (!f) { say('Point at a canal or reservoir link first (or click one).'); return; }
      e.preventDefault();
      await verdict(f, { p: 'proxy', x: 'remove', u: 'unset', e: 'done' }[key]);
    }
  });

  for (const name of Object.keys(TOOLS)) {
    const b = $(`tool-${name}`);
    if (b) b.onclick = () => setMode(name);
  }
  if ($('undoedit')) $('undoedit').onclick = () => undoLast();
  paint();

  return {
    setMode, traceChanged, recorded, paint, tell, refreshed, keyHelp, hasDraft,
    get mode() { return mode; },
    realignTarget: () => (mode === 'realign' ? target : null),
  };
}
