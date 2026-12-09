"""
Relabelling protocol v2 (branch relabel-gemini-4-neon).

Object properties are re-annotated once per object class by an LLM (prompt in
prompts/relabel_classes.txt, responses in data/annotations_v2/class_labels.json) and
then frozen. The annotation is applied to the loaded pools before any run:

  * semantic tags   : fragile / sharp / rollable (+ glass/ceramic for fragile objects) from
                      the class label; every previous tag containing a semantic word is removed;
  * properties      : fragility, max_load_kg, material written to a per-object property
                      cache, so the L1+ enrichment step reads the class label;
  * scale           : if the largest mesh dimension lies outside the plausible size range of
                      the class by more than a factor 1.5, the mesh is scaled uniformly to
                      the nearest bound; if the
                      object then still fits the container in no axis-aligned orientation,
                      it is scaled down further until it fits (flagged ``shrunk_to_fit``);
  * IR-BPP-Kitchen  : geometry kept (scaled by the IR-BPP authors; the IR-BPP policy was
                      trained on it); only labels and mass clipping are applied;
  * mass            : previous mass x s^3 (constant density), clipped to the class mass range;
                      measured YCB masses of unscaled objects are kept;
  * orientations    : fragile -> upright only; rollable -> upright + 8 side poses;
                      otherwise upright + 4 side poses.

Manual corrections (data/annotations_v2/label_corrections.json, with reasons) are applied on
top of the LLM labels. Consistency: ``fragile`` is true exactly when fragility > 0.7 (the threshold used by the hard
rules); labels violating this are corrected and counted in the report.
"""
import itertools
import os
import json
import re
from pathlib import Path

import numpy as np

from ..geometry.extractor import GeometryExtractor
from ..geometry.rotations import Rotations24

FIT_MARGIN = 0.995          # scale so the object fits with 0.5 % margin
# IR-BPP-Kitchen meshes were scaled by the IR-BPP authors and the pretrained IR-BPP policy
# was trained on them at this scale; their geometry is kept (labels and masses are applied).
NO_RESCALE = {"IR-BPP-Kitchen-Stress"}
SIZE_TOL = 1.5              # rescale only if the largest dimension is off by more than x1.5
                            # (scans of real objects and tilted AABBs are left unchanged)
SEMANTIC_TAGS = {"fragile", "delicate", "glass", "ceramic", "sharp", "rollable", "spherical",
                 "heavy", "concave", "hollow"}


def class_key(dataset: str, item_id: str) -> str:
    """Object class used for labelling (variants of one object type share a label)."""
    if dataset == "YCB-Stress":
        return re.sub(r"^\d{3}(-[A-Z])?\s+", "", item_id).replace("_", " ").strip()
    if dataset == "IR-BPP-Kitchen-Stress":
        s = re.sub(r"^\d{3}(-[a-z])?_", "", item_id)
        s = re.sub(r"_poisson", "", s)
        s = re.sub(r"(_\d+_?|_)$", "", s)
        return s.replace("_", " ").strip()
    if dataset == "OPA-Full-Stress":
        return re.sub(r"_[0-9a-f]{8}$", "", item_id).replace("_", " ").strip()
    raise ValueError(dataset)


def all_items(pool):
    return [it for v in pool.values() for it in v] if isinstance(pool, dict) else list(pool)


def load_labels(path):
    """Class labels with the manual corrections (label_corrections.json next to it) applied."""
    path = Path(path)
    labels = json.loads(path.read_text())["labels"]
    corr = path.parent / "label_corrections.json"
    if corr.exists():
        for c in json.loads(corr.read_text())["corrections"]:
            labels[c["dataset"]][c["class"]].update(c["set"])
    return labels


def _consistent(lab):
    """Enforce fragile <=> fragility > 0.7. Returns (label, corrected?)."""
    lab = dict(lab)
    fr = float(lab["fragility"])
    fixed = False
    if lab["fragile"] and fr <= 0.7:
        lab["fragility"], fixed = 0.75, True
    elif not lab["fragile"] and fr > 0.7:
        lab["fragility"], fixed = 0.7, True
    return lab, fixed


def _fits(ext, box):
    return any(np.all(np.array(p) <= np.array(box) + 1e-9) for p in itertools.permutations(ext))


def _fit_scale(ext, box):
    """Largest uniform scale <= 1 such that some axis permutation of ext fits box."""
    best = 0.0
    for p in itertools.permutations(ext):
        best = max(best, min(b / e for b, e in zip(box, p)))
    return min(1.0, best * FIT_MARGIN)


