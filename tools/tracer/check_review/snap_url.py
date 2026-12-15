# B1 editor UI test against a fake or real /api server. Never a real token; non-GET to GitHub aborted.
import json, sys, time
from playwright.sync_api import sync_playwright
BASE = sys.argv[1]            # e.g. http://127.0.0.1:9473
OUT = '/tmp/claude-1000/s/336678991875/scratchpad/b1/'
GL = ['--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader']
NONGET = []; RES = []; ERRS = []
def check(n, ok, d=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f'  [{d}]' if d and not ok else ''), flush=True)
def gh(route):
    u = route.request.url
    if route.request.method != 'GET': NONGET.append(u); return route.abort()
    if u.endswith('/user'): b = {'login': 'automated-test'}
    elif '/contents' in u: return route.fulfill(status=404, body='{}')
    else: b = {'permissions': {'push': True}, 'private': False, 'default_branch': 'main'}
    route.fulfill(status=200, content_type='application/json', body=json.dumps(b))
def outside(route):
    u = route.request.url
    if u.startswith(BASE) or 'unpkg.com' in u: return route.continue_()
    route.fulfill(status=404, body='')
with sync_playwright() as pw:
    b = pw.chromium.launch(args=GL)
    ctx = b.new_context(viewport={'width': 1366, 'height': 800})
    ctx.route('**/*', outside)
    p = ctx.new_page()
    p.route('https://api.github.com/**', gh)
    p.on('pageerror', lambda e: ERRS.append(str(e)))
    p.on('console', lambda m: ERRS.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    reqs = []
    p.on('request', lambda r: reqs.append((r.method, r.url, r.post_data)) if '/api/' in r.url else None)
    p.add_init_script("localStorage.setItem('rewt_net_view', JSON.stringify({lon:-3.49,lat:50.69,zoom:12.5}))")
    p.goto(BASE + '/trace/#map=13.50/53.80000/-1.55000')
    p.fill('#token', 'ghp_fake_for_a_test'); p.click('#signin')
    p.wait_for_function("window.rewt && window.rewt.net && window.rewt.net.features().length > 0", timeout=60000)
    p.wait_for_timeout(1500)
    c = p.evaluate("(() => { const c = window.rewt.map.getCenter(); return [c.lng, c.lat, window.rewt.map.getZoom()]; })()")
    check('the address sets the view (not the remembered one)', abs(c[0]+1.55)<1e-3 and abs(c[1]-53.8)<1e-3 and abs(c[2]-13.5)<0.01, c)
    p.evaluate("window.rewt.map.jumpTo({center:[-1.5, 53.81], zoom: 12})"); p.wait_for_timeout(1200)
    h = p.evaluate("location.hash")
    check('the address follows the map', h.startswith('#map=12.00/53.81000/-1.50000'), h)
    p.goto(BASE + '/trace/#map=11.00/53.70000/-1.60000'); p.wait_for_timeout(1500)
    c = p.evaluate("(() => { const c = window.rewt.map.getCenter(); return [c.lng, c.lat, window.rewt.map.getZoom()]; })()")
    check('a changed address moves the map', abs(c[0]+1.6)<1e-3 and abs(c[2]-11)<0.01, c)
    p.evaluate("window.rewt.map.jumpTo({center:[-3.49, 50.69], zoom: 12.5})"); p.wait_for_timeout(1000)
    p.wait_for_function("window.rewt.net.features().length > 60", timeout=30000); p.wait_for_timeout(1500)
    ev = lambda: p.evaluate("""async () => new Promise(r => { const q = indexedDB.open('rewt-tracer'); q.onsuccess = () => {
        const g = q.result.transaction('events').objectStore('events').getAll(); g.onsuccess = () => r(g.result); } })""")
    def px(lon, lat):
        return p.evaluate("([a,b]) => { const q = window.rewt.map.project([a,b]); const r = document.getElementById('map').getBoundingClientRect(); return [q.x + r.left, q.y + r.top]; }", [lon, lat])
    inside = lambda q: 450 < q[0] < 1250 and 150 < q[1] < 650
    print('features', p.evaluate('window.rewt.net.features().length'), p.evaluate('window.rewt.map.getZoom()'), p.evaluate('window.rewt.map.getCenter().lat'))
    ends = []
    for f in p.evaluate("window.rewt.net.features()"):
        if f['properties']['state'] == 'removed' or not f['properties']['link_id'].startswith('os:'): continue
        for ll in (f['geometry']['coordinates'][0], f['geometry']['coordinates'][-1]):
            q = px(*ll)
            if inside(q): ends.append((q, ll))
    pick = []
    for q, ll in sorted(ends, key=lambda t: t[0][0]):
        if all(abs(q[0]-r[0][0]) + abs(q[1]-r[0][1]) > 120 for r in pick): pick.append((q, ll))
    check('three link ends to draw beside', len(pick) >= 3, len(pick))
    A, B, C = pick[0][1], pick[len(pick)//2][1], pick[-1][1]
    def near(ll, dx=4, dy=3):
        q = px(*ll); return q[0]+dx, q[1]+dy
    p.keyboard.press('t'); p.wait_for_timeout(600)
    n0 = len(ev())
    for ll in (A, B, C):
        p.mouse.click(*near(ll)); p.wait_for_timeout(500)
    p.keyboard.press('Enter'); p.wait_for_timeout(2500)
    e = sorted(ev(), key=lambda e: (e['created'], e['seq']))[-1]
    ok = e['act'] == 'trace'
    check('a trace was recorded', ok and len(ev()) == n0 + 1, e['act'])
    if ok:
        d = json.loads(e['payload']['annotation']['body'][2]['value'])
        sn = d.get('snapped_to') or []
        print('snapped_to', sn, d.get('control_origin'), d.get('control_points'), [A, B, C], d.get('nosnap_points'))
        check('first point snapped', sn and sn[0] in ('node', 'edge'), sn)
        check('middle point did NOT snap', len(sn) >= 3 and sn[1] is None, sn)
        check('last point snapped on finishing', len(sn) >= 3 and sn[-1] in ('node', 'edge'), sn)
    check('no page errors', not [x for x in ERRS if 'Offscreen' not in x], ERRS[:3])
    check('nothing sent to GitHub', not NONGET)
    print(sum(RES), '/', len(RES))
    b.close()
