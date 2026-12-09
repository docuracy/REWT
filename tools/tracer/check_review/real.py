import sys, json, urllib.request
from playwright.sync_api import sync_playwright
R=[]
def check(n, ok, d=''): R.append(bool(ok)); print(('PASS ' if ok else 'FAIL ')+n+(f'  [{d}]' if d else ''), flush=True)
def real(route):
    rq = route.request
    r = urllib.request.Request('http://127.0.0.1:9312'+rq.url.split('9311')[1], data=rq.post_data_buffer, method='POST',
        headers={'Content-Type': 'application/json', 'Origin': 'http://127.0.0.1:9312', 'Host': '127.0.0.1:9312'})
    try: body = urllib.request.urlopen(r, timeout=120).read(); route.fulfill(status=200, content_type='application/json', body=body)
    except Exception as e: print('API ERR', rq.url, e); route.fulfill(status=500, body=str(e))
with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
    p = b.new_context(viewport={'width':1200,'height':800}).new_page()
    errs=[]; p.on('pageerror', lambda e: errs.append(str(e)))
    p.route('**/api/**', real); p.route('https://api.github.com/**', lambda r: r.abort())
    p.goto('http://127.0.0.1:9311/harness.html'); p.wait_for_function('window.READY===true', timeout=60000)
    ev=lambda js: p.evaluate(js)
    p.keyboard.press('v'); p.wait_for_function("document.querySelector('#reviewpos').textContent.includes('of')", timeout=60000)
    check('canal list real', 'of 500' in p.inner_text('#reviewpos'), p.inner_text('#reviewpos'))
    p.wait_for_function("document.querySelector('#reviewtab-cutoff').textContent.includes('600')", timeout=60000)
    check('tab counts real', p.inner_text('#reviewtab-reservoir') == 'Reservoir 146', p.inner_text('#reviewtab-reservoir'))
    p.click('#reviewtab-reservoir'); p.wait_for_function("window.MAP.getSource('reservoir-src') && window.MAP.getSource('reservoir-src')._data.geometry", timeout=60000)
    p.wait_for_timeout(2500)
    g = ev("() => window.MAP.getSource('reservoir-src')._data.geometry")
    check('real outline drawn', g['type'] in ('Polygon','MultiPolygon') and 'Ardleigh' in p.inner_text('#reservoirinfo'), p.inner_text('#reservoirinfo'))
    check('outline in view', ev("() => window.MAP.queryRenderedFeatures({layers:['reservoir-line']}).length") > 0)
    p.click('#reservoirremove'); p.wait_for_function("!document.querySelector('#reservoirinfo').textContent.includes('Ardleigh')", timeout=60000)
    L = ev('() => window.LOG.map(e => e.payload)'); check('verdict recorded', L[-1]['feature_id'].startswith('res:') and L[-1]['verdict']=='remove', L[-1])
    check('server dropped it from list, count fell', 'of 145' in p.inner_text('#reviewpos'), p.inner_text('#reviewpos'))
    ev("() => window.MAP.jumpTo({center:[-3.56,50.67], zoom:12})"); p.wait_for_timeout(1500)
    p.keyboard.press('o'); p.wait_for_function("window.MAP.querySourceFeatures('ohm').length>0", timeout=60000)
    check('real OHM lines', ev("() => window.MAP.querySourceFeatures('ohm').length") > 0)
    ev("() => { const m=window.MAP; const q=m.queryRenderedFeatures({layers:['ohm-line']})[0]; const c=q.geometry.coordinates; const a=Array.isArray(c[0][0])?c[0]:c; m.jumpTo({center:a[Math.floor(a.length/2)], zoom:15}); }"); p.wait_for_timeout(2500)
    f = {'x':600,'y':400}
    n0 = len(ev('() => window.LOG'))
    p.mouse.click(f['x'], f['y']); p.wait_for_timeout(1500)
    L = ev('() => window.LOG.map(e => e.payload)'); check('real adopt recorded', len(L)==n0+1 and L[-1]['op']=='adopt' and len(L[-1]['geometry']['coordinates'])>2, str(L[-1])[:150])
    p.wait_for_timeout(1500)
    print(ev("() => JSON.stringify(window.MAP.querySourceFeatures('ohm').map(f=>f.properties).filter(p=>p.ohm_id=='%s'))" % L[-1]['ohm_id']), ev('() => window.SAID'))
    check('server marks it adopted', ev("() => window.MAP.querySourceFeatures('ohm').some(f => f.properties.adopted===true)"))
    check('no page errors', not errs, errs)
    b.close()
print(sum(R),'/',len(R)); 
