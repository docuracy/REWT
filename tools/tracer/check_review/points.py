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
    last = lambda: sorted(events(), key=lambda e: (e['created'], e['seq']))[-1]
    def px(lon, lat):
        return ev("([a,b]) => { const q = window.rewt.map.project([a,b]); const r = document.getElementById('map').getBoundingClientRect(); return [q.x + r.left, q.y + r.top]; }", [lon, lat])
    # Acorne Bridge (Hampshire), as the Crossings queue has it
    ev("() => window.rewt.map.jumpTo({center: [-1.40196, 50.90454], zoom: 15})"); p.wait_for_timeout(2500)
    p.wait_for_function("window.rewt.map.getSource('infra-pts') && window.rewt.map.getSource('infra-pts')._data.features.length > 0", timeout=60000)
    n = ev("() => window.rewt.map.getSource('infra-pts')._data.features.length")
    check('points are drawn at z15', n > 0, n)
    p.keyboard.press('g'); p.wait_for_timeout(400)
    check('G turns the Points tool on', 'Points' in p.inner_text('#toolhint') and p.is_visible('#pointbox'))
    f = ev("() => window.rewt.map.getSource('infra-pts')._data.features.find(f => /Acorne/.test(f.properties.name))")
    check('Acorne Bridge is among them', f is not None)
    x, y = px(*f['geometry']['coordinates']); p.mouse.click(x, y); p.wait_for_timeout(500)
    check('clicking it selects it and offers Move/Remove', p.is_visible('#pt_move') and 'Acorne' in p.inner_text('#pointbox'), p.inner_text('#pointbox'))
    p.click('#pt_move'); p.wait_for_timeout(200)
    nx, ny = x + 60, y - 40; p.mouse.click(nx, ny)
    p.wait_for_function("() => [...window.rewt.map.getSource('infra-pts')._data.features].some(f => f.properties.moved)", timeout=90000)
    e = last()
    check('a move event was recorded', e['payload']['op'] == 'infra' and e['payload']['to'] == 'move' and e['payload']['infra_id'] == f['properties']['id'], e['payload'])
    g = ev("() => window.rewt.map.getSource('infra-pts')._data.features.find(f => f.properties.id === %r)" % f['properties']['id'])
    mx, my = px(*g['geometry']['coordinates'])
    check('the server returns it at the new place', abs(mx - nx) < 4 and abs(my - ny) < 4 and g['properties']['moved'], (mx, my, nx, ny))
    # add
    p.click('#pt_x'); p.mouse.click(x - 120, y + 120); p.wait_for_selector('#pt_ok')
    p.select_option('#pt_type', 'ford'); p.fill('#pt_name', 'Test ford'); p.fill('#pt_hi', '1300'); p.click('#pt_ok')
    p.wait_for_function("() => window.rewt.map.getSource('infra-pts')._data.features.some(f => f.properties.name === 'Test ford')", timeout=90000)
    e = last(); P = e['payload']
    check('an add event was recorded', P['op'] == 'infra' and P['to'] == 'add' and P['type'] == 'ford' and P['infra_name'] == 'Test ford' and P['latest'] == 1300, P)
    check('and the new point is drawn and selected', ev("() => window.rewt.map.getSource('infra-pts')._data.features.some(f => f.properties.name === 'Test ford' && f.properties.pre1550)"))
    p.click('#pt_rm')
    p.wait_for_function("() => !window.rewt.map.getSource('infra-pts')._data.features.some(f => f.properties.name === 'Test ford')", timeout=90000)
    check('Remove records and the point goes', last()['payload']['to'] == 'remove' and not ev("() => window.rewt.map.getSource('infra-pts')._data.features.some(f => f.properties.name === 'Test ford')"))
    p.keyboard.press('Escape'); p.wait_for_timeout(300)
    check('Esc leaves the tool', not p.is_visible('#pointbox'))
    check('no non-GET to GitHub, no page errors', not NONGET and not [e for e in ERRS if 'OffscreenCanvas' not in e and 'compositeTile' not in e], (NONGET, ERRS))
    br.close()
print(sum(RES), '/', len(RES))