def rotations_for(lab):
    sem = Rotations24.semantic_mapping()
    if lab["fragile"]:
        return list(sem["upright"])
    if lab["rollable"]:
        return list(sem["upright"]) + list(sem["side"][:8])
    return list(sem["upright"]) + list(sem["side"][:4])


def apply_labels(pool, dataset, labels, mesh_dir, container_size):
    """Apply class labels and scale corrections in place. Returns (props_cache, report)."""
    mesh_dir = Path(mesh_dir)
    mesh_dir.mkdir(parents=True, exist_ok=True)
    props, report = {}, []
    items = all_items(pool)
    # YCB masses come from the dataset metadata (measured), except placeholder values shared by
    # many objects (e.g. 0.3 kg for every toy part); those are treated as estimates.
    measured_mass = set()
    if dataset == "YCB-Stress":
        from collections import Counter
        cnt = Counter(round(it.mass_kg, 4) for it in items)
        measured_mass = {it.id for it in items if cnt[round(it.mass_kg, 4)] < 5}
    for it in items:
        if dataset == "IR-BPP-Kitchen-Stress" and it.id.startswith("ycb_"):
            key = class_key("YCB-Stress", it.id[4:])      # YCB utensils added to Kitchen
            lab, fixed = _consistent(labels["YCB-Stress"][key])
        else:
            key = class_key(dataset, it.id)
            lab, fixed = _consistent(labels[dataset][key])
        mesh = GeometryExtractor.load_mesh(it.mesh_path, smart_scale=False)
        mesh.apply_translation(-mesh.bounds[0])
        ext0 = np.array(mesh.extents, dtype=float)
        dmax = float(ext0.max())
        lo, hi = lab["size_cm"]["min"] / 100.0, lab["size_cm"]["max"] / 100.0
        s = 1.0
        if dataset in NO_RESCALE:
            pass
        elif dmax > hi * SIZE_TOL:
            s = hi / dmax
        elif dmax < lo / SIZE_TOL:
            s = lo / dmax
        shrunk = False
        if dataset not in NO_RESCALE and not _fits(ext0 * s, container_size):
            s *= _fit_scale(ext0 * s, container_size)
            shrunk = True
        if abs(s - 1.0) > 1e-9:
            mesh.apply_scale(s)
            mesh.apply_translation(-mesh.bounds[0])
            out = mesh_dir / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', it.id)}.obj"
            # atomic write: several runs may load the same pool concurrently
            tmp = out.with_name(f".{out.stem}.{os.getpid()}.obj")
            mesh.export(str(tmp))
            os.replace(tmp, out)
            it.mesh_path = str(out)
        volume = GeometryExtractor.mesh_volume_m3(mesh)
        mass0 = float(it.mass_kg)
        if it.id in measured_mass and abs(s - 1.0) < 1e-9:
            mass = mass0                      # measured dataset mass (YCB) is kept
        else:
            mass = float(np.clip(mass0 * s ** 3, lab["mass_kg"]["min"], lab["mass_kg"]["max"]))
        it.aabb = tuple(float(x) for x in mesh.extents)
        it.volume_m3 = volume
        it.mass_kg = mass
        it.density_kg_m3 = mass / max(volume, 1e-9)
        keep = [t for t in it.tags if not any(w in t.lower() for w in SEMANTIC_TAGS)]
        new = []
        if lab["fragile"]:
            new.append("fragile")
        if lab["sharp"]:
            new.append("sharp")
        if lab["rollable"]:
            new.append("rollable")
        mat = str(lab["material"]).lower()
        if lab["fragile"] and mat in ("glass", "ceramic"):
            new.append(mat)
        it.tags = keep + new
        it.allowed_rot_ids = rotations_for(lab)
        props[it.id] = {"fragility": float(lab["fragility"]), "max_load_kg": float(lab["max_load_kg"]),
                        "material": mat}
        report.append({"id": it.id, "class": key, "scale": s, "shrunk_to_fit": shrunk,
                       "max_dim_cm_before": round(dmax * 100, 1),
                       "max_dim_cm_after": round(float(mesh.extents.max()) * 100, 1),
                       "mass_before": round(mass0, 4), "mass_after": round(mass, 4),
                       "label_corrected": fixed, "tags": sorted(new)})
    return props, report
