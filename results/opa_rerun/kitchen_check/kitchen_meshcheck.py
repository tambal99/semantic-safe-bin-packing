import json,csv,sys,os,numpy as np
sys.path.insert(0,'/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel/src')
from semantic_packing import experiment as ex
from semantic_packing.geometry.extractor import GeometryExtractor
from semantic_packing.geometry.mesh import clean_mesh
rows=list(csv.DictReader(open('manifest_10seed.csv')))
batches={}
for r in rows:
    for l in open(r['path']):
        d=json.loads(l)
        if d['dataset']=='IR-BPP-Kitchen-Stress': batches[d['seed']]=d['batch_ids']
ex.use_property_cache('/tmp/claude-1000/s/884991057439/scratchpad/kprops.json')
pool=ex.load_pool('IR-BPP-Kitchen-Stress')
used=set(i for b in batches.values() for i in b)
out=[]
for it in pool:
    if it.id not in used: continue
    m=GeometryExtractor.load_mesh(it.mesh_path); c=clean_mesh(m)
    same = len(c.faces)==len(m.faces)
    out.append((it.id,len(m.faces),len(c.faces)))
    if not same: print('DIFF',it.id,len(m.faces),len(c.faces),[s for s,b in batches.items() if it.id in b])
print('n used',len(out),'max faces',max(o[1] for o in out),'n>200k',sum(o[1]>200000 for o in out))
