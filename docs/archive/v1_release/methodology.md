> **Archived documentation of the previous release (protocol v1: 420 runs, `gemini-2.5-flash-lite`).**
> It does not describe the revised manuscript, whose evidence is in [`results/phase2/`](../../../results/phase2/);
> see the [main README](../../../README.md). Kept unchanged except for this note and the link paths.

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
- **Container fit (candidate feasibility, manuscript Eq. 9).** A rotation whose X or Y extent exceeds the container has no valid
  position (`ENFORCE_CONTAINER_FIT = True`).
- Scores, lower is better (IR-BPP formulas), with `cx, cy` the action-grid indices:
  DBLF `(cx + cy)·0.02 + 100·posZ`; FirstFit `cx + cy` (successive anti-diagonals; equal scores
  keep the stable generation order: rotation, then `cx`, then `cy`); HM
  `(cx + cy)·0.02 + 100·Σ heightmap after placement` over the rectangular bounding-box cells.
  Scores are rounded to six decimals before sorting.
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
| L1 | per-object `allowed_rot_ids` (admissible orientations assigned by the loaders from the tags, e.g. fragile objects upright only); candidates in score order; first candidate that passes `check_hard_rules` |
| L2 | the passing candidates are collected in score order (the loop stops after 3); only the first two are compared: the LLM receives exactly these two if `|s₁ − s₂| ≤ 0.05` (raw score units; for FirstFit equal scores) and they are ≥ 5 cm apart; otherwise the first candidate |
| L3 | `_pack_level3`: best passing candidate of DBLF, FirstFit, HM; de-duplication at 2 cm; LLM selects if ≥ 2 remain |
| L4 | `_pack_level4`: top-3 passing candidates per heuristic (DBLF, FirstFit, HM order); de-duplication at 2 cm (a near-duplicate replaces the kept candidate if its raw score is lower); if the maximum pairwise distance of the remaining candidates is < 5 cm, the lowest raw score wins without LLM; otherwise the LLM selects among all of them. No clustering is performed. |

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
- After five failed attempts, or if the choice letter is out of range, candidate A is returned
  without a logged decision. Such fallback decisions are detected in the experiments (a call
  without a logged decision, record field `llm_silent_fallbacks`) and mark the run INVALID. None
  occurred in the archived runs: in all 420 records the number of calls equals the number of
  logged decisions.
- The record field `llm_fallbacks` does **not** count fallback decisions. It is the selector's
  counter `stats['fallbacks']`, which is incremented for every failed attempt that raised a
  non-quota exception (API or network error, unparsable JSON) and was then retried. Quota errors
  (HTTP 429) are retried without being counted. The name is kept for compatibility with the
  archived records; read it as "failed LLM attempts that were retried". The archive contains 34
  such attempts (YCB 13, IR-BPP-Kitchen 11, OPA 10), all followed by a successful attempt.
- Client-side rate limit: 100 calls per minute.
- Every successful decision is logged (prompt, choice, reason) and stored in the run record.

## Stress-test sampling

Code: `experiment.sample_batch` and `datasets/sampling.biased_sample`. The frozen tags (after
property enrichment) are used.

1. `random.seed(seed)` and `np.random.seed(seed)`, seeds 0–9.
2. OPA only: one mesh variant per class is drawn (`random.choice`), giving 69 candidates. YCB
   (98) and IR-BPP-Kitchen (120) use the whole pool.
3. Category lists: fragile (a tag containing "fragile"), heavy (mass ≥ 0.3 kg and not fragile),
   rollable (tag `rollable` or `spherical`), sharp (a tag containing "sharp").
4. Quotas, filled in this order: 4 fragile, 3 heavy, 2 rollable, 2 sharp. Each list is shuffled
   and objects already picked are skipped, so every quota adds new objects. Categories overlap
   (e.g. a fragile rollable glass), so a batch can contain more objects of a category than its
   quota.
5. Filling: the remaining places up to 30 are drawn from the concatenation
   `rest + fragile + heavy + rollable + sharp`. An object in k categories appears k times in that
   list, so it is proportionally more likely to be drawn.
6. The batch is shuffled; this order is the arrival order of the online packing.

The same object sequence is used for all 14 configurations of a seed. The resulting instances
(object ids in arrival order, frozen tags, masses) are listed in `data/splits/`.

## Metrics (`evaluation/`)

All metrics except stability are computed on the planned placements (AABBs at the planned poses)
with the frozen tags.

| Metric | Definition |
|---|---|
| U (AABB) | Σ AABB volumes of packed objects at the placed orientation / container volume, capped at 1. The manuscript's U (Table 1, η) |
| U_mesh | Σ mesh volumes of packed objects / container volume. Used for the IR-BPP comparison (tilted IR-BPP poses have overlapping AABBs) |
| Num | number of packed objects |
| Viol | support events: an object resting (within 1 cm) on another object whose capacity it exceeds (fragile tags {fragile, glass, ceramic, concave} → 0.3 kg, otherwise 10 kg), plus resting with mass > 0.2 kg on a fragile object; one pair can contribute two events |
| NeighViol | unique pairs of a sharp object side-adjacent (< 3 cm, overlapping in height) to a rollable or fragile object |
| SCS | share of packed objects without a "bad neighbour" within 3 cm on any of 6 sides (sharp ↔ rollable/fragile; heavy > 1 kg on fragile), in % |
| Stab | PyBullet, convex hulls, real masses, friction 0.5, 10 s at 240 Hz; share of objects displaced < 2 cm |
| Fragile fall rate | per instance: fragile-tagged (fragile, glass, ceramic, concave) packed objects whose height drops > 2 cm during the stability simulation / fragile-tagged packed objects; mean over the instances that packed at least one such object |
| Runtime | wall-clock time per processed object (including LLM retries), split into geometry, rules, LLM, network and physics; the manuscript reports the mean and the 95th percentile over all objects of a configuration |
| η | (SCS_q / SCS_b(q)) · (U_q / U_b(q)) from configuration means; b(q) = L0 of the same heuristic for L1/L2, the L0 method with the highest mean U for L3/L4 (`scripts/manuscript_tables.py`) |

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
