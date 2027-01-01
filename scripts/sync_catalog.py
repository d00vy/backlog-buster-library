"""Merge a sanitized local launcher catalog into the app after library refresh."""
import argparse, json, pathlib, urllib.request, urllib.error, urllib.parse, unicodedata
from export_library import catalog
RANKED={'Should Definitely Play','Worth Trying','Maybe Someday','Probably Not Interested'}
MAX_NON_PC=2000
CLAIM_ALIASES={
    'bread fred':'bread and fred',
    'grow go cozy deliveries':'grow and go cozy deliveries',
    'gmh good morning human':'good morning human',
    'wargame construction set iii age of rifles 1846 1905 campaigns':'wargame construction set iii age of rifles 1846 1905',
    'warhammer 40 000 speed freeks':'warhammer 40k speed freeks',
}
def normalize_title(title):
    title=unicodedata.normalize('NFC',title).lower().translate(str.maketrans('','','™®©'))
    return ' '.join(''.join(ch if unicodedata.category(ch)[0] in 'LN' else ' ' for ch in title).split())

def claim_key(title):
    key=normalize_title(title)
    return CLAIM_ALIASES.get(key,key)

def merge_non_pc(existing,incoming,games):
    owned={claim_key(g['title']) for g in games if isinstance(g.get('title'),str)}
    merged={}
    for r in [*(existing or []),*(incoming or [])]:
        if claim_key(r['title']) in owned:continue
        k=(r['service'],normalize_title(r['title']))
        if k not in merged or r['checked']>=merged[k]['checked']:merged[k]=r
    if len(merged)>MAX_NON_PC:raise ValueError('Too many non-PC claim records')
    return list(merged.values())

def merge_catalog(existing,new):
    old={g['id']:g for g in existing['games']};n0=len(old)
    for g in new['games']:
        previous=old.get(g['id'])
        if previous and g['priority']=='Unranked' and previous.get('priority') in RANKED:
            g={**g,'priority':previous['priority']}
        # Launcher refreshes must not discard compatibility evidence or manual choices.
        if previous:
            g={**g}
            for field in ('play_evidence','play_modes'):
                if field in previous and field not in g:
                    g[field]=previous[field]
        old[g['id']]=g
    games=list(old.values())
    merged={**new,'games':games}
    if 'non_pc_claims' in existing or 'non_pc_claims' in new:
        merged['non_pc_claims']=merge_non_pc(existing.get('non_pc_claims'),new.get('non_pc_claims'),games)
    return merged,len(old)-n0

def sync(base,new):
    u=urllib.parse.urlsplit(base)
    if not u.hostname or u.username or u.password or u.query or u.fragment or not (u.scheme=='https' or (u.scheme=='http' and u.hostname in ['localhost','127.0.0.1'])):raise ValueError('Use trusted HTTPS or local test server.')
    url=base.rstrip('/')+'/api/state'
    for attempt in range(3):
        with urllib.request.urlopen(url,timeout=15) as r:state=json.load(r)
        state['catalog'],added=merge_catalog(state['catalog'],new)
        try:
            req=urllib.request.Request(url,method='PUT',headers={'Content-Type':'application/json'},data=json.dumps(state).encode())
            with urllib.request.urlopen(req,timeout=15):return added
        except urllib.error.HTTPError as e:
            if e.code!=409:raise
    raise RuntimeError('Concurrent state changes; retry later')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--home',type=pathlib.Path,default=pathlib.Path.home());p.add_argument('--steam-export',type=pathlib.Path);p.add_argument('--steam-collections',type=pathlib.Path);a=p.parse_args()
    new=catalog(a.home,a.steam_export,a.steam_collections)
    print('New store entries:',sync(a.url,new))
