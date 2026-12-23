"""
Experiment protocol of the revised manuscript ("Fit" protocol).

  * datasets YCB-Stress, IR-BPP-Kitchen-Stress, OPA-Full-Stress; container 0.32 x 0.32 x 0.20 m;
    30 objects per instance; seeds 0-9; biased stress-test sampling (datasets/sampling.py);
  * semantic labels are frozen once per object before any run: tag dictionaries of the loaders
    plus the cached LLM property enrichment (data/annotations/llm_properties_cache.json), applied
    to the whole object pool, so that every configuration of a seed is run and evaluated on
    identical labels; every configuration receives a deep copy of the seed's batch;
  * container fit is enforced (packer.ENFORCE_CONTAINER_FIT);
  * LLM: gemini-2.5-flash-lite, API-default generation parameters, no system prompt.

Configurations: L0-L2 for each heuristic (DBLF, FIRSTFIT, HM), L3 and L4 (cross-heuristic),
and IR-BPP alone, with L1 rules, and with L1 rules + LLM selection.
"""
import copy
import itertools
import json
import os
import platform
import random
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .schemas import Container
from .packing import packer as up
from .datasets.sampling import biased_sample, biased_sample_hard
from .evaluation import metrics as paper_metrics
from .evaluation import extended as mx
from .evaluation import instrumentation
from .evaluation.instrumentation import REC
from .evaluation.diagnostics import DIAG, ENABLED as DIAG_ENABLED
from .evaluation.scs_all import evaluate_scs_all
from .evaluation.phase2_metrics import evaluate_phase2
from .geometry.mesh import TwoLevelGeometry
from .llm.replay import ReplayClient

instrumentation.install()

REPO = Path(__file__).resolve().parents[2]
DATA_ROOT = Path(os.getenv("SEMPACK_DATA", REPO / "data"))
CACHE_ROOT = Path(os.getenv("SEMPACK_CACHE", REPO / "cache"))
FROZEN_PROPERTIES = REPO / "data" / "annotations" / "llm_properties_cache.json"

CONTAINER = Container(id="Box", size=(0.32, 0.32, float(os.getenv("SEMPACK_CONTAINER_H", "0.20"))),
                      payload_limit_kg=100.0)   # height 0.30 only for the labelled 30 cm diagnostic
NUM_ITEMS = 30
DEFAULT_LLM_MODEL = "gemini-2.5-flash-lite"

DATASETS = {"ycb": "YCB-Stress", "ir_bpp_kitchen": "IR-BPP-Kitchen-Stress", "opa": "OPA-Full-Stress"}

PAPER_CONFIGS = [
    ("DBLF_L0", "DBLF", 0), ("FIRSTFIT_L0", "FIRSTFIT", 0), ("HM_L0", "HM", 0),
    ("DBLF_L1", "DBLF", 1), ("FIRSTFIT_L1", "FIRSTFIT", 1), ("HM_L1", "HM", 1),
    ("DBLF_L2", "DBLF", 2), ("FIRSTFIT_L2", "FIRSTFIT", 2), ("HM_L2", "HM", 2),
    ("META_L3", "DBLF", 3), ("META_L4", "DBLF", 4),
]
REF5_CONFIGS = [("REF5", None), ("REF5_L1", "L1"), ("REF5_LLM", "LLM")]
ALL_CONFIGS = [c[0] for c in PAPER_CONFIGS] + [c[0] for c in REF5_CONFIGS]

# Phase-1 controls; the 14 configurations above are unchanged.
#   *_DET           : identical shortlist / trigger / fallback, packer.DeterministicSelector decides
#   *_L0_ORIENT     : level 0 (no rules, no LLM) restricted to the admissible (L1) rotations
CONTROL_CONFIGS = [
    ("META_L3_DET", "DBLF", 3, "det"), ("META_L4_DET", "DBLF", 4, "det"),
    ("DBLF_L0_ORIENT", "DBLF", 0, "orient"), ("HM_L0_ORIENT", "HM", 0, "orient"),
    # Phase 2: information-matched contextual selectors (shared records, shortlist policy v2)
    ("META_L3_CTX_DET", "DBLF", 3, "ctx_det"), ("META_L3_CTX_LLM", "DBLF", 3, "ctx_llm"),
    ("META_L4_CTX_DET", "DBLF", 4, "ctx_det"), ("META_L4_CTX_LLM", "DBLF", 4, "ctx_llm"),
    # L2 evaluation: contextual L2 tie-break (same records/prompt/model as L3/L4 CTX);
    # the _DET variant is a zero-cost trigger-count / matched control
    ("DBLF_L2_CTX_LLM", "DBLF", 2, "ctx_llm"), ("DBLF_L2_CTX_DET", "DBLF", 2, "ctx_det"),
    ("FIRSTFIT_L2_CTX_LLM", "FIRSTFIT", 2, "ctx_llm"), ("HM_L2_CTX_LLM", "HM", 2, "ctx_llm"),
]
REF5_CONTROL_CONFIGS = [("REF5_DET_MATCHED", "LLM", "det"),
                        # Phase 2: information-matched contextual selectors (shared records)
                        ("REF5_CTX_DET", "LLM", "ctx_det"), ("REF5_CTX_LLM", "LLM", "ctx_llm")]
