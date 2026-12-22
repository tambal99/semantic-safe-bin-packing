# Compare gpu_dist with trimesh.proximity.closest_point on real OPA meshes and random points near them.
import sys, time, glob, numpy as np, trimesh
sys.path.insert(0, sys.argv[1])
from gpu_dist import point_mesh_distance
rng = np.random.default_rng(0); worst = 0
files = sorted(glob.glob(sys.argv[2] + "/**/*.obj", recursive=True))
pick = [files[k] for k in rng.choice(len(files), 6, replace=False)]
for f in pick:
    m = trimesh.load(f, force="mesh", process=False)
    if len(m.faces) > 300000: continue
    pts = np.vstack([trimesh.sample.sample_surface(m, 1500, seed=1)[0] + rng.normal(0, 0.01, (1500, 3)),
                     m.bounds[0] + rng.random((500, 3)) * (m.bounds[1] - m.bounds[0])])
    t = time.time(); ref = np.concatenate([trimesh.proximity.closest_point(m, pts[i:i+128])[1] for i in range(0, len(pts), 128)]); t1 = time.time() - t
    t = time.time(); g = point_mesh_distance(m.triangles, pts); t2 = time.time() - t
    err = np.abs(g - ref).max(); worst = max(worst, err)
    print(f"{f.split('/')[-2][:30]:30s} faces={len(m.faces):7d} pts={len(pts)} max|diff|={err:.3e} m  trimesh {t1:.1f}s  gpu {t2:.2f}s")
print("WORST", worst)
