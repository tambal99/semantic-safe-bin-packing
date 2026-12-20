"""L2 first delivery: DBLF_L2_CTX_LLM against the saved DBLF_L1 episodes on the same batches.

usage: l2_report.py <out_dir> <l1_raw.jsonl>... -- <l2_raw.jsonl>...
Writes <out_dir>/l2_episodes.csv   L1 and L2 rows (same columns as pilot_results.csv)
       <out_dir>/l2_counts.csv     per batch: steps, >=2 safe candidates, triggers, valid calls, B, retries, fallbacks
       <out_dir>/l2_paired.csv     per batch L2 - L1 differences
       <out_dir>/l2_timing.csv     per (scenario, config): per-object wall time mean / P95, calls/object, call latency
       <out_dir>/l2_decisions.csv  one row per L2 model decision
       <out_dir>/l2_batches.csv    ordered 30 batch IDs per (scenario, seed) and the L1 match check
No metric is recomputed: every value is read from the run_benchmark records.
"""
import csv, json, sys
from statistics import mean
import numpy as np
from build_pilot_tables import row, DS

L1, L2 = "DBLF_L1", "DBLF_L2_CTX_LLM"


def p95(v):
    # same definition as the manuscript timing table (make_manuscript_tables.py): numpy linear interpolation
    return float(np.percentile(v, 95)) if v else None


def write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def main():
    out = sys.argv[1]; i = sys.argv.index("--")
    l1 = [json.loads(l) for p in sys.argv[2:i] for l in open(p)]
    l2 = [json.loads(l) for p in sys.argv[i + 1:] for l in open(p)]
    l1 = {(r["dataset"], r["seed"]): r for r in l1 if r["config"] == L1}
    l2 = {(r["dataset"], r["seed"]): r for r in l2 if r["config"] == L2}
    keys = sorted(l2)

    eps, counts, paired, batches, decs = [], [], [], [], []
    for k in keys:
        a, b = l1[k], l2[k]
        ra, rb = row(a), row(b)
        ra.update(pair_level="L1", selector="none")         # L1: no selector
        rb.update(pair_level="L2", selector="ctx_llm")      # L2: contextual LLM tie-break
        eps += [ra, rb]
        diag = b.get("diagnostics") or []
        dl = b.get("llm_decisions") or []
        trig = [d for d in diag if d.get("l2_trigger")]
        counts.append({
            "dataset": DS[k[0]], "seed": k[1], "steps": len(diag),
            "steps_ge2_safe": sum(1 for d in diag if d.get("l2_n_safe") == 2),
            "steps_score_gap_le_0p05": sum(1 for d in diag if d.get("l2_n_safe") == 2
                                           and d.get("l2_score_gap", 1) <= 0.05 + 1e-9),
            "close_score_but_dist_lt_5cm": sum(1 for d in diag if d.get("l2_n_safe") == 2
                                               and d.get("l2_score_gap", 1) <= 0.05 + 1e-9
                                               and not d.get("l2_trigger")),
            "steps_only_A": sum(1 for d in diag if d.get("l2_n_safe") == 1),
            "steps_no_safe": sum(1 for d in diag if not d.get("placed")),
            "l2_triggers": len(trig),
            "valid_llm_choices": sum(1 for d in dl if not d.get("fallback")),
            "chose_B": sum(1 for d in dl if not d.get("fallback") and d.get("choice") == "B"),
            "agree_with_ctx_det": sum(1 for d in dl if not d.get("fallback") and d.get("choice") == d.get("det_choice")),
            "retries": sum((d.get("attempt") or 1) - 1 for d in dl if not d.get("fallback")),
            "fallbacks": sum(1 for d in dl if d.get("fallback")),
            "model_versions": ";".join(sorted({d.get("model_version") or "" for d in dl if d.get("model_version")})),
            "prompt_version": ";".join(sorted({d.get("prompt_version") or "" for d in dl})),
            "prompt_sha256_16_distinct": len({d.get("prompt_sha256_16") for d in dl}),
        })
        ta = [o["total_s"] for o in a["timing"]["objects"]]
        tb = [o["total_s"] for o in b["timing"]["objects"]]
        pr = {"dataset": DS[k[0]], "seed": k[1]}
        for m in ("n_packed", "scs_all", "y_safe", "mesh_util", "settled_y_safe", "settled_mesh_util",
                  "settled_n_retained", "fragile_n_fell_in_bin", "fragile_n_escaped", "fragile_n_packed"):
            x, y = ra.get(m), rb.get(m)
            pr[f"L1_{m}"], pr[f"L2_{m}"] = x, y
            pr[f"d_{m}"] = round(y - x, 2) if x is not None and y is not None else None
        pr["L1_mean_obj_s"], pr["L2_mean_obj_s"] = round(mean(ta), 3), round(mean(tb), 3)
        pr["d_mean_obj_s"] = round(mean(tb) - mean(ta), 3)
        pr["identical_placements"] = a.get("placements") == b.get("placements")
        paired.append(pr)
        batches.append({"dataset": DS[k[0]], "seed": k[1], "batch_ids": " ".join(b["batch_ids"]),
                        "matches_saved_L1_ids_and_order": b["batch_ids"] == a["batch_ids"],
                        "n_ids": len(b["batch_ids"])})
        for j, d in enumerate(dl):
            decs.append({"dataset": DS[k[0]], "seed": k[1], "i": j, "item_id": d.get("item_id"),
                         "choice": d.get("choice"), "ctx_det_choice": d.get("det_choice"),
                         "fallback": d.get("fallback", False), "attempt": d.get("attempt"),
                         "latency_s": d.get("latency_s"), "tok_in": d.get("tok_in"), "tok_out": d.get("tok_out"),
                         "tok_thought": d.get("tok_thought"), "model_version": d.get("model_version"),
                         "prompt_version": d.get("prompt_version"), "prompt_sha256_16": d.get("prompt_sha256_16"),
                         "reason": (d.get("reason") or "")[:300]})

    timing = []
    for ds in sorted({k[0] for k in keys}):
        for cfg, src in ((L1, l1), (L2, l2)):
            recs = [src[k] for k in keys if k[0] == ds]
            objs = [o for r in recs for o in r["timing"]["objects"]]
            lat = [d["latency_s"] for r in recs for d in (r.get("llm_decisions") or []) if d.get("latency_s")]
            ncall = sum(o.get("llm_calls", 0) for o in objs)
            timing.append({"dataset": DS[ds], "config": cfg, "object_steps": len(objs),
                           "mean_s_per_object": round(mean(o["total_s"] for o in objs), 3),
                           "p95_s_per_object": round(p95([o["total_s"] for o in objs]), 3),
                           "calls_per_object": round(ncall / len(objs), 4),
                           "mean_latency_per_call_s": round(mean(lat), 2) if lat else "n/a (no calls)",
                           "p95_latency_per_call_s": round(p95(lat), 2) if lat else "n/a (no calls)"})

    write(f"{out}/l2_episodes.csv", eps)
    write(f"{out}/l2_counts.csv", counts)
    write(f"{out}/l2_paired.csv", paired)
    write(f"{out}/l2_timing.csv", timing)
    write(f"{out}/l2_batches.csv", batches)
    if decs:
        write(f"{out}/l2_decisions.csv", decs)


if __name__ == "__main__":
    main()
