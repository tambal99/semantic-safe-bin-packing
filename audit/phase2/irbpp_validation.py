"""IR-BPP (REF5*) validation from the stage logs written by ir_bpp_adapter (Phase 2, §3.2).

Usage: irbpp_validation.py <out_prefix> <raw.jsonl> [<raw.jsonl> ...]

Per episode:
  * runtime environment (bin dims in sim units / metres, stages, gravity, settle rule)
  * attempted / accepted / in-loop failures (fell_out)
  * IR-BPP end-of-episode: bodies outside the container footprint (> 5 mm), below the floor
  * drop from the in-loop settled pose to the end-of-episode pose (later bodies pushing earlier ones)
  * tunnelling indicators at the end of the IR-BPP episode: AABB pairs interpenetrating by
    > 1 cm on all three axes, bodies whose bottom is below the floor
  * common final evaluation (retained / escaped, Phase-2 metrics)
Writes <out_prefix>.csv and <out_prefix>_summary.json.
"""
import csv
import json
import sys
from collections import defaultdict

import numpy as np

OUT_TOL = 0.005
DEEP = 0.01


def _n(v):
    return len(v) if isinstance(v, (list, dict)) else int(v or 0)


def episode(r):
    i = r["ref5_info"]
    env = i.get("runtime_env", {})
    st = {s["item_id"]: s for s in i.get("stages", [])}
    end = i.get("end_of_episode", [])
    drops, deep_pairs = [], []
    for e in end:
        s = st.get(e["item_id"])
        if s and s.get("in_loop_settled"):
            drops.append(s["in_loop_settled"]["lo"][2] - e["lo"][2])
    for a in range(len(end)):
        for b in range(a + 1, len(end)):
            lo = np.maximum(end[a]["lo"], end[b]["lo"]); hi = np.minimum(end[a]["hi"], end[b]["hi"])
            if np.all(hi - lo > DEEP):
                deep_pairs.append((end[a]["item_id"], end[b]["item_id"], round(float((hi - lo).min()), 4)))
    p2 = r.get("phase2", {})
    cs = p2.get("common_settled", {})
    return {
        "dataset": r["dataset"], "seed": r["seed"], "config": r["config"],
        "bin_sim_units": env.get("bin_sim_units"), "bin_m": env.get("bin_m"),
        "wall_height_m": env.get("wall_height_m"), "policy_training_bin_m": env.get("policy_training_bin_m"),
        "n_input": len(r["batch_ids"]), "n_attempted": len(st), "n_in_loop_fail": _n(i.get("fell_out")),
        "n_no_candidate": _n(i.get("no_candidate")),
        "n_retained_irbpp_end": len(end),
        "n_outside_irbpp_end": sum(1 for e in end if e["outside_m"] > OUT_TOL),
        "n_below_floor_irbpp_end": sum(1 for e in end if e["below_floor"]),
        "max_outside_irbpp_end_m": round(max([e["outside_m"] for e in end] or [0]), 4),
        "max_drop_after_acceptance_m": round(max(drops or [0]), 4),
        "n_drop_gt_2cm": sum(1 for d in drops if d > 0.02),
        "n_deep_aabb_pairs_end": len(deep_pairs), "deep_pairs": json.dumps(deep_pairs),
        "common_sim_geom": r.get("stab_detail", {}).get("sim_geom") if isinstance(r.get("stab_detail"), dict) else None,
        "common_n_packed": p2.get("n_packed"), "common_n_retained": cs.get("n_retained"),
        "common_n_escaped": cs.get("n_escaped"), "common_retained_mesh_util": cs.get("retained_mesh_util"),
        "common_y_safe_retained": cs.get("y_safe_retained"), "scs_all_settled": cs.get("scs_all"),
    }


def main():
    out, paths = sys.argv[1], sys.argv[2:]
    rows = []
    for pth in paths:
        for line in open(pth):
            r = json.loads(line)
            if r["config"].startswith("REF5") and r.get("ref5_info", {}).get("stages") is not None:
                rows.append(episode(r))
    if not rows:
        sys.exit("no REF5 records with stage logs")
    with open(out + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    agg = defaultdict(lambda: defaultdict(float))
    for r in rows:
        k = f'{r["dataset"]}|{r["config"]}|H={r["wall_height_m"]}'
        a = agg[k]; a["episodes"] += 1
        for c in ("n_input", "n_attempted", "n_in_loop_fail", "n_retained_irbpp_end", "n_outside_irbpp_end",
                  "n_below_floor_irbpp_end", "n_drop_gt_2cm", "n_deep_aabb_pairs_end", "common_n_packed",
                  "common_n_retained", "common_n_escaped"):
            a[c] += r[c] or 0
        a["mean_common_retained_mesh_util"] += (r["common_retained_mesh_util"] or 0) / 1.0
    for a in agg.values():
        a["mean_common_retained_mesh_util"] /= a["episodes"]
    json.dump({"rows": len(rows), "by_dataset_config": agg}, open(out + "_summary.json", "w"), indent=2)
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    main()
