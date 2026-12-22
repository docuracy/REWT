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
    p.goto(BASE + '/trace/')
    p.fill('#token', 'ghp_fake_for_a_test'); p.click('#signin')
    p.wait_for_function("window.rewt && window.rewt.net && window.rewt.net.features().length > 0", timeout=60000)
    p.wait_for_timeout(1500)
    ev = lambda: p.evaluate("""async () => new Promise(r => { const q = indexedDB.open('rewt-tracer'); q.onsuccess = () => {
        const g = q.result.transaction('events').objectStore('events').getAll(); g.onsuccess = () => r(g.result); } })""")
    sumtxt = lambda: p.inner_text('#netsum')
    feat = lambda lid: p.evaluate("(id) => window.rewt.net.link(id)?.properties ?? null", lid)
    def px(lon, lat):
        return p.evaluate("([a,b]) => { const q = window.rewt.map.project([a,b]); const r = document.getElementById('map').getBoundingClientRect(); return [q.x + r.left, q.y + r.top]; }", [lon, lat])
    def settle(): p.wait_for_timeout(2500)
    def lastev(): return (ev() or [None])[-1] if False else sorted(ev(), key=lambda e: (e['created'], e['seq']))[-1]

    def click_link(f):
        c = f['geometry']['coordinates']; m = c[len(c)//2]; p.mouse.click(*px(*m)); settle()
    F = lambda: p.evaluate("window.rewt.net.features()")
    flagged = [f for f in F() if f['properties']['flag']=='canal' and f['properties']['feature_id'] and not f['properties']['decision']]
    check('a flagged canal link exists here', len(flagged) > 0)
    f0 = flagged[0]; fid = f0['properties']['feature_id']; lid = f0['properties']['link_id']
    n0 = len(ev())
    p.keyboard.press('i'); settle(); click_link(f0)
    e = lastev(); check('stand-in mode: one click records review proxy', e['act']=='edit' and e['payload'].get('op')=='review' and e['payload'].get('verdict')=='proxy' and e['payload'].get('feature_id')==fid, e)
    check('stand-in: link now shows decision proxy', feat(lid)['decision']=='proxy', feat(lid))
    p.keyboard.press('Escape'); p.keyboard.press('k'); settle()
    f1 = [f for f in F() if f['properties']['link_id']==lid][0]
    click_link(f1)
    e = lastev(); check('remove mode on a flagged link: review remove', e['payload'].get('op')=='review' and e['payload'].get('verdict')=='remove', e)
    plain = [f for f in F() if not f['properties']['flag'] and f['properties']['state'] in ('water','cutoff') and f['properties']['link_id'].startswith('os:') and 200 < f['properties']['km']*1000 < 3000 and 150 < px(*f['geometry']['coordinates'][len(f['geometry']['coordinates'])//2])[0] < 1200 and 150 < px(*f['geometry']['coordinates'][len(f['geometry']['coordinates'])//2])[1] < 650]
    pl = plain[0]; click_link(pl)
    e = lastev(); check('remove mode on a plain link: delete', e['payload'].get('op')=='delete' and pl['properties']['link_id'] in e['payload']['link_ids'], e)
    check('plain link now removed', feat(pl['properties']['link_id'])['state']=='removed')
    p.keyboard.press('k'); p.keyboard.press('b'); settle()
    pl2 = [f for f in F() if f['properties']['link_id']==pl['properties']['link_id']][0]
    click_link(pl2)
    e = lastev(); check('put back mode: restores/unsets the removal', (e['payload'].get('to') in ('unset','restore')), e)
    check('plain link back in the network', feat(pl['properties']['link_id'])['state']!='removed')
    check('no page errors', not [x for x in ERRS if 'Offscreen' not in x], ERRS[:3])
    check('nothing sent to GitHub', not NONGET)
    print(sum(RES), '/', len(RES))
    b.close()
