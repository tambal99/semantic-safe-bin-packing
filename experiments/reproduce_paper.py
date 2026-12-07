"""
Reproduce the results of the revised manuscript.

  python experiments/reproduce_paper.py --offline
      Level 1 (minutes, no datasets, no API key): regenerate all tables and figures from the
      archived per-instance records (results/benchmark/*.jsonl) into results/generated/, check
      that the tables are identical to the archived ones (results/benchmark/tables/ and
      results/manuscript/), and check every manuscript table value and the values shown in
      Figures 4 and 6 against the published values (scripts/manuscript_tables.py).

  python experiments/reproduce_paper.py --replay [--datasets ycb ir_bpp_kitchen opa] [--seeds 0-9]
      Level 2 (hours, datasets + IR-BPP required, no API key): re-run every configuration on the
      original instances. Deterministic configurations are recomputed; LLM selections are answered
      from the archived responses. Every record is then compared with the archived record
      (scripts/verify_reproduction.py), and tables are regenerated from the new records.

New LLM requests (statistical reproduction) are run with experiments/run_benchmark.py --llm live.
"""
import argparse
import filecmp
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ARCHIVE = REPO / "results" / "benchmark"
TABLES = ["table_benchmark.csv", "table_benchmark.tex", "table_runtime.csv", "table_runtime.tex",
          "table_stability.csv", "table_stability.tex"]
MANUSCRIPT = REPO / "results" / "manuscript"
MANUSCRIPT_TABLES = [f"{t}.{ext}" for t in ("table1_cross_dataset", "table2_cost_benefit", "table_irbpp_comparison",
                                             "table_runtime", "table_fragile_fall_rate") for ext in ("csv", "tex")]
DATASET_FILE = {"ycb": "YCB_Stress", "ir_bpp_kitchen": "IR_BPP_Kitchen_Stress", "opa": "OPA_Full_Stress"}


def run(cmd):
    print("$ " + " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd]).returncode


def offline(out):
    raw = sorted(ARCHIVE.glob("*.jsonl"))
    if run([sys.executable, REPO / "scripts" / "generate_tables.py", "--raw", *raw, "--out", out]):
        return 1
    bad = [t for t in TABLES if not filecmp.cmp(out / t, ARCHIVE / "tables" / t, shallow=False)]
    for t in TABLES:
        print(f"  {'identical' if t not in bad else 'DIFFERENT'}: {t}")
    rc = run([sys.executable, REPO / "scripts" / "manuscript_tables.py", "--out", out / "manuscript"])
    bad_m = [t for t in MANUSCRIPT_TABLES
             if not filecmp.cmp(out / "manuscript" / t, MANUSCRIPT / t, shallow=False)]
    for t in MANUSCRIPT_TABLES:
        print(f"  {'identical' if t not in bad_m else 'DIFFERENT'}: manuscript/{t}")
    print(f"tables and figures written to {out}")
    return 1 if bad or bad_m or rc else 0


def replay(out, datasets, seeds):
    rc = 0
    new_files = []
    for ds in datasets:
        d = out / ds
        rc |= run([sys.executable, REPO / "experiments" / "run_benchmark.py", "--dataset", ds,
                   "--configs", "all", "--seeds", seeds, "--llm", "replay", "--out", d])
        f = d / f"{DATASET_FILE[ds]}_raw.jsonl"
        new_files.append(f)
        rc |= run([sys.executable, REPO / "scripts" / "verify_reproduction.py", "--new", f,
                   "--archive", ARCHIVE / f"{ds}.jsonl", "--report", out / f"verify_{ds}.csv"])
    rc |= run([sys.executable, REPO / "scripts" / "generate_tables.py", "--raw", *new_files,
               "--out", out / "tables"])
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--offline", action="store_true")
    g.add_argument("--replay", action="store_true")
    ap.add_argument("--datasets", nargs="+", default=list(DATASET_FILE), choices=list(DATASET_FILE))
    ap.add_argument("--seeds", default="0-9")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.offline:
        sys.exit(offline(Path(a.out) if a.out else REPO / "results" / "generated"))
    sys.exit(replay(Path(a.out) if a.out else REPO / "results" / "new" / "replay", a.datasets, a.seeds))


if __name__ == "__main__":
    main()
