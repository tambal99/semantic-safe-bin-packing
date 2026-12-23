import json, csv, numpy as np, trimesh, sys, warnings, matplotlib
warnings.filterwarnings("ignore"); matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
REPO="/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel"; DATA="/home/ulugbek/Documents/ulugbek/sempack_work/data/opa_dataset/"
D="/tmp/claude-1000/s/884991057439/scratchpad/opa_diag/6160519_OPA_Diagnostics_22Dec/"
man={o['objaverse_uid'][:8]:o for o in json.load(open(REPO+'/data/annotations/dataset_manifest.json'))['OPA-Full-Stress']['objects']}
rev=list(csv.DictReader(open(D+"Review_sampled_objects.csv", encoding="utf-8-sig")))
asm={r['uid']:r for r in csv.DictReader(open("assembly2.csv"))}
def draw(ax, mesh, title):
    f=mesh.faces
    if len(f)>15000:
        ar=mesh.area_faces; f=f[np.argsort(-ar)[:15000]]
    v=mesh.vertices; tri=v[f]
    n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-12
    shade=0.35+0.65*np.abs(n@np.array([0.3,-0.5,0.8])/np.linalg.norm([0.3,-0.5,0.8]))
    ax.add_collection3d(Poly3DCollection(tri, facecolors=np.c_[shade*0.4,shade*0.6,shade*0.9,np.ones(len(shade))], edgecolor=np.c_[shade*0.4,shade*0.6,shade*0.9,np.ones(len(shade))], linewidths=0.3))
    lo,hi=v.min(0),v.max(0); c=(lo+hi)/2; r=(hi-lo).max()/2
    ax.set_xlim(c[0]-r,c[0]+r); ax.set_ylim(c[1]-r,c[1]+r); ax.set_zlim(c[2]-r,c[2]+r); ax.set_box_aspect((1,1,1))
    ax.view_init(elev=20, azim=-60); ax.set_axis_off(); ax.set_title(title, fontsize=7)
items=rev if len(sys.argv)<3 else [r for r in rev if r['Experiment ID'] in sys.argv[2].split(",")]
per=20
for s in range(0,len(items),per):
    fig=plt.figure(figsize=(20,16))
    for i,r in enumerate(items[s:s+per]):
        eid=r['Experiment ID']; o=man[eid.split('_')[-1]]
        sc=trimesh.load(DATA+o['file'], force=None)
        mesh=sc.dump(concatenate=True) if isinstance(sc,trimesh.Scene) else sc
        a=asm[o['objaverse_uid']]
        flag=" MISASSEMBLED" if a['parts_misplaced']=='True' else ""
        ax=fig.add_subplot(4,5,i+1,projection="3d")
        draw(ax, mesh, f"{s+i+1}. {eid} [{r['Assigned class']}]{flag}\n{r['Source title'][:45]}")
    fig.tight_layout(); fig.savefig(f"{sys.argv[1]}_{s//per:02d}.png", dpi=55); plt.close(fig)
    print("sheet", s//per, flush=True)
