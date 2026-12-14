import hashlib, os, sys, json, numpy as np, trimesh
from scipy.spatial import ConvexHull
root, data = sys.argv[1], sys.argv[2]
cache = {f[:-4] for f in os.listdir(root) if f.endswith('.obj') and '_' not in f}
rows = []
for dp, _, fs in os.walk(data):
    for f in fs:
        if not f.lower().endswith(('.obj', '.ply', '.stl', '.glb')): continue
        p = os.path.join(dp, f)
        k = hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
        if k not in cache: continue
        try:
            m = trimesh.load(p, force='mesh')
        except Exception: continue
        parts, cur = [], []
        for line in open(os.path.join(root, k + '.obj')):
            if line.startswith('o ') and cur: parts.append(np.array(cur)); cur = []
            elif line.startswith('v '): cur.append([float(x) for x in line.split()[1:4]])
        if cur: parts.append(np.array(cur))
        vp = sum(ConvexHull(q).volume for q in parts if len(q) >= 4)
        ext_m = m.extents; allp = np.vstack(parts); ext_v = allp.max(0) - allp.min(0)
        rows.append(dict(mesh=os.path.relpath(p, data), watertight=bool(m.is_watertight),
                         mesh_vol=float(abs(m.volume)) if m.is_watertight else None,
                         hull_vol=float(m.convex_hull.volume), vhacd_vol=float(vp), n_parts=len(parts),
                         bbox_growth_mm=float(1000 * np.max(ext_v - ext_m) / 2)))
json.dump(rows, open(sys.argv[3], 'w'))
w = [r for r in rows if r['watertight'] and r['mesh_vol'] > 0]
rat = np.array([r['vhacd_vol'] / r['mesh_vol'] for r in w]); g = np.array([r['bbox_growth_mm'] for r in rows])
print(len(rows), 'matched;', len(w), 'watertight')
print('vhacd/mesh volume ratio: median %.3f p90 %.3f max %.2f; >1.10: %d' % (np.median(rat), np.percentile(rat, 90), rat.max(), (rat > 1.1).sum()))
print('bbox half-growth mm: median %.2f p90 %.2f max %.2f' % (np.median(g), np.percentile(g, 90), g.max()))
