import sys, glob, time, numpy as np, trimesh
sys.path.insert(0, sys.argv[1]); from gpu_dist import point_mesh_distance, point_mesh_distance_pruned
rng = np.random.default_rng(1); files = sorted(glob.glob(sys.argv[2] + "/**/*.obj", recursive=True)); worst = 0
for f in [files[k] for k in rng.choice(len(files), 8, replace=False)]:
    m = trimesh.load(f, force="mesh", process=False)
    if len(m.faces) > 400000: continue
    pts = np.vstack([trimesh.sample.sample_surface(m, 3000, seed=1)[0] + rng.normal(0, 0.01, (3000, 3)), m.bounds[0] + rng.random((1000, 3)) * (m.bounds[1] - m.bounds[0])])
    t = time.time(); a = point_mesh_distance(m.triangles, pts); ta = time.time() - t
    t = time.time(); b = point_mesh_distance_pruned(m.triangles, pts); tb = time.time() - t
    worst = max(worst, np.abs(a - b).max()); print(f"faces={len(m.faces):7d} max|full-pruned|={np.abs(a-b).max():.1e}  full {ta:.2f}s  pruned {tb:.2f}s")
print("WORST", worst)
