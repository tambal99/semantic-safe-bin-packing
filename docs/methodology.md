# Methodology (implementation reference)

This document maps the method of the manuscript to the code. All numbers are the values used in
the reported experiments; they are also listed in `configs/experiment.yaml`, which the tests check
against the code.

## Problem setting

Online packing: objects arrive in a fixed order (the sampled order of the instance), and for each
object the method chooses a pose in a container of 0.32 × 0.32 × 0.20 m or skips the object if no
feasible pose exists. The packing sequence is not optimised. Units: metres, kilograms.

## Geometric candidate generation (`packing/packer.py`)

`HeightmapSpace` is a port of the IR-BPP heightmap logic.

- Heightmap resolution 1 cm (32 × 32 cells); action grid 2 cm (16 × 16 positions).
- For every allowed rotation (24 axis-aligned rotations; rotations with identical AABB extents,
  rounded to 1 mm, are evaluated once), the object mesh is ray-cast to bottom/top height maps.
- `posZ` of a grid position is `max((heightmap_region − bottom) · bottom_mask)`. A position is
  valid if `posZ + height ≤ container height`.
- **Container fit (Eq. 9).** A rotation whose X or Y extent exceeds the container has no valid
  position (`ENFORCE_CONTAINER_FIT = True`).
- Scores, lower is better (IR-BPP formulas): DBLF `(cx + cy)·0.02 + 100·posZ`; FirstFit `cx + cy`;
  HM `(cx + cy)·0.02 + 100·Σ heightmap after placement`.
- After a placement the heightmap is raised where the object has material.

## Semantic properties

1. Each loader assigns semantic tags (YCB/IR-BPP: per-object dictionaries in the loaders; OPA:
   class properties from `annotations.json`).
2. `extract_properties_from_tags` derives fragility, maximum load, material, rollability and
   sharpness from the tags.
3. The cached LLM property enrichment (`data/annotations/llm_properties_cache.json`) overrides
   fragility, maximum load and material.
4. `sync_tags_from_properties` adds the tags `fragile` (fragility > 0.7), `glass`/`ceramic`
   (fragility > 0.4 and that material) and `rollable`.

In the experiments this is done once per object before any run (`experiment.freeze_labels`), so
that every configuration is run and evaluated on identical labels.

## Levels L0–L4

| Level | Implementation |
|---|---|
| L0 | `_pack_single`: all 24 rotations, best-scoring valid candidate of one heuristic |
| L1 | per-object `allowed_rot_ids` (semantic rotation filter); candidates in score order; first candidate that passes `check_hard_rules` |
| L2 | up to 3 passing candidates; the LLM is asked only if `|s₁ − s₂| ≤ 0.05` and the two candidates are ≥ 5 cm apart; otherwise the best candidate |
| L3 | `_pack_level3`: best passing candidate of DBLF, FirstFit, HM; de-duplication at 2 cm; LLM selects if ≥ 2 remain |
| L4 | `_pack_level4`: top-3 passing candidates per heuristic; de-duplication at 2 cm (lower score kept); if all candidates lie within 5 cm, the best score wins without LLM; otherwise the LLM selects |

Hard rules (`check_hard_rules`, applied from L1 on), on the 5-side context of a candidate
(`get_5side_context`: walls within 5 mm; side neighbours within 2 cm; supports within 2 cm in
height):

1. object mass > maximum load of a supporting object, or a support with fragility > 0.7 and
   object mass > 0.2 kg → reject;
2. rollable object placed on another object without any lateral support (wall or neighbour) → reject;
3. sharp object adjacent to a rollable or fragile (fragility > 0.7) neighbour → reject;
4. fragile or rollable object adjacent to a sharp neighbour → reject.

## LLM selection (`LLMSelector`)

- One user message per decision, no system prompt, API-default generation parameters.
- The prompt (`prompts/candidate_selection.txt`) describes the object and, for each candidate, the
  base, lateral supports and side neighbours.