KNOWN_CONFIGS = ALL_CONFIGS + [c[0] for c in CONTROL_CONFIGS] + [c[0] for c in REF5_CONTROL_CONFIGS]
LLM_CONFIGS = {"DBLF_L2", "FIRSTFIT_L2", "HM_L2", "META_L3", "META_L4", "REF5_LLM",
               "META_L3_CTX_LLM", "META_L4_CTX_LLM", "REF5_CTX_LLM", "DBLF_L2_CTX_LLM",
               "FIRSTFIT_L2_CTX_LLM", "HM_L2_CTX_LLM"}
DETERMINISTIC_CONFIGS = [c for c in ALL_CONFIGS if c not in LLM_CONFIGS]


def uses_llm_config(name):
    """Configurations that receive the LLM configuration (property enrichment and/or selection)."""
    return name in LLM_CONFIGS or name.endswith("_L1")


# Protocol v2 (branch relabel-gemini-4-neon): SEMPACK_PROTOCOL=v2 applies the LLM class labels
# and scale corrections of data/annotations_v2/class_labels.json to every pool (see
# datasets/relabel.py). The default (v1) is the protocol of the manuscript.
PROTOCOL = os.getenv("SEMPACK_PROTOCOL", "v1")
CLASS_LABELS = REPO / "data" / "annotations_v2" / "class_labels.json"


# SEMPACK_KITCHEN_SHARP=ycb adds the YCB knife, fork and scissors (ids "ycb_<name>") to the
# IR-BPP-Kitchen pool: the IR-BPP kitchen set contains no sharp utensils.
KITCHEN_SHARP = os.getenv("SEMPACK_KITCHEN_SHARP", "")
KITCHEN_SHARP_YCB = ("Knife", "Fork", "Scissors")


def dataset_variant(dataset):
    """Explicit name of the evaluated pool/sampler variant."""
    if dataset == "IR-BPP-Kitchen-Stress" and KITCHEN_SHARP == "ycb":
        return "IR-BPP-Kitchen-Hard+YCB" if STRESS == "hard" else "IR-BPP-Kitchen+YCB"
    return f"{dataset}{'-Hard' if STRESS == 'hard' else ''}"


def _kitchen_sharp_items():
    from .datasets.ycb import YCBLoader
    items = [it for it in YCBLoader(str(DATA_ROOT / "YCB_Dataset")).load_all_items()
             if it.id in KITCHEN_SHARP_YCB]
    assert len(items) == len(KITCHEN_SHARP_YCB), [it.id for it in items]
    for it in items:
        it.id = f"ycb_{it.id}"
    return items


def load_pool(dataset, relabel=None):
    pool = _load_pool_raw(dataset)
    if dataset == "IR-BPP-Kitchen-Stress" and KITCHEN_SHARP == "ycb":
        pool = list(pool) + _kitchen_sharp_items()
    if relabel is None:
        relabel = PROTOCOL == "v2"
    if relabel:
        from .datasets import relabel as rl
        props, report = rl.apply_labels(pool, dataset, rl.load_labels(CLASS_LABELS),
                                        CACHE_ROOT / "relabel_meshes" / dataset, CONTAINER.size)
        cache_path = Path(up.LLMSelector.CACHE_FILE)
        cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
        cache.update(props)
        cache_path.write_text(json.dumps(cache, indent=1))
        load_pool.last_report = report
    return pool


