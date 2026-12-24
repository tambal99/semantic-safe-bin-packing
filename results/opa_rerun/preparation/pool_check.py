import json,sys,os,time,numpy as np
sys.path.insert(0,'/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel/src')
from semantic_packing import experiment as ex
from semantic_packing.geometry.mesh import TwoLevelGeometry
t=time.time()
ex.use_property_cache(sys.argv[1])
pool=ex.load_pool('OPA-Full-Stress')
print('load s',round(time.time()-t))
rep={r['id']:r for r in ex.load_pool.last_report}
M=json.load(open('opa_rerun/replacement_mapping_60.json')); new={v['id'] for v in M.values()}
rows=[]
for s in range(10):
    b=ex.sample_batch(pool,s,'OPA-Full-Stress')
    for it in b:
        m=TwoLevelGeometry(it.mesh_path).mesh
        rows.append({'seed':s,'id':it.id,'replaced':it.id in new,'ext_cm':[round(float(x)*100,1) for x in m.extents],'faces':int(len(m.faces)),
                     'mass':round(it.mass_kg,3),'tags':sorted(it.tags),'scale':round(rep[it.id]['scale'],3),'shrunk':rep[it.id]['shrunk_to_fit']})
json.dump(rows,open('opa_rerun/pool_check_v2.json','w'),indent=0)
u={r['id']:r for r in rows}
print('distinct',len(u),'max faces',max(r['faces'] for r in u.values()),'shrunk',sum(r['shrunk'] for r in u.values()))
for r in u.values():
    if r['replaced']: print(r['id'],r['ext_cm'],r['faces'],r['mass'],r['scale'],r['shrunk'],r['tags'])
