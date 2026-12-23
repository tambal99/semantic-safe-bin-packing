import json, gzip, csv, collections, numpy as np, trimesh, sys, warnings
warnings.filterwarnings("ignore")
REPO="/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel"; DATA="/home/ulugbek/Documents/ulugbek/sempack_work/data/opa_dataset/"
lv=json.load(gzip.open('/home/ulugbek/.objaverse/hf-objaverse-v1/lvis-annotations.json.gz'))
u2c=collections.defaultdict(list)
for c,us in lv.items():
    for u in us: u2c[u].append(c)
m=json.load(open(REPO+'/data/annotations/dataset_manifest.json'))['OPA-Full-Stress']['objects']
out=[]
for o in m:
    s=trimesh.load(DATA+o['file'], force=None)
    if isinstance(s, trimesh.Scene):
        geoms=[g for g in s.geometry.values() if isinstance(g, trimesh.Trimesh)]
        naive=trimesh.util.concatenate(geoms)
        proper=s.dump(concatenate=True)
        ngeom=len(geoms); ninst=len(s.graph.nodes_geometry)
        nonid=sum(1 for n in s.graph.nodes_geometry if not np.allclose(s.graph.get(n)[0], np.eye(4)))
    else:
        naive=proper=s; ngeom=ninst=1; nonid=0
    en, ep = naive.extents, proper.extents
    # shape comparison independent of uniform scale and frame: sorted extents ratio
    rs=np.sort(en)/max(en.max(),1e-12); rp=np.sort(ep)/max(ep.max(),1e-12)
    out.append({"class":o['class'],"uid":o['objaverse_uid'],"file":o['file'],"geometries":ngeom,"instances":ninst,
                "non_identity_transforms":nonid,"faces_naive":len(naive.faces),"faces_proper":len(proper.faces),
                "naive_extents":np.round(en,4).tolist(),"proper_extents":np.round(ep,4).tolist(),
                "shape_diff":round(float(np.abs(rs-rp).max()),3),
                "lvis":";".join(u2c.get(o['objaverse_uid'],[]))})
    print(len(out), o['class'], out[-1]['geometries'], out[-1]['non_identity_transforms'], out[-1]['shape_diff'], flush=True)
w=csv.DictWriter(open(sys.argv[1],'w',newline=''),fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
