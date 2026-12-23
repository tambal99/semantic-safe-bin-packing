"""Geometry audit v2: geometry_audit.py with the fixes found after the ten-seed audit (22 Dec).

Same episodes, transforms (v' = R v - min(R v) + xyz), containment test, sampling (vertices + 20k
area samples per surface, seed 1), GWN > 0.5 inside test, 1 mm / TOL classes and output format as
geometry_audit.py. Changes:

1. Mesh cleaning before any test. Degenerate faces and duplicate faces are removed (duplicates are
   detected on the sorted vertex indices, so a face and its reversed copy count as duplicates), then
   the winding is made consistent (trimesh.repair.fix_winding / fix_inversion). 29 of the 262 placed
   meshes contain duplicate faces. Bleach_18bf5a07 has 4,763,300 faces of which 78,227 are
   unique. A face stored twice with opposite orientation cancels in the winding number; the
   duplicated Bleach mesh made open3d quadric decimation return a 57 x 18 x 22 mm fragment of the
   270 x 200 x 122 mm object, and the v1 depths for Bleach were distances to that fragment.
2. Decimation (only for cleaned meshes above solid.GWN_MAX_FACES) is checked: if the extents of
   the decimated mesh differ from the original by more than 1 mm, the full mesh is used.
3. Distances are exact point-triangle distances on the GPU
   (results/l2_eval/ten_seed/geometry/gpu_distance/gpu_dist.py), validated against trimesh.
4. Upper-bound check. A point inside solid M2 cannot be farther than half of the smallest extent of
   M2's axis-aligned box from M2's surface (rotations are axis permutations). Depths per direction
   are compared with that bound; a pair exceeding it by more than 0.5 mm is classed
   `inconsistent_bound` (the inside/outside classification is wrong for that pair) and is not
   counted as a penetration.
5. Interior check per pair. If more than 1 % of the tested points have an ambiguous winding number
   (0.2 < w < 0.8) with respect to the other mesh, a depth > TOL is `ambiguous_penetration` even if
   the voxel proxy of both meshes is reliable.

usage: geometry_audit_v2.py <records.jsonl> <out_prefix> [config_regex] [tol_m] [H]
"""
import csv, json, os, re, sys, time
from collections import defaultdict
from pathlib import Path
import numpy as np, trimesh
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "results/l2_eval/ten_seed/geometry/gpu_distance"))
from semantic_packing.geometry import solid
from semantic_packing.geometry.mesh import TwoLevelGeometry
from gpu_dist import point_mesh_distance_pruned

recs, prefix = sys.argv[1], sys.argv[2]
creg = re.compile(sys.argv[3]) if len(sys.argv) > 3 else re.compile(".*")
TOL = float(sys.argv[4]) if len(sys.argv) > 4 else 0.002
W, D, H = 0.32, 0.32, float(sys.argv[5]) if len(sys.argv) > 5 else 0.20
BOUND_SLACK = 0.0005
# SEMPACK_AUDIT_MESHMAP: mesh map of another prepared object set (OPA rerun of 24 Dec: data_v2)
MM = {k: os.path.expandvars(v) for k, v in json.load(open(os.getenv("SEMPACK_AUDIT_MESHMAP")
                                                          or REPO / "results/phase01/mesh_map.json")).items()}


def clean(m: trimesh.Trimesh) -> trimesh.Trimesh:
    c = m.copy()
    c.update_faces(c.nondegenerate_faces(height=1e-12))
    c.update_faces(c.unique_faces())
    c.remove_unreferenced_vertices()
    trimesh.repair.fix_winding(c)
    trimesh.repair.fix_inversion(c)
    return c


_m, MESH_INFO = {}, {}
CLEAN_DIR = Path(os.getenv("SEMPACK_CACHE", "cache")) / "clean_v2"; CLEAN_DIR.mkdir(parents=True, exist_ok=True)
def mesh(k):
    """(cleaned mesh, mesh used for GWN/distance) in the object frame."""
    if k not in _m:
        if len(_m) > 48:
            _m.pop(next(iter(_m)))
        # disk cache of the cleaned (and, if needed, decimated) mesh, keyed by the mesh file hash
        cf = CLEAN_DIR / (solid.file_key(MM[k]) + "_clean_v2.npz")
        if cf.exists():
            z = np.load(cf, allow_pickle=True)
            c = trimesh.Trimesh(z["cv"], z["cf"], process=False)
            g = c if z["dec"].item() is False else trimesh.Trimesh(z["gv"], z["gf"], process=False)
            info = z["info"].item()
        else:
            raw = TwoLevelGeometry(MM[k]).mesh
            c = clean(raw)
            g, dec = c, False
            if len(c.faces) > solid.GWN_MAX_FACES:
                d = solid._decimate(c, solid.GWN_MAX_FACES)
                if np.abs(d.extents - c.extents).max() <= 0.001:
                    g, dec = d, True
            info = {"faces_raw": int(len(raw.faces)), "faces_clean": int(len(c.faces)),
                    "faces_used": int(len(g.faces)), "decimated": dec}
            np.savez(cf, cv=c.vertices, cf=c.faces, gv=g.vertices, gf=g.faces, dec=np.array(dec, dtype=object),
                     info=np.array(info, dtype=object))
        MESH_INFO[k] = info
        _m[k] = (c, g)
    return _m[k]


