import json, gzip, os, sys, numpy as np, trimesh, warnings, matplotlib
warnings.filterwarnings("ignore"); matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from multiprocessing import Pool
sys.path.insert(0,'/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel/src')
from semantic_packing.datasets.opa import load_glb_v2
P=json.load(gzip.open('/home/ulugbek/.objaverse/hf-objaverse-v1/object-paths.json.gz'))
C=json.load(open('cands_all.json'))
SF=json.load(open('sketchfab_candidates.json')); NAMES={u:n for v in SF.values() for u,n in v}
def draw(ax, mesh, title, azim):
    f=mesh.faces
    if len(f)>12000: f=f[np.argsort(-mesh.area_faces)[:12000]]
    v=mesh.vertices; tri=v[f]
    n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-12
    sh=0.35+0.65*np.abs(n@np.array([0.3,-0.5,0.8])/np.linalg.norm([0.3,-0.5,0.8]))
    col=np.c_[sh*0.4,sh*0.6,sh*0.9,np.ones(len(sh))]
    ax.add_collection3d(Poly3DCollection(tri, facecolors=col, edgecolor=col, linewidths=0.2))
    lo,hi=v.min(0),v.max(0); c=(lo+hi)/2; r=(hi-lo).max()/2
    ax.set_xlim(c[0]-r,c[0]+r); ax.set_ylim(c[1]-r,c[1]+r); ax.set_zlim(c[2]-r,c[2]+r); ax.set_box_aspect((1,1,1))
    ax.view_init(elev=15, azim=azim); ax.set_axis_off(); ax.set_title(title, fontsize=7)
def job(spec):
    cls,a,b=(spec.split(':')+[None,None])[:3]
    v=C[cls]; a=int(a) if a else 0; b=int(b) if b else min(len(v['cands']),6+2*v['need'])
    L=v['cands'][a:b]; k=len(L)
    info=[]
    fig=plt.figure(figsize=(4*min(k,7)*1.0, 3.6*2*((k+6)//7)))
    for i,(u,src) in enumerate(L):
        p=os.path.expanduser('~/.objaverse/hf-objaverse-v1/'+P[u])
        r={'uid':u,'src':src,'name':NAMES.get(u,''),'idx':a+i}
        try:
            m=load_glb_v2(p)
            cc=m.split(only_watertight=False) if len(m.faces)<300000 else []
            big=[x for x in cc if x.area>0.02*m.area]
            r.update(faces=int(len(m.faces)), ext=[round(float(e),4) for e in m.extents], bodies=len(cc), big_bodies=len(big), mb=round(os.path.getsize(p)/1e6,1))
            row=(i//7)*2; col=i%7
            for j,az in enumerate((-60,30)):
                ax=fig.add_subplot(2*((k+6)//7),7,(row+j)*7+col+1,projection='3d')
                e=m.extents/m.extents.max()
                draw(ax,m,f"{a+i}. {u[:8]} {src[:28]}\n{r['name'][:30]} f={len(m.faces)} ext={e.round(2)}" if j==0 else f"{a+i}. az30 bodies={len(big)}/{len(cc)}",az)
        except Exception as ex: r['error']=str(ex)[:100]
        info.append(r)
    fig.tight_layout(); fig.savefig(f"sheets/{cls.replace(' ','_')}{'_%d'%a if a else ''}.png",dpi=48); plt.close(fig)
    return cls+(f':{a}' if a else ''),info
if __name__=='__main__':
    cl=sys.argv[1:] or list(C)
    with Pool(6) as pool: res=dict(pool.map(job,cl))
    old=json.load(open('cand_info.json')) if os.path.exists('cand_info.json') else {}
    old.update(res); json.dump(old,open('cand_info.json','w'),indent=1); print('ok',len(res))
