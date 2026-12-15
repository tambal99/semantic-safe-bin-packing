"""Independent final geometry audit of placed objects (Phase 2).

For every record: (1) containment of the transformed mesh vertices in the container
[0,W]x[0,D]x[0,H] (tolerance 1e-6 m); (2) every pair of objects whose boxes overlap: exact
sample-based penetration depth (vertices + 20k area samples of each surface tested against the
other solid with the generalized winding number; depth = distance to the other surface;
geometry/solid.exact_pair_depth). This is independent of the voxel proxy used by the planner.

Classes (planning tolerance TOL, declared before the comparative runs):
  contact                 depth <= 1 mm
  within_tolerance        1 mm < depth <= TOL
  confirmed_penetration   depth > TOL and both meshes have a reliable solid (GWN field not
                          ambiguous, not shell-only)
  ambiguous_penetration   depth > TOL and at least one mesh is open/ambiguous (shell-only or
                          GWN-ambiguous fraction > 1 %): the solid interior is not defined, so
                          the depth may be nesting into an open surface or real overlap
Rows are written for every pair with depth > 1 mm and for every containment failure.
usage: geometry_audit.py <records.jsonl> <out_prefix> [config_regex] [tol_m] [H]
"""
import csv, json, re, sys, time
from collections import defaultdict
from pathlib import Path
import numpy as np, trimesh
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.geometry import solid
from semantic_packing.geometry.mesh import TwoLevelGeometry

recs, prefix = sys.argv[1], sys.argv[2]
creg = re.compile(sys.argv[3]) if len(sys.argv) > 3 else re.compile(".*")
TOL = float(sys.argv[4]) if len(sys.argv) > 4 else 0.002
W, D, H = 0.32, 0.32, float(sys.argv[5]) if len(sys.argv) > 5 else 0.20
MM = {k: __import__("os").path.expandvars(v) for k, v in json.load(open(REPO / "results/phase01/mesh_map.json")).items()}  # paths use $SEMPACK_DATA / $SEMPACK_CACHE
_m = {}
def mesh(k):
    if k not in _m:
        if len(_m) > 16: _m.pop(next(iter(_m)))
        _m[k] = TwoLevelGeometry(MM[k]).mesh
    return _m[k]

# Checkpointing: every audited episode is appended to <prefix>_episodes.jsonl at once; a restart
# skips the episodes already there. SEMPACK_AUDIT_MAX_EP=N makes the process exit (code 3) after N
# new episodes, so a driver loop can bound the memory of one process; the csv/summary are written
# only when every selected episode is in the checkpoint.
import os
# SEMPACK_AUDIT_REVERSE=1: walk the records from the end and write to <base>_rev_episodes.jsonl;
# a forward and a reverse process on the same base share the "done" set and meet in the middle.
REV = os.getenv("SEMPACK_AUDIT_REVERSE", "0") == "1"
base = prefix[:-4] if prefix.endswith("_rev") else prefix
CK = Path(base + ("_rev" if REV else "") + "_episodes.jsonl")
CKS = [Path(base + "_episodes.jsonl"), Path(base + "_rev_episodes.jsonl")]
done = {}
for ck in CKS:
    if ck.exists():
        for l in open(ck):
            e = json.loads(l); done.setdefault(e["key"], e)
MAX_EP = int(os.getenv("SEMPACK_AUDIT_MAX_EP", "0"))
n_new = 0
t0 = time.time()
lines = open(recs).readlines()
for line in (reversed(lines) if REV else lines):
    r = json.loads(line)
    if not creg.search(r["config"]):
        continue
    key = f"{r['dataset']}|{r['seed']}|{r['config']}|{r.get('test', '')}|{r.get('model', '')}"
    if key in done:
        continue
    if MAX_EP and n_new >= MAX_EP:
        print("checkpoint exit", flush=True); sys.exit(3)
    rows = []
    ds = r["dataset"]; stage = "settled_IR-BPP_end_of_episode" if r["config"].startswith("REF5") else "planned"
    g = f"{ds}|{r['config']}" + ("@" + r["model"] if r.get("model") not in (None, "gemini-4-neon") and r["config"] == "META_L3" else "")
    S = defaultdict(float); S["episodes"] += 1; S["objects"] += len(r["placements"])
    T, rel = {}, {}
    for p in r["placements"]:
        k = f"{ds}|{p['id']}"; m = mesh(k)
        v = m.vertices @ np.asarray(p["R"]).T; v = v - v.min(0) + np.asarray(p["xyz"])
        T[p["id"]] = trimesh.Trimesh(v, m.faces, process=False)
        px = solid.proxy_for(MM[k], m).meta
        rel[p["id"]] = solid.reliable_solid(px)
        lo, hi = v.min(0), v.max(0)
        out = max(float(-lo.min()), float((hi - [W, D, H]).max()), 0.0)
        if out > 1e-6:
            S["outside_container"] += 1; S["max_outside_m"] = max(S["max_outside_m"], out)
            rows.append({"test": r.get("test", ""), "dataset": ds, "seed": r["seed"], "config": r["config"], "stage": stage,
                         "kind": "outside_container", "item": p["id"], "magnitude_mm": round(out * 1000, 2), "class": "outside"})
    ids = list(T); ep_bad = False
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            A, B = T[ids[i]], T[ids[j]]
            if np.any(np.minimum(A.bounds[1], B.bounds[1]) <= np.maximum(A.bounds[0], B.bounds[0])):
                continue
            S["box_overlapping_pairs"] += 1
            d = solid.exact_pair_depth(A, B)["depth"]
            if d <= 0.001:
                S["contact"] += 1; continue
            both = rel[ids[i]] and rel[ids[j]]
            cls = "within_tolerance" if d <= TOL else ("confirmed_penetration" if both else "ambiguous_penetration")
            S[cls] += 1
            if cls == "confirmed_penetration":
                ep_bad = True; S["max_confirmed_mm"] = max(S["max_confirmed_mm"], d * 1000)
            rows.append({"test": r.get("test", ""), "dataset": ds, "seed": r["seed"], "config": r["config"], "stage": stage,
                         "kind": "pair", "item": f"{ids[i]}|{ids[j]}", "magnitude_mm": round(d * 1000, 2), "class": cls})
    S["episodes_with_confirmed"] += ep_bad
    with open(CK, "a") as f:
        f.write(json.dumps({"key": key, "group": g, "S": dict(S), "rows": rows}) + "\n")
    n_new += 1
    print(f"{g} seed {r['seed']} {time.time()-t0:.0f}s", flush=True)

CK.touch()
eps = {}
for ck in CKS:
    if ck.exists():
        for l in open(ck):
            e = json.loads(l); eps.setdefault(e["key"], e)     # an episode audited twice counts once
rows, summ = [], defaultdict(lambda: defaultdict(float))
for e in eps.values():
    rows += e["rows"]; G = summ[e["group"]]
    for k, v in e["S"].items():
        G[k] = max(G[k], v) if k.startswith("max_") else G[k] + v

cols = ["test", "dataset", "seed", "config", "stage", "kind", "item", "magnitude_mm", "class"]
with open(prefix + ".csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
Path(prefix + "_summary.json").write_text(json.dumps({"tolerance_m": TOL, "container_m": [W, D, H],
                                                       "groups": {k: dict(v) for k, v in summ.items()}}, indent=1))
print("done", len(rows))
