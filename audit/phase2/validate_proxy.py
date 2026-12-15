"""Validates the voxel solid proxy against the exact sample-based GWN depth on real placed pairs.

Pairs: placements of our methods (planned poses) from the archived v2 records and the v2.1 pilot,
all pairs whose boxes overlap. Sample: every pair flagged by the phase-1 audit (ray-parity depth
> 1 mm) plus a seeded random sample of the remaining overlapping pairs per dataset.
Writes results/phase2/proxy_validation.csv and prints error statistics.
usage: validate_proxy.py [n_random_per_dataset]
"""
import csv, json, random, sys
from collections import defaultdict
from pathlib import Path
import numpy as np, trimesh
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.geometry import solid
from semantic_packing.geometry.mesh import TwoLevelGeometry

NR = int(sys.argv[1]) if len(sys.argv) > 1 else 150
MM = {k: __import__("os").path.expandvars(v) for k, v in json.load(open(REPO / "results/phase01/mesh_map.json")).items()}  # paths use $SEMPACK_DATA / $SEMPACK_CACHE
flag = set()
for f in ("containment_audit.csv", "containment_audit_pilot.csv"):
    for r in csv.DictReader(open(REPO / "results/phase01" / f)):
        if r["kind"] == "interpenetration" and not r["config"].startswith("REF5") and r["magnitude_m"] \
                and float(r["magnitude_m"]) > 0.001:
            flag.add((r["dataset"], r.get("test", ""), r["seed"], r["config"], r["item"]))

pairs = defaultdict(list)
for src in ("results/v2_all_results.jsonl", "results/phase01/pilot_raw.jsonl"):
    for line in open(REPO / src):
        r = json.loads(line)
        if r["config"].startswith("REF5"):
            continue
        test = r.get("test", "pilot")
        pl = r["placements"]
        for i in range(len(pl)):
            for j in range(i + 1, len(pl)):
                a, b = pl[i], pl[j]
                lo = np.maximum(a["xyz"], b["xyz"]); hi = np.minimum(np.add(a["xyz"], a["aabb"]), np.add(b["xyz"], b["aabb"]))
                if np.all(hi > lo):
                    key = (r["dataset"], r.get("test", ""), str(r["seed"]), r["config"], f"{a['id']}|{b['id']}")
                    pairs[r["dataset"]].append((key in flag, test, r["seed"], r["config"], a, b, r["dataset"]))
rng = random.Random(0)
sample = []
for ds, P in pairs.items():
    fl = [p for p in P if p[0]]; rest = [p for p in P if not p[0]]
    sample += fl + rng.sample(rest, min(NR, len(rest)))
    print(ds, "overlapping pairs", len(P), "flagged", len(fl))

_m = {}
def mesh(ds, i):
    k = f"{ds}|{i}"
    if k not in _m:
        if len(_m) > 60: _m.pop(next(iter(_m)))
        _m[k] = TwoLevelGeometry(MM[k]).mesh
    return _m[k]

rows = []
for n, (fl, test, seed, cfg, a, b, ds) in enumerate(sample):
    T = []
    for p in (a, b):
        m = mesh(ds, p["id"]); v = m.vertices @ np.asarray(p["R"]).T; v = v - v.min(0) + np.asarray(p["xyz"])
        T.append(trimesh.Trimesh(v, m.faces, process=False))
    pa, pb = solid.proxy_for(MM[f"{ds}|{a['id']}"]), solid.proxy_for(MM[f"{ds}|{b['id']}"])
    dp = solid.pair_depth(pa.rotated(a["R"]), a["xyz"], pb.rotated(b["R"]), b["xyz"])
    ex = solid.exact_pair_depth(T[0], T[1])
    rows.append({"dataset": ds, "test": test, "seed": seed, "config": cfg, "pair": f"{a['id']}|{b['id']}",
                 "flagged_phase1": fl, "proxy_depth_mm": round(dp * 1000, 3), "exact_depth_mm": round(ex["depth"] * 1000, 3),
                 "exact_n_inside": ex["n_inside"],
                 "reliable_solids": solid.reliable_solid(pa.meta) and solid.reliable_solid(pb.meta),
                 "a_shell_only": pa.meta["shell_only"], "b_shell_only": pb.meta["shell_only"]})
    if n % 50 == 0:
        print(n, len(sample), flush=True)
out = REPO / "results/phase2/proxy_validation.csv"
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
e = np.array([r["proxy_depth_mm"] - r["exact_depth_mm"] for r in rows])
print("pairs", len(rows), "error mm: mean", e.mean().round(2), "p5", np.percentile(e, 5).round(2),
      "p95", np.percentile(e, 95).round(2), "max |e|", np.abs(e).max().round(2))
