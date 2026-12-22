import sys, glob, numpy as np, trimesh
sys.path.insert(0, sys.argv[1]); from gpu_dist import point_mesh_distance
rng = np.random.default_rng(0)
files = sorted(glob.glob(sys.argv[2] + "/**/*.obj", recursive=True))
for f in [files[k] for k in rng.choice(len(files), 6, replace=False)]:
    m = trimesh.load(f, force="mesh", process=False)
    if len(m.faces) > 3000: continue
    pts = np.vstack([trimesh.sample.sample_surface(m, 300, seed=1)[0] + rng.normal(0, 0.01, (300, 3)), m.bounds[0] + rng.random((100, 3)) * (m.bounds[1] - m.bounds[0])])
    tri = m.triangles
    # brute force with trimesh's exact per-triangle closest point
    bf = np.array([np.linalg.norm(trimesh.triangles.closest_point(tri, np.repeat(p[None], len(tri), 0)) - p, axis=1).min() for p in pts])
    cp = trimesh.proximity.closest_point(m, pts)[1]
    g = point_mesh_distance(tri, pts)
    print(f"faces={len(tri)}  |gpu-bruteforce| max={np.abs(g-bf).max():.2e}  |trimesh.closest_point-bruteforce| max={np.abs(cp-bf).max():.2e}  closest_point>bf by >1um: {(cp-bf>1e-6).sum()}/{len(pts)}")
