"""Summaries for the OPA rerun (results/opa_rerun) next to the ten-seed set (results/l2_eval/ten_seed).

usage: opa_rerun_summary.py <new_dir> <old_dir>
Writes <new_dir>/paired_summary.md       same layout as the ten-seed paired_summary.md
       <new_dir>/opa_old_vs_new.csv      per OPA configuration: ten-seed mean vs rerun mean (SD), difference
       <new_dir>/opa_old_vs_new_paired.md  paired comparisons: ten-seed vs rerun (OPA)
Values are read from the paired.csv / table_main.csv files written by l2_extension_tables.py.
"""
import csv, sys
from collections import defaultdict

new, old = sys.argv[1], sys.argv[2]
SHORT = {"Kitchen-Hard+YCB": "Kitchen", "OPA-standard": "OPA"}


def paired(d):
    rows = defaultdict(list); summ = {}
    for r in csv.DictReader(open(f"{d}/paired.csv")):
        if r["seed"].startswith("mean"): summ[(r["dataset"], r["comparison"])] = [r, None]
        elif r["seed"] == "SD": summ[(r["dataset"], r["comparison"])][1] = r
        else: rows[(r["dataset"], r["comparison"])].append(float(r["d_scs_all"]))
    return rows, summ


def sign(v):
    return f"{sum(x > 0 for x in v)}/{sum(x < 0 for x in v)}/{sum(x == 0 for x in v)}"


def f(x):
    return f"{float(x):+.1f}"


rn, sn = paired(new); ro, so = paired(old)
L = ["| Scenario | Comparison | SCS_all mean (SD) | Y_safe mean | batches +/−/0 (SCS_all) |", "|---|---|---|---|---|"]
for k, (m, s) in sn.items():
    L.append(f"| {SHORT[k[0]]} | {k[1]} | {f(m['d_scs_all'])} ({float(s['d_scs_all']):.1f}) | {f(m['d_y_safe'])} | {sign(rn[k])} |")
open(f"{new}/paired_summary.md", "w").write("\n".join(L) + "\n")

L = ["| Comparison (OPA) | ten-seed SCS_all mean (SD) | rerun SCS_all mean (SD) | ten-seed Y_safe | rerun Y_safe | ten-seed +/−/0 | rerun +/−/0 |",
     "|---|---|---|---|---|---|---|"]
for k, (m, s) in sn.items():
    if SHORT[k[0]] != "OPA": continue
    mo, so_ = so[k]
    L.append(f"| {k[1]} | {f(mo['d_scs_all'])} ({float(so_['d_scs_all']):.1f}) | {f(m['d_scs_all'])} ({float(s['d_scs_all']):.1f}) | "
             f"{f(mo['d_y_safe'])} | {f(m['d_y_safe'])} | {sign(ro[k])} | {sign(rn[k])} |")
open(f"{new}/opa_old_vs_new_paired.md", "w").write("\n".join(L) + "\n")

tm = lambda d: {(r["dataset"], r["config"]): r for r in csv.DictReader(open(f"{d}/table_main.csv"))}
tn, to = tm(new), tm(old)
out = []
for (ds, c), r in tn.items():
    if SHORT[ds] != "OPA": continue
    o = to[(ds, c)]; x = {"config": c, "level": r["level"]}
    for m in ["scs_all", "y_safe", "settled_y_safe", "mesh_util", "n_packed"]:
        x[f"{m}_ten_seed"] = o[f"{m}_mean"]; x[f"{m}_rerun"] = r[f"{m}_mean"]
        x[f"{m}_diff"] = round(float(r[f"{m}_mean"]) - float(o[f"{m}_mean"]), 2)
    x["fragile_fell_ten_seed"], x["fragile_fell_rerun"] = o["fragile_fell"], r["fragile_fell"]
    out.append(x)
w = csv.DictWriter(open(f"{new}/opa_old_vs_new.csv", "w", newline=""), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("written")
