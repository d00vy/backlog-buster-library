#!/usr/bin/env python3
"""Read-only export of launcher catalogs. No auth tokens or account IDs exported."""
import argparse, datetime, json, pathlib, collections
P=['Should Definitely Play','Worth Trying','Maybe Someday','Probably Not Interested']
STORES={'legendary':'Epic','gog':'GOG','nile':'Amazon'}
def label(s): return s.lstrip('- ').strip()
def read(p): return json.loads(p.read_text())
def catalog(home, steamfile=None, steamcollections=None):
    root=home/'.config/heroic'
    cats_path = root/'store/config.json'
    cats=read(cats_path).get('games',{}).get('customCategories',{}) if cats_path.is_file() else {}
    byid=collections.defaultdict(list)
    for name,ids in cats.items():
        for id in ids: byid[id].append(label(name))
    games=[]; excluded=0;source={}
    for fn,k in [('legendary_library.json','library'),('gog_library.json','games'),('nile_library.json','library')]:
        path=root/'store_cache'/fn
        if not path.is_file(): continue
        a=read(path)[k]; store={'legendary_library.json':'Epic','gog_library.json':'GOG','nile_library.json':'Amazon'}[fn]
        source[store]={'entries':len(a),'cache_modified':datetime.datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec='minutes')}
        for x in a:
            title=x.get('title','').strip(); id=x['app_name']+'_'+x['runner']; tags=byid[id]
            if (x.get('install') or {}).get('is_dlc') or 'Utility / Obsolete' in tags or title=='Galaxy Common Redistributables':
                excluded+=1;continue
            if not title: continue
            games.append({'id':id,'title':title,'store':STORES[x['runner']], 'priority':next((p for p in P if p in tags),'Unranked'),'tags':[t for t in tags if t not in P and t!='Played / Finished'],'history':'Played / Finished' in tags,'installed':bool(x.get('is_installed')), 'playtime':None})
    if steamfile is None:
        return {'schema':1,'generated':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'sources':source,'excluded':excluded,'games':games}
    steam=read(steamfile)['games']; sc=collections.defaultdict(list)
    for path in ([steamcollections] if steamcollections is not None else []):
        for key,data in read(path):
            if not key.startswith('user-collections.'): continue
            try: v=json.loads(data.get('value','{}')); name=label(v.get('name',''))
            except (ValueError,TypeError,AttributeError): continue
            if not name: continue
            for i in set(v.get('added',[]))-set(v.get('removed',[])): sc[str(i)].append(name)
    source['Steam']={'entries':len(steam),'cache_modified':datetime.datetime.fromtimestamp(steamfile.stat().st_mtime).isoformat(timespec='minutes'),'warning':'Owned-game names/playtime from older export; collection labels from local cache.'}
    for x in steam:
        id=str(x['appid']); tags=sc[id]; title=x['name'].strip()
        if not title or 'Hidden' in tags: continue
        games.append({'id':'steam_'+id,'title':title,'store':'Steam','priority':next((p for p in P if p in tags),'Unranked'),'tags':[t for t in tags if t not in P],'history':False,'installed':None,'playtime':x.get('playtime_forever_minutes')})
    return {'schema':1,'generated':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'sources':source,'excluded':excluded,'games':games}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--home',type=pathlib.Path,default=pathlib.Path.home());p.add_argument('--steam-export',type=pathlib.Path);p.add_argument('--steam-collections',type=pathlib.Path);p.add_argument('--output',type=pathlib.Path,default=pathlib.Path('my-catalog.json'));a=p.parse_args()
    data=catalog(a.home,a.steam_export,a.steam_collections)
    a.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print('Catalog:',len(data['games']),'store entries;',data['excluded'],'known DLC/utility excluded')
    print(collections.Counter(x['store'] for x in data['games']))
