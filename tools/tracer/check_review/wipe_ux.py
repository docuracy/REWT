# Wipe (22 Dec 2026): one click takes out a cut-off patch, refuses water that reaches the sea.
#   .venv/bin/python tools/tracer/serve.py PORT      (PORT >= 9000; never 8765)
#   /usr/bin/python3 tools/tracer/check_review/wipe_ux.py http://127.0.0.1:PORT
# Headless; a fake token; GitHub stubbed, every non-GET to it aborted.
import json, sys, urllib.request
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip('/')
GL = ['--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader']
RES, NONGET = [], []


def check(n, ok, d=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f'  [{str(d)[:300]}]' if d and not ok else ''), flush=True)


def gh(route):
    u = route.request.url
    if route.request.method != 'GET':
        NONGET.append(u); return route.abort()
    b = {'login': 'automated-test'} if u.endswith('/user') else {'permissions': {'push': True}, 'private': False, 'default_branch': 'main'}
    if '/contents' in u: return route.fulfill(status=404, body='{}')
    route.fulfill(status=200, content_type='application/json', body=json.dumps(b))


def api(path, body):
    host = BASE.split('//')[1]
    rq = urllib.request.Request(BASE + path, json.dumps(body).encode(), {'Content-Type': 'application/json', 'Origin': BASE, 'Host': host})
    return json.loads(urllib.request.urlopen(rq, timeout=180).read())


pol = {'flagged': 'removed'}
items = api('/api/review', {'kind': 'isolated', 'events': [], 'policy': pol})['items']
# a patch of several links, small enough to be wholly on screen at z13
it = next((i for i in items if 4 <= i['n_links'] <= 40 and i['km'] < 8), None)
if it is None:
    print('SKIPPED: no isolated patch of 4-40 links is left in the data (the review is finished); nothing was tested'); sys.exit(0)
w, s, e_, n = it['bbox']
with sync_playwright() as pw:
    br = pw.chromium.launch(args=GL)
    ctx = br.new_context(viewport={'width': 1366, 'height': 850})
    p = ctx.new_page(); p.route('https://api.github.com/**', gh)
    errs = []; p.on('pageerror', lambda x: errs.append(str(x)))
    p.add_init_script("if (!sessionStorage.getItem('s')) { sessionStorage.setItem('s','1'); localStorage.clear(); "
                      "localStorage.setItem('rewt_net_view', JSON.stringify(%s)); }" % json.dumps({'lon': (w + e_) / 2, 'lat': (s + n) / 2, 'zoom': 13.2}))
    p.goto(BASE + '/trace/'); p.fill('#token', 'ghp_fake_for_a_test'); p.click('#signin')
    p.wait_for_function("window.rewt && window.rewt.net && window.rewt.net.features().length > 0", timeout=120000); p.wait_for_timeout(2500)
    ev = lambda js, *a: p.evaluate(js, *a)
    events = lambda: ev("""async () => new Promise(r => { const q = indexedDB.open('rewt-tracer'); q.onsuccess = () => {
        const g = q.result.transaction('events').objectStore('events').getAll(); g.onsuccess = () => r(g.result); } })""")
    log = lambda: [x for x in events() if x['act'] in ('edit', 'trace', 'withdraw')]
    px = lambda lon, lat: ev("([a,b]) => { const q = window.rewt.map.project([a,b]); const r = document.getElementById('map').getBoundingClientRect(); return [q.x + r.left, q.y + r.top]; }", [lon, lat])
    F = lambda: ev("window.rewt.net.features()")
    mid = lambda f: f['geometry']['coordinates'][len(f['geometry']['coordinates']) // 2]
    mine = [f for f in F() if f['properties']['link_id'] in set(it['link_ids'])]
    check('the isolated patch is on screen', len(mine) > 1, len(mine))
    check('the Wipe button is there', p.is_visible('#tool-wipe'))
    p.keyboard.press('w'); p.wait_for_timeout(300)
    check('W turns Wipe on', p.get_attribute('#tool-wipe', 'aria-pressed') == 'true')
    n0 = len(log())
    # control: a link that reaches the sea is refused and records nothing
    sea = next((f for f in F() if f['properties'].get('connected') and f['properties']['state'] == 'water' and 'os:' in f['properties']['link_id']
                and 150 < px(*mid(f))[0] < 1200 and 150 < px(*mid(f))[1] < 600), None)
    if sea:
        p.mouse.click(*px(*mid(sea))); p.wait_for_timeout(2500)
        check('wiping water that reaches the sea records nothing', len(log()) == n0, len(log()) - n0)
    first = mine[len(mine) // 2]
    p.mouse.click(*px(*mid(first))); p.wait_for_timeout(300)
    p.wait_for_function("async (n) => (await new Promise(r => { const q = indexedDB.open('rewt-tracer'); q.onsuccess = () => { const g = q.result.transaction('events').objectStore('events').getAll(); g.onsuccess = () => r(g.result.length); } })) > n", arg=n0, timeout=60000)
    d = log()[-1]; pl = d['payload']
    check('one delete event', len(log()) == n0 + 1 and pl.get('op') == 'delete' and pl.get('to') == 'remove', pl.get('op'))
    check('it names the whole patch, not one link', len(pl['link_ids']) == it['n_links'], (len(pl['link_ids']), it['n_links']))
    after = api('/api/review', {'kind': 'isolated', 'events': log(), 'policy': pol})
    check('the patch has left the Unconnected list', all(i['feature_id'] != it['feature_id'] for i in after['items']) and after['total'] == len(items) - 1, (after['total'], len(items)))
    p.keyboard.press('Control+z'); p.wait_for_timeout(1500)
    check('Ctrl+Z withdraws the whole wipe', api('/api/review', {'kind': 'isolated', 'events': [x for x in log() if x['act'] != 'withdraw' and x['uuid'] not in {w2['payload'].get('target') for w2 in log() if w2['act'] == 'withdraw'}], 'policy': pol})['total'] == len(items))
    check('no page errors', not errs, errs[:2])
    check('no non-GET to github', not NONGET, NONGET)
print(f"{sum(RES)}/{len(RES)} passed"); sys.exit(0 if all(RES) else 1)
