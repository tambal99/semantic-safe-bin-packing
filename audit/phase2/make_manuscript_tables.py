"""LaTeX tables of the revised manuscript, generated from the Stage B tables.
Usage: python make_manuscript_tables.py <results/phase2> <out_dir>"""
import csv, json, os, statistics as st, sys

src, out = sys.argv[1], sys.argv[2]
R = {(r["dataset"], r["seed"], r["config"]): r for r in csv.DictReader(open(os.path.join(src, "pilot_results.csv")))}
DS = [("Kitchen-Hard+YCB", "Kitchen-Hard+YCB"), ("OPA-standard", "OPA-standard")]
CFG = [("DBLF_L0", "L0 DBLF"), ("DBLF_L0_ORIENT", "L0 DBLF, L1 orientations"), ("DBLF_L1", "L1 DBLF"),
       ("META_L3_CTX_DET", "L3 contextual DET"), ("META_L3_CTX_LLM", "L3 contextual LLM"),
       ("META_L4_CTX_DET", "L4 contextual DET"), ("META_L4_CTX_LLM", "L4 contextual LLM"),
       ("REF5", "IR-BPP"), ("REF5_L1", "IR-BPP + rules"),
       ("REF5_CTX_DET", "IR-BPP + rules + ctx.\\ DET"), ("REF5_CTX_LLM", "IR-BPP + rules + ctx.\\ LLM")]
SEEDS = ("0", "1", "2")
f = lambda x: float(x) if x not in ("", None) else None


def mean(ds, cfg, col):
    v = [f(R[(ds, s, cfg)][col]) for s in SEEDS]
    v = [x for x in v if x is not None]
    return st.mean(v) if v else None


def fr(ds, cfg):
    p = sum(int(R[(ds, s, cfg)]["fragile_n_packed"]) for s in SEEDS)
    b = sum(int(R[(ds, s, cfg)]["fragile_n_fell_in_bin"]) + int(R[(ds, s, cfg)]["fragile_n_escaped"]) for s in SEEDS)
    return 100.0 * b / p if p else None, b, p


lines = [r"\begin{table}[H]\centering\scriptsize",
         r"\caption{Stage~B pilot outcomes (means over three paired seeds, 30 input objects per episode). "
         r"Primary: planned poses for the geometric methods and IR-BPP's own end-of-episode state for IR-BPP (escaped objects count as failures). "
         r"Settled: common final simulation with V-HACD proxies, which start with proxy overlaps in every episode (Section~\ref{sec:sim_diag}); settled values are diagnostic. "
         r"$Y_{\rm safe}$ is normalized by the 30 input objects. Fragile fall/escape pools all fragile objects packed in the three episodes.}",
         r"\label{tab:main}",
         r"\begin{tabular}{lrrrrrr}\toprule",
         r"Configuration & SCS$_{\rm all}$ (\%) & $Y_{\rm safe}$ (\%) & Settled $Y_{\rm safe}$ (\%) & Retained $U_{\rm mesh}$ (\%) & Retained obj. & Fragile fall/esc. (\%) \\ \midrule"]
for ds, name in DS:
    lines.append(r"\multicolumn{7}{l}{\textbf{%s}} \\" % name)
    for c, lab in CFG:
        p, b, n = fr(ds, c)
        lines.append(f"{lab} & {mean(ds,c,'scs_all'):.1f} & {mean(ds,c,'y_safe'):.1f} & {mean(ds,c,'settled_y_safe'):.1f} & "
                     f"{mean(ds,c,'settled_mesh_util'):.1f} & {mean(ds,c,'settled_n_retained'):.1f} & {p:.1f} ({b}/{n}) \\\\")
lines += [r"\bottomrule\end{tabular}\end{table}"]
open(os.path.join(out, "table_phase2_outcomes.tex"), "w").write("\n".join(lines) + "\n")