def _load_pool_raw(dataset):
    if dataset == "YCB-Stress":
        from .datasets.ycb import YCBLoader
        return YCBLoader(str(DATA_ROOT / "YCB_Dataset")).load_all_items()
    if dataset == "IR-BPP-Kitchen-Stress":
        from .datasets.ir_bpp import IRBPPLoader
        return IRBPPLoader(str(DATA_ROOT / "ir_bpp"), subset="kitchen").load_all_items()
    if dataset == "OPA-Full-Stress":
        from .datasets.opa import OPALoader
        return OPALoader(str(DATA_ROOT / "opa_dataset"), subset=None).load_variants_by_class()
    raise ValueError(f"unknown dataset: {dataset}")


def oversized_ids(items):
    """Objects that fit the container in no axis-aligned orientation."""
    B = np.array(CONTAINER.size)
    bad = []
    for it in items:
        ext = TwoLevelGeometry(it.mesh_path).mesh.extents
        if not any(np.all(np.array(p) <= B + 1e-6) for p in itertools.permutations(ext)):
            bad.append(it.id)
    return bad


def use_property_cache(path):
    """Point LLMSelector at a working copy of the frozen property annotations."""
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FROZEN_PROPERTIES, path)
    up.LLMSelector.CACHE_FILE = str(path)


def live_llm_config(model):
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    return {"api_key": key, "model": model} if key else None


def check_live_llm(cfg):
    """One minimal request; returns (ok, message)."""
    if not cfg:
        return False, "no API key (set GEMINI_API_KEY)"
    try:
        import google.genai as genai
        # Keep a reference to the client: google-genai closes a client that is garbage-collected,
        # so a temporary Client(...).models.generate_content(...) fails ("client has been closed").
        client = genai.Client(api_key=cfg["api_key"])
        r = client.models.generate_content(model=cfg["model"], contents="Reply with OK.")
        return True, (r.text or "").strip()[:20]
    except Exception as e:
        return False, str(e)[:200]


def replay_llm_config(model, decisions=None):
    up._GLOBAL_RL._max = 10 ** 9      # client-side rate limit is irrelevant for replay
    return {"client": ReplayClient(decisions), "model": model}


def freeze_labels(pool, cfg):
    """Apply tag-derived properties and the cached LLM enrichment once to every object."""
    items = [it for v in pool.values() for it in v] if isinstance(pool, dict) else list(pool)
    props = up.build_all_properties(items)
    for it in items:
        up.sync_tags_from_properties(it, props[it.id])
    sel = up.LLMSelector(cfg)
    n_uncached = sum(1 for it in items if it.id not in sel._props_cache)
    props = sel.enrich_properties(items, props)
    for it in items:
        up.sync_tags_from_properties(it, props[it.id])
    n_after = sum(1 for it in items if it.id not in sel._props_cache)
    return {"n_objects": len(items), "n_uncached_before": n_uncached, "n_uncached_after": n_after,
            "enrich_calls": sel.stats.get("enrichments", 0)}


STRESS = os.getenv("SEMPACK_STRESS", "standard")   # "hard": datasets.sampling.biased_sample_hard


# SEMPACK_BATCH_FILE (OPA rerun, 24 Dec 2026): JSON {dataset: {seed: [object ids in order]}}. It
# fixes the ordered batch of a seed, which is the original batch with replaced objects substituted
# slot by slot. Replacement meshes have other masses, so the biased sampler would otherwise draw
# different class slots.
BATCH_FILE = os.getenv("SEMPACK_BATCH_FILE", "")


def sample_batch(pool, seed, dataset=None):
    random.seed(seed)
    np.random.seed(seed)
    if BATCH_FILE and dataset is not None:
        fixed = json.loads(Path(BATCH_FILE).read_text()).get(dataset, {})
        if str(seed) in fixed:
            by_id = {it.id: it for it in (([it for v in pool.values() for it in v])
                                          if isinstance(pool, dict) else pool)}
            missing = [i for i in fixed[str(seed)] if i not in by_id]
            if missing:
                raise KeyError(f"fixed batch of seed {seed}: ids not in the pool: {missing}")
            return [by_id[i] for i in fixed[str(seed)]]
    sampler = biased_sample_hard if STRESS == "hard" else biased_sample
    if isinstance(pool, dict):
        one = [random.choice(v) for v in pool.values()]
        return sampler(one, min(NUM_ITEMS, len(one)))
    return sampler(pool, min(NUM_ITEMS, len(pool)))


