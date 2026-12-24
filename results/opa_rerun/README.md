# OPA rerun: 60 replaced objects, corrected GLB assembly, 18 configurations x 10 seeds

**Date:** 23–24 Dec 2026.
**Code:** `57ec8d2` (preparation) and `1ffcedd` (waiting out transient Gemini 503 errors; see "Run notes").
**Model and settings:** Gemini 4 Neon with unchanged settings. Selector records are `contextual_v1.2`. The protocol is v2 with
the standard OPA stress order.
**Decisions:** these follow the corresponding author's final OPA decisions of 23 Dec. He agreed to 42 replacements and, of
the 23 unresolved IDs, kept 5 and replaced 18, which gives 60 replacements in total.

## Contents
| Path | What |
|---|---|
| `episodes.csv`, `table_main.csv`, `paired.csv`, `paired_summary.md`, `batch_check.csv`, `timing.csv`, `l2_breakdown.csv`, `decisions.csv` | Same tables as `../l2_eval/ten_seed`, built by `audit/phase2/l2_extension_tables.py . 9 manifest.csv` |
| `opa_old_vs_new.csv`, `opa_old_vs_new_paired.md` | OPA, ten-seed set vs rerun (`audit/phase2/opa_rerun_summary.py . ../l2_eval/ten_seed`) |
| `raw/opa_v2_det_raw.jsonl` | 120 OPA episodes of the 12 configurations without LLM calls |
| `raw/opa_v2_llm_raw.jsonl` | 60 OPA episodes of the 6 LLM configurations |
| `raw/kitchen_ten_seed_retained_raw.jsonl` | The 180 Kitchen episodes of the ten-seed set, retained unchanged (see "Kitchen") |
| `raw/meta/` | `run_benchmark` metadata of every OPA job (data root, batch file, `opa_prep=v2`, `mesh_fix=true`) |
| `raw/superseded/` | Discarded episodes that contain fallback decisions (see "Run notes"); not used in any table |
| `selection/` | Candidate search, download, renders (`sheets/`), selection script and the final mapping `replacement_mapping_60.csv` |
| `preparation/` | Original and fixed batches, pool check, decimation check, mesh map for the audit, job scripts |
| `kitchen_check/` | Kitchen replay with the corrected mesh handling, compared with the archived episodes |
| `geometry_v2/` | Geometry audit v2 of the 140 OPA planner episodes |

## Replacements (`selection/replacement_mapping_60.csv`)
- There are 60 replaced IDs, each with its own replacement object. No UID is used twice. The 5 kept IDs are unchanged.
- **Candidates.**
  - The candidate pool is Objaverse LVIS objects of the same class (or a matching LVIS category) that are not already in the pool.
  - Where LVIS had too few usable objects, it was supplemented with Sketchfab public-search hits. This applies to bleach,
    cigarettes, level, ruler, saw and spray bottle.
  - Bleach also draws on LVIS detergent bottles.
- **Selection rule.** The candidates of a class are taken in a fixed order (`cand_build.py`). The first candidate is chosen
  that meets all of the following:
  - it is the class;
  - it is a single complete object;
  - it stands correctly upright in Z after assembly;
  - it has at most 300k faces after cleaning.
- **Independence.** The rule does not look at any packing result. The rejection reasons for skipped candidates are in the
  `rejected_before` column.
- **Sources.** 51 replacements are from LVIS and 9 are from Sketchfab.
- **Labels and properties.** Class labels, the size range and the mass range are those of the original class
  (`data/annotations_v2/class_labels.json`), as for every other OPA object.
- **Recurring IDs.** The same replacement is used wherever an ID recurs. This makes 93 replaced slots over the 10 seeds:
  9, 7, 9, 9, 11, 7, 10, 7, 11 and 13 for seeds 0–9 (`preparation/fixed_batches_opa_v2.json`).

## Preparation changes (planner and audit)
1. **GLB assembly and up axis (`SEMPACK_OPA_PREP=v2`).**
   - The previous loader concatenated the GLB geometries and ignored the node transforms.
   - The new loader assembles the scene with its node transforms. It then converts the glTF Y-up frame to the packer's
     Z-up frame, cleans the mesh and centres it.
   - Of 50 objects in tall classes, 28 have their tall axis along glTF Y. The earlier loader did not use the glTF up axis,
     so many of these objects could enter the planner lying on their side.
