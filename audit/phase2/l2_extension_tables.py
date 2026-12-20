"""Extension tables (manuscript 6160519 revision): 18 configurations x 2 scenarios x seeds.

usage: l2_extension_tables.py <out_dir> <max_seed> <manifest.csv>
manifest.csv columns: path,machine,label   (one run-record file per line; label e.g. stageB / l2_first / new)
Writes <out_dir>/episodes.csv          one row per (scenario, seed, config) with provenance columns
       <out_dir>/batch_check.csv       per (scenario, seed): identical ordered 30-object batch for all configs
       <out_dir>/table_main.csv        per (scenario, config): mean and SD over seeds, fragile counts
       <out_dir>/paired.csv            per (scenario, comparison, seed): differences; plus mean/SD rows
       <out_dir>/timing.csv            per (scenario, config): per-object mean/P95, calls/object, call latency
       <out_dir>/l2_breakdown.csv      per (scenario, heuristic, seed): 2-safe / gap<=0.05 / triggers / B
       <out_dir>/decisions.csv         one row per selector decision of the LLM configurations
No metric is recomputed: values are read from the run_benchmark records (via build_pilot_tables.row).
"""
import csv, json, sys
from collections import defaultdict
from statistics import mean, stdev
import numpy as np
from build_pilot_tables import row, DS

CONFIGS = ["DBLF_L0", "DBLF_L0_ORIENT", "DBLF_L1", "DBLF_L2_CTX_LLM",
           "FIRSTFIT_L0", "FIRSTFIT_L1", "FIRSTFIT_L2_CTX_LLM", "HM_L0", "HM_L1", "HM_L2_CTX_LLM",
           "META_L3_CTX_DET", "META_L3_CTX_LLM", "META_L4_CTX_DET", "META_L4_CTX_LLM",
           "REF5", "REF5_L1", "REF5_CTX_DET", "REF5_CTX_LLM"]
LLM = {"DBLF_L2_CTX_LLM", "FIRSTFIT_L2_CTX_LLM", "HM_L2_CTX_LLM", "META_L3_CTX_LLM", "META_L4_CTX_LLM", "REF5_CTX_LLM"}
LEVEL = {"DBLF_L0": "L0", "DBLF_L0_ORIENT": "L0-orient", "DBLF_L1": "L1", "DBLF_L2_CTX_LLM": "L2",
         "FIRSTFIT_L0": "L0", "FIRSTFIT_L1": "L1", "FIRSTFIT_L2_CTX_LLM": "L2", "HM_L0": "L0", "HM_L1": "L1",
         "HM_L2_CTX_LLM": "L2", "META_L3_CTX_DET": "L3", "META_L3_CTX_LLM": "L3", "META_L4_CTX_DET": "L4",
         "META_L4_CTX_LLM": "L4", "REF5": "IR-BPP", "REF5_L1": "IR-BPP+rules", "REF5_CTX_DET": "IR-BPP+rules",
         "REF5_CTX_LLM": "IR-BPP+rules"}
COMPARISONS = [  # (name, A, B): difference A - B per batch
    ("L1 - ORIENT (DBLF)", "DBLF_L1", "DBLF_L0_ORIENT"),
    ("L1 - L0 (DBLF)", "DBLF_L1", "DBLF_L0"),
    ("L1 - L0 (FirstFit)", "FIRSTFIT_L1", "FIRSTFIT_L0"),
    ("L1 - L0 (HM)", "HM_L1", "HM_L0"),
    ("L2 - L1 (DBLF)", "DBLF_L2_CTX_LLM", "DBLF_L1"),
    ("L2 - L1 (FirstFit)", "FIRSTFIT_L2_CTX_LLM", "FIRSTFIT_L1"),
    ("L2 - L1 (HM)", "HM_L2_CTX_LLM", "HM_L1"),
    ("L3 LLM - DET", "META_L3_CTX_LLM", "META_L3_CTX_DET"),
    ("L4 LLM - DET", "META_L4_CTX_LLM", "META_L4_CTX_DET"),
    ("IR-BPP rules+LLM - rules+DET", "REF5_CTX_LLM", "REF5_CTX_DET"),
    ("IR-BPP rules - original", "REF5_L1", "REF5"),
]
METRICS = ["scs_all", "y_safe", "settled_y_safe", "mesh_util", "settled_mesh_util", "settled_n_retained", "n_packed"]


