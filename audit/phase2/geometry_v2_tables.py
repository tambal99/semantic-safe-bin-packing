"""Tables of the v2 geometry audit and comparison with v1. usage: geometry_v2_tables.py <out_dir> <v1_episode_csv>"""
import json, glob, csv, sys, collections
out, v1csv = sys.argv[1], sys.argv[2]
eps = {}
for f in sorted(glob.glob(out + "/raw/*_episodes.jsonl")):
    for l in open(f):
        e = json.loads(l); eps.setdefault(e["key"], e)
assert len(eps) == 280, len(eps)
v1 = {(r["scenario"], int(r["seed"]), r["config"]): r for r in csv.DictReader(open(v1csv))}
C = ["contact", "within_tolerance", "confirmed_penetration", "ambiguous_penetration", "inconsistent_bound", "outside_container"]
rows, pairs = [], []
for k, e in sorted(eps.items()):
    ds, seed, cfg = k.split("|")[:3]; S = e["S"]; o = v1[(ds, int(seed), cfg)]
    rows.append({"scenario": ds, "seed": seed, "config": cfg, **{c: int(S.get(c, 0)) for c in C},
                 "max_confirmed_mm": round(S.get("max_confirmed_mm", 0), 2),
                 "v1_confirmed": o["confirmed_penetration"], "v1_ambiguous": o["ambiguous_penetration"], "v1_max_confirmed_mm": o["max_confirmed_mm"]})
    for r in e["rows"]:
        pairs.append({"scenario": ds, "seed": seed, "config": cfg, **{x: r.get(x) for x in ("kind", "item", "magnitude_mm", "class", "ambiguous_frac", "exceeds_bound")}})
def wcsv(p, R):
    w = csv.DictWriter(open(p, "w", newline=""), fieldnames=list(R[0])); w.writeheader(); w.writerows(R)
wcsv(out + "/geometry_v2_episodes_s0_9.csv", rows); wcsv(out + "/geometry_v2_pairs_s0_9.csv", pairs)
by = collections.defaultdict(lambda: collections.Counter())
summ = []
for sc in sorted({r["scenario"] for r in rows}):
    for lab, sel in (("0-4", lambda s: s < 5), ("5-9", lambda s: s >= 5), ("0-9", lambda s: True)):
        R = [r for r in rows if r["scenario"] == sc and sel(int(r["seed"]))]
        summ.append({"scenario": sc, "seeds": lab, "episodes": len(R),
                     "episodes_confirmed": sum(r["confirmed_penetration"] > 0 for r in R),
                     "confirmed_pairs": sum(r["confirmed_penetration"] for r in R),
                     "max_confirmed_mm": max(r["max_confirmed_mm"] for r in R),
                     "ambiguous_pairs": sum(r["ambiguous_penetration"] for r in R),
                     "inconsistent_bound_pairs": sum(r["inconsistent_bound"] for r in R),
                     "containment_failures": sum(r["outside_container"] for r in R),
                     "v1_episodes_confirmed": sum(int(r["v1_confirmed"]) > 0 for r in R),
                     "v1_confirmed_pairs": sum(int(r["v1_confirmed"]) for r in R),
                     "v1_max_confirmed_mm": max(float(r["v1_max_confirmed_mm"]) for r in R)})
wcsv(out + "/geometry_v2_summary.csv", summ)
cfgs = collections.OrderedDict()
for r in rows:
    k = (r["scenario"], r["config"]); c = cfgs.setdefault(k, collections.Counter())
    c["episodes"] += 1; c["episodes_confirmed"] += r["confirmed_penetration"] > 0; c["confirmed_pairs"] += r["confirmed_penetration"]
    c["ambiguous_pairs"] += r["ambiguous_penetration"]; c["max_confirmed_mm"] = max(c["max_confirmed_mm"], r["max_confirmed_mm"])
wcsv(out + "/geometry_v2_by_config.csv", [{"scenario": k[0], "config": k[1], **v} for k, v in sorted(cfgs.items())])
for s in summ: print(s)