2. **Mesh cleaning (`SEMPACK_MESH_FIX=1`).** Before the proxy and the exact check are built, degenerate and duplicate faces
   are removed. Unreferenced vertices are dropped and the winding is made consistent. This is the same cleaning as in
   geometry audit v2.
3. **Decimation check.** Decimation above 200k faces is accepted only if the bounds match the cleaned mesh within 1 mm.
   - All 14 pool meshes above 200k faces passed. Their largest deviation is 0.035 mm (`preparation/decim_check.py`).
   - The largest of these meshes is Detergent_072fe13c, with 2.0M faces.
4. **Fixed batches (`SEMPACK_BATCH_FILE`).** Each seed uses its original 30 class slots in the original order. Only the
   replaced IDs change. Fixed batches are needed because `biased_sample` depends on mass.
   - All 18 configurations used the same ordered batch (`batch_check.csv`).
   - The pool has 201 distinct objects. Sizes and masses of the replacements lie within their class ranges.
   - 16 objects are shrunk to fit the container, as before (`preparation/pool_check_v2.json`).
5. **Caches.** The proxy and V-HACD caches were rebuilt in a fresh cache directory; the cache names carry a `meshfix` tag.

## Checks
- **OPA episodes.** 180/180 episodes, with 0 missing and 0 duplicates.
  - The 12 configurations without LLM calls were run with the API disabled. Any call would have marked the episode
    INVALID; 0 episodes are INVALID.
- **LLM decisions.** There are 588 decisions in the LLM configurations.
  - Fallbacks: 0. All decisions are `contextual_v1.2` and all are `gemini-4-neon`.
  - 11 decisions needed a second or later attempt (all succeeded):
    - 10 are 503 errors in 8 DBLF-/FirstFit-L2 episodes run before `1ffcedd`, which still counted a 503 as an attempt;
    - 1 (seed 9 DBLF-L2) is a single 402 when the credit ran out; attempt 2 succeeded.
  - After `1ffcedd`, 93 transient 503 waits did not consume an attempt.
- **Kitchen.** All 180 Kitchen episodes are retained, as explained below. The Kitchen rows of `table_main.csv` and
  `paired_summary.md` are identical to the ten-seed set.

## Kitchen (`kitchen_check/`)
- The Kitchen meshes are not affected by the GLB assembly change. They have at most 7,252 faces, so decimation does not apply.
- Cleaning removes 1–3 duplicate faces from 8 Kitchen meshes, and their proxies change.
- **Replay.**
  - All 180 Kitchen episodes were replayed with `SEMPACK_MESH_FIX=1` and the fresh cache.
  - The 6 LLM configurations replayed the archived LLM answers. Any API call or divergence from the archive would have
    marked the episode INVALID.
  - `kitchen_replay_comparison.csv` compares the placements (object, order, rotation, position to 1 µm) with the
    archived episodes.
- **Result.** 180/180 episodes are unchanged and 0 are INVALID. The Kitchen results of the ten-seed set are therefore
  retained without a rerun.

## Results
Paired differences over the 10 batches are in `paired_summary.md`. The OPA comparison with the ten-seed set is in
`opa_old_vs_new_paired.md`, and per-configuration means are in `opa_old_vs_new.csv`.

OPA paired differences (SCS_all and Y_safe in points; batches +/−/0 by SCS_all):