def pair_depth_v2(A, GA, B, GB, n_samples=20000):
    """A, B: placed cleaned meshes; GA, GB: placed meshes used for GWN/distance."""
    lo = np.maximum(A.bounds[0], B.bounds[0]); hi = np.minimum(A.bounds[1], B.bounds[1])
    out = {"depth": 0.0, "exceeds_bound": False, "ambiguous_frac": 0.0, "n_inside": 0}
    n_tested = n_amb = 0
    for M1, M2, G2 in ((A, B, GB), (B, A, GA)):
        pts = np.vstack([M1.vertices, trimesh.sample.sample_surface(M1, n_samples, seed=1)[0]])
        pts = pts[np.all((pts >= lo - 1e-9) & (pts <= hi + 1e-9), axis=1)]
        if not len(pts):
            continue
        w = np.concatenate([solid.gwn(G2, pts[i:i + 4096]) for i in range(0, len(pts), 4096)])
        n_tested += len(w); n_amb += int(((w > 0.2) & (w < 0.8)).sum())
        ins = w > 0.5
        if ins.any():
            d = point_mesh_distance_pruned(G2.triangles, pts[ins])
            dm = float(d.max())
            out["n_inside"] += int(ins.sum())
            out["depth"] = max(out["depth"], dm)
            if dm > M2.extents.min() / 2 + BOUND_SLACK:
                out["exceeds_bound"] = True
    out["ambiguous_frac"] = n_amb / n_tested if n_tested else 0.0
    return out


base = prefix
CK = Path(base + "_episodes.jsonl")
done = {}
if CK.exists():
    for l in open(CK):
        e = json.loads(l); done.setdefault(e["key"], e)
MAX_EP = int(os.getenv("SEMPACK_AUDIT_MAX_EP", "0"))
SHARD = os.getenv("SEMPACK_AUDIT_SHARD")          # "i/n": only records with index % n == i
n_new = 0
t0 = time.time()
lines = open(recs).readlines()
for li, line in enumerate(lines):
    if SHARD:
        si, sn = map(int, SHARD.split("/"))
        if li % sn != si:
            continue
    r = json.loads(line)
    if not creg.search(r["config"]):
        continue
    key = f"{r['dataset']}|{r['seed']}|{r['config']}|{r.get('test', '')}|{r.get('model', '')}"
    if key in done:
        continue
    if MAX_EP and n_new >= MAX_EP:
        print("checkpoint exit", flush=True); sys.exit(3)
    rows = []
    ds = r["dataset"]
    g = f"{ds}|{r['config']}"
    S = defaultdict(float); S["episodes"] += 1; S["objects"] += len(r["placements"])
    T, G, rel = {}, {}, {}
    for p in r["placements"]:
        k = f"{ds}|{p['id']}"; c, gm = mesh(k)
        R = np.asarray(p["R"]).T; vc = c.vertices @ R; off = np.asarray(p["xyz"]) - vc.min(0)
        v = vc + off                                   # same convention as the planner
        T[p["id"]] = trimesh.Trimesh(v, c.faces, process=False)
        G[p["id"]] = T[p["id"]] if gm is c else trimesh.Trimesh(gm.vertices @ R + off, gm.faces, process=False)
        rel[p["id"]] = solid.reliable_solid(solid.proxy_for(MM[k]).meta)
        lo, hi = v.min(0), v.max(0)
        out = max(float(-lo.min()), float((hi - [W, D, H]).max()), 0.0)
        if out > 1e-6:
            S["outside_container"] += 1; S["max_outside_m"] = max(S["max_outside_m"], out)
            rows.append({"dataset": ds, "seed": r["seed"], "config": r["config"], "kind": "outside_container",
                         "item": p["id"], "magnitude_mm": round(out * 1000, 2), "class": "outside"})
    ids = list(T); ep_bad = False
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            A, B = T[ids[i]], T[ids[j]]
            if np.any(np.minimum(A.bounds[1], B.bounds[1]) <= np.maximum(A.bounds[0], B.bounds[0])):
                continue
            S["box_overlapping_pairs"] += 1
            res = pair_depth_v2(A, G[ids[i]], B, G[ids[j]])
            d = res["depth"]
            if d <= 0.001:
                S["contact"] += 1; continue
            if d <= TOL:
                cls = "within_tolerance"
            elif res["exceeds_bound"]:
                cls = "inconsistent_bound"
            elif rel[ids[i]] and rel[ids[j]] and res["ambiguous_frac"] <= 0.01:
                cls = "confirmed_penetration"
            else:
                cls = "ambiguous_penetration"
            S[cls] += 1
            if cls == "confirmed_penetration":
                ep_bad = True; S["max_confirmed_mm"] = max(S["max_confirmed_mm"], d * 1000)
            rows.append({"dataset": ds, "seed": r["seed"], "config": r["config"], "kind": "pair",
                         "item": f"{ids[i]}|{ids[j]}", "magnitude_mm": round(d * 1000, 2), "class": cls,
                         "ambiguous_frac": round(res["ambiguous_frac"], 4), "exceeds_bound": res["exceeds_bound"]})
    S["episodes_with_confirmed"] += ep_bad
    with open(CK, "a") as f:
        f.write(json.dumps({"key": key, "group": g, "S": dict(S), "rows": rows,
                            "mesh_info": {i: MESH_INFO.get(f"{ds}|{i}") for i in ids}}) + "\n")
    n_new += 1
    print(f"{g} seed {r['seed']} {time.time()-t0:.0f}s", flush=True)
print("done", flush=True)
