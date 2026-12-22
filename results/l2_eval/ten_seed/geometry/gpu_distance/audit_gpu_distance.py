# Runs audit/phase2/geometry_audit.py unchanged, except that the point-to-surface distance in
# solid.exact_pair_depth is computed by gpu_dist.point_mesh_distance_pruned (exact brute force on the GPU)
# instead of trimesh.proximity.closest_point. Usage: run from the repo root, same arguments as the audit.
import sys, os, runpy, types
sys.path.insert(0, "src"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gpu_dist import point_mesh_distance_pruned
from semantic_packing.geometry import solid
solid.CP_CHUNK = 10 ** 9                                   # one call per pair
import trimesh.proximity
# only exact_pair_depth calls closest_point (checked with grep); it uses the distances only
trimesh.proximity.closest_point = lambda mesh, q: (None, point_mesh_distance_pruned(mesh.triangles, q), None)
sys.argv = ["audit/phase2/geometry_audit.py"] + sys.argv[1:]
runpy.run_path("audit/phase2/geometry_audit.py", run_name="__main__")
