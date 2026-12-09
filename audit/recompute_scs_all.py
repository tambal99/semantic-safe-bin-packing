"""Offline recomputation of SCS_all (evaluation/scs_all.py) for the archived Test 1 / Test 2
records from their stored placements (AABB, min corner) and the frozen v2 annotations
(tags and masses stored in each record; max_load_kg from the frozen class labels).
L0-L4: planned placements; REF5*: end-of-episode simulated poses (as archived).
Writes results/phase01/scs_all_archived.csv and scs_all_archived_summary.csv.
"""
import csv
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.datasets import relabel as rl  # noqa: E402
from semantic_packing.evaluation.scs_all import evaluate_scs_all, EVENT_TYPES  # noqa: E402

labels = rl.load_labels(REPO / "data" / "annotations_v2" / "class_labels.json")


def max_load(ds, iid):
    if ds == "IR-BPP-Kitchen-Stress" and iid.startswith("ycb_"):
        lab, _ = rl._consistent(labels["YCB-Stress"][rl.class_key("YCB-Stress", iid[4:])])
    else:
        lab, _ = rl._consistent(labels[ds][rl.class_key(ds, iid)])
    return float(lab["max_load_kg"])


rows = []
for line in open(REPO / "results" / "v2_all_results.jsonl"):
    r = json.loads(line)
    ds = r["dataset"]
    info = {}
    for iid in r["batch_ids"]:
        t = set(x.lower() for x in r["item_tags"][iid])
        info[iid] = {"mass": r["item_mass"][iid], "fragile": "fragile" in t or "delicate" in t,
                     "sharp": "sharp" in t, "rollable": "rollable" in t or "spherical" in t,
                     "max_load_kg": max_load(ds, iid)}
    sa = evaluate_scs_all(r["placements"], info)
    packed = [p["id"] for p in r["placements"]]
    rows.append({"test": r["test"], "dataset": ds, "seed": r["seed"], "config": r["config"],
                 "stage": "settled_end_of_episode" if r["config"].startswith("REF5") else "planned",
                 "n_packed": len(packed), "n_unpacked": len(r["batch_ids"]) - len(packed),
                 "packed_fragile": sum(info[i]["fragile"] for i in packed),
                 "packed_sharp": sum(info[i]["sharp"] for i in packed),
                 "packed_rollable": sum(info[i]["rollable"] for i in packed),
                 "packed_heavy_gt1kg": sum(info[i]["mass"] > 1 for i in packed),
                 "scs_legacy": round(r["scs"], 2),
                 "scs_all": None if sa["scs_all"] is None else round(sa["scs_all"], 2),
                 **{f"ev_{t}": sa["events"][t] for t in EVENT_TYPES},
                 "fragile_support_0p2": sa["fragile_support_0p2"],
                 "viol_legacy": r["viol"], "uti_mesh": round(r["uti_mesh"] * 100, 2),
                 "uti_aabb_unclipped": round(sum(p["aabb"][0] * p["aabb"][1] * p["aabb"][2]
                                                 for p in r["placements"]) / 0.02048 * 100, 2),
                 "stab": round(r["stab"], 2)})
out = REPO / "results" / "phase01"
with open(out / "scs_all_archived.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

grp = defaultdict(list)
for x in rows:
    grp[(x["test"], x["dataset"], x["config"])].append(x)
summ = []
for (t, ds, c), xs in sorted(grp.items()):
    m = lambda k: round(st.mean(x[k] for x in xs if x[k] is not None), 2)
    summ.append({"test": t, "dataset": ds, "config": c, "episodes": len(xs), "scs_legacy": m("scs_legacy"),
                 "scs_all": m("scs_all"), **{f"ev_{e}": m(f"ev_{e}") for e in EVENT_TYPES},
                 "fragile_support_0p2": m("fragile_support_0p2"), "n_packed": m("n_packed"),
                 "uti_mesh": m("uti_mesh"), "uti_aabb_unclipped": m("uti_aabb_unclipped"), "stab": m("stab")})
with open(out / "scs_all_archived_summary.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summ[0])); w.writeheader(); w.writerows(summ)
print("rows", len(rows))
for s in summ:
    print(f"{s['test']:8} {s['dataset'][:12]:12} {s['config']:12} SCS {s['scs_legacy']:6} SCS_all {s['scs_all']:6} "
          f"ovl {s['ev_overload']:4} hof {s['ev_heavy_on_fragile']:4} sf {s['ev_sharp_fragile']:4} sr {s['ev_sharp_rollable']:4} "
          f"fs02 {s['fragile_support_0p2']:4} Um {s['uti_mesh']:5} Ua {s['uti_aabb_unclipped']:6}")
