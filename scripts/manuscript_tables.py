"""
Regenerate the tables and quantitative figures of the revised manuscript from the archived
per-instance records and compare them with the published values.

  python scripts/manuscript_tables.py                     # writes results/generated/manuscript/
  python scripts/manuscript_tables.py --out DIR --no-figures

Inputs:  results/benchmark/{ycb,ir_bpp_kitchen,opa}.jsonl   (archived records, read only)
         results/manuscript/published_values.json          (values printed in the manuscript)

Outputs (CSV with full precision, LaTeX with the printed precision):
  table1_cross_dataset        Table 1: U (AABB), Stab, Viol, SCS for L0-L4
  table2_cost_benefit         Table 2: dU, dViol, dSCS and the safety-compactness index eta
  table_irbpp_comparison      IR-BPP comparison: U_mesh, packed objects, Viol, SCS, Stab
  table_runtime               time per processed object: mean and 95th percentile
  table_fragile_fall_rate     mean fragile-object fall rate in the post-packing simulation
  fig4_scs_by_level.pdf/.png  Figure 4: highest mean SCS within each reasoning level
  fig6_eta_index.pdf/.png     Figure 6: highest eta within each reasoning level
  comparison.csv              every regenerated value next to the published value

All values are means over the ten seeds of a configuration, computed from unrounded record
fields; a value matches when it equals the published value at the printed precision. Three
published values lie at a rounding boundary and were rounded from the 3-decimal values of
results/benchmark/tables/*.csv (Table 1, OPA L3 U: 64.4498 -> 64.450 -> 64.5; fall-rate table,
OPA L1 HM: 25.2500 -> 25.2 and Kitchen L2 DBLF+LLM: 13.8501 -> 13.850 -> 13.8); they are reported
as "match after 3-decimal pre-rounding". Exit status 1 if a value matches under neither rounding.

Definitions (manuscript Sections 4 and 6):
  U        = 100 * uti (AABB-based utilization, Eq. "utilization")
  U_mesh   = 100 * uti_mesh (mesh volume / container volume; IR-BPP comparison only)
  eta_q    = (SCS_q / SCS_b(q)) * (U_q / U_b(q)); b(q) is the L0 run of the same heuristic for
             L1/L2 and the L0 method with the highest mean U for L3/L4. Delta columns are
             q minus b(q).
  runtime  = per-object wall-clock time (timing.objects[].total_s), pooled over the ten
             instances; mean and numpy's default (linear) 95th percentile.
  fragile fall rate = per instance, fragile-tagged packed objects whose height dropped by more
             than 2 cm in the stability simulation / fragile-tagged packed objects; averaged
             over instances that packed at least one fragile object.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
ARCHIVE = REPO / "results" / "benchmark"
PUBLISHED = REPO / "results" / "manuscript" / "published_values.json"

DATASETS = [("ycb", "YCB-Stress", "YCB-Stress"),
            ("ir_bpp_kitchen", "IR-BPP-Kitchen-Stress", "IR-BPP-Kitchen-Stress"),
            ("opa", "OPA-Full-Stress", "OPA-Full-Stress")]
FRAMEWORK = ["DBLF_L0", "FIRSTFIT_L0", "HM_L0", "DBLF_L1", "FIRSTFIT_L1", "HM_L1",
             "DBLF_L2", "FIRSTFIT_L2", "HM_L2", "META_L3", "META_L4"]
ALL = FRAMEWORK + ["REF5", "REF5_L1", "REF5_LLM"]
LEVEL = {c: c.split("_")[-1] for c in FRAMEWORK}
LABEL = {"DBLF_L0": ("L0", "DBLF"), "FIRSTFIT_L0": ("L0", "FirstFit"), "HM_L0": ("L0", "HM"),
         "DBLF_L1": ("L1", "DBLF"), "FIRSTFIT_L1": ("L1", "FirstFit"), "HM_L1": ("L1", "HM"),
         "DBLF_L2": ("L2", "DBLF+LLM"), "FIRSTFIT_L2": ("L2", "FF+LLM"), "HM_L2": ("L2", "HM+LLM"),
         "META_L3": ("L3", "Meta-Agent"), "META_L4": ("L4", "Meta-Top3"),
         "REF5": ("", "IR-BPP"), "REF5_L1": ("", "IR-BPP + L1 rules"),
         "REF5_LLM": ("", "IR-BPP + L1 + LLM")}
SAME_HEURISTIC_L0 = {"DBLF_L1": "DBLF_L0", "FIRSTFIT_L1": "FIRSTFIT_L0", "HM_L1": "HM_L0",
                     "DBLF_L2": "DBLF_L0", "FIRSTFIT_L2": "FIRSTFIT_L0", "HM_L2": "HM_L0"}
IRBPP_ROWS = ["DBLF_L0", "HM_L1", "META_L3", "REF5", "REF5_L1", "REF5_LLM"]


def load():
    recs = {}
    for stem, ds, _ in DATASETS:
        for line in open(ARCHIVE / f"{stem}.jsonl"):
            r = json.loads(line)
            assert not r.get("INVALID"), (stem, r["seed"], r["config"])
            recs.setdefault((ds, r["config"]), []).append(r)
    for key, rs in recs.items():
        assert sorted(r["seed"] for r in rs) == list(range(10)), key
    return recs


def fragile_fall_rate(rs):
    rates = []
    for r in rs:
        per = r["stab_detail"].get("per_object", [])
        frag = [o for o in per if o["fragile"]]
        if frag:
            rates.append(100.0 * sum(o["fell"] for o in frag) / len(frag))
    return float(np.mean(rates))


def summarize(recs):
    s = {}
    for (ds, c), rs in recs.items():
        t = np.array([o["total_s"] for r in rs for o in r["timing"]["objects"]])
        s[(ds, c)] = {
            "U": float(np.mean([100 * r["uti"] for r in rs])),
            "U_mesh": float(np.mean([100 * r["uti_mesh"] for r in rs])),
            "Packed": float(np.mean([r["num"] for r in rs])),
            "Viol": float(np.mean([r["viol"] for r in rs])),
            "SCS": float(np.mean([r["scs"] for r in rs])),
            "Stab": float(np.mean([r["stab"] for r in rs])),
            "t_mean": float(t.mean()), "t_p95": float(np.percentile(t, 95)), "n_objects": int(len(t)),
            "fragile_fall_rate": fragile_fall_rate(rs),
        }
    return s


def baseline(s, ds, c):
    if c in SAME_HEURISTIC_L0:
        return SAME_HEURISTIC_L0[c]
    return max(["DBLF_L0", "FIRSTFIT_L0", "HM_L0"], key=lambda b: s[(ds, b)]["U"])


def eta_rows(s):
    out = {}
    for _, ds, _ in DATASETS:
        for c in FRAMEWORK[3:]:
            b = baseline(s, ds, c)
            q, base = s[(ds, c)], s[(ds, b)]
            out[(ds, c)] = {"baseline": b, "dU": q["U"] - base["U"], "dViol": q["Viol"] - base["Viol"],
                            "dSCS": q["SCS"] - base["SCS"],
                            "eta": (q["SCS"] / base["SCS"]) * (q["U"] / base["U"])}
    return out


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def write_wide_tex(path, caption, configs, cols, getter, signed=()):
    """Level | Method | 4 columns per dataset (manuscript Tables 1 and 2)."""
    head = " & ".join(n for _, n, _ in cols)
    tex = [f"% Generated by scripts/manuscript_tables.py from results/benchmark/*.jsonl. {caption}",
           "\\begin{tabular}{@{}ll " + " ".join(["c" * len(cols)] * 3) + "@{}}", "\\toprule",
           " & & " + " & ".join(f"\\multicolumn{{{len(cols)}}}{{c}}{{\\textbf{{{lab}}}}}" for _, _, lab in DATASETS)
           + " \\\\", "Level & Method & " + " & ".join([head] * 3) + " \\\\", "\\midrule"]
    last = None
    for c in configs:
        lv, name = LABEL[c]
        if last is not None and lv != last:
            tex.append("\\midrule")
        cells = []
        for _, ds, _ in DATASETS:
            for key, _, nd in cols:
                v = getter(ds, c)[key]
                cells.append(f"{v:+.{nd}f}" if key in signed else f"{v:.{nd}f}")
        tex.append(f"{lv if lv != last else ''} & {name} & " + " & ".join(cells) + " \\\\")
        last = lv
    tex += ["\\bottomrule", "\\end{tabular}"]
    path.write_text("\n".join(tex) + "\n")


def tables(s, eta, out):
    t1 = [{"dataset": ds, "config": c, **{k: s[(ds, c)][k] for k in ("U", "Stab", "Viol", "SCS")}}
          for _, ds, _ in DATASETS for c in FRAMEWORK]
    write_csv(out / "table1_cross_dataset.csv", t1)
    write_wide_tex(out / "table1_cross_dataset.tex", "Table 1: means over 10 seeds; U is AABB-based.",
                   FRAMEWORK, [("U", "$U$", 1), ("Stab", "Stab.", 1), ("Viol", "Viol.", 1), ("SCS", "SCS", 1)],
                   lambda ds, c: s[(ds, c)])

    t2 = [{"dataset": ds, "config": c, **eta[(ds, c)]} for _, ds, _ in DATASETS for c in FRAMEWORK[3:]]
    write_csv(out / "table2_cost_benefit.csv", t2)
    write_wide_tex(out / "table2_cost_benefit.tex", "Table 2: differences to b(q) and eta.",
                   FRAMEWORK[3:], [("dU", "$\\Delta U$ (pp)", 1), ("dViol", "$\\Delta$Viol", 1),
                                   ("dSCS", "$\\Delta$SCS (pp)", 1), ("eta", "$\\eta$", 2)],
                   lambda ds, c: eta[(ds, c)], signed=("dU", "dViol", "dSCS"))

    t3 = [{"dataset": ds, "config": c, **{k: s[(ds, c)][k] for k in ("U_mesh", "Packed", "Viol", "SCS", "Stab")}}
          for _, ds, _ in DATASETS for c in IRBPP_ROWS]
    write_csv(out / "table_irbpp_comparison.csv", t3)
    tex = ["% Generated by scripts/manuscript_tables.py. Means over 10 paired seeds; U_mesh = mesh volume / bin volume.",
           "\\begin{tabular}{lrrrrr}", "\\toprule",
           "Dataset / method & $U_{\\rm mesh}$ (\\%) & Packed & Viol. & SCS (\\%) & Stab. (\\%) \\\\", "\\midrule"]
    for _, ds, lab in DATASETS:
        tex.append(f"\\multicolumn{{6}}{{l}}{{\\textbf{{{lab}}}}} \\\\")
        for c in IRBPP_ROWS:
            v = s[(ds, c)]
            name = " ".join(x for x in LABEL[c] if x)
            tex.append(f"{name} & {v['U_mesh']:.1f} & {v['Packed']:.1f} & {v['Viol']:.1f} & {v['SCS']:.1f} & {v['Stab']:.1f} \\\\")
    tex += ["\\bottomrule", "\\end{tabular}"]
    (out / "table_irbpp_comparison.tex").write_text("\n".join(tex) + "\n")

    t4 = [{"dataset": ds, "config": c, "n_objects": s[(ds, c)]["n_objects"], "mean_s": s[(ds, c)]["t_mean"],
           "p95_s": s[(ds, c)]["t_p95"]} for _, ds, _ in DATASETS for c in ALL]
    write_csv(out / "table_runtime.csv", t4)
    t5 = [{"dataset": ds, "config": c, "fragile_fall_rate_pct": s[(ds, c)]["fragile_fall_rate"]}
          for _, ds, _ in DATASETS for c in ALL]
    write_csv(out / "table_fragile_fall_rate.csv", t5)
    for name, cell, head in [
            ("table_runtime", lambda v: f"{v['t_mean']:.2f} / {v['t_p95']:.2f}",
             "Configuration & YCB mean / P95 & Kitchen mean / P95 & OPA mean / P95"),
            ("table_fragile_fall_rate", lambda v: f"{v['fragile_fall_rate']:.1f}",
             "Configuration & YCB (\\%) & Kitchen (\\%) & OPA (\\%)")]:
        tex = [f"% Generated by scripts/manuscript_tables.py from results/benchmark/*.jsonl.",
               "\\begin{tabular}{lrrr}", "\\toprule", head + " \\\\", "\\midrule"]
        for c in ALL:
            name_c = " ".join(x for x in LABEL[c] if x)
            tex.append(name_c + " & " + " & ".join(cell(s[(ds, c)]) for _, ds, _ in DATASETS) + " \\\\")
        tex += ["\\bottomrule", "\\end{tabular}"]
        (out / f"{name}.tex").write_text("\n".join(tex) + "\n")


def best_by_level(values, levels):
    """values: {(ds, config): float}. Highest value within each level, with its configuration."""
    return {(ds, lv): max((values[(ds, c)], c) for c in FRAMEWORK if LEVEL[c] == lv and (ds, c) in values)
            for _, ds, _ in DATASETS for lv in levels}


def figures(s, eta, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 13, "savefig.dpi": 300,
                         "savefig.bbox": "tight", "axes.spines.top": False, "axes.spines.right": False})
    levels = ["L0", "L1", "L2", "L3", "L4"]
    colors = {"L0": "#757575", "L1": "#00796B", "L2": "#1565C0", "L3": "#6A1B9A", "L4": "#BF360C"}
    best = best_by_level({k: v["SCS"] for k, v in s.items()}, levels)
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.5))
    for ax, (_, ds, _) in zip(axes, DATASETS):
        vals = [best[(ds, lv)][0] for lv in levels]
        bars = ax.bar(levels, vals, color=[colors[l] for l in levels], alpha=0.85, width=0.6)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.0f}", ha="center", va="bottom", fontsize=10)
        ax.set_title(ds.replace("-Stress", ""))
        ax.set_ylim(0, 100)
        ax.grid(True, axis="y", alpha=0.25, linestyle="--")
    axes[0].set_ylabel("SCS (%)")
    plt.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(out / f"fig4_scs_by_level.{ext}")
    plt.close(fig)

    rows = ["L1", "L2", "L3", "L4"]
    best_eta = best_by_level({k: v["eta"] for k, v in eta.items()}, rows)
    grid = np.array([[best_eta[(ds, lv)][0] for _, ds, _ in DATASETS] for lv in rows])
    fig, ax = plt.subplots(figsize=(8, 5))
    lo, hi = min(1.0, grid.min()), grid.max()
    im = ax.imshow(grid, cmap="viridis", aspect="auto", vmin=lo, vmax=hi)
    ax.set_xticks(range(3))
    ax.set_xticklabels([d for _, d, _ in DATASETS])
    ax.set_yticks(range(4))
    ax.set_yticklabels(rows)
    ax.set_xlabel("Dataset")
    ax.set_ylabel("Reasoning level")
    ax.set_title("Baseline-normalized joint safety-compactness index")
    for i in range(4):
        for j in range(3):
            v = grid[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=13,
                    color="black" if (v - lo) / max(hi - lo, 1e-6) > 0.55 else "white")
    cb = fig.colorbar(im, ax=ax, pad=0.02)
    cb.set_label(r"$\eta = (\mathrm{SCS}_q/\mathrm{SCS}_{b(q)})(U_q/U_{b(q)})$", rotation=270, labelpad=22)
    plt.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(out / f"fig6_eta_index.{ext}")
    plt.close(fig)
    return best, best_eta


def compare(s, eta, pub):
    """Yield (table, key, field, regenerated, published, decimals, match)."""
    def check(table, key, field, value, published, nd):
        if float(f"{value:.{nd}f}") == published:
            status = "match"
        elif float(f"{round(value, 3):.{nd}f}") == published:
            status = "match after 3-decimal pre-rounding"
        else:
            status = "MISMATCH"
        return (table, key, field, value, published, nd, status)

    for key, cols in pub["table1_cross_dataset"].items():
        ds, c = key.split("|")
        for f, p in cols.items():
            yield check("table1_cross_dataset", key, f, s[(ds, c)][f], p, 1)
    for key, cols in pub["table2_cost_benefit"].items():
        ds, c = key.split("|")
        for f, p in cols.items():
            yield check("table2_cost_benefit", key, f, eta[(ds, c)][f], p, 2 if f == "eta" else 1)
    for key, cols in pub["table_irbpp_comparison"].items():
        ds, c = key.split("|")
        for f, p in cols.items():
            yield check("table_irbpp_comparison", key, f, s[(ds, c)][f], p, 1)
    for key, cols in pub["table_runtime"].items():
        ds, c = key.split("|")
        yield check("table_runtime", key, "mean", s[(ds, c)]["t_mean"], cols["mean"], 2)
        yield check("table_runtime", key, "p95", s[(ds, c)]["t_p95"], cols["p95"], 2)
    for key, cols in pub["table_fragile_fall_rate"].items():
        ds, c = key.split("|")
        yield check("table_fragile_fall_rate", key, "fragile_fall_rate", s[(ds, c)]["fragile_fall_rate"],
                    cols["fragile_fall_rate"], 1)
    best = best_by_level({k: v["SCS"] for k, v in s.items()}, ["L0", "L1", "L2", "L3", "L4"])
    for ds, vals in pub["figure4_best_scs_by_level"].items():
        for lv, p in zip(["L0", "L1", "L2", "L3", "L4"], vals):
            yield check("figure4_best_scs_by_level", f"{ds}|{lv}", "SCS", best[(ds, lv)][0], p, 0)
    best_eta = best_by_level({k: v["eta"] for k, v in eta.items()}, ["L1", "L2", "L3", "L4"])
    for ds, vals in pub["figure6_max_eta_by_level"].items():
        for lv, p in zip(["L1", "L2", "L3", "L4"], vals):
            yield check("figure6_max_eta_by_level", f"{ds}|{lv}", "eta", best_eta[(ds, lv)][0], p, 2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(REPO / "results" / "generated" / "manuscript"))
    ap.add_argument("--no-figures", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s = summarize(load())
    eta = eta_rows(s)
    tables(s, eta, out)
    if not a.no_figures:
        figures(s, eta, out)
    rows = list(compare(s, eta, json.load(open(PUBLISHED))))
    write_csv(out / "comparison.csv", [dict(zip(["table", "key", "field", "regenerated", "published", "decimals",
                                                 "status"], r)) for r in rows])
    by_table = {}
    for r in rows:
        by_table.setdefault(r[0], [0, 0])
        by_table[r[0]][0] += r[6] != "MISMATCH"
        by_table[r[0]][1] += 1
    for t, (ok, n) in by_table.items():
        print(f"  {t}: {ok}/{n} values match the manuscript")
    for r in rows:
        if r[6] != "match":
            print(f"  {r[6]}: {r[0]} {r[1]} {r[2]}: regenerated {r[3]:.4f}, published {r[4]}")
    print(f"written to {out}")
    return 0 if all(r[6] != "MISMATCH" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
