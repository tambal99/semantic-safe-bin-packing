"""Writes results/phase01/experiment_config.json: versions, hashes, seeds, batch ids, model
settings, prompts, thresholds, shortlist policy, metric definitions and reproduction commands
of the phase-0/1 work."""
import hashlib
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "results" / "phase01"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True).stdout.strip()


src = (REPO / "src/semantic_packing/packing/packer.py").read_text()
m = re.search(r'prompt = f"""(You are a physics-aware.*?)"""', src, re.S)
sel_prompt = m.group(1) if m else None
(REPO / "prompts").mkdir(exist_ok=True)
if sel_prompt:
    (REPO / "prompts" / "selection_prompt_template.txt").write_text(sel_prompt)

batches, models, versions = {}, {}, {}
raw = OUT / "pilot_raw.jsonl"
if raw.exists():
    for line in raw.open():
        r = json.loads(line)
        key = f"{r['scenario']}|seed{r['seed']}"
        ids = r["batch_ids"]
        prev = batches.get(key)
        if prev and prev["ids"] != ids:
            raise SystemExit(f"batch mismatch across configurations: {key} {r['config_id']}")
        batches[key] = {"ids": ids, "sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest()}
        for d in r.get("llm_decisions", []):
            if d.get("model_version"):
                versions.setdefault(r["model"], set()).add(d["model_version"])

diff = git("diff", "HEAD")
cfg = {
    "protocol": "v2.1 (pilot) = v2 data (gemini-4-neon class labels + corrections, rescale/shrink, mass clipping) "
                "+ all-side-neighbour gate fix + planner floor clamp; archived Test 1/2 = v2",
    "git": {"branch": git("rev-parse", "--abbrev-ref", "HEAD"), "head": git("rev-parse", "HEAD"),
            "uncommitted_diff_sha256": hashlib.sha256(diff.encode()).hexdigest(),
            "note": "phase-0/1 code is uncommitted in the worktree; the diff hash identifies it"},
    "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
    "env_flags_pilot": {"SEMPACK_PROTOCOL": "v2", "SEMPACK_GATE_ALL_NEIGHBOURS": "1", "SEMPACK_FLOOR_CLAMP": "1",
                        "SEMPACK_DIAG": "1",
                        "kitchen_hard_ycb": {"SEMPACK_STRESS": "hard", "SEMPACK_KITCHEN_SHARP": "ycb"},
                        "opa_standard": {"SEMPACK_STRESS": "standard"}},
    "data_hashes_sha256": {
        "data/annotations_v2/class_labels.json": sha(REPO / "data/annotations_v2/class_labels.json"),
        "data/annotations_v2/label_corrections.json": sha(REPO / "data/annotations_v2/label_corrections.json"),
        "prompts/relabel_classes.txt": sha(REPO / "prompts/relabel_classes.txt"),
        "prompts/selection_prompt_template.txt": sha(REPO / "prompts/selection_prompt_template.txt") if sel_prompt else None,
        "results/phase01/preprocessing_manifest.csv": sha(OUT / "preprocessing_manifest.csv") if (OUT / "preprocessing_manifest.csv").exists() else None,
        "per-object final mesh hashes": "preprocessing_manifest.csv column final_mesh_sha256_16",
    },
    "container_m": [0.32, 0.32, 0.20], "container_volume_m3": 0.02048, "items_per_episode": 30,
    "pilot": {"scenarios": {"kitchen_hard_ycb": "IR-BPP-Kitchen-Hard+YCB (hard sampler, 120 IR-BPP kitchen objects + YCB knife, fork, scissors)",
                            "opa_standard": "OPA-Full-Stress standard sampler (342 OPA meshes, one variant per class sampled)"},
              "seeds": [0, 1, 2],
              "configs": ["DBLF_L0", "DBLF_L0_ORIENT", "DBLF_L1", "META_L3", "META_L3_DET", "META_L4", "META_L4_DET",
                          "REF5_L1", "REF5_LLM", "REF5_DET_MATCHED", "META_L3@gemini-2.5-flash-lite"],
              "batch_ids": batches},
    "models": {"gemini-4-neon": {"role": "selection (L3, L4, REF5_LLM)", "temperature": "API default (not set)",
                                 "thinking": "API default (not set)", "max_output_tokens": "API default",
                                 "retries": "5 attempts per call (quota: 30 s + 15 s x attempt; other errors: 2 s x attempt)",
                                 "fallback": "candidate A", "observed_model_version": sorted(versions.get("gemini-4-neon", []))},
               "gemini-2.5-flash-lite": {"role": "model comparison on META_L3 (same shortlist policy)", "temperature": "API default",
                                         "thinking": "API default", "observed_model_version": sorted(versions.get("gemini-2.5-flash-lite", []))},
               "price_assumption_usd_per_1M_tokens": {"gemini-4-neon": [3.0, 15.0], "gemini-2.5-flash-lite": [0.10, 0.40],
                                                      "note": "list prices from third-party summaries; output includes thinking tokens"}},
    "rule_thresholds": {"L1_support_tolerance_m": 0.02, "L1_lateral_proximity_m": 0.02, "L1_wall_m": 0.005,
                        "fragile_fragility_gt": 0.7, "fragile_support_mass_gt_kg": 0.2, "load": "mass > support max_load_kg (individual)",
                        "prompt_fragile_label_gt": 0.5, "SCS_proximity_m": 0.03, "SCS_heavy_gt_kg": 1.0,
                        "Viol_support_tolerance_m": 0.01, "Viol_fixed_max_load_kg": {"fragile_tag": 0.3, "other": 10.0}},
    "shortlist_policy": {"L2": "top-2 rule-passing (same heuristic); trigger |s1-s2|<=0.05 AND dist>=0.05 m",
                         "L3": "best rule-passing per DBLF/FIRSTFIT/HM; 2 cm dedup (first kept); selector if >1",
                         "L4": "top-3 rule-passing per heuristic; 2 cm dedup (lower raw score replaces); selector if max pairwise spread >= 5 cm else lowest raw score",
                         "REF5_LLM / REF5_DET_MATCHED / REF5_L1": "IR-BPP Q order; first <=3 rule-passing; 2 cm dedup; selector if >1 (REF5_L1 = candidate A)",
                         "DET selector": "packer.deterministic_choice (exclusion >1 kg on base fragility >0.5; max lateral; base max_load ok; lower height; order)"},
    "metrics": {"SCS_legacy": "metrics.evaluate_6side_semantic_score", "SCS_all": "evaluation/scs_all.py (planned AABB and settled hull bounds)",
                "uti_mesh": "sum of object mesh volumes / 0.02048 m3 (main compactness metric)",
                "uti_aabb_unclipped": "sum of placed AABB volumes / 0.02048 m3 (not clipped; can exceed 100 % for nested/tilted objects)",
                "stab": "PyBullet 10 s, displacement < 2 cm", "fragile_fell": "fragile object with z drop > 2 cm in the stability simulation"},
    "commands": {
        "tests": "PYTHONPATH=<extra_pkgs>:<pytest> python -m pytest -q tests/",
        "rule cases": "python audit/rule_cases.py",
        "manifest": "SEMPACK_DATA=... SEMPACK_CACHE=... python audit/preprocessing_manifest.py",
        "containment": "python audit/containment_audit.py results/v2_all_results.jsonl results/phase01/mesh_map.json results/phase01/containment_audit 6",
        "SCS_all archived": "python audit/recompute_scs_all.py",
        "pilot (one process)": "SEMPACK_PROTOCOL=v2 SEMPACK_DIAG=1 SEMPACK_GATE_ALL_NEIGHBOURS=1 SEMPACK_FLOOR_CLAMP=1 SEMPACK_STRESS=hard "
                               "SEMPACK_KITCHEN_SHARP=ycb GEMINI_API_KEY=... python experiments/run_benchmark.py --dataset ir_bpp_kitchen "
                               "--configs DBLF_L0,DBLF_L0_ORIENT,DBLF_L1,META_L3_DET,META_L4_DET,REF5_L1,REF5_DET_MATCHED,META_L3,META_L4,REF5_LLM "
                               "--seeds 0 --llm live --llm-model gemini-4-neon --out results/phase01/pilot/kitchen_hard_ycb/neon_s0",
        "analysis": "python audit/pilot_analysis.py && python audit/experiment_config.py"},
}
(OUT / "experiment_config.json").write_text(json.dumps(cfg, indent=1, default=list))
print("written; batches", len(batches), "versions", {k: sorted(v) for k, v in versions.items()})
