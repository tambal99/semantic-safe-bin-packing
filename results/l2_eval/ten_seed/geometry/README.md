# Geometry audit: all 280 planner episodes of the ten-seed set

> **Superseded by `../geometry_v2` (23 Dec).** The Bleach_18bf5a07 depths below (65-167 mm) are invalid (broken decimation of a mesh with duplicated faces), and Bleach was not placed in the other 12 seed 7 configurations (placement failed). See `../geometry_v2/README.md`.

Same independent mesh audit as before (`audit/phase2/geometry_audit.py`, tolerance 2 mm). 14 planner configurations
x 10 seeds x 2 scenarios = 280 episodes, all audited (0 missing). IR-BPP configurations are not part of the planner
collision check.

- `geometry_planner_episodes_s0_9.csv`: one row per episode.
  - Seeds 0–4 are taken from `../../five_seed_v1_2/geometry`.
  - Seeds 5–9 come from `geometry_s5_9_episodes.jsonl`, with per-pair rows in its `rows` field.
- Seeds 5–9 were audited on two PCs with identical code (checked by md5).
- Some episodes used `solid.CP_CHUNK = 8` instead of 128. This only changes the chunk size and peak memory.

## The six OPA seed 7 episodes (HM-L1, HM-L2, L3-DET, L3-LLM, L4-DET, L4-LLM)

The seed 7 batch contains `Bleach_18bf5a07`, a mesh of 4.7 million triangles. With `trimesh.proximity.closest_point`
its point-to-surface distances needed more than 25 GB of RAM, or more than 15 hours without finishing. For these six
episodes only, that call was replaced by an exact brute-force point–triangle distance on the GPU (`gpu_distance/`):
- `gpu_dist.py`: the distance code.
- `audit_gpu_distance.py`: runs the unchanged audit script with this replacement.

**Validation**
- The GPU distance equals an exhaustive per-triangle computation with `trimesh.triangles.closest_point` within
  4e-10 m (`truth.py`). `trimesh.proximity.closest_point` itself is occasionally a few µm to 0.1 mm larger
  (`check_vs_trimesh.py`).
- The exact triangle pruning gives bit-identical distances to the unpruned GPU computation (`check_pruned.py`).
- Re-auditing three already audited OPA episodes with the GPU distance reproduced every class count and every pair
  depth to 0.01 mm (`validation_vs_trimesh.txt`).

## Results

| Scenario | Seeds | Episodes | Containment failures | Episodes with confirmed interpenetration (> 2 mm) | Confirmed pairs | Max (mm) | Ambiguous pairs |
|---|---|---|---|---|---|---|---|
| Kitchen | 5–9 | 70 | 0 | 1 (FirstFit-L2 s7, 2.08 mm) | 1 | 2.08 | 0 |
| Kitchen | 0–9 | 140 | 0 | 3 | 3 | 2.37 | 0 |
| OPA | 5–9 | 70 | 0 | 27 | 40 | 166.68 | 32 |
| OPA | 0–9 | 140 | 0 | 35 | 50 | 166.68 | 56 |

**Bleach_18bf5a07 (OPA seed 7, HM-L1 and HM-L2).** Both episodes have the same placement. The Bleach box
(0.270 × 0.200 × 0.122 m, placed at z = 0.069 m) overlaps six objects placed below it, with depths of 6–167 mm (Teapot
166.7, Apple 114.9, Spray bottle 106.8, Lemon 103.6, Soap 64.9, Sunglasses 47.6). The planner's collision check did
not reject this placement. The most likely cause is the planner's collision proxy for this 4.7-million-triangle mesh;
this has not been checked yet. In OPA seed 7, the other configurations place this object without such an overlap.

Excluding these two episodes, the maximum confirmed depth in OPA is 20.15 mm (DBLF-L0 s9). Confirmed interpenetrations
occur at every level from L0 to L4, and the same object pair often recurs in several configurations of one batch.
They are therefore a planner / collision-proxy issue for some OPA objects, not an LLM effect.
