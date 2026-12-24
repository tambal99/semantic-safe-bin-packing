import json,csv,sys,os,numpy as np, trimesh
sys.path.insert(0,'/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel/src')
from semantic_packing import experiment as ex
from semantic_packing.geometry.extractor import GeometryExtractor
from semantic_packing.geometry.mesh import clean_mesh
from semantic_packing.geometry import solid
ex.use_property_cache('/tmp/claude-1000/s/884991057439/scratchpad/kprops.json')
pool=ex.load_pool('IR-BPP-Kitchen-Stress')
rows=list(csv.DictReader(open('manifest_10seed.csv')))
used=set()
for r in rows:
    for l in open(r['path']):
        d=json.loads(l)
        if d['dataset']=='IR-BPP-Kitchen-Stress': used|=set(d['batch_ids'])
nd=0
for it in pool:
    if it.id not in used: continue
    m=GeometryExtractor.load_mesh(it.mesh_path); m.apply_translation(-m.bounds[0])
    c=clean_mesh(m); c.apply_translation(-c.bounds[0])
    same_faces = len(c.faces)==len(m.faces) and np.array_equal(np.sort(m.vertices[m.faces].reshape(-1,9),0), np.sort(c.vertices[c.faces].reshape(-1,9),0))
    if same_faces: continue
    nd+=1
    pm=solid.build_proxy(m); pc=solid.build_proxy(c)
    rng=np.random.default_rng(0); pts=m.bounds[0]+rng.random((20000,3))*m.extents
    wm=solid.gwn(m,pts); wc=solid.gwn(c,pts)
    flips=int(((wm>0.5)!=(wc>0.5)).sum())
    print(it.id, len(m.faces), len(c.faces), 'proxy_equal', pm.occ.shape==pc.occ.shape and bool((pm.occ==pc.occ).all()), pm.meta['interior_method'], 'gwn max diff %.4f'%np.abs(wm-wc).max(), 'inside flips',flips, flush=True)
print('meshes changed by cleaning:',nd,'of',len(used))