PAIRS = [("DBLF_L0_ORIENT", "DBLF_L0", "Orientation restriction only (ORIENT $-$ L0)"),
         ("DBLF_L1", "DBLF_L0_ORIENT", "Semantic filter (L1 $-$ ORIENT)"),
         ("REF5_L1", "REF5", "Rules on IR-BPP (IR-BPP+rules $-$ IR-BPP)"),
         ("META_L3_CTX_LLM", "META_L3_CTX_DET", "L3: LLM $-$ contextual DET"),
         ("META_L4_CTX_LLM", "META_L4_CTX_DET", "L4: LLM $-$ contextual DET"),
         ("REF5_CTX_LLM", "REF5_CTX_DET", "IR-BPP: LLM $-$ contextual DET")]
COLS = [("scs_all", "SCS$_{\\rm all}$"), ("y_safe", "$Y_{\\rm safe}$"), ("settled_y_safe", "Settled $Y_{\\rm safe}$"), ("settled_mesh_util", "Ret.\\ $U_{\\rm mesh}$")]
lines = [r"\begin{table}[H]\centering\scriptsize",
         r"\caption{Paired differences in percentage points (mean over seeds 0--2; in parentheses the number of seeds with a positive / negative difference). Descriptive only: three pairs per scenario do not support statistical inference.}",
         r"\label{tab:paired}",
         r"\begin{tabular}{llrrrr}\toprule",
         "Comparison & Scenario & " + " & ".join(c[1] for c in COLS) + r" \\ \midrule"]
for a, b, lab in PAIRS:
    for k, (ds, name) in enumerate(DS):
        cells = []
        for col, _ in COLS:
            d = [f(R[(ds, s, a)][col]) - f(R[(ds, s, b)][col]) for s in SEEDS]
            cells.append(f"{st.mean(d):+.1f}".replace("-", "$-$") + f" ({sum(x > 0.05 for x in d)}/{sum(x < -0.05 for x in d)})")
        lines.append((lab if k == 0 else "") + f" & {name.split('-')[0]} & " + " & ".join(cells) + r" \\")
lines += [r"\bottomrule\end{tabular}\end{table}"]
open(os.path.join(out, "table_phase2_paired.tex"), "w").write("\n".join(lines) + "\n")

# runtime from the raw object-step timings
import numpy as np
T = {}
for fn in ("kitchen_hard_ycb_raw.jsonl", "opa_standard_raw.jsonl"):
    for line in open(os.path.join(src, "pilot_raw", fn)):
        r = json.loads(line)
        ds = "Kitchen-Hard+YCB" if r["dataset"].startswith("IR-BPP") else "OPA-standard"
        t = [o["total_s"] for o in r["timing"]["objects"]]
        calls = sum(1 for d in (r.get("llm_decisions") or []))
        T.setdefault((ds, r["config"]), [[], 0])
        T[(ds, r["config"])][0].extend(t)
        T[(ds, r["config"])][1] += calls
lines = [r"\begin{table}[H]\centering\scriptsize",
         r"\caption{Wall-clock time per processed object (s): mean / 95th percentile over the 90 object steps (three episodes of 30 objects, skipped objects included), and selector invocations per processed object (for the LLM configurations, each invocation is one model query; the contextual DET is invoked in the same situations without a model call). Robot motion and the common final simulation are excluded; IR-BPP times include its in-loop physics. L2 was not re-run under the Stage~B protocol.}",
         r"\label{tab:runtime}",
         r"\begin{tabular}{lrrrr}\toprule",
         r"Configuration & Kitchen mean / P95 & Kitchen sel./obj. & OPA mean / P95 & OPA sel./obj. \\ \midrule"]
for c, lab in CFG:
    cells = []
    for ds, _ in DS:
        t, calls = T[(ds, c)]
        cells.append(f"{np.mean(t):.2f} / {np.percentile(t, 95):.2f} & {calls / len(t):.2f}")
    lines.append(f"{lab} & " + " & ".join(cells) + r" \\")
lines += [r"\bottomrule\end{tabular}\end{table}"]
open(os.path.join(out, "table_phase2_runtime.tex"), "w").write("\n".join(lines) + "\n")
print("ok")
