# The network editor's behaviour fixes (UX audits, 9 Dec 2026), against a REAL server:
#   .venv/bin/python tools/tracer/serve.py PORT      (PORT >= 9000; never 8765)
#   /usr/bin/python3 tools/tracer/check_review/editor_ux.py http://127.0.0.1:PORT
# Headless. A fake token; GitHub answered by a stub, every non-GET to it aborted; no human
# confirmation is ever recorded (nothing is published: the page holds by default).
import json, sys, urllib.request
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip('/')
GL = ['--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader']
NONGET, RES, ERRS = [], [], []


def check(n, ok, d=''):
    RES.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + n + (f'  [{str(d)[:300]}]' if d and not ok else ''), flush=True)


def gh(route):
    u = route.request.url
    if route.request.method != 'GET':
        NONGET.append(u); return route.abort()
    if u.endswith('/user'): b = {'login': 'automated-test'}
    elif '/contents' in u: return route.fulfill(status=404, body='{}')
    else: b = {'permissions': {'push': True}, 'private': False, 'default_branch': 'main'}
    route.fulfill(status=200, content_type='application/json', body=json.dumps(b))


def outside(route):
    u = route.request.url
    if u.startswith(BASE) or 'unpkg.com' in u: return route.continue_()
    route.fulfill(status=404, body='')


def api(path, body):
    host = BASE.split('//')[1]
    rq = urllib.request.Request(BASE + path, json.dumps(body).encode(),
                                {'Content-Type': 'application/json', 'Origin': BASE, 'Host': host})
    return json.loads(urllib.request.urlopen(rq, timeout=180).read())


