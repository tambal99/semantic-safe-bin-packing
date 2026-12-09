"""Task F: per-object preprocessing manifest of protocol v2.

For every object of every pool: original and final dimensions, scale, shrink-to-fit flag,
original and final mass, label source and manual correction, fit in an EMPTY container under
(a) any of the 24 axis-aligned rotations and (b) the allowed rotations, before and after
preprocessing, and a hash of the final mesh. Also writes the id -> final mesh path map used by
the containment audit.

Run with SEMPACK_PROTOCOL unset (the script applies the labels itself), SEMPACK_DATA,
SEMPACK_CACHE as for the runs.
"""
import copy, csv, hashlib, json, sys
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing import experiment as ex
from semantic_packing.datasets import relabel as rl
from semantic_packing.packing.packer import UnifiedPacker
from semantic_packing.geometry.mesh import TwoLevelGeometry

OUT = REPO / "results" / "phase01"
B = np.array(ex.CONTAINER.size)
ROT = UnifiedPacker.ROTATIONS
TOL = 1e-6


def ext_of(path):
    return np.array(TwoLevelGeometry(path).mesh.extents, dtype=float)


def fits(ext, rot_ids):
    return any(np.all(np.abs(ROT[r]) @ ext <= B + TOL) for r in rot_ids)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


labels = rl.load_labels(ex.CLASS_LABELS)
corr = {(c["dataset"], c["class"]): c for c in
        json.loads((ex.CLASS_LABELS.parent / "label_corrections.json").read_text())["corrections"]}
rows, mesh_map = [], {}
for ds in ["YCB-Stress", "IR-BPP-Kitchen-Stress", "OPA-Full-Stress"]:
    raw = ex._load_pool_raw(ds)
    if ds == "IR-BPP-Kitchen-Stress":
        raw = list(raw) + ex._kitchen_sharp_items()
    before = {it.id: (it.mesh_path, float(it.mass_kg), list(it.allowed_rot_ids), sorted(it.tags))
              for it in rl.all_items(raw)}
    pool = copy.deepcopy(raw)
    props, report = rl.apply_labels(pool, ds, labels, ex.CACHE_ROOT / "relabel_meshes" / ds, ex.CONTAINER.size)
    rep = {r["id"]: r for r in report}
    for it in rl.all_items(pool):
        p0, m0, rot0, tags0 = before[it.id]
        e0, e1 = ext_of(p0), ext_of(it.mesh_path)
        tool = ds == "IR-BPP-Kitchen-Stress" and it.id.startswith("ycb_")
        lds = "YCB-Stress" if tool else ds
        r = rep[it.id]
        c = corr.get((lds, r["class"]))
        pr = props[it.id]
        mesh_map[f"{ds}|{it.id}"] = it.mesh_path
        rows.append({
            "pool": ("IR-BPP-Kitchen-Hard+YCB (added tool)" if tool else ds), "item_id": it.id,
            "class": r["class"], "label_source": "gemini-4-neon class label" + (" + manual correction" if c else ""),
            "manual_correction": json.dumps(c["set"]) if c else "", "correction_reason": c["reason"] if c else "",
            "fragile_threshold_fix": r["label_corrected"],
            "orig_dim_cm": " x ".join(f"{v*100:.1f}" for v in e0), "orig_max_dim_cm": round(e0.max()*100, 2),
            "scale": round(r["scale"], 5), "rescaled_to_class_size": abs(r["scale"] - 1) > 1e-9 and not r["shrunk_to_fit"],
            "shrunk_to_fit": r["shrunk_to_fit"],
            "final_dim_cm": " x ".join(f"{v*100:.1f}" for v in e1), "final_max_dim_cm": round(e1.max()*100, 2),
            "orig_mass_kg": round(m0, 4), "final_mass_kg": round(float(it.mass_kg), 4),
            "fragility": pr["fragility"], "max_load_kg": pr["max_load_kg"], "material": pr["material"],
            "tags_before": " ".join(tags0), "tags_after": " ".join(sorted(it.tags)),
            "n_allowed_rot_before": len(rot0), "n_allowed_rot_after": len(it.allowed_rot_ids),
            "fits_empty_any24_before": fits(e0, range(24)), "fits_empty_allowed_before": fits(e0, rot0),
            "fits_empty_any24_after": fits(e1, range(24)), "fits_empty_allowed_after": fits(e1, it.allowed_rot_ids),
            "final_mesh_sha256_16": sha(it.mesh_path), "final_mesh": str(it.mesh_path),
        })
    print("done", ds, flush=True)

OUT.mkdir(parents=True, exist_ok=True)
with open(OUT / "preprocessing_manifest.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
(OUT / "mesh_map.json").write_text(json.dumps(mesh_map, indent=0))
print("rows", len(rows))
