"""Tables of the geometry audit v2 for the 140 OPA planner episodes of the OPA rerun, next to the ten-seed audit v2.

usage: opa_rerun_geometry_tables.py <out_dir> <ten_seed_v2_episode_csv>
Reads <out_dir>/raw/*_episodes.jsonl (checkpoint of audit/phase2/geometry_audit_v2.py) and writes
  geometry_v2_episodes.csv   one row per episode, with the ten-seed v2 values of the same (seed, config)
  geometry_v2_pairs.csv      every pair with depth > 1 mm
  geometry_v2_by_config.csv  per configuration
  geometry_v2_summary.csv    per seed range, rerun and ten-seed
"""
import json, glob, csv, sys, collections
out, oldcsv = sys.argv[1], sys.argv[2]
eps = {}
for f in sorted(glob.glob(out + "/raw/*_episodes.jsonl")):
    for l in open(f):
        e = json.loads(l); eps.setdefault(e["key"], e)
assert len(eps) == 140, len(eps)
old = {(int(r["seed"]), r["config"]): r for r in csv.DictReader(open(oldcsv)) if r["scenario"] == "OPA-Full-Stress"}
C = ["contact", "within_tolerance", "confirmed_penetration", "ambiguous_penetration", "inconsistent_bound", "outside_container"]
rows, pairs = [], []
for k, e in sorted(eps.items()):
    ds, seed, cfg = k.split("|")[:3]; S = e["S"]; o = old[(int(seed), cfg)]
    rows.append({"scenario": ds, "seed": seed, "config": cfg, **{c: int(S.get(c, 0)) for c in C},
                 "max_confirmed_mm": round(S.get("max_confirmed_mm", 0), 2),
                 "ten_seed_confirmed": o["confirmed_penetration"], "ten_seed_ambiguous": o["ambiguous_penetration"],
                 "ten_seed_inconsistent_bound": o["inconsistent_bound"], "ten_seed_max_confirmed_mm": o["max_confirmed_mm"]})
    for r in e["rows"]:
        pairs.append({"scenario": ds, "seed": seed, "config": cfg,
                      **{x: r.get(x) for x in ("kind", "item", "magnitude_mm", "class", "ambiguous_frac", "exceeds_bound")}})
def wcsv(p, R):
    w = csv.DictWriter(open(p, "w", newline=""), fieldnames=list(R[0])); w.writeheader(); w.writerows(R)
wcsv(out + "/geometry_v2_episodes.csv", rows); wcsv(out + "/geometry_v2_pairs.csv", pairs)
summ = []
for lab, sel in (("0-4", lambda s: s < 5), ("5-9", lambda s: s >= 5), ("0-9", lambda s: True)):
    R = [r for r in rows if sel(int(r["seed"]))]
    summ.append({"seeds": lab, "episodes": len(R),
                 "episodes_confirmed": sum(r["confirmed_penetration"] > 0 for r in R),
                 "confirmed_pairs": sum(r["confirmed_penetration"] for r in R),
                 "max_confirmed_mm": max(r["max_confirmed_mm"] for r in R),
                 "ambiguous_pairs": sum(r["ambiguous_penetration"] for r in R),
                 "inconsistent_bound_pairs": sum(r["inconsistent_bound"] for r in R),
                 "containment_failures": sum(r["outside_container"] for r in R),
                 "ten_seed_episodes_confirmed": sum(int(r["ten_seed_confirmed"]) > 0 for r in R),
                 "ten_seed_confirmed_pairs": sum(int(r["ten_seed_confirmed"]) for r in R),
                 "ten_seed_max_confirmed_mm": max(float(r["ten_seed_max_confirmed_mm"]) for r in R),
                 "ten_seed_ambiguous_pairs": sum(int(r["ten_seed_ambiguous"]) for r in R),
                 "ten_seed_inconsistent_bound_pairs": sum(int(r["ten_seed_inconsistent_bound"]) for r in R)})
wcsv(out + "/geometry_v2_summary.csv", summ)
cf = collections.OrderedDict()
for r in rows:
    c = cf.setdefault(r["config"], collections.Counter())
    c["episodes"] += 1; c["episodes_confirmed"] += r["confirmed_penetration"] > 0; c["confirmed_pairs"] += r["confirmed_penetration"]
    c["ambiguous_pairs"] += r["ambiguous_penetration"]; c["inconsistent_bound_pairs"] += r["inconsistent_bound"]
    c["max_confirmed_mm"] = max(c["max_confirmed_mm"], r["max_confirmed_mm"])
    c["ten_seed_confirmed_pairs"] += int(r["ten_seed_confirmed"])
wcsv(out + "/geometry_v2_by_config.csv", [{"config": k, **v} for k, v in sorted(cf.items())])
for s in summ: print(s)
