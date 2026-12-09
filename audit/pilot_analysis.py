"""Phase-1 pilot analysis: per-episode table, candidate diagnostics, fixed-state agreement,
paired comparisons. Writes into results/phase01/:
  pilot_raw.jsonl                 all pilot records (+ scenario, model)
  pilot_results.csv               one row per episode (all outcomes, incl. failures)
  candidate_diagnostics.jsonl     one row per processed object (Task B)
  pilot_summary.json              aggregates used in next_steps.md
"""
import csv
import glob
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.datasets.relabel import class_key  # noqa: E402

OUT = REPO / "results" / "phase01"
PRICES = {"gemini-4-neon": (3.0, 15.0), "gemini-2.5-flash-lite": (0.10, 0.40)}   # USD / 1M tokens (list prices, approx.)

recs = []
for f in sorted(glob.glob(str(OUT / "pilot" / "*" / "*" / "*_raw.jsonl"))):
    scen = Path(f).parts[-3]
    model = "gemini-2.5-flash-lite" if "flashlite" in f else "gemini-4-neon"
    for line in open(f):
        r = json.loads(line)
        r["scenario"], r["model"] = scen, model
        r["config_id"] = r["config"] + ("@flashlite" if model != "gemini-4-neon" else "")
        recs.append(r)

with open(OUT / "pilot_raw.jsonl", "w") as f:
    for r in recs:
        f.write(json.dumps(r, default=float) + "\n")


def ep_row(r):
    objs = r["timing"]["objects"]
    calls = sum(o.get("llm_calls", 0) for o in objs)
    tin = sum(o.get("tok_in", 0) for o in objs)
    tout = sum(o.get("tok_out", 0) + o.get("tok_thought", 0) for o in objs)
    api = [o["llm_api_s"] / o["llm_calls"] for o in objs if o.get("llm_calls")]
    per = r["stab_detail"].get("per_object", [])
    pin, pout = PRICES.get(r["model"], (0, 0))
    uses_llm = r["config"] in ("META_L3", "META_L4", "REF5_LLM")
    sa, sas = r.get("scs_all_detail") or {}, r.get("scs_all_settled_detail") or {}
    return {"scenario": r["scenario"], "variant": r.get("dataset_variant"), "seed": r["seed"],
            "config": r["config_id"], "model": r["model"] if uses_llm else "-",
            "n_packed": r["num"], "n_unpacked": r["failed"], "scs_legacy": round(r["scs"], 2),
            "scs_all": sa.get("scs_all"), "scs_all_settled": sas.get("scs_all") if sas else None,
            **{f"ev_{k}": v for k, v in (sa.get("events") or {}).items()},
            "fragile_support_0p2": sa.get("fragile_support_0p2"),
            "viol": r["viol"], "neighviol": r["neighviol"],
            "uti_mesh": round(r["uti_mesh"] * 100, 2),
            "uti_aabb_unclipped": round(sum(p["aabb"][0] * p["aabb"][1] * p["aabb"][2] for p in r["placements"]) / 0.02048 * 100, 2),
            "stab": round(r["stab"], 2),
            "fragile_packed": sum(1 for o in per if o["fragile"]),
            "fragile_fell": sum(1 for o in per if o["fragile"] and o["fell"]),
            "selector_calls": r["llm_stats"].get("calls", 0) if r["llm_stats"] else 0,
            "llm_api_calls": calls, "tok_in": tin, "tok_out_incl_thought": tout,
            "cost_usd": round(tin / 1e6 * pin + tout / 1e6 * pout, 4),
            "llm_latency_mean_s": round(st.mean(api), 2) if api else None,
            "llm_latency_p95_s": round(sorted(api)[int(0.95 * (len(api) - 1))], 2) if api else None,
            "wall_s": round(r["wall_s"], 1), "s_per_object": round(r["wall_s"] / max(1, len(objs)), 2),
            "invalid": r.get("INVALID", ""), "fallbacks": r.get("llm_silent_fallbacks", 0)}


