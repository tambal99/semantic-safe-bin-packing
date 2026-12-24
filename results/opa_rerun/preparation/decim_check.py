import json,sys,time,numpy as np
sys.path.insert(0,'/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel/src')
from semantic_packing.geometry import solid
from semantic_packing.geometry.mesh import TwoLevelGeometry
rows=json.load(open('opa_rerun/pool_check_v2.json')); u={r['id']:r for r in rows}
import glob,os
paths={}
for p in glob.glob('data_v2/opa_dataset/_scaled_cache/*.obj')+glob.glob('cache_v2/relabel_meshes/OPA-Full-Stress/*.obj'):
    paths[os.path.basename(p)[:-4]]=p   # relabel copy overrides scaled copy
for i,r in sorted(u.items(), key=lambda x:-x[1]['faces']):
    if r['faces']<=200000: break
    m=TwoLevelGeometry(paths[i]).mesh; t=time.time()
    d=solid._decimate(m,200000); L=solid.DECIMATION_LOG[-1]
    print(i,r['faces'],L,'%.0fs'%(time.time()-t),'seeds',sorted({x['seed'] for x in rows if x['id']==i}),flush=True)
