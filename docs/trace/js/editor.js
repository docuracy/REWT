/**
 * The tools that edit the network (D-125): Draw, Realign, Split, Delete, and the verdict keys
 * on a flagged link. Ported from the sibling repository's tracer (`beat`), as far as they
 * apply to a line network:
 *
 *   T  Draw      the spline tracer; Enter finishes, Enter again records, the tool stays on
 *   R  Realign   click a link, then draw where it really runs; recording replaces its
 *                geometry (the id is kept) and the tool stays on for the next. beat's
 *                Realign removes "the line between the trace's two ends"; here the link is
 *                named first, because a link is the unit the log can refer to.
 *   S  Split     click a link: it is cut in two at the point nearest the click
 *   D  Delete    click a link to take it out; click a removed one to put it back
 *   P / X / U    on a flagged (canal or reservoir) link under the pointer, or selected:
 *                accept as a stand-in for a lost channel / remove / back to unreviewed
 *   N            show or hide the network
 *   Ctrl+Z       withdraw the last recorded op (a `withdraw` event; nothing is erased)
 *   Esc          leave the tool (after the tracer's own two Escapes)
 *
 * With no tool on, a click selects a link and says what it is. Joining at nodes is the
 * server's: an end within `trace_snap_m` of a node or a link joins it. This module records
 * nothing itself; it calls `record(op)` (app.js) and the log is the record.
 */

import { typingIn } from './tracer.js';
import { nearestOn } from './network.js';

const TOOLS = {
  draw: { key: 't', hint: 'Draw: click along the channel; Enter finishes, Enter again records. '
    + 'Ends within the snap distance of the network join it.' },
  realign: { key: 'r', hint: 'Realign: click the link that is in the wrong place, then draw where '
    + 'it really runs. Recording replaces its geometry.' },
  split: { key: 's', hint: 'Split: click a link where it should be cut in two.' },
  putback: { key: 'b', hint: 'Put back: click a removed link to restore it (a link you removed yourself '
    + 'is simply un-removed).' },
  standin: { key: 'i', hint: 'Stand in: click a canal or reservoir link to accept its whole stretch as '
    + 'a stand-in for a lost channel.' },
  remove: { key: 'k', hint: 'Remove: click a link to take it out; on a canal or reservoir the whole '
    + 'stretch goes.' },
  delete: { key: 'd', hint: 'Delete: click a link to take it out; click a removed one to put it back.' },
};

