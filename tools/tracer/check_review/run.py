import sys, json
from playwright.sync_api import sync_playwright
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9311
URL = f'http://127.0.0.1:{PORT}/harness.html'
GL = ['--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader']
R = []
def check(n, ok, d=''):
    R.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f'  [{d}]' if d else ''), flush=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(args=GL)
    p = b.new_context(viewport={'width': 1200, 'height': 800}).new_page()
    errs = []; p.on('pageerror', lambda e: errs.append(str(e)))
    nongh = []; p.route('https://api.github.com/**', lambda r: (nongh.append(r.request.method), r.abort()))
    p.goto(URL)
    p.wait_for_function('window.READY === true', timeout=60000)
    ev = lambda js, *a: p.evaluate(js, *a)
    idle = lambda: p.evaluate("() => new Promise(r => { const m = window.MAP; const t=setTimeout(r,4000); m.once('idle',()=>{clearTimeout(t);r()}); m.triggerRepaint(); })")
    log = lambda: ev('() => window.LOG.map(e => e.payload)')
    # ---- harness can fail
    try:
        assert ev('() => window.LOG.length') == 99; check('SELF-TEST: a false assertion is caught', False)
    except AssertionError: check('SELF-TEST: a false assertion is caught', True)
    # ---- review
    check('review list hidden until opened', not p.is_visible('#reviewbody'))
    check('OHM off by default (no layer visible)', ev("() => !window.MAP.getLayer('ohm-line') || window.MAP.getLayoutProperty('ohm-line','visibility')==='none'"))
    p.keyboard.press('v'); p.wait_for_selector('#reviewpos')
    p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of 3')")
    check('V opens the list; canal count 3', '1 of 3' in p.inner_text('#reviewpos'), p.inner_text('#reviewpos'))
    p.wait_for_function("document.querySelector('#reviewtab-reservoir').textContent.includes('2')")
    tabs = [p.inner_text(f'#reviewtab-{k}') for k in ('canal', 'reservoir', 'cutoff')]
    check('tabs carry counts', tabs == ['Canal 3', 'Reservoir 2', 'Cut off 2'], tabs)
    check('first item is Canal A', 'Canal A' in p.inner_text('#reviewitem'))
    idle()
    c = ev('() => window.MAP.getCenter()'); check('map flew to item 1', abs(c['lng']+1.0) < .05 and abs(c['lat']-52.0) < .05, c)
    check('highlight frame drawn', ev("() => window.MAP.getSource('review-hilite')._data.features.length") == 1)
    p.click('#reviewnext'); p.wait_for_function("document.querySelector('#reviewpos').textContent.startsWith('2')")
    check('Next moves to Canal B', 'Canal B' in p.inner_text('#reviewitem'))
    p.keyboard.press('['); p.wait_for_function("document.querySelector('#reviewpos').textContent.startsWith('1')")
    check('[ goes back', 'Canal A' in p.inner_text('#reviewitem'))
    p.keyboard.press(']'); p.wait_for_function("document.querySelector('#reviewpos').textContent.startsWith('2')")
    # layout
    r = ev("() => ['reviewctrl','reservoirctrl','ohmctrl'].map(i => document.getElementById(i).getBoundingClientRect().toJSON())")
    ov = [(i, j) for i in range(3) for j in range(i+1, 3) if r[i]['width'] and r[j]['width'] and not (r[i]['bottom'] <= r[j]['top'] or r[j]['bottom'] <= r[i]['top'])]
    check('controls do not overlap', not ov, ov)
    # verdict: proxy on B
    n0 = len(log())
    p.click('#reviewproxy'); p.wait_for_function("!document.querySelector('#reviewpos').textContent.includes('of 3')")
    L = log()
    check('Proxy records op review/proxy for c2', len(L) == n0+1 and L[-1]['op'] == 'review' and L[-1]['verdict'] == 'proxy' and L[-1]['feature_id'] == 'c2', L[-1:])
    items_txt = p.inner_text('#reviewpos')
    check('list refreshed: 2 left, B gone', '2 unreviewed' in items_txt and 'Canal B' not in p.inner_text('#reviewitem'), items_txt)
    # skip sinks
    first = p.inner_text('#reviewitem'); assert 'Canal C' in first
    n0 = len(log()); p.click('#reviewskip'); p.wait_for_timeout(300)
    check('Skip records nothing', len(log()) == n0)
    check('Skip moved on', first != p.inner_text('#reviewitem'), p.inner_text('#reviewitem'))
    check('skip did not stay on the skipped item', 'skipped this session' not in p.inner_text('#reviewitem') and 'Canal A' in p.inner_text('#reviewitem'), p.inner_text('#reviewitem'))
    p.click('#reviewnext'); p.wait_for_timeout(200)
    check('skipped item sits at the end, flagged', 'skipped this session' in p.inner_text('#reviewitem') and 'Canal C' in p.inner_text('#reviewitem'), p.inner_text('#reviewitem'))
    p.click('#reviewnext'); p.wait_for_timeout(200)
    # another tool active
    ev('() => { window.BUSY = true }'); n0 = len(log())
    p.click('#reviewremove'); p.wait_for_timeout(300)
    check('verdict blocked while another tool is active', len(log()) == n0 and len(ev('() => window.SAID')) == 1)
    ev('() => { window.BUSY = false }')
    p.click('#reviewremove'); p.wait_for_timeout(500)
    check('same click records once the tool is free (control)', len(log()) == n0+1 and log()[-1]['verdict'] == 'remove')
    # reservoir
    p.click('#reviewtab-reservoir'); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of 2')")
    p.wait_for_function("window.MAP.getSource('reservoir-src') && window.MAP.getSource('reservoir-src')._data.geometry"); idle()
    g = ev("() => window.MAP.getSource('reservoir-src')._data.geometry")
    check('reservoir outline drawn (Polygon, Res One)', g['type'] == 'Polygon' and abs(g['coordinates'][0][0][1]-52.18) < .001 and 'Res One' in p.inner_text('#reservoirinfo'), p.inner_text('#reservoirinfo'))
    check('reservoir extent frame drawn', ev("() => window.MAP.getSource('reservoir-frame-src')._data.geometry.type") == 'LineString')
    check('reservoir verdict box visible with 3 controls', p.is_visible('#reservoirctrl') and all(p.is_visible(i) for i in ('#reservoirproxy', '#reservoirremove', '#reservoirskip')))
    check('reservoir line rendered', ev("() => window.MAP.queryRenderedFeatures({layers:['reservoir-line']}).length") > 0)
    n0 = len(log()); p.click('#reservoirproxy'); p.wait_for_function("document.querySelector('#reservoirinfo').textContent.includes('Res Two')")
    L = log(); check('reservoir proxy recorded; list advanced to Res Two', len(L) == n0+1 and L[-1]['feature_id'] == 'r1' and L[-1]['verdict'] == 'proxy', L[-1])
    g = ev("() => window.MAP.getSource('reservoir-src')._data.geometry"); check('outline switched to r2', abs(g['coordinates'][0][0][1]-52.28) < .001)
    p.click('#reviewtab-cutoff'); p.wait_for_function("document.querySelector('#reviewitem').textContent.includes('Piece 1')")
    check('cut-off tab lists cut-off pieces and clears reservoir outline', not p.is_visible('#reservoirctrl') and ev("() => window.MAP.getSource('reservoir-src')._data.type") == 'FeatureCollection')
    p.keyboard.press('v'); p.wait_for_timeout(200)
    check('V closes list and clears highlight', not p.is_visible('#reviewbody') and ev("() => window.MAP.getSource('review-hilite')._data.features.length") == 0)
    # ---- OHM
    ev("() => window.MAP.jumpTo({center:[-1.0,52.0], zoom:12})"); idle()
    p.keyboard.press('o'); p.wait_for_function("window.MAP.getLayer('ohm-line')"); idle()
    n = ev("() => window.MAP.queryRenderedFeatures({layers:['ohm-line']}).length")
    check('O shows OHM layer with its lines', n >= 2, n)
    p.wait_for_function("window.MAP.querySourceFeatures('ohm').length >= 2")
    pt = ev("() => { const m = window.MAP; const q = m.project([-1.02+0.01, 52.005]); return {x:q.x,y:q.y}; }")
    # (-1.01, 52.005) is the midpoint of Old Cut's first segment
    p.mouse.move(pt['x'], pt['y']); p.wait_for_selector('.maplibregl-popup', timeout=5000)
    check('hover shows name', 'Old Cut' in p.inner_text('.maplibregl-popup'), p.inner_text('.maplibregl-popup'))
    ev('() => { window.BUSY = true }'); n0 = len(log())
    p.mouse.click(pt['x'], pt['y']); p.wait_for_timeout(400)
    check('no adoption while another tool is active', len(log()) == n0)
    ev('() => { window.BUSY = false }')
    p.mouse.click(pt['x'], pt['y']); p.wait_for_function('window.LOG.length > %d' % n0)
    L = log(); a = L[-1]
    check('click adopts: op adopt with id, name, full geometry', a['op'] == 'adopt' and a['ohm_id'] == '101' and a['name'] == 'Old Cut' and a['geometry']['coordinates'] == [[-1.02, 52.0], [-1.0, 52.01], [-0.98, 52.0]], a)
    p.wait_for_function("window.MAP.querySourceFeatures('ohm').some(f => f.properties.adopted === true && f.properties.ohm_id == 101)")
    check('adopted shown as adopted', True)
    n1 = len(log()); p.mouse.click(pt['x'], pt['y']); p.wait_for_timeout(500)
    check('not adoptable twice', len(log()) == n1)
    p.keyboard.press('o'); p.wait_for_timeout(300); n1 = len(log()); p.mouse.click(pt['x'], pt['y']); p.wait_for_timeout(300)
    check('hidden layer: click does nothing, layer hidden', len(log()) == n1 and ev("() => window.MAP.getLayoutProperty('ohm-line','visibility')") == 'none')
    check('OHM did not touch network sources', ev("() => Object.keys(window.MAP.getStyle().sources).filter(s => /^(channels|network)/.test(s))") == [])
    check('no page errors', not errs, errs); check('no non-GET to github', not nongh)
    p.screenshot(path='/tmp/claude-1000/s/336678991875/scratchpad/b2/last.png')
    b.close()
print(f'{sum(R)}/{len(R)} passed'); sys.exit(0 if all(R) else 1)
