import json, csv, numpy as np, trimesh, sys, warnings
warnings.filterwarnings("ignore")
REPO="/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel"; DATA="/home/ulugbek/Documents/ulugbek/sempack_work/data/opa_dataset/"
m=json.load(open(REPO+'/data/annotations/dataset_manifest.json'))['OPA-Full-Stress']['objects']
out=[]
for o in m:
    s=trimesh.load(DATA+o['file'], force=None)
    r={"uid":o['objaverse_uid'],"class":o['class']}
    if not isinstance(s, trimesh.Scene):
        r.update(parts_misplaced=False, nonuniform_global=False, global_rot_axis_aligned=True, max_part_offset_rel=0.0); out.append(r); continue
    Ts=[s.graph.get(n)[0] for n in s.graph.nodes_geometry]
    T0=Ts[0]; rel=[np.linalg.inv(T0)@T for T in Ts]
    mis=any(not np.allclose(R, np.eye(4), atol=1e-4) for R in rel)
    # offset of each part between naive and proper, relative to object size
    proper=s.dump(concatenate=True); size=float(proper.extents.max())
    off=0.0
    if mis:
        for n,T in zip(s.graph.nodes_geometry,Ts):
            g=s.geometry[s.graph.get(n)[1]]
            if not isinstance(g,trimesh.Trimesh): continue
            v=g.vertices[:2000]; vt=trimesh.transform_points(v, np.linalg.inv(T0)@T)
            off=max(off,float(np.linalg.norm(vt-v,axis=1).max()))
        # express naive-vs-proper displacement in the frame of part 0 relative to the proper object size in that frame
        s0=float(trimesh.util.concatenate([g for g in s.geometry.values() if isinstance(g,trimesh.Trimesh)]).extents.max())
        off=off/max(s0,1e-12)
    A=T0[:3,:3]; sv=np.linalg.svd(A,compute_uv=False)
    R_=A/np.cbrt(abs(np.linalg.det(A))) if abs(np.linalg.det(A))>1e-12 else A
    r.update(parts_misplaced=mis, nonuniform_global=bool(sv.max()/max(sv.min(),1e-12)>1.01),
             global_rot_axis_aligned=bool(np.all(np.isclose(np.abs(R_/np.max(np.abs(R_))),0,atol=1e-3)|np.isclose(np.abs(R_/np.max(np.abs(R_))),1,atol=1e-3))),
             max_part_offset_rel=round(off,3))
    out.append(r)
w=csv.DictWriter(open(sys.argv[1],'w',newline=''),fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("misplaced parts",sum(r['parts_misplaced'] for r in out),"offset>5%",sum(r['max_part_offset_rel']>0.05 for r in out),"nonuniform",sum(r['nonuniform_global'] for r in out),"rot not axis-aligned",sum(not r['global_rot_axis_aligned'] for r in out))
