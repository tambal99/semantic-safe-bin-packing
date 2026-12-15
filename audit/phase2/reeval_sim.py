"""Re-runs the final PyBullet stability evaluation on RECORDED placements under different
simulation geometries (Phase 2): legacy (bug-compatible: orientation applied twice), hull
(orientation once, convex hull), vhacd (orientation once, convex decomposition).
No re-packing: the placements are exactly those stored in the records.

usage: reeval_sim.py <records.jsonl> <out.csv> [modes=legacy,hull,vhacd] [config_regex]
"""
import csv, json, re, sys, time
from pathlib import Path
import numpy as np
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.evaluation import extended as E
from semantic_packing.schemas import Item, Placement, Pose6D, Container
from semantic_packing.geometry.rotations import Rotations24

recs, out = sys.argv[1], sys.argv[2]
modes = (sys.argv[3] if len(sys.argv) > 3 else "legacy,hull,vhacd").split(",")
creg = re.compile(sys.argv[4]) if len(sys.argv) > 4 else re.compile(".*")
MM = {k: __import__("os").path.expandvars(v) for k, v in json.load(open(REPO / "results/phase01/mesh_map.json")).items()}  # paths use $SEMPACK_DATA / $SEMPACK_CACHE
ROT = Rotations24.generate_rotations_24()
C = Container(id="Box", size=(0.32, 0.32, 0.20), payload_limit_kg=100.0)


class Res:
    def __init__(self, pls): self.placements = pls


rows = []
t0 = time.time()
for line in open(recs):
    r = json.loads(line)
    if not creg.search(r["config"]):
        continue
    ds = r["dataset"]
    items, pls = [], []
    for p in r["placements"]:
        R = np.asarray(p["R"], float) if p.get("R") is not None else ROT[p["rot_idx"]]
        items.append(Item(id=p["id"], mesh_path=MM[f"{ds}|{p['id']}"], volume_m3=1e-6,
                          mass_kg=float(r["item_mass"][p["id"]]), aabb=tuple(p["aabb"]),
                          allowed_rot_ids=list(range(24)), tags=list(r["item_tags"].get(p["id"], [])),
                          density_kg_m3=1000.0, fill_ratio=1.0))
        pls.append(Placement(item_id=p["id"], container_id="Box", pose=Pose6D(*p["xyz"], 0, 0, 0),
                             rotation_idx=int(p["rot_idx"]), aabb_rotated=tuple(p["aabb"]), rotation_matrix=R))
    row = {"dataset": ds, "seed": r["seed"], "config": r["config"], "n_packed": len(pls),
           "n_non_identity_rot": sum(1 for q in pls if not np.allclose(q.rotation_matrix, np.eye(3), atol=1e-3)),
           "stab_recorded": r.get("stab")}
    for m in modes:
        E.SIM_GEOM = m
        st = E.evaluate_stability_detailed(Res(pls), C, items)
        po = st.get("per_object", [])
        inside = 0
        for o in po:
            if "settled_lo" in o:
                lo, hi = np.array(o["settled_lo"]), np.array(o["settled_hi"])
                inside += bool(np.all(lo >= -0.005) and np.all(hi[:2] <= 0.325))
        ip = st.get("initial_penetration") or {}
        row.update({f"stab_{m}": round(st["stab"], 2), f"retained_{m}": inside,
                    f"init_pen_pairs_{m}": ip.get("pairs_gt_tol"), f"init_pen_max_mm_{m}": round(1000 * (ip.get("max_depth_m") or 0), 2)})
    rows.append(row)
    print(f"{ds} {r['config']} s{r['seed']} " + " ".join(f"{m}={row[f'stab_{m}']}" for m in modes), f"{time.time()-t0:.0f}s", flush=True)

with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("done", len(rows))
