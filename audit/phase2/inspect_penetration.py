"""Reproduce one archived/pilot interpenetration on the transformed meshes and plot sections.
usage: inspect_penetration.py <records.jsonl> <seed> <config> <idA> <idB> <out.png> [test]"""
import json, sys
import numpy as np, trimesh
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
MM = {k: __import__("os").path.expandvars(v) for k, v in json.load(open(REPO / "results/phase01/mesh_map.json")).items()}  # paths use $SEMPACK_DATA / $SEMPACK_CACHE
recs, seed, cfg, a, b, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
test = sys.argv[7] if len(sys.argv) > 7 else None
for line in open(recs):
    r = json.loads(line)
    if r["seed"] == seed and r["config"] == cfg and (test is None or r.get("test") == test) and \
            {a, b} <= {p["id"] for p in r["placements"]}:
        break
else:
    sys.exit("record not found")
ds = r["dataset"]; P = {p["id"]: p for p in r["placements"]}
def tm(i):
    m = trimesh.load(MM[f"{ds}|{i}"], force="mesh", process=False); m.apply_translation(-m.bounds[0])
    v = m.vertices @ np.asarray(P[i]["R"]).T; v = v - v.min(0) + np.asarray(P[i]["xyz"])
    return trimesh.Trimesh(v, m.faces, process=False)
A, B = tm(a), tm(b)
order = [p["id"] for p in r["placements"]]
print("placement order", a, order.index(a), b, order.index(b), "watertight", A.is_watertight, B.is_watertight)
print("A bounds", A.bounds.round(4).tolist(), "\nB bounds", B.bounds.round(4).tolist())
res = {}
for n1, M1, n2, M2 in ((a, A, b, B), (b, B, a, A)):
    if not M2.is_watertight: continue
    inside = M2.contains(M1.vertices)
    if inside.any():
        _, d, _ = trimesh.proximity.closest_point(M2, M1.vertices[inside])
        k = int(np.argmax(d)); res[(n1, n2)] = (float(d.max()), M1.vertices[inside][k])
        print(f"{inside.sum()} vertices of {n1} inside {n2}; max depth {d.max()*100:.2f} cm at {M1.vertices[inside][k].round(4)}")
if not res: sys.exit("no vertex inside")
(_, _), (depth, pt) = max(res.items(), key=lambda kv: kv[1][0])
fig, ax = plt.subplots(1, 2, figsize=(11, 5))
for k, (normal, lab) in enumerate((([1, 0, 0], "x"), ([0, 1, 0], "y"))):
    for M, col, name in ((A, "tab:blue", a), (B, "tab:red", b)):
        s = M.section(plane_origin=pt, plane_normal=normal)
        if s is None: continue
        for e in s.discrete:
            ax[k].plot(e[:, 1 if lab == "x" else 0] * 100, e[:, 2] * 100, color=col, lw=1, label=name)
    ax[k].plot(pt[1 if lab == "x" else 0] * 100, pt[2] * 100, "k*", ms=12, label=f"deepest vertex ({depth*100:.2f} cm)")
    h, l = ax[k].get_legend_handles_labels(); d = dict(zip(l, h)); ax[k].legend(d.values(), d.keys(), fontsize=8)
    ax[k].set_aspect("equal"); ax[k].set_title(f"section {lab} = {pt[0 if lab=='x' else 1]*100:.1f} cm")
    ax[k].set_xlabel(("y" if lab == "x" else "x") + " [cm]"); ax[k].set_ylabel("z [cm]")
fig.suptitle(f"{ds} seed {seed} {cfg}: {a} (placed #{order.index(a)}) vs {b} (#{order.index(b)})")
fig.tight_layout(); fig.savefig(out, dpi=110); print("saved", out)
