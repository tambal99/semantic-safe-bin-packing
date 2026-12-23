# Geometry audit v2: all 280 planner episodes of the ten-seed set (supersedes `../geometry`)

Audit script `audit/phase2/geometry_audit_v2.py`; tables are built by `audit/phase2/geometry_v2_tables.py`.

The audit covers the same 280 planner episodes (14 configurations x 10 seeds x 2 scenarios) as v1. Placements, transforms,
sampling, tolerance (2 mm) and classes are also the same. Placements and packing results are unchanged; no experiment was
rerun. v2 was run on 22-23 Dec on PC1 (shard 2/3) and PC2 (shards 0/3, 1/3) with md5-identical code. Raw checkpoints are in `raw/`.

## Why v2

An independent check by the corresponding author found depths above their geometric upper bound. We confirmed it: 15 v1
pair rows exceed half the smallest box extent of the solid they are supposed to be inside.

1. **Bleach_18bf5a07 (10 rows, OPA s7 HM-L1/HM-L2).**
   - The mesh has 4,763,300 faces, of which 78,227 are unique; each face is stored about 61 times.
   - On this duplicated mesh, open3d quadric decimation (applied above 200k faces) returned a 57 x 18 x 22 mm fragment of the
     270 x 200 x 122 mm object. The v1 Bleach depths (65-167 mm) were distances to that fragment and are invalid.
   - With the cleaned mesh, the six objects are not inside the bottle.
2. **Notebook_a5483e74 (OPA s5).** The mesh is open and 7.1 mm thick. The winding number classifies points as inside although
   they are 5 mm from its surface, which exceeds the 3.6 mm bound. v1 classed these rows as ambiguous.
3. **Duplicate faces elsewhere.** 29 of the 262 placed meshes contain duplicate faces (up to 47 %). A face stored twice with
   opposite orientation cancels in the winding number, so v1 could also miss penetrations.
   - The other 21 decimated OPA meshes match their originals: 99th-percentile surface deviation below 1 mm (sample-based).
4. **Bleach in the other configurations.** v1/README stated that the other 12 configurations of OPA seed 7 place Bleach
   without overlap. This was wrong: Bleach was not placed in those configurations (placement failed).

## Changes in v2

- **Mesh cleaning.** Degenerate and duplicate faces are removed (duplicates matched on sorted vertex indices). The winding is
  then made consistent (`trimesh.repair.fix_winding` / `fix_inversion`). This happens before any test.
- **Decimation check.** Decimation is accepted only if the extents match the cleaned mesh within 1 mm; otherwise the full
  mesh is used.
- **Distances.** Exact point-triangle distances are computed on the GPU (`../geometry/gpu_distance/gpu_dist.py`).
- **Upper-bound check per direction.** A depth above half the smallest extent of the containing solid's box (+0.5 mm) is
  classed `inconsistent_bound`, meaning the inside/outside test is wrong for that pair. It is not counted as a penetration.
- **Ambiguity check per pair.** A pair is `confirmed_penetration` only if both voxel proxies are reliable (as in v1) and at
  most 1 % of its tested points have an ambiguous winding number (0.2 < w < 0.8). Otherwise it is `ambiguous_penetration`.

## Results (`geometry_v2_summary.csv`; v1 in brackets)

| Scenario | Seeds | Episodes with confirmed (> 2 mm) | Confirmed pairs | Max (mm) | Ambiguous pairs | inconsistent_bound | Containment failures |
|---|---|---|---|---|---|---|---|
| Kitchen | 0-4 | 2 (2) | 2 (2) | 2.37 (2.37) | 0 | 0 | 0 |
| Kitchen | 5-9 | 1 (1) | 1 (1) | 2.08 (2.08) | 0 | 0 | 0 |
| Kitchen | 0-9 | 3/140 (3) | 3 (3) | 2.37 (2.37) | 0 | 0 | 0 |
| OPA | 0-4 | 7 (8) | 9 (10) | 6.94 (6.94) | 36 | 0 | 0 |
| OPA | 5-9 | 18 (27) | 21 (40) | 7.43 (166.68) | 37 | 11 | 0 |
| OPA | 0-9 | 25/140 (35) | 30 (50) | 7.43 (166.68) | 73 | 11 | 0 |

- **Kitchen** is unchanged.
- **OPA.** All confirmed interpenetrations are at most 7.43 mm (Calculator|Lighter, DBLF-L0 s7).
  - The v1 maximum of 20.15 mm (Book|Saw, DBLF-L0 s9) is ambiguous in v2: 53 % of its points have an ambiguous winding
    number (open Saw mesh).
  - In OPA s7 HM-L1/HM-L2, Bleach_18bf5a07 has two confirmed pairs: Candle 5.76 mm and Soap 2.95 mm.
  - All 11 `inconsistent_bound` rows involve Notebook_a5483e74 in seed 5.
- **By level.** Confirmed pairs occur at L0, L1, L2 and L4, in DBLF, FirstFit and HM. The same object pair recurs across
  configurations of one batch, for example:
  - Controller|Hammer 2.8 mm in DBLF L0/ORIENT/L1/L2, s7;
  - Tape|Soap 2.51 mm in FirstFit L0/L1/L2, s7.

  This is a planner / collision-proxy tolerance effect for some OPA objects, not an LLM effect.

## Files

- `geometry_v2_episodes_s0_9.csv`: one row per episode, with the v1 values alongside.
- `geometry_v2_pairs_s0_9.csv`: every pair with depth > 1 mm, with its ambiguous fraction and bound flag.
- `geometry_v2_by_config.csv`: per scenario and configuration.
- `geometry_v2_summary.csv`: the table above.