def run_config(name, items, dataset, cfg, seed):
    REC.reset_instance()
    DIAG.reset()
    t0 = time.time()
    if name.startswith("REF5"):
        from .baselines import ir_bpp_adapter as ra
        if name in [c[0] for c in REF5_CONTROL_CONFIGS]:
            sem, selector = dict((c[0], c[1:]) for c in REF5_CONTROL_CONFIGS)[name]
        else:
            sem, selector = dict(REF5_CONFIGS)[name], "llm"
        weights = "kitchen_online.pt" if dataset == "IR-BPP-Kitchen-Stress" else "general_online.pt"
        res = ra.pack_ref5(items, CONTAINER, dataset, weights,
                           mesh_dir=CACHE_ROOT / "ref5_meshes" / dataset / "objs",
                           kitchen_root=DATA_ROOT / "ir_bpp" / "kitchen",
                           semantic=sem, llm_config=cfg if (sem and selector in ("llm", "ctx_llm")) else None,
                           seed=seed, selector=selector)
        decisions = res.llm_decisions
        extra = {"ref5_info": res.ref5_info, "weights": weights}
        llm_stats = res.llm_stats
    elif name in [c[0] for c in CONTROL_CONFIGS]:
        _, scoring, level, kind = next(c for c in CONTROL_CONFIGS if c[0] == name)
        packer = up.UnifiedPacker(scoring_method=scoring, experiment_level=level,
                                  llm_config=cfg if kind == "ctx_llm" else None,
                                  selector={"det": "det", "ctx_det": "ctx_det", "ctx_llm": "ctx_llm"}.get(kind, "llm"),
                                  orient_only=(kind == "orient"))
        res = packer.pack_items(items, CONTAINER)
        decisions = packer.get_llm_decisions()
        llm_stats = dict(packer.llm.stats) if packer.llm else {}
        extra = {"packer_stats": packer.stats}
    else:
        _, scoring, level = next(c for c in PAPER_CONFIGS if c[0] == name)
        packer = up.UnifiedPacker(scoring_method=scoring, experiment_level=level,
                                  llm_config=cfg if level > 0 else None)
        res = packer.pack_items(items, CONTAINER)
        decisions = packer.get_llm_decisions()
        llm_stats = dict(packer.llm.stats) if packer.llm else {}
        extra = {"packer_stats": packer.stats}
    wall = time.time() - t0
    return res, wall, REC.summary(), decisions, llm_stats, extra


def scs_info(items):
    """Per-object inputs of SCS_all: v2 tags, mass and the frozen labelled max_load_kg."""
    try:
        cache = json.loads(Path(up.LLMSelector.CACHE_FILE).read_text())
    except Exception:
        cache = {}
    out = {}
    for it in items:
        t = set(x.lower() for x in it.tags)
        out[it.id] = {"mass": it.mass_kg, "fragile": "fragile" in t or "delicate" in t,
                      "sharp": "sharp" in t, "rollable": "rollable" in t or "spherical" in t,
                      "max_load_kg": cache.get(it.id, {}).get("max_load_kg")}
    return out


def evaluate(res, items):
    vb = mx.violation_breakdown(res, items)
    scs = paper_metrics.evaluate_6side_semantic_score(res, items)
    st = mx.evaluate_stability_detailed(res, CONTAINER, items)
    info = scs_info(items)
    sa = evaluate_scs_all(res.placements, info)
    settled = [{"id": o["item_id"], "xyz": o["settled_lo"],
                "aabb": [h - l for h, l in zip(o["settled_hi"], o["settled_lo"])]}
               for o in st.get("per_object", []) if "settled_lo" in o]
    sa_settled = evaluate_scs_all(settled, info) if settled else None
    r5 = getattr(res, "ref5_info", None) or {}
    ph2 = evaluate_phase2(placements_json(res), st.get("per_object", []), info, len(items),
                          {it.id: it.volume_m3 for it in items},
                          stage=("irbpp_end_of_episode" if r5 else "planned"), C=tuple(CONTAINER.size),
                          ref5_end=r5.get("end_of_episode"))
    return {"phase2": ph2, "scs_info": info,"scs_all": sa["scs_all"], "scs_all_detail": sa,
            "scs_all_settled": sa_settled["scs_all"] if sa_settled else None,
            "scs_all_settled_detail": sa_settled,
            "uti": mx.utilization(res, items, CONTAINER),
            "uti_mesh": mx.utilization_mesh(res, items, CONTAINER),
            "aabb_overlap": mx.aabb_overlap_fraction(res, CONTAINER), "num": len(res.placements),
            "failed": len(items) - len(res.placements), "scs": scs, "stab": st["stab"],
            "stab_detail": st, **vb}