- The reply must be `{"choice": "A", "reason": "..."}`; JSON is extracted from Markdown fences if
  present.
- Retries: up to 5 attempts. Quota errors wait 30 + 15·attempt s; other errors wait 2·(attempt + 1) s.
- After failed attempts, or if the choice letter is out of range, candidate A is returned. Such
  silent fallbacks are detected in the experiments (a call without a logged decision) and mark the
  run INVALID; none occurred in the archived runs.
- Client-side rate limit: 100 calls per minute.
- Every successful decision is logged (prompt, choice, reason) and stored in the run record.

## Stress-test sampling (`datasets/sampling.py`, `experiment.sample_batch`)

`random.seed(seed)` and `np.random.seed(seed)`. For OPA, one random mesh variant per class is drawn
first. Then `biased_sample` forces at least 4 fragile, 3 heavy (≥ 0.3 kg, not fragile), 2 rollable
and 2 sharp objects, fills up to 30 objects from the remaining pool and shuffles the batch.
The resulting instances are listed in `data/splits/`.

## Metrics (`evaluation/`)

All metrics except stability are computed on the planned placements (AABBs at the planned poses)
with the frozen tags.

| Metric | Definition |
|---|---|
| U (AABB) | Σ AABB volumes of packed objects / container volume, capped at 1 (Eq. 24) |
| U_mesh | Σ mesh volumes of packed objects / container volume (IR-BPP's compactness measure) |
| Num | number of packed objects |
| Viol | support events: an object resting (within 1 cm) on another object whose capacity it exceeds (fragile tags {fragile, glass, ceramic, concave} → 0.3 kg, otherwise 10 kg), plus resting with mass > 0.2 kg on a fragile object; one pair can contribute two events |
| NeighViol | unique pairs of a sharp object side-adjacent (< 3 cm, overlapping in height) to a rollable or fragile object |
| SCS | share of packed objects without a "bad neighbour" within 3 cm on any of 6 sides (sharp ↔ rollable/fragile; heavy > 1 kg on fragile), in % |
| Stab | PyBullet, convex hulls, real masses, friction 0.5, 10 s at 240 Hz; share of objects displaced < 2 cm |
| Fragile fall rate | fragile objects whose height drops > 2 cm during the stability simulation / fragile objects packed |
| Runtime | wall-clock time per placement decision, split into geometry, rules, LLM, network and physics |

## IR-BPP baseline

`baselines/ir_bpp_adapter.py` runs IR-BPP's own pipeline per object:
`Space.get_possible_position` (8 Z-rotations, 2 cm grid) → `getConvexHullActions` (≤ 500
candidates) → DQN expected Q values (eval mode, CPU) → placement in IR-BPP's PyBullet interface →
simulation to a quasi-static state → heightmap re-shot from the simulated scene.

Differences from the original IR-BPP setting:

- container height 0.20 m instead of 0.30 m (X/Y and resolutions are the same, so the released
  networks accept the input);
- an object without a feasible candidate is skipped and packing continues (IR-BPP ends the episode);
- an object that falls out of the bin in simulation is removed and counted as not packed;
- IR-BPP-Kitchen meshes are already planar-stable poses (as in IR-BPP). For YCB/OPA the most
  probable planar-stable pose of the convex hull is used (`trimesh.poses.compute_stable_poses`);
  near-flat objects with a degenerate hull keep the loader pose;
- `general_online.pt` is used for YCB and OPA, for which no dedicated checkpoint exists.

Semantic plug-in:

- `REF5_L1`: candidates in Q order; the first one passing our hard rules.
- `REF5_LLM`: top-3 rule-passing candidates, 2 cm de-duplication, LLM selection with the
  candidate-selection prompt.

The final poses of IR-BPP are simulated poses and need not be axis-aligned. They are converted to
an AABB at the final orientation for the semantic metrics.
