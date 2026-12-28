# A fake /api following DESIGN-D125.md exactly; reads op fields from e.payload or e itself.
import os
import http.server, json, functools, sys
DOCS=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..','..','docs'))
VEND='/mnt/salvage/valor-ecclesiasticus/taxatio-1802/preview/vendor/maplibre-gl/4.7.1/'
import os; HERE=os.path.dirname(os.path.abspath(__file__))+'/'
def box(lon,lat,d=0.02): return [lon-d,lat-d,lon+d,lat+d]
ITEMS={'canal':[('c1','Canal A',-1.0,52.0),('c2','Canal B',-1.1,52.05),('c3','Canal C',-0.9,52.1)],
       'reservoir':[('r1','Res One',-1.0,52.2),('r2','Res Two',-1.2,52.3)],
       'cutoff':[('x1','Piece 1',-0.8,51.9),('x2','Piece 2',-0.7,51.8)],
       'isolated':[('i1','Piece I',-0.6,51.7)],
       'loose':[('l1','Loose 1',-0.5,51.6)],
       'retrace':[('o1','OHM 1',-0.4,51.7)],
       'lost':[('w1','Lost 1',-0.3,51.8)], 'tasks':[('t1','Task 1',-0.3,51.7)], 'infra':[('i1','Bridge 1',-0.3,51.6)]}
def ops(events): return [e.get('payload',e) for e in events if e.get('act')=='edit' or 'payload' in e]
def decided(events):
    d={}
    for o in ops(events):
        if o.get('op')=='review': d[o['feature_id']]=o['verdict']
    return {k for k,v in d.items() if v!='unset'}
def poly(lon,lat,d=0.02): return {'type':'Polygon','coordinates':[[[lon-d,lat-d],[lon+d,lat-d],[lon+d,lat+d],[lon-d,lat+d],[lon-d,lat-d]]]}
OHM=[(101,'Old Cut',[[-1.02,52.0],[-1.0,52.01],[-0.98,52.0]]),(102,'Lost Brook',[[-1.02,51.98],[-0.98,51.98]])]
class H(http.server.SimpleHTTPRequestHandler):
    asked=[]
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path=='/asked':
            d=json.dumps(H.asked).encode(); H.asked=[]
            self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(d))); self.end_headers(); self.wfile.write(d); return
        return super().do_GET()
    def translate_path(self,p):
        if p=='/harness.html': return HERE+'harness.html'
        if p.startswith('/vendor/'): return VEND+p[8:]
        return DOCS+p
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        ev=b.get('events',[]); p=self.path
        if p=='/api/review':
            dec=decided(ev); k=b['kind']
            out=[dict(feature_id=f,name=n,km=3.2,lon=lo,lat=la,bbox=box(lo,la),why='flagged by the restricted set',flag=k,state='water',n_links=4,
                      link_ids=[f+'-l1',f+'-l2'], **({'break':{'lon':lo+0.01,'lat':la-0.01,'where':'removed link'}} if k in ('cutoff','isolated','loose') else {}))
                 for f,n,lo,la in ITEMS[k] if f not in dec]
            H.asked.append((k, b.get('limit')))
            lim=b.get('limit')
            r={'kind':k,'total':len(out),'items':out if lim is None else out[:lim]}
        elif p=='/api/reservoir':
            f={x[0]:x for x in ITEMS['reservoir']}[b['feature_id']]
            r=dict(feature_id=f[0],name=f[1],outline=poly(f[2],f[3]),area_ha=120,completed='1890')
        elif p=='/api/ohm':
            ad={str(o['ohm_id']) for o in ops(ev) if o.get('op')=='adopt'}
            r={'type':'FeatureCollection','features':[{'type':'Feature','properties':{'ohm_id':i,'name':n,'adopted':str(i) in ad},
               'geometry':{'type':'LineString','coordinates':c}} for i,n,c in OHM]}
        else: self.send_error(404); return
        d=json.dumps(r).encode(); self.send_response(200); self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(d))); self.end_headers(); self.wfile.write(d)
http.server.ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()
