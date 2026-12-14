"""Build Stage B pilot tables (Phase 2, Task 5).

usage: build_pilot_tables.py <out_dir> <raw.jsonl> [<raw.jsonl> ...]
Writes  <out_dir>/pilot_results.csv           one row per episode
        <out_dir>/candidate_diagnostics.jsonl  one row per (episode, object) planner diagnostic
        <out_dir>/pilot_paired.csv            CTX_LLM - CTX_DET per (dataset, seed, level)
        <out_dir>/pilot_decisions.csv         one row per contextual selector decision
        <out_dir>/pilot_aggregates.json       means per (dataset, config) + decision agreement
No metric is recomputed here: every value is read from the records written by run_benchmark.
"""
import csv, json, sys
from collections import defaultdict
from statistics import mean

PAIRS = {"META_L3_CTX_DET": ("L3", "ctx_det"), "META_L3_CTX_LLM": ("L3", "ctx_llm"),
         "META_L4_CTX_DET": ("L4", "ctx_det"), "META_L4_CTX_LLM": ("L4", "ctx_llm"),
         "REF5_CTX_DET": ("REF5", "ctx_det"), "REF5_CTX_LLM": ("REF5", "ctx_llm")}
DS = {"IR-BPP-Kitchen-Stress": "Kitchen-Hard+YCB", "OPA-Full-Stress": "OPA-standard"}


def row(r):
    p2 = r.get("phase2", {}); cs = p2.get("common_settled", {}); fr = cs.get("fragile", {})
    dec = r.get("llm_decisions") or []
    tok = defaultdict(float)
    for d in dec:
        for k in ("tok_in", "tok_out", "tok_thought", "latency_s"):
            tok[k] += d.get(k) or 0
    level, sel = PAIRS.get(r["config"], ("control", "none"))
    return {
        "dataset": DS.get(r["dataset"], r["dataset"]), "seed": r["seed"], "config": r["config"],
        "pair_level": level, "selector": sel, "llm_mode": r.get("llm_mode"),
        "n_input": p2.get("n_input"), "n_packed": p2.get("n_packed"), "failed": r.get("failed"),
        "uti_box": round(100 * r["uti"], 2) if r.get("uti") is not None else None,
        "mesh_util": p2.get("mesh_util"),
        "scs_all": p2.get("scs_all"), "n_compatible": p2.get("n_compatible"), "y_safe": p2.get("y_safe"),
        "ev_sharp_fragile": p2.get("events", {}).get("sharp_fragile"),
        "ev_sharp_rollable": p2.get("events", {}).get("sharp_rollable"),
        "ev_heavy_on_fragile": p2.get("events", {}).get("heavy_on_fragile"),
        "ev_overload": p2.get("events", {}).get("overload"),
        "fragile_support_0p2": p2.get("fragile_support_0p2"),
        "viol_legacy": r.get("viol"), "neighviol_legacy": r.get("neighviol"),
        "stab": r.get("stab"), "sim_geom": (r.get("stab_detail") or {}).get("sim_geom"),
        # initial_penetration is a dict {pairs_gt_tol, max_depth_m, tol_m}; len() of it was always 3
        "init_pen_pairs": ((r.get("stab_detail") or {}).get("initial_penetration") or {}).get("pairs_gt_tol"),
        "init_pen_max_mm": round(1000 * (((r.get("stab_detail") or {}).get("initial_penetration") or {}).get("max_depth_m") or 0), 2),
        "settled_n_retained": cs.get("n_retained"), "settled_n_escaped": cs.get("n_escaped"),
        "settled_scs_all": cs.get("scs_all"), "settled_y_safe": cs.get("y_safe_retained"),
        "settled_mesh_util": cs.get("retained_mesh_util"),
        "fragile_n_input": fr.get("n_input"), "fragile_n_packed": fr.get("n_packed"),
        "fragile_n_retained": fr.get("n_retained"), "fragile_n_fell_in_bin": fr.get("n_fell_in_bin"),
        "fragile_n_escaped": fr.get("n_escaped"),
        "sel_decisions": len(dec), "llm_fallbacks": r.get("llm_fallbacks"),
        "agree_with_det": sum(1 for d in dec if d.get("choice") == d.get("det_choice")) if dec else None,
        "det_tied_all": sum(1 for d in dec if d.get("det_tied_all")) if dec else None,
        "tok_in": int(tok["tok_in"]), "tok_out": int(tok["tok_out"]), "tok_thought": int(tok["tok_thought"]),
        "llm_latency_s": round(tok["latency_s"], 1), "wall_s": round(r.get("wall_s") or 0, 1),
    }


