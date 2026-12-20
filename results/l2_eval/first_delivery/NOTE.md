# L2 first delivery: DBLF-L2 on the six existing batches (manuscript 6160519)

**Date:** 20 Dec 2026.
**Code:** commit `9801108` (branch `l2-eval`), based on tag `phase2-submission` (`7f227e0`). The six runs used the
working tree of this commit; the only later edit adds two configuration names (FIRSTFIT/HM L2), which do
not affect DBLF.
**Setting:** protocol v2.2 (Stage B), unchanged:
- 0.32 x 0.32 x 0.20 m bin;
- frozen meshes, annotations and orientation sets;
- collision validation and the L1 filter;
- DBLF ranking and the common V-HACD simulation.

The flags are in `settings/run_job.sh`.

**Model:** `gemini-4-neon`, with the API's default temperature, as in the Stage B runs. Model calls use the same contextual
records, prompt (`contextual_v1`) and selector code as META_L3/L4_CTX_LLM. An example prompt is in
`settings/L2_prompt_example_OPA_seed0.txt`; the full prompts are in `raw/*.jsonl` → `llm_decisions`.
**The 66 Stage B episodes were not changed.** The L1 rows are the saved DBLF_L1 records.

## L2 rule as implemented (Algorithm 1, Eqs. 12, 19–21)
A and B are the first two candidates in DBLF order that pass the filter and collision checks. The model is called only if
|ψ(A) − ψ(B)| ≤ 0.05 (raw DBLF score) **and** the distance between their rotated-bounding-box minimum corners
is ≥ 0.05 m. Otherwise A is placed without a call. If there is no safe candidate, the object is skipped.

Unit tests check the boundary: 0.05 / 5 cm triggers a call; 0.06 or 4 cm does not. A tolerance of 1e-9 absorbs
floating-point error.

**Fallback, as in the current contextual comparison:** after 5 failed attempts, the contextual DET choice is used.
No fallback occurred.

## Checks before combining
- **Batches.** The 30 object IDs and their order match the saved DBLF_L1 batch in all six cases (`l2_batches.csv`).
- **Regression.** Rerunning DBLF_L1 (Kitchen, seed 0) on this machine reproduces the saved record exactly
  (placements and metrics); only the timings differ.
- **Consistency.** When the model chose A in every call, or the trigger did not fire, the L2 placements are identical to
  L1 (Kitchen seeds 0 and 1, OPA seed 2).

## Trigger and decision counts (`l2_counts.csv`)
| Scenario | Seed | Steps with ≥2 safe | Triggers | Valid LLM choices | Chose B | Retries | Fallbacks |
|---|---|---|---|---|---|---|---|
| Kitchen | 0 | 19 | 1 | 1 | 0 | 0 | 0 |
| Kitchen | 1 | 17 | 0 | 0 | 0 | 0 | 0 |
| Kitchen | 2 | 17 | 2 | 2 | 1 | 0 | 0 |
| OPA | 0 | 21 | 2 | 2 | 1 | 0 | 0 |
| OPA | 1 | 17 | 2 | 2 | 2 | 0 | 0 |
| OPA | 2 | 18 | 0 | 0 | 0 | 0 | 0 |

Totals:
- **Triggers:** 7 in 180 object steps. 109 steps had two safe candidates; in 75 of them the DBLF score gap
  was ≤ 0.05, and 68 of these 75 failed the 5 cm separation requirement (A and B were close neighbours).
  The separation condition, not the score gap, is what limits L2 calls (columns
  `steps_score_gap_le_0p05` and `close_score_but_dist_lt_5cm` in `l2_counts.csv`).
- **Model choices:** B in 4 of 7 calls. The model agreed with the contextual DET in 5 of 7.
- **Tokens:** 6,342 in, 864 out and 13,623 thinking, about $0.24 at $3 / $15 per 1M tokens.

