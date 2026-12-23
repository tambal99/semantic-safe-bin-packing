"""Per-direction details of the v2 audit for every pair reported by geometry_audit_v2.py (depth > 1 mm).

For each pair and each direction (points of source S tested against target T): tested points, points
with w > 0.5, ambiguous points (0.2 < w < 0.8), the winning (deepest) inside point with its
coordinates and winding number, its depth, the bound min over axes of
min((u-l)/2, u-a, b-l) (target box [l,u], source box [a,b]; this also accounts for the relative
position of the boxes), and the classification at ambiguity thresholds 0 %, 1 % and 5 %.
Same meshes, sampling and GPU distance as geometry_audit_v2.py.
usage: geometry_v2_pair_details.py <records.jsonl> <pairs.csv> <out.csv> [shard i/n]
"""
import csv, json, os, sys, numpy as np, trimesh, importlib.util
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src")); sys.path.insert(0, str(REPO / "results/l2_eval/ten_seed/geometry/gpu_distance"))
from semantic_packing.geometry import solid
from gpu_dist import point_mesh_distance_pruned
# reuse the mesh loader (cleaning + cached decimation) of geometry_audit_v2.py without running it
src = open(REPO / "audit/phase2/geometry_audit_v2.py").read().split("\nbase = prefix")[0]
src = src.replace("recs, prefix = sys.argv[1], sys.argv[2]", "recs, prefix = None, None").replace("creg = re.compile(sys.argv[3]) if len(sys.argv) > 3 else re.compile(\".*\")", "creg = None")
src = src.replace("TOL = float(sys.argv[4]) if len(sys.argv) > 4 else 0.002", "TOL = 0.002").replace("W, D, H = 0.32, 0.32, float(sys.argv[5]) if len(sys.argv) > 5 else 0.20", "W, D, H = 0.32, 0.32, 0.20")
ns = {"__file__": str(REPO / "audit/phase2/geometry_audit_v2.py")}; exec(compile(src, "geometry_audit_v2_loader", "exec"), ns)
mesh, MM, TOL = ns["mesh"], ns["MM"], 0.002
recs = {}
for l in open(sys.argv[1]):
    r = json.loads(l); recs[(r["dataset"], str(r["seed"]), r["config"])] = r
pairs = [p for p in csv.DictReader(open(sys.argv[2])) if p["kind"] == "pair"]
if len(sys.argv) > 4:
    si, sn = map(int, sys.argv[4].split("/")); pairs = pairs[si::sn]
def placed(k, p):
    c, g = mesh(k); R = np.asarray(p["R"]).T; vc = c.vertices @ R; off = np.asarray(p["xyz"]) - vc.min(0)
    C = trimesh.Trimesh(vc + off, c.faces, process=False)
    return C, (C if g is c else trimesh.Trimesh(g.vertices @ R + off, g.faces, process=False))
out = []
done = set()
if Path(sys.argv[3]).exists():
    for r in csv.DictReader(open(sys.argv[3])): done.add((r["scenario"], r["seed"], r["config"], r["pair"]))
f = open(sys.argv[3], "a", newline=""); w = None
for p in pairs:
    key = (p["scenario"], p["seed"], p["config"], p["item"])
    if key in done: continue
    rec = recs[(p["scenario"], p["seed"], p["config"])]; P = {q["id"]: q for q in rec["placements"]}
    a, b = p["item"].split("|"); ds = p["scenario"]
    (A, GA), (B, GB) = placed(f"{ds}|{a}", P[a]), placed(f"{ds}|{b}", P[b])
    rel = solid.reliable_solid(solid.proxy_for(MM[f"{ds}|{a}"]).meta) and solid.reliable_solid(solid.proxy_for(MM[f"{ds}|{b}"]).meta)
    lo = np.maximum(A.bounds[0], B.bounds[0]); hi = np.minimum(A.bounds[1], B.bounds[1])
    row = {"scenario": ds, "seed": p["seed"], "config": p["config"], "pair": p["item"], "v2_depth_mm": p["magnitude_mm"], "v2_class": p["class"], "both_proxies_reliable": rel}
    tested = amb = 0; best = (0.0, None)
    for tag, (S, T, GT, sn, tn) in {"AinB": (A, B, GB, a, b), "BinA": (B, A, GA, b, a)}.items():
        pts = np.vstack([S.vertices, trimesh.sample.sample_surface(S, 20000, seed=1)[0]])
        pts = pts[np.all((pts >= lo - 1e-9) & (pts <= hi + 1e-9), axis=1)]
        wv = np.concatenate([solid.gwn(GT, pts[i:i + 4096]) for i in range(0, len(pts), 4096)]) if len(pts) else np.zeros(0)
        ins = wv > 0.5; na = int(((wv > 0.2) & (wv < 0.8)).sum()); tested += len(wv); amb += na
        l_, u_ = T.bounds; a_, b_ = S.bounds
        bound = float(np.min(np.minimum.reduce([(u_ - l_) / 2, u_ - a_, b_ - l_])))
        d = point_mesh_distance_pruned(GT.triangles, pts[ins]) if ins.any() else np.zeros(0)
        k = int(np.argmax(d)) if len(d) else None
        dm = float(d[k]) if k is not None else 0.0
        wp = pts[ins][k] if k is not None else None
        row.update({f"{tag}_target": tn, f"{tag}_tested": len(wv), f"{tag}_inside": int(ins.sum()), f"{tag}_ambiguous": na,
                    f"{tag}_depth_mm": round(dm * 1000, 3), f"{tag}_bound_mm": round(bound * 1000, 3),
                    f"{tag}_exceeds_bound": dm > bound + 0.0005,
                    f"{tag}_winning_point_m": "" if wp is None else ";".join(f"{x:.6f}" for x in wp),
                    f"{tag}_winning_w": "" if k is None else round(float(wv[ins][k]), 4),
                    f"{tag}_winning_point_in_target_box": "" if wp is None else bool(np.all((wp >= l_ - 1e-9) & (wp <= u_ + 1e-9)))})
        if dm > best[0]: best = (dm, tag)
    row["winning_direction"] = best[1] or ""
    frac = amb / tested if tested else 0.0; row["ambiguous_frac"] = round(frac, 5)
    dmax = best[0]; exceeds = bool(best[1] and row[f"{best[1]}_exceeds_bound"])
    for thr in (0.0, 0.01, 0.05):
        cls = "contact" if dmax <= 0.001 else "within_tolerance" if dmax <= TOL else "inconsistent_bound" if exceeds else ("confirmed_penetration" if rel and frac <= thr else "ambiguous_penetration")
        row[f"class_at_{int(thr*100)}pct"] = cls
    if w is None:
        w = csv.DictWriter(f, fieldnames=list(row)); 
        if not done: w.writeheader()
    w.writerow(row); f.flush(); print(len(out), key, row["class_at_1pct"], flush=True); out.append(row)
print("done", flush=True)