def main():
    out, paths = sys.argv[1], sys.argv[2:]
    recs = [json.loads(l) for p in paths for l in open(p)]
    rows = [row(r) for r in recs]
    rows.sort(key=lambda x: (x["dataset"], x["config"], x["seed"]))
    with open(f"{out}/pilot_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    with open(f"{out}/candidate_diagnostics.jsonl", "w") as f:
        for r in recs:
            for i, d in enumerate(r.get("diagnostics") or []):
                f.write(json.dumps({"dataset": DS.get(r["dataset"], r["dataset"]), "seed": r["seed"],
                                    "config": r["config"], "step": i, **d}) + "\n")

    dec_rows = []
    for r in recs:
        if r["config"] not in PAIRS: continue
        for i, d in enumerate(r.get("llm_decisions") or []):
            dec_rows.append({"dataset": DS.get(r["dataset"]), "seed": r["seed"], "config": r["config"],
                             "i": i, "item_id": d.get("item_id"), "n_candidates": d.get("n_candidates"),
                             "choice": d.get("choice"), "det_choice": d.get("det_choice"),
                             "det_step": d.get("det_step"), "det_tied_all": d.get("det_tied_all"),
                             "fallback": d.get("fallback", False), "latency_s": d.get("latency_s"),
                             "tok_in": d.get("tok_in"), "tok_out": d.get("tok_out"),
                             "tok_thought": d.get("tok_thought"), "reason": (d.get("reason") or "")[:300]})
    with open(f"{out}/pilot_decisions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dec_rows[0])); w.writeheader(); w.writerows(dec_rows)

    METRICS = ["n_packed", "mesh_util", "scs_all", "y_safe", "stab", "settled_n_retained",
               "settled_n_escaped", "settled_scs_all", "settled_y_safe", "settled_mesh_util",
               "fragile_n_retained", "viol_legacy", "neighviol_legacy"]
    idx = {(x["dataset"], x["seed"], x["config"]): x for x in rows}
    paired = []
    for (ds, seed, cfg), x in idx.items():
        if cfg not in PAIRS or PAIRS[cfg][1] != "ctx_llm": continue
        y = idx.get((ds, seed, cfg.replace("CTX_LLM", "CTX_DET")))
        if not y: continue
        pr = {"dataset": ds, "seed": seed, "level": PAIRS[cfg][0]}
        for m in METRICS:
            a, b = x.get(m), y.get(m)
            pr[f"d_{m}"] = None if a is None or b is None else round(a - b, 3)
        paired.append(pr)
    paired.sort(key=lambda p: (p["dataset"], p["level"], p["seed"]))
    with open(f"{out}/pilot_paired.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(paired[0])); w.writeheader(); w.writerows(paired)

    agg = {"by_dataset_config": {}, "paired_mean_diff": {}, "decisions": {}}
    g = defaultdict(list)
    for x in rows: g[(x["dataset"], x["config"])].append(x)
    for (ds, cfg), xs in sorted(g.items()):
        agg["by_dataset_config"][f"{ds}|{cfg}"] = {
            "episodes": len(xs),
            **{m: round(mean(v[m] for v in xs if v[m] is not None), 2)
               for m in METRICS + ["failed", "tok_in", "tok_out", "tok_thought", "wall_s"]
               if any(v[m] is not None for v in xs)}}
    gp = defaultdict(list)
    for p in paired: gp[(p["dataset"], p["level"])].append(p); gp[("ALL", p["level"])].append(p); gp[("ALL", "ALL")].append(p)
    for k, ps in gp.items():
        agg["paired_mean_diff"]["|".join(k)] = {
            "n_pairs": len(ps),
            **{m: {"mean": round(mean(p[f"d_{m}"] for p in ps), 2),
                   "llm_better_or_eq": None,
                   "n_pos": sum(p[f"d_{m}"] > 0 for p in ps), "n_zero": sum(p[f"d_{m}"] == 0 for p in ps),
                   "n_neg": sum(p[f"d_{m}"] < 0 for p in ps)} for m in METRICS}}
        for m in METRICS: agg["paired_mean_diff"]["|".join(k)][m].pop("llm_better_or_eq")
    gd = defaultdict(list)
    for d in dec_rows: gd[(d["dataset"], d["config"])].append(d)
    for (ds, cfg), ds_ in sorted(gd.items()):
        tied = [d for d in ds_ if d["det_tied_all"]]; untied = [d for d in ds_ if not d["det_tied_all"]]
        agg["decisions"][f"{ds}|{cfg}"] = {
            "n": len(ds_), "fallbacks": sum(bool(d["fallback"]) for d in ds_),
            "agree": sum(d["choice"] == d["det_choice"] for d in ds_),
            "n_det_tied_all": len(tied), "agree_when_tied": sum(d["choice"] == d["det_choice"] for d in tied),
            "n_det_decisive": len(untied), "agree_when_decisive": sum(d["choice"] == d["det_choice"] for d in untied),
            "det_step_counts": {s: sum(d["det_step"] == s for d in ds_) for s in sorted({d["det_step"] for d in ds_})}}
    json.dump(agg, open(f"{out}/pilot_aggregates.json", "w"), indent=1)
    print(len(rows), "episodes;", len(dec_rows), "selector decisions;", len(paired), "pairs")


if __name__ == "__main__":
    main()