rows = [ep_row(r) for r in recs]
rows.sort(key=lambda x: (x["scenario"], x["config"], x["seed"]))
with open(OUT / "pilot_results.csv", "w", newline="") as f:
    keys = sorted({k for x in rows for k in x}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
    w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)

# ---------------- candidate diagnostics (Task B)
DS = {"kitchen_hard_ycb": "IR-BPP-Kitchen-Stress", "opa_standard": "OPA-Full-Stress"}
diag_rows = []
for r in recs:
    for k, d in enumerate(r.get("diagnostics", [])):
        iid = d.get("item_id", "")
        ds = DS[r["scenario"]]
        cls = class_key("YCB-Stress", iid[4:]) if iid.startswith("ycb_") else class_key(ds, iid)
        diag_rows.append({"scenario": r["scenario"], "seed": r["seed"], "config": r["config_id"], "step": k,
                          "class": cls, **d})
with open(OUT / "candidate_diagnostics.jsonl", "w") as f:
    for d in diag_rows:
        f.write(json.dumps(d, default=float) + "\n")


def frac(xs, pred):
    xs = list(xs)
    return round(sum(1 for x in xs if pred(x)) / len(xs), 3) if xs else None


summary = {"headroom": {}, "rejection_by_rule": {}, "rejection_by_class_top": {}, "agreement": {}, "paired": {},
           "llm_choice_distribution": {}}
by = defaultdict(list)
for d in diag_rows:
    by[(d["scenario"], d["config"])].append(d)
for (sc, cfg), ds in sorted(by.items()):
    g = [d for d in ds if "n_geom" in d]
    sl = [d for d in ds if "shortlist_n" in d]
    sel = [d for d in sl if d.get("shortlist_n", 0) >= 2]
    summary["headroom"][f"{sc}|{cfg}"] = {
        "objects": len(ds),
        "fits_empty_container": frac(ds, lambda d: d.get("fits_empty_container", True)),
        "zero_geometric": frac(g, lambda d: d["n_geom"] == 0),
        "zero_safe": frac(g, lambda d: d["n_safe"] == 0),
        "one_safe": frac(g, lambda d: d["n_safe"] == 1),
        "two_plus_safe": frac(g, lambda d: d["n_safe"] >= 2),
        "median_geom": st.median([d["n_geom"] for d in g]) if g else None,
        "median_safe": st.median([d["n_safe"] for d in g]) if g else None,
        "two_plus_distinct_shortlisted": frac(sl, lambda d: d.get("shortlist_n", 0) >= 2),
        "selector_invoked": frac(sl, lambda d: d.get("selector_invoked")),
        "det_discriminates_given_2plus": frac(sel, lambda d: not d.get("det_tied_all")),
        "det_tied_all_given_2plus": frac(sel, lambda d: d.get("det_tied_all")),
        "det_deciding_step": dict(Counter(d.get("det_step") for d in sel)),
    }
    rej = Counter()
    tot = sum(d["n_geom"] for d in g)
    for d in g:
        rej.update(d.get("rejected_by_rule", {}))
    summary["rejection_by_rule"][f"{sc}|{cfg}"] = {k: round(v / tot, 3) for k, v in rej.items()} if tot else {}
    cls_rej = defaultdict(lambda: [0, 0])
    for d in g:
        cls_rej[d["class"]][0] += d["n_rejected"]; cls_rej[d["class"]][1] += d["n_geom"]
    top = sorted(((c, round(a / b, 3), b) for c, (a, b) in cls_rej.items() if b >= 200), key=lambda x: -x[1])[:8]
    summary["rejection_by_class_top"][f"{sc}|{cfg}"] = top