| Comparison (OPA) | ten-seed SCS_all mean (SD) | rerun SCS_all mean (SD) | ten-seed Y_safe | rerun Y_safe | ten-seed +/−/0 | rerun +/−/0 |
|---|---|---|---|---|---|---|
| L1 - ORIENT (DBLF) | +13.1 (16.5) | +5.0 (13.7) | +8.0 | +3.0 | 8/0/2 | 6/4/0 |
| L1 - L0 (DBLF) | +23.4 (24.8) | +11.2 (10.8) | +13.3 | +7.0 | 8/1/1 | 9/1/0 |
| L1 - L0 (FirstFit) | +24.0 (19.8) | +23.7 (12.2) | +13.3 | +14.7 | 9/1/0 | 10/0/0 |
| L1 - L0 (HM) | +20.5 (15.1) | +21.4 (14.1) | +11.0 | +13.7 | 10/0/0 | 10/0/0 |
| L2 - L1 (DBLF) | -5.9 (13.4) | +4.1 (6.3) | -2.0 | +3.3 | 1/3/6 | 5/2/3 |
| L2 - L1 (FirstFit) | -1.4 (6.6) | +1.3 (4.1) | +1.0 | +1.0 | 2/3/5 | 1/0/9 |
| L2 - L1 (HM) | -4.5 (10.2) | -1.4 (3.2) | -1.7 | -1.0 | 1/3/6 | 0/2/8 |
| L3 LLM - DET | -5.5 (12.8) | -4.7 (10.2) | -3.3 | -3.0 | 2/6/2 | 1/8/1 |
| L4 LLM - DET | -2.1 (13.8) | -4.4 (14.6) | -0.7 | -2.7 | 3/4/3 | 4/4/2 |
| IR-BPP rules+LLM - rules+DET | -3.3 (29.7) | +7.9 (25.0) | -2.7 | +3.3 | 3/6/1 | 6/4/0 |
| IR-BPP rules - original | +1.8 (14.9) | -0.5 (12.5) | +2.0 | +0.7 | 5/4/1 | 4/6/0 |

- **Kitchen.** The Kitchen rows are identical to the ten-seed set.
- **Utilisation.** `mesh_util` is lower in the rerun for every OPA configuration, by 1.6–8.8 points. The objects are now
  assembled and upright, and 60 of them are different objects.

## Geometry audit (`geometry_v2/`)
- **Coverage.** All 140 OPA planner episodes were audited with audit v2, on the same meshes as the planner.
- **Results, rerun vs ten-seed set:**
  - confirmed interpenetrations (> 2 mm): 11 pairs in 11 episodes, against 30 pairs in 25 episodes;
  - ambiguous pairs: 23, against 73;
  - pairs exceeding their geometric bound: 0, against 11;
  - containment failures: 0.
- **Depth.** 10 of the 11 confirmed pairs are at most 7.37 mm deep.
- **Open finding.** One pair is 15.29 mm deep: Cake | Banana_028021b9 (a replacement), seed 3 FirstFit-L0. Its cause has
  not yet been analysed; see `geometry_v2/README.md`.

## Run notes
- **Machines.**
  - All 180 OPA episodes ran on PC2 (GPU for the exact check) with code and data md5-identical to PC1.
  - The Kitchen replay ran on PC1 on the CPU. Kitchen meshes are small.
  - An earlier OPA start on PC1 (CPU only) ran out of memory before any episode finished. It was aborted, and nothing
    from it is used.
- **Gemini 503 outage.**
  - During the first LLM hours, Gemini returned "503 high demand" for 50–70 % of the calls.
  - With the code of `57ec8d2`, each 503 counted as one of the 5 attempts. Two episodes therefore received fallback
    decisions: OPA seed 4 HM-L2 and seed 6 L3-LLM, with 2 fallbacks each.
  - Both episodes were discarded (`raw/superseded/fallback_503_raw.jsonl`).
  - Commit `1ffcedd` waits out transient errors (503/500/504) without using an attempt. The LLM jobs were restarted with it.
  - 12 episodes that had finished before the restart, with 0 fallbacks, were kept. They ran on the `57ec8d2` selector,
    which differs only in this retry handling.
- **Prepaid credit.**
  - The prepaid Gemini credit ran out twice on 24 Dec. Calls then returned HTTP 402 on every
    attempt and fell back to the deterministic choice.
  - The jobs were stopped, and the affected episodes were discarded (24 records, `raw/superseded/fallback_402_credits_raw.jsonl`).
  - They were rerun after each top-up.
- **Latency.** Latency per call was much higher than in the ten-seed set during the 503 outage, at times several minutes.
  Wall times and the timing table therefore reflect API load and parallel jobs, not the method.
