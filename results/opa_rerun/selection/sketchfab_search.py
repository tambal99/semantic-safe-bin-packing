import json, gzip, urllib.request, urllib.parse, sys, time
paths=json.load(gzip.open('/home/ulugbek/.objaverse/hf-objaverse-v1/object-paths.json.gz'))
Q={'bleach':['bleach bottle','bleach'],'cigarettes':['cigarette pack','cigarettes box','cigarettes'],
   'level':['spirit level','bubble level tool','level tool'],'ruler':['ruler','measuring ruler'],
   'saw':['hand saw','handsaw','saw tool'],'spray bottle':['spray bottle','trigger spray bottle']}
out={}
for cls,qs in Q.items():
    seen=[]
    for q in qs:
        url="https://api.sketchfab.com/v3/search?"+urllib.parse.urlencode({'type':'models','q':q,'count':24})
        for page in range(3):
            try: d=json.load(urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'research-client'}),timeout=30))
            except Exception as e: print('err',cls,q,e); break
            for r in d.get('results',[]):
                u=r['uid']
                if u in paths and u not in [s[0] for s in seen]: seen.append((u,r['name']))
            url=d.get('next')
            if not url: break
            time.sleep(0.5)
    out[cls]=seen; print(cls,len(seen),[n for _,n in seen[:12]])
json.dump(out,open('sketchfab_candidates.json','w'),indent=1)
