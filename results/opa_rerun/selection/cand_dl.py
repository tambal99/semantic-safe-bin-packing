import json, objaverse, sys
C=json.load(open('cands_all.json'))
uids=[]
for cls,v in C.items():
    k=min(len(v['cands']), 6+2*v['need'])
    uids+= [u for u,_ in v['cands'][:k]]
print(len(uids), flush=True)
p=objaverse.load_objects(uids=uids, download_processes=8)
json.dump(p,open('cand_paths.json','w'),indent=1); print('done',len(p))