def p95(v):
    return float(np.percentile(v, 95)) if v else None  # same definition as the manuscript timing table


def sd(v):
    return round(stdev(v), 2) if len(v) > 1 else None


def write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def main():
    out, max_seed, manifest = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    recs, dup = {}, []
    for m in csv.DictReader(open(manifest)):
        for line in open(m["path"]):
            r = json.loads(line)
            if r["config"] not in CONFIGS or r["seed"] > max_seed:
                continue
            k = (r["dataset"], r["seed"], r["config"])
            if k in recs:
                dup.append(k)
                continue
            recs[k] = (r, m["machine"], m["label"])
    missing = [(d, s, c) for d in DS for s in range(max_seed + 1) for c in CONFIGS if (d, s, c) not in recs]

    eps = []
    for (d, s, c), (r, mach, lab) in sorted(recs.items()):
        x = row(r)
        x.update(pair_level=LEVEL[c], selector=("ctx_llm" if c in LLM else ("ctx_det" if "CTX_DET" in c else "none")),
                 machine=mach, source=lab, batch_group=("pilot (seeds 0-2)" if s <= 2 else "additional"),
                 overlaps_v1_dev_seeds=(s >= 3))
        eps.append(x)
    write(f"{out}/episodes.csv", eps)

    bc = []
    for d in DS:
        for s in range(max_seed + 1):
            ids = {c: recs[(d, s, c)][0]["batch_ids"] for c in CONFIGS if (d, s, c) in recs}
            ref = next(iter(ids.values())) if ids else None
            bc.append({"dataset": DS[d], "seed": s, "n_configs": len(ids),
                       "identical_ordered_batch": all(v == ref for v in ids.values()),
                       "n_objects": len(ref) if ref else 0})
    write(f"{out}/batch_check.csv", bc)

    R = {(d, s, c): row(r) for (d, s, c), (r, _, _) in recs.items()}
    main_rows = []
    for d in DS:
        for c in CONFIGS:
            rs = [R[(d, s, c)] for s in range(max_seed + 1) if (d, s, c) in R]
            if not rs:
                continue
            o = {"dataset": DS[d], "config": c, "level": LEVEL[c], "n_seeds": len(rs)}
            for m in METRICS:
                v = [x[m] for x in rs if x[m] is not None]
                o[f"{m}_mean"] = round(mean(v), 2) if v else None
                o[f"{m}_sd"] = sd(v)
            fp = sum(x["fragile_n_packed"] or 0 for x in rs)
            o["fragile_fell"] = f"{sum(x['fragile_n_fell_in_bin'] or 0 for x in rs)}/{fp}"
            o["fragile_escaped"] = f"{sum(x['fragile_n_escaped'] or 0 for x in rs)}/{fp}"
            main_rows.append(o)
    write(f"{out}/table_main.csv", main_rows)

    pr = []
    for d in DS:
        for name, a, b in COMPARISONS:
            diffs = defaultdict(list)
            for s in range(max_seed + 1):
                if (d, s, a) not in R or (d, s, b) not in R:
                    continue
                o = {"dataset": DS[d], "comparison": name, "seed": s}
                for m in METRICS:
                    x, y = R[(d, s, a)][m], R[(d, s, b)][m]
                    o[f"d_{m}"] = round(x - y, 2) if x is not None and y is not None else None
                    if o[f"d_{m}"] is not None:
                        diffs[m].append(o[f"d_{m}"])
                pr.append(o)
            if diffs:
                o = {"dataset": DS[d], "comparison": name, "seed": f"mean (n={len(diffs['scs_all'])})"}
                o.update({f"d_{m}": round(mean(diffs[m]), 2) if diffs[m] else None for m in METRICS})
                pr.append(o)
                o = {"dataset": DS[d], "comparison": name, "seed": "SD"}
                o.update({f"d_{m}": sd(diffs[m]) for m in METRICS})
                pr.append(o)
    write(f"{out}/paired.csv", pr)

    tm = []
    for d in DS:
        for c in CONFIGS:
            rr = [recs[(d, s, c)][0] for s in range(max_seed + 1) if (d, s, c) in recs]
            objs = [o for r in rr for o in (r.get("timing") or {}).get("objects", [])]
            if not objs:
                continue
            lat = [x["latency_s"] for r in rr for x in (r.get("llm_decisions") or []) if x.get("latency_s")]
            dec = [x for r in rr for x in (r.get("llm_decisions") or [])]
            tm.append({"dataset": DS[d], "config": c, "object_steps": len(objs),
                       "mean_s_per_object": round(mean(o["total_s"] for o in objs), 3),
                       "p95_s_per_object": round(p95([o["total_s"] for o in objs]), 3),
                       "selector_decisions_per_object": round(len(dec) / len(objs), 4),
                       "llm_calls_per_object": round(len(lat) / len(objs), 4) if c in LLM else 0,
                       "mean_latency_per_call_s": round(mean(lat), 2) if lat else "n/a",
                       "p95_latency_per_call_s": round(p95(lat), 2) if lat else "n/a",
                       "fallbacks": sum(1 for x in dec if x.get("fallback")),
                       "retries": sum((x.get("attempt") or 1) - 1 for x in dec if not x.get("fallback")),
                       "tok_in": sum(x.get("tok_in") or 0 for x in dec),
                       "tok_out": sum(x.get("tok_out") or 0 for x in dec),
                       "tok_thought": sum(x.get("tok_thought") or 0 for x in dec)})
    write(f"{out}/timing.csv", tm)

    l2 = []
    for d in DS:
        for c in ("DBLF_L2_CTX_LLM", "FIRSTFIT_L2_CTX_LLM", "HM_L2_CTX_LLM"):
            for s in range(max_seed + 1):
                if (d, s, c) not in recs:
                    continue
                r = recs[(d, s, c)][0]; dg = r.get("diagnostics") or []; dl = r.get("llm_decisions") or []
                two = [x for x in dg if x.get("l2_n_safe") == 2]
                close = [x for x in two if x.get("l2_score_gap", 1) <= 0.05 + 1e-9]
                l2.append({"dataset": DS[d], "config": c, "seed": s, "steps": len(dg), "steps_ge2_safe": len(two),
                           "score_gap_le_0p05": len(close), "close_but_dist_lt_5cm": sum(1 for x in close if not x.get("l2_trigger")),
                           "triggers": sum(1 for x in dg if x.get("l2_trigger")),
                           "valid_llm_choices": sum(1 for x in dl if not x.get("fallback")),
                           "chose_B": sum(1 for x in dl if not x.get("fallback") and x.get("choice") == "B"),
                           "agree_ctx_det": sum(1 for x in dl if not x.get("fallback") and x.get("choice") == x.get("det_choice")),
                           "fallbacks": sum(1 for x in dl if x.get("fallback"))})
    write(f"{out}/l2_breakdown.csv", l2)

    dec_rows = []
    for (d, s, c), (r, mach, lab) in sorted(recs.items()):
        if c not in LLM:
            continue
        for i, x in enumerate(r.get("llm_decisions") or []):
            dec_rows.append({"dataset": DS[d], "seed": s, "config": c, "i": i, "item_id": x.get("item_id"),
                             "n_candidates": x.get("n_candidates"), "choice": x.get("choice"),
                             "ctx_det_choice": x.get("det_choice"), "fallback": x.get("fallback", False),
                             "attempt": x.get("attempt"), "latency_s": x.get("latency_s"),
                             "model_version": x.get("model_version"), "prompt_version": x.get("prompt_version"),
                             "reason": (x.get("reason") or "")[:300]})
    if dec_rows:
        write(f"{out}/decisions.csv", dec_rows)

    print(f"episodes {len(recs)}; missing {len(missing)}; duplicates skipped {len(dup)}")
    for m in missing[:40]:
        print("  missing", m)
    for k in dup[:10]:
        print("  duplicate", k)


if __name__ == "__main__":
    main()
