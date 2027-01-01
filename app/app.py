#!/usr/bin/env python3
"""LAN-only single-user prototype with atomic JSON persistence and optimistic revision checks."""
import json, os, pathlib, threading, tempfile, time, datetime, re
import claims
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT=pathlib.Path(__file__).resolve().parent
DATA=pathlib.Path(os.environ.get('BACKLOG_DATA',ROOT.parent/'data'))
STATE=DATA/'state.json'
LIMIT=15_000_000
LOCK=threading.RLock()
def initial():
    c=json.loads((ROOT/'catalog.json').read_text())
    return {'schema':1,'catalog':c,'progress':{},'revision':0,'claims':[],'claim_sync':{}}
def load():return json.loads(STATE.read_text()) if STATE.exists() else initial()
def save(s):
    DATA.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=DATA,delete=False) as f:
        json.dump(s,f,ensure_ascii=False);f.flush();os.fsync(f.fileno());name=f.name
    os.replace(name,STATE)
def valid_non_pc(records):
    return isinstance(records,list) and len(records)<=2000 and all(isinstance(r,dict) and set(r)=={'title','service','reason','checked'} and isinstance(r.get('title'),str) and bool(r['title'].strip()) and len(r['title'])<=500 and r.get('service')=='Epic' and isinstance(r.get('reason'),str) and bool(r['reason'].strip()) and len(r['reason'])<=500 and isinstance(r.get('checked'),str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',r['checked']) is not None for r in records)

def valid_mode_fields(game):
    """Optional per-store evidence and manual choices; old schema 1 remains valid."""
    if 'play_evidence' in game:
        evidence = game['play_evidence']
        if (not isinstance(evidence, dict) or
                set(evidence) - {'deck', 'controller', 'keyboard', 'source', 'checked'} or
                not ({'deck', 'controller', 'keyboard'} & set(evidence)) or
                ('deck' in evidence and (game.get('store') != 'Steam' or
                    evidence['deck'] not in ['verified', 'playable', 'unsupported', 'unknown'])) or
                ('controller' in evidence and evidence['controller'] not in ['full', 'partial', 'none', 'unknown']) or
                ('keyboard' in evidence and evidence['keyboard'] not in ['full', 'none', 'unknown']) or
                not isinstance(evidence.get('source'), str) or not evidence['source'].strip() or
                len(evidence['source']) > 300 or not isinstance(evidence.get('checked'), str) or
                not re.fullmatch(r'\d{4}-\d{2}-\d{2}', evidence['checked'])):
            return False
    if 'play_modes' in game:
        modes = game['play_modes']
        if not isinstance(modes, dict) or any(k not in {'handheld', 'desktop', 'couch'} or type(v) is not bool for k, v in modes.items()):
            return False
    return True

def valid(x):
    c=x.get('catalog',{});g=c.get('games',[]);pr=x.get('progress',{})
    return x.get('schema')==1 and c.get('schema')==1 and ('non_pc_claims' not in c or valid_non_pc(c['non_pc_claims'])) and isinstance(g,list) and len(g)<20000 and all(isinstance(i,dict) and isinstance(i.get('id'),str) and len(i['id'])<180 and isinstance(i.get('title'),str) and len(i['title'])<1000 and i.get('store') in ['Epic','GOG','Amazon','Steam'] and i.get('priority') in ['Should Definitely Play','Worth Trying','Maybe Someday','Probably Not Interested','Unranked'] and isinstance(i.get('tags'),list) and all(isinstance(t,str) for t in i['tags']) and isinstance(i.get('history'),bool) and valid_mode_fields(i) for i in g) and len(set(i['id'] for i in g))==len(g) and isinstance(pr,dict) and all(isinstance(p,dict) and p.get('status') in ['Backlog','Playing','Finished','Played / unknown','Parked','Dropped'] and isinstance(p.get('date'),str) for p in pr.values())
ALLOWED_HOSTS = {h.strip().lower() for h in os.environ.get('BACKLOG_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()}
class Handler(BaseHTTPRequestHandler):
    def allowed_host(self):
        host = self.headers.get('Host', '').lower().split(':', 1)[0]
        if host not in ALLOWED_HOSTS:
            self.reply(403, {'error': 'host not allowed'})
            return False
        return True
    def reply(self,code,body,typ='application/json'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if not self.allowed_host(): return
        if self.path=='/api/state':
            with LOCK:self.reply(200,load())
        elif self.path=='/health':self.reply(200,{'ok':True})
        elif self.path in ('/','/index.html'):self.reply(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        else:self.reply(404,{'error':'not found'})
    def do_PUT(self):
        if not self.allowed_host(): return
        if self.path!='/api/state':return self.reply(404,{'error':'not found'})
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
        # Deny browser cross-origin writes. No CORS grant.
        origin=self.headers.get('Origin')
        if origin and origin not in ['http://'+self.headers.get('Host',''),'https://'+self.headers.get('Host','')]:return self.reply(403,{'error':'origin mismatch'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=LIMIT:raise ValueError()
            x=json.loads(self.rfile.read(n))
            if not isinstance(x,dict) or not valid(x):raise ValueError()
        except (ValueError,TypeError,AttributeError,KeyError):return self.reply(400,{'error':'invalid state'})
        with LOCK:
            old=load()
            if x.get('revision')!=old['revision']:return self.reply(409,{'error':'stale revision'})
            x['revision']=old['revision']+1
            # Client catalog/progress updates must never overwrite the server-owned claim inbox.
            x['claims']=old.get('claims',[]);x['claim_sync']=old.get('claim_sync',{})
            save(x);self.reply(200,x)
def poll():
    base=os.environ.get('FGC_URL','').strip()
    if not base:return
    try:
        interval = max(300, int(os.environ.get('FGC_POLL_SECONDS', '86400')))
    except ValueError:
        interval = 86400
        print('Invalid FGC_POLL_SECONDS; using daily interval', flush=True)
    while True:
        try:
            incoming=claims.fetch(base)
            with LOCK:
                s=load();merged,added=claims.merge(s.get('claims',[]),incoming)
                s['claims']=merged;s['claim_sync']={'checked':datetime.datetime.now(datetime.timezone.utc).isoformat(),'count':len(merged),'ok':True}
                s['revision']+=1;save(s)
                print('Claim poll: '+str(len(incoming))+' records, '+str(added)+' new',flush=True)
        except Exception as e:
            # Do not log data, credentials or response content.
            print('Claim poll failed: '+type(e).__name__,flush=True)
            with LOCK:
                s=load();s['claim_sync']={**s.get('claim_sync',{}),'last_attempt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'ok':False}
                s['revision']+=1;save(s)
        time.sleep(interval)
if __name__=='__main__':
    if os.environ.get('FGC_URL'):threading.Thread(target=poll,daemon=True).start()
    ThreadingHTTPServer((os.environ.get('BACKLOG_BIND','127.0.0.1'),int(os.environ.get('BACKLOG_PORT','8097'))),Handler).serve_forever()