export function createEditor({ map, tracer, net, record, say, undoLast }) {
  const $ = (id) => document.getElementById(id);
  let mode = null;
  let target = null;        // Realign: the link being redrawn (a feature)
  let switching = false;
  let hovered = null;       // the link under the pointer

  const hasDraft = () => (tracer().active && tracer().result().controlPoints.length > 0);

  function paint() {
    for (const [name, t] of Object.entries(TOOLS)) {
      const b = $(`tool-${name}`);
      if (!b) continue;
      b.setAttribute('aria-pressed', String(mode === name));
      b.classList.toggle('on', mode === name);
      b.title = `${t.hint} (${t.key.toUpperCase()})`;
    }
    const hint = $('toolhint');
    if (hint) {
      hint.textContent = !mode ? 'No tool on: click a link to see what it is and what can be said of it.'
        : mode === 'realign' && target
          ? `Realign ${target.properties.name || 'the link'}: now draw where it really runs. `
            + 'Enter finishes, Enter again records; Esc to choose another link.'
          : TOOLS[mode].hint;
      if (mode && !net.detailed) {
        hint.textContent += ' (The whole-country view is up: zoom in to about z10 to use this tool; '
          + 'selecting, Stand in, Remove on a canal and Put back work here.)';
      }
    }
    $('assistnote')?.toggleAttribute('hidden', mode !== 'draw' && !(mode === 'realign' && target));
    for (const id of ['finish', 'abandon', 'record', 'undo']) {
      $(id)?.toggleAttribute('hidden', !(mode === 'draw' || (mode === 'realign' && target)));
    }
    if ($('record')) $('record').textContent = mode === 'realign' ? 'Record realign' : 'Record this trace';
    if ($('undo')) $('undo').textContent = 'Drop point';
  }

  function setMode(next) {
    if (next === mode) next = null;
    if (next === 'draw' && !net.detailed) {
      say('Zoom in to about z10 to draw: the whole-country view leaves out the small channels.');
      return false;
    }
    if (hasDraft()) { say('Finish or abandon the line first.'); return false; }
    switching = true;
    try {
      if (tracer().active) { tracer().cancel(); tracer().stop(); }
      mode = next;
      target = null;
      net.select(null);
      selection(null);
      if (mode === 'draw') tracer().start();
      net.quiet(mode === 'draw');
      map.getCanvas().style.cursor = mode && mode !== 'draw'
        ? 'pointer' : '';
    } finally { switching = false; }
    paint();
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

  function selection(f) {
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
      if (p.decision) add('Unreview (U)', () => verdict(f, 'unset'), 'Back to unreviewed');
    }
    add(p.state === 'removed' ? 'Put back' : 'Delete link', () => deleteLink(f));
    add('Close', () => { net.select(null); selection(null); });
    box.appendChild(row);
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
                   lon, lat });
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

  /* ── clicks ──────────────────────────────────────────────────────────────────── */

  map.on('click', async (e) => {
    if (tracer().active) return;                    // a click is a point on the line
    const f = net.at(e.point, { removed: mode !== 'realign' });
    if (!f) { if (!mode) { net.select(null); selection(null); } return; }
    const p = f.properties;
    const needsDetail = ['split', 'delete', 'realign'].includes(mode)
      || (mode === 'remove' && !(p.flag && p.feature_id && p.decision !== 'remove'));
    if (needsDetail && !net.detailed) {
      say('Zoom in to about z10 to use this tool: the whole-country view is simplified.');
      return;
    }
    if (mode === 'split') {
      if (p.state === 'removed') { say('That link is removed; put it back first.'); return; }
      const ll = here(f, e);
      await record({ op: 'split', link_id: p.link_id, lon: ll[0], lat: ll[1], name: p.name });
    } else if (mode === 'delete') {
      await deleteLink(f, e);
    } else if (mode === 'putback') {
      if (p.state !== 'removed') { say('That link is already in the network.'); return; }
      await deleteLink(f, e);
    } else if (mode === 'standin') {
      if (!p.flag || !p.feature_id) { say('That is not a canal or reservoir link.'); return; }
      await verdict(f, 'proxy');
    } else if (mode === 'remove') {
      if (p.flag && p.feature_id && p.decision !== 'remove') await verdict(f, 'remove');
      else if (p.state === 'removed') say('Already removed.');
      else await deleteLink(f, e);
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

  map.on('mousemove', (e) => { hovered = tracer().active ? null : net.at(e.point); });

  /* ── keys ────────────────────────────────────────────────────────────────────── */

  /* Capture, so that the decision is made on what the tracer's own Escape had not yet done. */
  addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || typingIn(e.target) || tracer().active) return;
    if (mode) { setMode(null); say('Tool off.'); }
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
    const tool = Object.entries(TOOLS).find(([, t]) => t.key === key)?.[0];
    if (tool) {
      /* Not while a line is being drawn: `d` or `s` must never throw one away. */
      e.preventDefault();
      setMode(tool);
      return;
    }
    if (key === 'n') { net.show(!net.shown); return; }
    if (['p', 'x', 'u'].includes(key) && !tracer().active) {
      const f = (hovered?.properties.flag ? hovered : null)
        ?? (net.selected ? net.link(net.selected) : null);
      if (!f) { say('Point at a canal or reservoir link first (or click one).'); return; }
      e.preventDefault();
      await verdict(f, { p: 'proxy', x: 'remove', u: 'unset' }[key]);
    }
  });

  for (const name of Object.keys(TOOLS)) {
    const b = $(`tool-${name}`);
    if (b) b.onclick = () => setMode(name);
  }
  if ($('undoedit')) $('undoedit').onclick = () => undoLast();
  paint();

  return {
    setMode, traceChanged, recorded, paint,
    get mode() { return mode; },
    realignTarget: () => (mode === 'realign' ? target : null),
  };
}
