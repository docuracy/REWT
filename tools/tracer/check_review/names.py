# The Names queue (unnamed traces, in drawing order), against a REAL server:
#   .venv/bin/python tools/tracer/serve.py PORT      (PORT >= 9000; never 8765)
#   /usr/bin/python3 tools/tracer/check_review/names.py http://127.0.0.1:PORT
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
    p.keyboard.press('v'); p.wait_for_timeout(500); p.screenshot(path='/tmp/claude-1000/s/336678991875/scratchpad/names0.png')
    p.evaluate("document.querySelector('#reviewtab-names').click()"); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes(' of ')", timeout=60000)
    pos = lambda: p.inner_text('#reviewpos')
    total0 = int(pos().split(' of ')[1].split(' ')[0])
    check('the Names tab lists unnamed traces', total0 > 10, pos())
    check('the naming row is shown, Reviewed is offered', p.is_visible('#reviewname') and p.is_visible('#reviewdone') and p.is_visible('#reviewbreak'))
    first = ev("() => document.querySelector('#reviewitem').innerText")
    hint = p.query_selector_all('#reviewhints button')
    if hint:
        hint[0].click()
        check('a hint button fills the name', p.input_value('#reviewname') == hint[0].inner_text())
    p.fill('#reviewname', 'Test Brook'); p.evaluate("document.querySelector('#reviewnameok').click()")
    p.wait_for_function("(t) => { const n = +document.querySelector('#reviewpos').textContent.split(' of ')[1].split(' ')[0]; return n < t }", arg=total0, timeout=120000)
    e = last()
    check('one rename event, for that run', (e.get('payload') or {}).get('op') == 'rename' and e['payload']['new_name'] == 'Test Brook', e)
    check('the next item is on screen', ev("() => document.querySelector('#reviewitem').innerText") != first)
    check('the last name is one click away', any(b.inner_text() == 'Test Brook' for b in p.query_selector_all('#reviewhints button')))
    check('no page errors', not [x for x in ERRS if 'OffscreenCanvas' not in x and 'WebGL' not in x], ERRS[:3])
    check('nothing sent to GitHub', not NONGET)
    br.close()
print(sum(RES), '/', len(RES)); sys.exit(0 if all(RES) else 1)
