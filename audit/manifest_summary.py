"""Summary of preprocessing_manifest.csv -> results/phase01/annotation_agreement.json."""
import csv, json
from collections import defaultdict
from pathlib import Path
OUT = Path(__file__).resolve().parents[1] / "results" / "phase01"
rows = list(csv.DictReader(open(OUT / "preprocessing_manifest.csv")))
T = lambda v: v == "True"
FRAG_TAGS = {"fragile", "glass", "ceramic", "concave", "delicate"}
res = {}
for pool in sorted({r["pool"] for r in rows}):
    R = [r for r in rows if r["pool"] == pool]
    n = len(R)
    def c(f): return sum(1 for r in R if f(r))
    tags = lambda r: set(r["tags_after"].split())
    fr = lambda r: float(r["fragility"])
    res[pool] = {
        "objects": n,
        "manual_corrections": c(lambda r: r["manual_correction"] not in ("", "False")),
        "fragile_threshold_fix": c(lambda r: T(r["fragile_threshold_fix"])),
        "rescaled_to_class_size": c(lambda r: T(r["rescaled_to_class_size"])),
        "shrunk_to_fit": c(lambda r: T(r["shrunk_to_fit"])),
        "rescaled_and_shrunk": c(lambda r: T(r["rescaled_to_class_size"]) and T(r["shrunk_to_fit"])),
        "mass_changed": c(lambda r: abs(float(r["orig_mass_kg"]) - float(r["final_mass_kg"])) > 1e-6),
        "not_fit_any24_before": c(lambda r: not T(r["fits_empty_any24_before"])),
        "not_fit_allowed_before": c(lambda r: not T(r["fits_empty_allowed_before"])),
        "not_fit_any24_after": c(lambda r: not T(r["fits_empty_any24_after"])),
        "not_fit_allowed_after": c(lambda r: not T(r["fits_empty_allowed_after"])),
        "fragility_gt_0p7": c(lambda r: fr(r) > 0.7),
        "fragility_0p5_to_0p7": c(lambda r: 0.5 < fr(r) <= 0.7),
        "tag_fragile_but_fragility_le_0p7": c(lambda r: "fragile" in tags(r) and fr(r) <= 0.7),
        "fragility_gt_0p7_but_no_fragile_tag": c(lambda r: fr(r) > 0.7 and "fragile" not in tags(r)),
        "viol_fragile_tagset_but_fragility_le_0p7": c(lambda r: tags(r) & FRAG_TAGS and fr(r) <= 0.7),
        "sharp": c(lambda r: "sharp" in tags(r)), "rollable": c(lambda r: "rollable" in tags(r)),
        "heavy_gt_1kg": c(lambda r: float(r["final_mass_kg"]) > 1.0),
    }
(OUT / "annotation_agreement.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