with sync_playwright() as pw:
    br = pw.chromium.launch(args=GL)
    ctx = br.new_context(viewport={'width': 1366, 'height': 850})
    ctx.route('**/*', outside)
    p = ctx.new_page()
    p.route('https://api.github.com/**', gh)
    p.on('pageerror', lambda e: ERRS.append(str(e)))
    p.on('console', lambda m: ERRS.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    REQ = []
    p.on('request', lambda r: REQ.append(r.url.split('/api/')[1]) if '/api/' in r.url else None)
    START = {'lon': -3.49, 'lat': 50.69, 'zoom': 12.5}
    p.add_init_script("if (!sessionStorage.getItem('started')) { sessionStorage.setItem('started','1'); "
                      "localStorage.clear(); localStorage.setItem('rewt_net_view', JSON.stringify(%s)); }" % json.dumps(START))
    p.goto(BASE + '/trace/')
    p.fill('#token', 'ghp_fake_for_a_test'); p.click('#signin')

    def ready():
        p.wait_for_function("window.rewt && window.rewt.net && window.rewt.net.features().length > 0", timeout=120000)
        p.wait_for_timeout(1500)
    ready()
    ev = lambda js, *a: p.evaluate(js, *a)
    events = lambda: ev("""async () => new Promise(r => { const q = indexedDB.open('rewt-tracer'); q.onsuccess = () => {
        const g = q.result.transaction('events').objectStore('events').getAll(); g.onsuccess = () => r(g.result); } })""")
    def last():
        return sorted(events(), key=lambda e: (e['created'], e['seq']))[-1]
    F = lambda: ev("window.rewt.net.features()")
    feat = lambda lid: ev("(id) => window.rewt.net.link(id)?.properties ?? null", lid)
    centre = lambda: ev("() => { const c = window.rewt.map.getCenter(); return [c.lng, c.lat]; }")
    def px(lon, lat):
        return ev("([a,b]) => { const q = window.rewt.map.project([a,b]); const r = document.getElementById('map').getBoundingClientRect(); return [q.x + r.left, q.y + r.top]; }", [lon, lat])
    def idle():
        ev("() => new Promise(r => { const m = window.rewt.map; const t = setTimeout(r, 6000); m.once('idle', () => { clearTimeout(t); r(); }); m.triggerRepaint(); })")
    def settle(ms=1200): p.wait_for_timeout(ms)
    mid = lambda f: f['geometry']['coordinates'][len(f['geometry']['coordinates']) // 2]
    def onscreen(f, m=160):
        x, y = px(*mid(f)); return m < x < 1366 - m and m < y < 850 - 260
    advice = lambda: (p.inner_text('#advice') if p.is_visible('#advice') else '')
    hint = lambda: p.inner_text('#toolhint')
    def await_note():
        p.wait_for_function("document.getElementById('changenote').textContent.trim().length > 0", timeout=60000)
        return p.inner_text('#changenote')
    log = lambda: [e for e in events() if e['act'] in ('edit', 'trace', 'withdraw')]
    def wait_more(n):
        p.wait_for_function("async (n) => (await new Promise(r => { const q = indexedDB.open('rewt-tracer'); q.onsuccess = () => { const g = q.result.transaction('events').objectStore('events').getAll(); g.onsuccess = () => r(g.result.length); } })) > n", arg=n, timeout=60000)

    # ---- the harness can fail
    try:
        assert ev("1 + 1") == 3; check('SELF-TEST: a false assertion is caught', False)
    except AssertionError:
        check('SELF-TEST: a false assertion is caught', True)
    check('the page loaded the network here', len(F()) > 50, len(F()))

    # ---- 9: the summary counts YOUR edits; the server's figure is in the title
    p.wait_for_function("document.getElementById('netsum').textContent.includes('your edits')", timeout=60000)
    check('#netsum says "your edits: 0" at the start', 'your edits: 0' in p.inner_text('#netsum'), p.inner_text('#netsum'))
    check('#netsum title keeps the server figure', 'server applied' in (p.get_attribute('#netsum', 'title') or ''), p.get_attribute('#netsum', 'title'))
    check('no change note before any edit (control)', p.inner_text('#changenote').strip() == '')

    # ---- 1 + 14: an edit says what it changed, with one summary and no review requests
    plain = [f for f in F() if not f['properties'].get('flag') and f['properties']['state'] == 'water'
             and f['properties']['link_id'].startswith('os:') and 0.2 < f['properties']['km'] < 3 and onscreen(f)]
    cand = None
    evs = log()
    for f in plain[:40]:
        trial = {'uuid': 'trial-0000', 'act': 'edit', 'payload': {'op': 'delete', 'link_ids': [f['properties']['link_id']], 'to': 'remove'}}
        d = api('/api/diff', {'events': evs + [trial], 'policy': {'flagged': 'removed'}, 'without': ['trial-0000']})
        if d['cut']['km'] > 0.3:
            cand = (f, d); break
    check('found a connected link whose removal cuts water off (server /api/diff)', cand is not None)
    f, d = cand
    lid = f['properties']['link_id']
    n0 = len(events()); REQ.clear()
    p.keyboard.press('d'); settle(300)
    p.mouse.click(*px(*mid(f)))
    note = await_note()
    e = last()
    check('delete recorded', e['payload'].get('op') == 'delete' and lid in e['payload']['link_ids'], e['payload'])
    check('the change note says connected went down and cut off went up', '−' in note and 'connected' in note and '+' in note and 'cut off' in note, note)
    dx = float(p.get_attribute('#changenote', 'data-dx'))
    check('its cut-off figure is the server\'s (diff km = summary delta)', abs(dx - d['cut']['km']) < 0.15, (dx, d['cut']['km']))
    settle(600)
    check('one /api/channels and no /api/summary after the edit (the reply carries it)',
          REQ.count('channels') == 1 and REQ.count('summary') == 0, REQ)
    check('no /api/review requests while the panel is closed', REQ.count('review') == 0, REQ)
    check('#netsum now says "your edits: 1"', 'your edits: 1' in p.inner_text('#netsum'), p.inner_text('#netsum'))
    # Go to it: only when the cut is not all in view; here, test the button's flight if offered
    if p.is_visible('#changego'):
        c0 = centre(); p.click('#changego'); settle(1800); idle()
        cut_states = [feat(x)['state'] if feat(x) else None for x in d['cut']['link_ids'][:30]]
        check('"Go to it" flies to the water this edit cut off', centre() != c0 and 'cutoff' in cut_states, cut_states[:5])
    else:
        print('note: Go to it was not offered here (the cut is all in view)')
    p.keyboard.press('Escape')
    # undo: the note says the reverse; the count goes back
    p.keyboard.press('Control+z')
    p.wait_for_function("document.getElementById('changenote').textContent.includes('+') && document.getElementById('changenote').textContent.includes('connected')", timeout=60000)
    check('Ctrl+Z: the note says it reconnected', '−' in p.inner_text('#changenote') or 'cut off' in p.inner_text('#changenote'), p.inner_text('#changenote'))
    p.wait_for_function("document.getElementById('netsum').textContent.includes('your edits: 0')", timeout=30000)
    check('#netsum back to "your edits: 0" after the withdraw', True)

    # ---- 1: Go to it, forced: an edit at z16 whose cut runs out of the view
    p.keyboard.press('Escape')
    ev("([lon, lat]) => window.rewt.map.jumpTo({center: [lon, lat], zoom: 17})", mid(f)); settle(1500); idle()
    if not feat(lid):
        settle(2000)
    big = feat(lid)
    if big:
        ev("() => { if (window.rewt.editor.mode !== 'delete') window.rewt.editor.setMode('delete'); document.getElementById('changenote').replaceChildren(); }")
        n0 = len(events())
        p.mouse.click(*px(*mid({'geometry': ev("(id) => window.rewt.net.link(id).geometry", lid)})))
        wait_more(n0)
        p.wait_for_function("document.getElementById('changenote').textContent.includes('cut off')", timeout=60000)
        check('the z17 click deleted the link', last()['payload'].get('op') == 'delete', last()['payload'])
        check('a cut mostly out of view offers "Go to it"', p.is_visible('#changego'), p.inner_text('#changenote'))
        if p.is_visible('#changego'):
            z0 = ev("() => window.rewt.map.getZoom()")
            p.click('#changego'); settle(2000); idle(); settle(1500)
            ids = d['cut']['link_ids'][:50]
            st = [feat(x)['state'] for x in ids if feat(x)]
            check('"Go to it" zooms out to the cut-off water, now drawn cut off',
                  ev("() => window.rewt.map.getZoom()") < z0 and st and all(s == 'cutoff' for s in st), (st[:5], z0))
        p.keyboard.press('Escape')
        p.keyboard.press('Control+z'); settle(2500)
    ev("(v) => window.rewt.map.jumpTo({center: [v.lon, v.lat], zoom: v.zoom})", START); settle(1500); idle()

    # ---- 8: the hover popup says what the link is NOW, without the pointer moving
    plain = [g for g in F() if not g['properties'].get('flag') and g['properties']['state'] == 'water'
             and g['properties']['link_id'].startswith('os:') and 0.3 < g['properties']['km'] < 3 and onscreen(g)]
    h = plain[0]; hid = h['properties']['link_id']
    p.mouse.move(*px(*mid(h))); p.wait_for_selector('.maplibregl-popup', timeout=10000)
    before = p.inner_text('.maplibregl-popup')
    check('popup before: reaches an outlet (control)', 'reaches an outlet' in before, before)
    ev("(id) => window.rewt.record({ op: 'delete', link_ids: [id], to: 'remove', name: 'hover test' })", hid)
    p.wait_for_function("document.querySelector('.maplibregl-popup') && document.querySelector('.maplibregl-popup').textContent.includes('removed')", timeout=30000)
    check('popup after the edit says removed, pointer never moved', 'removed' in p.inner_text('.maplibregl-popup'), p.inner_text('.maplibregl-popup'))
    p.keyboard.press('Control+z'); settle(2500)

    # ---- 6: a notice is not a warning; it clears itself
    rm = ev("(id) => window.rewt.record({ op: 'delete', link_ids: [id], to: 'remove', name: 'notice test' })", hid); settle(1500)
    p.mouse.move(5, 5)
    p.keyboard.press('k'); settle(300)
    g = {'geometry': ev("(id) => window.rewt.net.link(id).geometry", hid)}
    p.mouse.click(*px(*mid(g))); settle(500)
    check('"Already removed." is a notice in the tool hint, not a warning', 'Already removed' in hint() and 'Already removed' not in advice(), (hint(), advice()))
    p.wait_for_timeout(5600)
    check('and it is gone after ~5 s', 'Already removed' not in hint(), hint())
    p.keyboard.press('Escape'); settle(300)
    check('Esc says nothing ("Tool off." dropped)', 'Tool off' not in advice() and 'Tool off' not in hint() and 'Tool off' not in p.inner_text('#status'))
    p.keyboard.press('Control+z'); settle(2500)

    # ---- 4 + 5: a half-drawn line pins the map; one Enter finishes and records
    p.keyboard.press('t'); settle(400)
    check('Draw hint: one Enter finishes and records; Ctrl+Z withdraws', 'finishes and records' in hint() and 'Ctrl+Z' in hint(), hint())
    p.mouse.click(600, 420); settle(250); p.mouse.click(700, 400); settle(400)
    check('"Record this trace" is hidden while drawing', not p.is_visible('#record'))
    c0 = centre(); ohm0 = ev("() => document.getElementById('ohmshow').getAttribute('aria-pressed')")
    for k in ['v', ']', 'o', 'n']:
        p.keyboard.press(k); settle(250)
    check('with a draft: V does not open the review list', not p.is_visible('#reviewbody'))
    check('with a draft: O does not toggle OHM, N does not hide the network',
          ev("() => document.getElementById('ohmshow').getAttribute('aria-pressed')") == ohm0 and ev("() => window.rewt.net.shown"))
    check('with a draft: the map did not move', centre() == c0)
    check('and the refusal is a warning', 'Finish or abandon' in advice(), advice())
    n0 = len(events())
    p.keyboard.press('Enter'); wait_more(n0); settle(1500)
    check('one Enter finished AND recorded the trace', last()['act'] == 'trace' and len(events()) == n0 + 1, last()['act'])
    # moving the map withdraws the refusal
    ev("() => window.rewt.map.panBy([5, 5], {duration: 0})"); settle(500)
    check('a refusal is withdrawn when the map moves', 'Finish or abandon' not in advice(), advice())
    p.keyboard.press('Control+z'); settle(2500)
    p.keyboard.press('Escape'); p.keyboard.press('Escape'); settle(300)
    p.keyboard.press('v'); settle(1500)
    check('control: without a draft V opens the review list', p.is_visible('#reviewbody'))

    # ---- 7 + 14: a verdict works with a tool on; one list refresh and the counts once
    p.click('#reviewtab-canal'); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of')", timeout=60000)
    settle(1500); idle()
    p.keyboard.press('k'); settle(300)
    item = ev("() => document.getElementById('reviewitem').textContent")
    n0 = len(events()); REQ.clear()
    p.click('#reviewproxy'); wait_more(n0); settle(2500)
    e = last()
    check('with the Remove tool on, the review Stand-in records (no draft, so allowed)', e['payload'].get('op') == 'review' and e['payload'].get('verdict') == 'proxy', e['payload'])
    rv = [r for r in REQ if r == 'review']
    check('a verdict: the list once from the edit, the two other counts once', len(rv) == 3, REQ)
    p.keyboard.press('Escape')
    p.keyboard.press('Control+z'); settle(2500)

    # ---- 2: cut-off pieces: no verdicts, the break, the exact highlight
    p.click('#reviewtab-cutoff'); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of')", timeout=60000)
    settle(2000); idle(); settle(1500)
    check('cut-off: Stand-in and Remove hidden', not p.is_visible('#reviewproxy') and not p.is_visible('#reviewremove'))
    check('cut-off: Go to the break offered', p.is_visible('#reviewbreak') and not p.is_disabled('#reviewbreak'))
    cut = api('/api/review', {'kind': 'cutoff', 'events': log(), 'policy': {'flagged': 'removed'}, 'limit': 1})['items'][0]
    check('server: a cut-off item carries break and link_ids', 'break' in cut and cut['link_ids'], list(cut))
    lit = ev("() => [...new Set(window.rewt.map.queryRenderedFeatures({layers:['review-links']}).map(f => f.properties.link_id))]")
    check('exactly its links are highlighted', lit and set(lit) <= set(cut['link_ids']), (lit[:5], cut['link_ids'][:5]))
    p.click('#reviewbreak'); settle(2500); idle()
    c = centre()
    check('Go to the break flies there', abs(c[0] - cut['break']['lon']) < 0.002 and abs(c[1] - cut['break']['lat']) < 0.002, (c, cut['break']))

    # ---- 13: the reservoir tab: one set of buttons, no second box
    p.click('#reviewtab-reservoir'); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of')", timeout=60000)
    settle(2500)
    check('reservoir: no second box, one set of verdict buttons', ev("() => !document.getElementById('reservoirctrl')") and p.is_visible('#reviewproxy'))
    p.wait_for_function("document.querySelector('#reviewitem').textContent.includes('teal') || document.querySelector('#reviewitem').textContent.includes('outline')", timeout=60000)
    check('its outline facts are in the review item', True)
    clip = ev("() => [...document.querySelectorAll('#reviewctrl button')].filter(b => b.offsetParent && b.scrollWidth > b.clientWidth + 1).map(b => b.id)")
    check('no review button label clipped (real page CSS)', not clip, clip)
    check('no "Proxy" left in the review panel', 'Proxy' not in p.inner_text('#reviewctrl'), p.inner_text('#reviewctrl'))

    # ---- 3: an OHM line under the pointer claims the click
    p.keyboard.press('v'); settle(300)
    ev("(v) => window.rewt.map.jumpTo({center: [v.lon, v.lat], zoom: 13.5})", START); settle(1500)
    p.keyboard.press('o')
    p.wait_for_function("window.rewt.map.getLayer('ohm-line') && window.rewt.map.querySourceFeatures('ohm').length > 0", timeout=60000)
    settle(1500); idle()
    spot = ev("""() => { const m = window.rewt.map; const W = m.getCanvas().clientWidth, H = m.getCanvas().clientHeight;
        for (const f of m.queryRenderedFeatures({layers:['ohm-line']})) {
          if (f.properties.adopted === true) continue;
          const c = f.geometry.type === 'LineString' ? f.geometry.coordinates : f.geometry.coordinates[0];
          for (const q of c) { const s = m.project(q); if (s.x > 200 && s.x < W - 200 && s.y > 200 && s.y < H - 300) {
            const net = window.rewt.net.at(s); return {x: s.x, y: s.y, id: f.properties.ohm_id, net: net ? net.properties.link_id : null}; } } }
        return null; }""")
    check('an unadopted OHM line is in view', spot is not None)
    r = ev("() => document.getElementById('map').getBoundingClientRect().toJSON()")
    p.keyboard.press('d'); settle(300)
    n0 = len(events())
    p.mouse.click(r['x'] + spot['x'], r['y'] + spot['y']); wait_more(n0); settle(2500)
    new = sorted(events(), key=lambda e: (e['created'], e['seq']))[n0:]
    check('Delete on, click on an OHM line: it is adopted and nothing is deleted',
          [x['payload'].get('op') for x in new] == ['adopt'], [x['payload'] for x in new])
    p.keyboard.press('Control+z'); settle(2500)
    # control: the same click with OHM hidden goes to the tool
    p.keyboard.press('o'); settle(500)
    if spot['net']:
        n0 = len(events())
        p.mouse.click(r['x'] + spot['x'], r['y'] + spot['y']); settle(2500)
        new = sorted(events(), key=lambda e: (e['created'], e['seq']))[n0:]
        check('control: OHM hidden, the same click deletes the network link', [x['payload'].get('op') for x in new] == ['delete'], [x['payload'] for x in new])
        p.keyboard.press('Control+z'); settle(2500)
    else:
        print('note: no network link under that OHM point; the hidden-layer control is skipped')
    p.keyboard.press('Escape')

    # ---- 10: the key overlay
    p.keyboard.press('?'); settle(200)
    kh = p.inner_text('#keyhelp') if p.is_visible('#keyhelp') else ''
    check('? opens the key overlay with every key', all(k in kh for k in ['Stand-in', 'Ctrl+Z', 'finish AND record', 'Put back', '[ ]', 'Esc', '?']), kh[:200])
    check('the overlay no longer says "Enter again records"', 'Enter again' not in kh)
    p.keyboard.press('Escape'); settle(200)
    check('Esc closes it', not p.is_visible('#keyhelp'))

    # ---- 12: the composited default sheet is not announced as blank
    comp = ev("() => window.rewt.backdrops().find(l => l.composited)?.id ?? null")
    ev("(id) => { const s = document.getElementById('backdrop'); s.value = id; s.dispatchEvent(new Event('change')); }", comp); settle(1500)
    check('composited sheet over Devon: no "blank here" warning', 'blank here' not in advice(), advice())
    ev("() => window.rewt.map.jumpTo({center: [-12.0, 49.0], zoom: 11})"); settle(800)
    ev("(id) => { const s = document.getElementById('backdrop'); s.value = id; s.dispatchEvent(new Event('change')); }", comp); settle(1000)
    check('control: over the open sea it is announced', 'blank here' in advice(), advice())
    ev("(v) => window.rewt.map.jumpTo({center: [v.lon, v.lat], zoom: v.zoom})", START); settle(1500)

    # ---- 11: the review panel and OHM come back as they were, without flying
    p.keyboard.press('o'); settle(300)
    p.keyboard.press('v'); settle(1500)
    p.click('#reviewtab-reservoir'); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of')", timeout=60000)
    settle(2500); idle()
    held = p.inner_text('#reviewitem').split('\n')[0]
    st = json.loads(ev("() => localStorage.getItem('rewt_review_state')"))
    check('state kept: open, reservoir', st['open'] and st['kind'] == 'reservoir' and st['feature_id'], st)
    ev("() => window.rewt.map.jumpTo({center: [-3.40, 50.72], zoom: 12})"); settle(1500)
    c0 = centre()
    p.reload(); ready(); settle(3000)
    p.wait_for_function("document.querySelector('#reviewitem') && document.querySelector('#reviewitem').textContent.length > 5", timeout=60000)
    settle(1500)
    check('after reload: review open on the reservoir tab, same item', p.is_visible('#reviewbody') and p.get_attribute('#reviewtab-reservoir', 'aria-pressed') == 'true'
          and p.inner_text('#reviewitem').split('\n')[0] == held, p.inner_text('#reviewitem')[:80])
    check('after reload: OHM on', ev("() => document.getElementById('ohmshow').getAttribute('aria-pressed')") == 'true')
    c1 = centre()
    check('after reload: the map did not fly', abs(c1[0] - c0[0]) < 1e-4 and abs(c1[1] - c0[1]) < 1e-4, (c0, c1))

    check('no page errors', not [x for x in ERRS if 'Offscreen' not in x], ERRS[:3])
    check('nothing sent to GitHub', not NONGET, NONGET)
    p.screenshot(path='/tmp/claude-1000/s/336678991875/scratchpad/x_end.png')
    print(f'{sum(RES)}/{len(RES)} passed')
    br.close()
sys.exit(0 if all(RES) else 1)