def placements_json(res):
    return [{"id": p.item_id, "xyz": [p.pose.x, p.pose.y, p.pose.z],
             "aabb": list(map(float, p.aabb_rotated)), "rot_idx": int(p.rotation_idx),
             "R": np.asarray(p.rotation_matrix).round(6).tolist() if p.rotation_matrix is not None else None}
            for p in res.placements]


def run_one(name, batch, dataset, cfg, seed, batch_oversized):
    """Run one configuration on one instance and return the result record."""
    items = copy.deepcopy(batch)
    res, wall, timing, decisions, llm_stats, extra = run_config(name, items, dataset, cfg, seed)
    ev = evaluate(res, items)
    rec = {"dataset": dataset, "seed": seed, "config": name, "batch_ids": [it.id for it in batch],
           "enforce_fit": bool(up.ENFORCE_CONTAINER_FIT), "batch_oversized": batch_oversized,
           "packed_oversized": [p.item_id for p in res.placements if p.item_id in batch_oversized],
           "item_tags": {it.id: sorted(it.tags) for it in items},
           "item_mass": {it.id: it.mass_kg for it in items},
           "wall_s": wall, "computation_time": res.computation_time,
           **ev, "timing": timing, "llm_stats": llm_stats, "llm_decisions": decisions,
           "placements": placements_json(res), **extra}
    if DIAG_ENABLED:
        rec["diagnostics"] = list(DIAG.steps)
    rec["dataset_variant"] = dataset_variant(dataset)
    rec["gate_all_side_neighbours"] = bool(up.ALL_SIDE_NEIGHBOURS)
    rec["floor_clamp"] = bool(up.FLOOR_CLAMP)
    rec["collision_check"] = bool(up.COLLISION_CHECK)
    rec["collision_tol_m"] = up.COLLISION_TOL_M if up.COLLISION_CHECK else None
    rec["container_m"] = list(CONTAINER.size)
    # LLMSelector.choose returns candidate A after repeated failures without logging a decision;
    # every call with >= 2 candidates increments stats['calls'] and a success logs a decision.
    silent = max(0, int(llm_stats.get("calls", 0) or 0) - len(decisions))
    rec["llm_fallbacks"] = int(llm_stats.get("fallbacks", 0) or 0)
    rec["llm_silent_fallbacks"] = silent
    client = (cfg or {}).get("client")
    if client is not None and getattr(client, "mismatches", 0):
        rec["replay_mismatches"] = client.mismatches
    if silent > 0:
        rec["INVALID"] = f"{silent} LLM decision(s) replaced by candidate A (failed LLM call)"
    return rec


def run_metadata(dataset, seeds, configs, llm_mode, model, freeze):
    return {"command": " ".join(Path(a).name if i == 0 else a for i, a in enumerate([sys.executable] + sys.argv)),
            "started": datetime.now().isoformat(timespec="seconds"),
            "dataset": dataset, "seeds": seeds, "configs": configs, "container": CONTAINER.size,
            "num_items": NUM_ITEMS, "llm_mode": llm_mode, "llm_model": model,
            "llm_temperature": "API default (not set)", "enforce_fit": bool(up.ENFORCE_CONTAINER_FIT),
            "python": sys.version.split()[0], "platform": platform.platform(), "freeze": freeze,
            "protocol": PROTOCOL, "stress": STRESS, "kitchen_sharp": KITCHEN_SHARP or None,
            "dataset_variant": dataset_variant(dataset),
            "gate_all_side_neighbours": bool(up.ALL_SIDE_NEIGHBOURS), "floor_clamp": bool(up.FLOOR_CLAMP),
            "diagnostics": DIAG_ENABLED,
            "opa_prep": os.getenv("SEMPACK_OPA_PREP") or None,
            "mesh_fix": os.getenv("SEMPACK_MESH_FIX") == "1",
            "batch_file": BATCH_FILE or None,
            "data_root": str(DATA_ROOT),
            "class_labels": (json.loads(CLASS_LABELS.read_text())["model"]
                             if PROTOCOL == "v2" and CLASS_LABELS.exists() else None),
            "relabel_report": getattr(load_pool, "last_report", None) if PROTOCOL == "v2" else None}