## L2 − L1, paired by batch (`l2_paired.csv`; percentage points unless stated)
| Scenario | Seed | SCS_all | Y_safe | Settled Y_safe | Retained U_mesh | Retained obj. |
|---|---|---|---|---|---|---|
| Kitchen | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0 |
| Kitchen | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0 |
| Kitchen | 2 | −15.0 | −10.0 | −10.0 | −0.3 | 0 |
| **Kitchen mean** | | **−5.0** | **−3.3** | **−3.3** | **−0.1** | **0** |
| OPA | 0 | +13.6 | +10.0 | +10.0 | −0.2 | 0 |
| OPA | 1 | −22.8 | −10.0 | −10.0 | +2.9 | +2 |
| OPA | 2 | 0.0 | 0.0 | 0.0 | 0.0 | 0 |
| **OPA mean** | | **−3.1** | **0.0** | **0.0** | **+0.9** | **+0.7** |

Fragile falls/escapes as counts over packed fragile objects (L1 → L2):

| Scenario | Fell | Escaped |
|---|---|---|
| Kitchen | 2/27 → 4/26 | 1/27 → 1/26 |
| OPA | 1/24 → 0/22 | 1/24 → 0/22 |

With three batches and 7 calls in total, these differences come from two or three individual decisions. They
do not show that L2 improves on L1.

## Timing (`l2_timing.csv`; P95 = numpy linear percentile, as in the manuscript timing table; per input object, including skipped objects and steps without a call; robot motion and the final simulation are excluded)
| Scenario | Config | Mean s/object | P95 s/object | Calls/object | Mean (P95) latency per call |
|---|---|---|---|---|---|
| Kitchen | L1 | 0.11 | 0.34 | 0 | n/a (no calls) |
| Kitchen | L2 | 0.75 | 0.76 | 0.033 | 18.8 s (36.7 s) |
| OPA | L1 | 5.78 | 18.48 | 0 | n/a (no calls) |
| OPA | L2 | 15.20 | 33.57 | 0.044 | 13.1 s (24.5 s) |

**Caveat on the OPA timing.** The L2 runs were the first OPA runs after the geometry caches were rebuilt on this
machine, and they ran in parallel with other jobs. OPA seed 2 has placements identical to L1 and no model call, yet it took
880 s against 131 s for L1. The OPA L2 − L1 time difference is therefore not a valid measure of L2 overhead. I will rerun
the timing with warm caches and no parallel jobs. In Kitchen, the difference is explained by the model calls
(3 calls of ~19 s over 90 objects ≈ 0.6 s/object).

## Geometry and simulation checks (`geometry/`)
- **Containment:** no failures.
- **Kitchen:** 0 confirmed interpenetrations > 2 mm.
- **OPA:** 1 confirmed interpenetration (seed 0, Pliers/Controller, 5.95 mm; not present at L1) and 1
  ambiguous case (open mesh). Both are of the known proxy false-negative type; L1 has 2 ambiguous OPA cases on these batches.
- **Simulation:** initial V-HACD proxy overlaps (pairs > 2 mm) are of the same size as in the L1 episodes (columns
  `init_pen_*` in `l2_episodes.csv`).

## Exclusions and incomplete runs
None. All six episodes completed live, with no retries or fallbacks. An optional zero-cost count with the
deterministic selector (`DBLF_L2_CTX_DET`) was run for Kitchen; its OPA part was stopped to free memory for the next
stage and is not used.

## Files
| Path | Contents |
|---|---|
| `l2_episodes.csv` | L1 and L2 rows, same columns as `pilot_results.csv` |
| `l2_counts.csv`, `l2_paired.csv`, `l2_timing.csv`, `l2_decisions.csv` | Tables above, with all model decisions |
| `l2_batches.csv` | Ordered batch IDs and the L1 match |
| `raw/` | Full run records (placements, diagnostics, decision logs with prompts), run metadata |
| `geometry/` | Independent geometry audit |
| `logs/`, `settings/` | Run logs, flags and the prompt example |

## Corrections (after an independent check of commit cb784a6)
- Steps with two safe candidates: **109**, not 108 (summation error in the first version of this note).
- `l2_episodes.csv`: the L2 rows are now labelled `pair_level=L2, selector=ctx_llm` (previously `control/none`,
  because the generic table builder did not know the new configuration).
- P95 values now use the same definition as the manuscript timing table (numpy linear interpolation);
  previously a nearest-rank P95 was used. Means and all performance results are unchanged.