# fixed-state agreement: LLM choice vs shadow deterministic choice on the same shortlist
for r in recs:
    if r["config"] not in ("META_L3", "META_L4", "REF5_LLM"):
        continue
    key = f"{r['scenario']}|{r['config_id']}"
    a = summary["agreement"].setdefault(key, {"decisions": 0, "agree": 0, "llm_choice": Counter(),
                                              "det_choice": Counter(), "tied_all": 0, "agree_when_det_discriminates": [0, 0],
                                              "llm_lateral_minus_det": [], "llm_height_minus_det_cm": [], "llm_base_ok_worse": 0})
    for d in r["llm_decisions"]:
        if "det_choice" not in d:
            continue
        a["decisions"] += 1
        a["agree"] += d["choice"] == d["det_choice"]
        a["llm_choice"][d["choice"]] += 1
        a["det_choice"][d["det_choice"]] += 1
        a["tied_all"] += bool(d.get("det_tied_all"))
        if not d.get("det_tied_all"):
            a["agree_when_det_discriminates"][1] += 1
            a["agree_when_det_discriminates"][0] += d["choice"] == d["det_choice"]
    for d in r.get("diagnostics", []):
        if not d.get("selector_invoked") or d.get("chosen_index") is None or not d.get("shortlist"):
            continue
        c, k = d["shortlist"][d["chosen_index"]], d["shortlist"][d["det_index"]]
        a["llm_lateral_minus_det"].append(c["lateral"] - k["lateral"])
        a["llm_height_minus_det_cm"].append(round((c["height"] - k["height"]) * 100, 2))
        a["llm_base_ok_worse"] += (k["base_ok"] and not c["base_ok"])
for key, a in summary["agreement"].items():
    n = a["decisions"]
    a["agreement_rate"] = round(a["agree"] / n, 3) if n else None
    ad = a.pop("agree_when_det_discriminates")
    a["agreement_when_det_discriminates"] = round(ad[0] / ad[1], 3) if ad[1] else None
    a["n_det_discriminates"] = ad[1]
    lat, hgt = a.pop("llm_lateral_minus_det"), a.pop("llm_height_minus_det_cm")
    a["mean_lateral_llm_minus_det"] = round(st.mean(lat), 3) if lat else None
    a["mean_height_llm_minus_det_cm"] = round(st.mean(hgt), 2) if hgt else None
    a["llm_choice"], a["det_choice"] = dict(a["llm_choice"]), dict(a["det_choice"])

# paired comparisons (same scenario, same seed)
E = {(x["scenario"], x["config"], x["seed"]): x for x in rows}
PAIRS = [("META_L3_DET", "META_L3"), ("META_L4_DET", "META_L4"), ("REF5_DET_MATCHED", "REF5_LLM"),
         ("REF5_L1", "REF5_LLM"), ("REF5_L1", "REF5_DET_MATCHED"), ("DBLF_L0", "DBLF_L0_ORIENT"),
         ("DBLF_L0_ORIENT", "DBLF_L1"), ("DBLF_L0", "DBLF_L1"), ("META_L3", "META_L3@flashlite"),
         ("META_L3_DET", "META_L3@flashlite")]
ENDP = ["scs_all", "scs_all_settled", "scs_legacy", "n_packed", "uti_mesh", "stab", "fragile_fell",
        "ev_sharp_fragile", "ev_sharp_rollable", "ev_overload", "ev_heavy_on_fragile", "viol", "cost_usd", "s_per_object"]
for sc in sorted({x["scenario"] for x in rows}):
    for a, b in PAIRS:
        seeds = sorted(s for (s_, c, s) in E if s_ == sc and c == a and (sc, b, s) in E)
        if not seeds:
            continue
        res = {"seeds": seeds}
        for k in ENDP:
            xa = [E[(sc, a, s)][k] for s in seeds]; xb = [E[(sc, b, s)][k] for s in seeds]
            if any(v is None for v in xa + xb):
                continue
            dif = [y - x for x, y in zip(xa, xb)]
            res[k] = {"mean_a": round(st.mean(xa), 2), "mean_b": round(st.mean(xb), 2),
                      "diffs_b_minus_a": [round(v, 2) for v in dif], "mean_diff": round(st.mean(dif), 2),
                      "b_better_count": None}
        summary["paired"][f"{sc}|{a} -> {b}"] = res
(OUT / "pilot_summary.json").write_text(json.dumps(summary, indent=1, default=float))
print(f"records {len(recs)}  diag rows {len(diag_rows)}")
