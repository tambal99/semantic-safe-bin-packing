# Geometry audit v2: the 140 OPA planner episodes of the OPA rerun

- **Episodes.** The audit covers the 14 planner configurations (all except the four IR-BPP configurations) x 10 seeds of
  `../raw/opa_v2_*_raw.jsonl`.
- **Method.** It uses the same audit (`audit/phase2/geometry_audit_v2.py`) as `../../l2_eval/ten_seed/geometry_v2`:
  - mesh cleaning;
  - decimation check;
  - exact GPU distances;
  - tolerance 2 mm;
  - upper-bound check and ambiguity check per pair.
- **Meshes.** The audit uses the same meshes as the planner: the assembled Z-up GLBs, the 60 replacements, and the
  class-rescaled meshes where the scale is not 1. They are listed in `../preparation/mesh_map_opa_v2.json`, set with
  `SEMPACK_AUDIT_MESHMAP`.
- **Run.** PC2 (GPU), 24 Dec; `mkinput.py` builds the input and `run.sh` runs the audit. The checkpoint is in `raw/`.
- **Tables.** They are built by `audit/phase2/opa_rerun_geometry_tables.py . ../../l2_eval/ten_seed/geometry_v2/geometry_v2_episodes_s0_9.csv`.
- **Kitchen.** The Kitchen placements are unchanged (`../kitchen_check`), so the Kitchen results of the ten-seed audit v2
  remain valid. That audit already used the cleaned meshes.

## Results (`geometry_v2_summary.csv`; ten-seed audit v2 in brackets)
| Seeds | Episodes with confirmed (> 2 mm) | Confirmed pairs | Max (mm) | Ambiguous pairs | inconsistent_bound | Containment failures |
|---|---|---|---|---|---|---|
| 0-4 | 3 (7) | 3 (9) | 15.29 (6.94) | 2 (36) | 0 (0) | 0 (0) |
| 5-9 | 8 (18) | 8 (21) | 7.37 (7.43) | 21 (37) | 0 (11) | 0 (0) |
| 0-9 | 11/140 (25) | 11 (30) | 15.29 (7.43) | 23 (73) | 0 (11) | 0 (0) |

**Confirmed pairs** (`geometry_v2_pairs.csv`, `class = confirmed_penetration`):

| Seed | Configuration | Pair | Depth (mm) |
|---|---|---|---|
| 3 | FirstFit-L0 | Cake_01e6aa06 \| Banana_028021b9 | 15.29 |
| 7 | L3-LLM | Calculator_054be0c3 \| Saw_a1274c87 | 7.37 |
| 7 | DBLF-L0-ORIENT | Hammer_3812462c \| Saw_a1274c87 | 4.16 |
| 2 | L3-LLM | Saw_0c82ef44 \| Pen_392270b6 | 3.61 |
| 7 | HM-L0 | Hammer_3812462c \| Saw_a1274c87 | 3.33 |
| 7 | DBLF-L0 | Calculator_054be0c3 \| Vase_04bef8e5 | 2.60 |
| 7 | L4-DET | Lemon_5afaf3ae \| Hammer_3812462c | 2.27 |
| 9 | DBLF-L0-ORIENT | Candle_497251bd \| Saw_00602ef5 | 2.16 |
| 0 | HM-L0 | Cup_1a9951a5 \| Spray_Bottle_ce1f5cfa | 2.15 |
| 6 | FirstFit-L1 | Cigarettes_73663d0f \| Apple_3ce1f250 | 2.14 |
| 6 | FirstFit-L2 | Cigarettes_73663d0f \| Apple_3ce1f250 | 2.14 |

- **Fewer pairs.** There are fewer confirmed pairs than in the ten-seed audit: 11 against 30.
- **No inconsistent bounds.** No pair exceeds its geometric bound. Notebook_a5483e74, which caused all 11
  `inconsistent_bound` rows in the ten-seed audit, is not in the rerun pool.
- **Ambiguous pairs.** The 23 ambiguous pairs are at most 7.47 mm deep. They mostly involve open meshes: Saw_00602ef5
  (10), Fork_2e138fb0 (10) and Detergent_21bb3c10 (6).
- **One pair is deeper than any in the ten-seed audit.**
  - It is Cake_01e6aa06 | Banana_028021b9, 15.29 mm deep, in seed 3 FirstFit-L0. Its ambiguous fraction is 0 and it is
    within its bound.
  - Banana_028021b9 is one of the 60 replacements, rescaled to the Banana class range (scale 0.556).
  - The audit used the same rescaled mesh as the planner.
  - It occurs in one configuration only. In HM-L0 the same pair is within tolerance (1.73 mm); in the other 12 planner
    configurations of this batch it is not reported.
  - This depth exceeds the 8 mm grey zone of the planner's exact check. The voxel proxy therefore did not detect this
    overlap, and the cause has not yet been analysed.
- **Levels.** Confirmed pairs occur at L0, L1, L2, L3 and L4. As in the ten-seed audit, the same object pair recurs across
  configurations of one batch (Hammer | Saw and Cigarettes | Apple). This is a collision-proxy tolerance effect for some
  OPA objects, not an LLM effect.

## Files
- `geometry_v2_episodes.csv`: one row per episode, with the ten-seed v2 values for the same seed and configuration. The
  batches differ in the replaced slots.
- `geometry_v2_pairs.csv`: every pair deeper than 1 mm.
- `geometry_v2_by_config.csv`: one row per configuration.
- `geometry_v2_summary.csv`: the table above.
