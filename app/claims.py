"""Poll only the documented successful-claims activity API. Never read sessions/config."""
import datetime, hashlib, json, re, unicodedata, urllib.request, urllib.parse
SERVICES={'epic-games':'Epic','prime-gaming':'Prime Gaming','gog':'GOG','steam':'Steam'}
def norm(s):
    s=unicodedata.normalize('NFC',s).casefold()
    return ' '.join(re.findall(r'\w+',re.sub('[™®©]','',s)))
def normalize(rows):
    if not isinstance(rows,list): raise ValueError('unexpected activity response')
    out={}
    for x in rows:
        if not isinstance(x,dict): continue
        service=x.get('service');title=x.get('title');status=x.get('status');at=x.get('at')
        if service not in SERVICES or not isinstance(title,str) or not title.strip() or len(title)>500 or not isinstance(status,str) or not isinstance(at,str): continue
        if status!='claimed' and not status.startswith('claimed and redeemed'): continue
        # Claimed ≠ confirmed in the launcher; in particular Prime can include redeemed codes elsewhere.
        title=title.strip(); key=hashlib.sha256((service+'\x00'+norm(title)).encode()).hexdigest()[:32]
        if key not in out or at>out[key]['at']:
            out[key]={'id':key,'title':title,'service':SERVICES[service],'status':status,'at':at[:40]}
    return list(out.values())
def fetch(base):
    u=urllib.parse.urlsplit(base)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment:raise ValueError('FGC URL must be a trusted HTTPS base URL')
    url=base.rstrip('/')+'/api/activity?limit=250'
    # Don't follow redirects (which could accidentally expose another service).
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**k):return None
    opener=urllib.request.build_opener(NoRedirect)
    with opener.open(url,timeout=20) as r:
        b=r.read(2_000_001)
    if len(b)>2_000_000:raise ValueError('activity response too large')
    return normalize(json.loads(b))
def merge(existing,incoming):
    old={x['id']:x for x in existing};added=0
    for x in incoming:
        if x['id'] not in old:added+=1
        if x['id'] not in old or x['at']>=old[x['id']]['at']:old[x['id']]=x
    return sorted(old.values(),key=lambda x:x['at'],reverse=True),added
