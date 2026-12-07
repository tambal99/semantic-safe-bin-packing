"""
Compare re-run records with the archived records of the manuscript, instance by instance.

  python scripts/verify_reproduction.py --new results/new/ir_bpp_kitchen/IR_BPP_Kitchen_Stress_raw.jsonl \
      --archive results/benchmark/ir_bpp_kitchen.jsonl [--report results/generated/verify_kitchen.csv]

For every (dataset, seed, config) present in both files the following are compared:
sampled object ids and order, frozen tags and masses, packed object ids, positions (xyz),
rotation index and matrix, AABB extents, Num, Viol (and its breakdown), NeighViol, SCS,
U (AABB), U_mesh, Stab and the per-object stability outcome, and the sequence of LLM choices.
Runtime fields are not compared. Exit code 1 if any compared instance differs.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

TOL = 1e-9          # positions, extents, rotation matrices (metres / unitless)
TOL_METRIC = 1e-9   # scalar metrics


def load(path):
    out = {}
    for line in open(path):
        r = json.loads(line)
        out[(r["dataset"], r["seed"], r["config"])] = r
    return out


def _close(a, b, tol):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a.shape == b.shape and bool(np.all(np.abs(a - b) <= tol))


def compare(new, old):
    diffs = []
    if new["batch_ids"] != old["batch_ids"]:
        diffs.append("batch_ids")
    if new["item_tags"] != old["item_tags"]:
        diffs.append("item_tags")
    if not all(abs(new["item_mass"][k] - v) <= TOL for k, v in old["item_mass"].items()):
        diffs.append("item_mass")
    pn, po = new["placements"], old["placements"]
    if [p["id"] for p in pn] != [p["id"] for p in po]:
        diffs.append("placed_ids")
    else:
        if not all(_close(a["xyz"], b["xyz"], TOL) for a, b in zip(pn, po)):
            diffs.append("xyz")
        if not all(_close(a["aabb"], b["aabb"], TOL) for a, b in zip(pn, po)):
            diffs.append("aabb")
        if [p["rot_idx"] for p in pn] != [p["rot_idx"] for p in po]:
            diffs.append("rot_idx")
        if not all((a["R"] is None and b["R"] is None) or _close(a["R"], b["R"], 1e-6) for a, b in zip(pn, po)):
            diffs.append("rotation_matrix")
    for k in ["num", "failed", "viol", "viol_overload", "viol_fragile_support", "neighviol",
              "neigh_sharp_rollable", "neigh_sharp_fragile"]:
        if new.get(k) != old.get(k):
            diffs.append(k)
    for k in ["scs", "uti", "uti_mesh", "stab"]:
        if not abs(float(new[k]) - float(old[k])) <= TOL_METRIC:
            diffs.append(k)
    sn = [(o["item_id"], o["stable"], o["fell"]) for o in new["stab_detail"].get("per_object", [])]
    so = [(o["item_id"], o["stable"], o["fell"]) for o in old["stab_detail"].get("per_object", [])]
    if sn != so:
        diffs.append("stab_per_object")
    cn = [d["choice"] for d in new.get("llm_decisions", [])]
    co = [d["choice"] for d in old.get("llm_decisions", [])]
    if cn != co:
        diffs.append("llm_choices")
    return diffs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--new", nargs="+", required=True)
    ap.add_argument("--archive", nargs="+", required=True)
    ap.add_argument("--report", default=None)
    a = ap.parse_args(argv)
    new, old = {}, {}
    for p in a.new:
        new.update(load(p))
    for p in a.archive:
        old.update(load(p))
    rows = []
    for key in sorted(set(new) & set(old), key=lambda k: (k[0], k[2], k[1])):
        n = new[key]
        d = ["INVALID: " + n["INVALID"]] if n.get("INVALID") else compare(n, old[key])
        if n.get("replay_mismatches"):
            d.append(f"replay_mismatches={n['replay_mismatches']}")
        rows.append({"dataset": key[0], "seed": key[1], "config": key[2],
                     "identical": not d, "differences": ";".join(d),
                     "num": n["num"], "viol": n["viol"], "scs": round(float(n["scs"]), 6),
                     "stab": round(float(n["stab"]), 6)})
    n_ok = sum(r["identical"] for r in rows)
    print(f"compared {len(rows)} instance-configurations: {n_ok} identical, {len(rows) - n_ok} different")
    for r in rows:
        if not r["identical"]:
            print(f"  DIFF {r['dataset']} seed={r['seed']} {r['config']}: {r['differences']}")
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        with open(a.report, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["dataset"])
            w.writeheader()
            w.writerows(rows)
    sys.exit(0 if n_ok == len(rows) else 1)


if __name__ == "__main__":
    main()
