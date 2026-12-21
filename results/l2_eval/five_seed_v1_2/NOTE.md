# Five-seed set after the selector-record fix (v1.2): 18 configurations × 2 scenarios × seeds 0–4 = 180 episodes

**Date:** 21 Dec 2026.
**Code:** commit `d04fefd` (main). Contextual records and prompt version: `contextual_v1.2`.

## What changed and which runs were redone
Two bugs were found in the contextual candidate records given to the selectors. They are fixed in `467b000` and
`d04fefd`, each with regression tests (111/111 pass; the new tests fail on the old code).

1. **Support relation.** A box below counted as a direct support whenever `gap < 1 cm`, so box overlaps of up to 3 cm
   (negative gap) were reported as supports. It now uses `|gap| < 1 cm`, the same rule as SCS_all and the load
   computation.
2. **Neighbours.** Boxes that overlapped along the contact axis were skipped. Neighbours now use exactly the SCS_all
   contact rule. A randomized test checks agreement in 3000 cases.

The bugs affect only the information given to the contextual selectors. The 9 configurations that use these records
were rerun for seeds 0–4 in both scenarios (90 episodes):
- DBLF/FirstFit/HM L2;
- L3 and L4 with DET and with LLM;
- IR-BPP rules + DET and rules + LLM.

The other 90 episodes are unaffected and are taken unchanged from the earlier five-seed set (`86dfa7e`):
- DBLF L0, ORIENT and L1;
- FirstFit/HM L0 and L1;
- IR-BPP and IR-BPP rules.

The metrics code was never affected.

**Runs discarded.** Reruns started after the first fix only were stopped and discarded.
**Model and settings.** Gemini 4 Neon with unchanged settings.

## Checks
- 180/180 episodes, 0 missing, 0 duplicate (scenario, seed, configuration).
- For every scenario and seed, all 18 configurations used the same ordered 30-object batch (`batch_check.csv`: 10/10).
- 0 fallbacks and 0 retries in all LLM decisions; all decisions carry prompt version `contextual_v1.2`.
- `episodes.csv` has a `source` column: `rerun_v1_2`, `stageB` (unchanged pilot records) or `new` (earlier five-seed
  runs). It also has a `machine` column; 50 unaffected episodes ran on a second identical PC, verified earlier by an
  exact rerun.
- Seeds 3–4 overlap with the v1 development seeds.

## Effect of the fix (`before_after_fix.csv`; means over 5 seeds, v1 → v1.2)
| Scenario | Config | SCS_all | Y_safe | Settled Y_safe |
|---|---|---|---|---|
| Kitchen | L3 DET | 69.6 → 83.7 | 44.7 → 56.0 | 34.0 → 41.3 |
| Kitchen | L3 LLM | 72.5 → 66.5 | 48.0 → 44.7 | 36.0 → 35.3 |
| Kitchen | L4 DET | 81.8 → 77.6 | 52.0 → 48.7 | 36.0 → 39.3 |
| Kitchen | L4 LLM | 80.5 → 84.7 | 50.7 → 52.7 | 42.7 → 44.7 |
| Kitchen | IR-BPP rules+DET | 50.6 → 56.6 | 35.3 → 38.7 | 30.7 → 27.3 |
| Kitchen | IR-BPP rules+LLM | 64.9 → 66.9 | 45.3 → 45.3 | 38.0 → 38.0 |
| OPA | L3 DET | 85.2 → 90.6 | 55.3 → 60.0 | 44.7 → 49.3 |
| OPA | L3 LLM | 74.9 → 79.6 | 51.3 → 52.0 | 44.0 → 49.3 |
| OPA | L4 DET | 84.3 → 89.2 | 56.7 → 58.0 | 46.7 → 44.0 |
| OPA | L4 LLM | 82.9 → 83.4 | 55.3 → 54.7 | 49.3 → 51.3 |
| OPA | IR-BPP rules+DET | 74.6 → 76.3 | 38.0 → 38.0 | 37.3 → 39.3 |
| OPA | IR-BPP rules+LLM | 75.5 → 81.1 | 42.0 → 40.0 | 40.0 → 39.3 |
| OPA | DBLF L2 | 79.6 → 74.6 | 52.0 → 50.0 | 52.7 → 50.0 |

Kitchen DBLF-L2 and HM-L2 are identical to v1, and the other L2 rows change little: L2 calls the model only when the
score/distance trigger fires.

## Paired differences after the fix (`paired.csv`; mean over 5 batches in pp, with SD and per-seed SCS_all)
| Comparison | Scenario | SCS_all (SD) | Y_safe | Settled Y_safe | Per-seed SCS_all |
|---|---|---|---|---|---|
| L3 LLM − DET | Kitchen | −17.3 (9.8) | −11.3 | −6.0 | −6.8, −19.6, −31.8, −10.0, −18.1 |
| L3 LLM − DET | OPA | −11.0 (8.6) | −8.0 | 0.0 | −18.3, −5.6, −21.1, −0.5, −9.5 |
| L4 LLM − DET | Kitchen | +7.1 (14.0) | +4.0 | +5.3 | +0.6, +14.9, −6.5, −1.1, +27.8 |
| L4 LLM − DET | OPA | −5.8 (18.3) | −3.3 | +7.3 | −29.1, 0.0, −11.8, +21.1, −9.1 |
| IR-BPP rules+LLM − rules+DET | Kitchen | +10.3 (15.8) | +6.7 | +10.7 | +15.2, +26.1, −13.0, +2.2, +21.1 |
| IR-BPP rules+LLM − rules+DET | OPA | +4.8 (9.9) | +2.0 | 0.0 | −3.4, −3.7, +16.1, +15.1, 0.0 |
| L2 − L1 (DBLF) | Kitchen | −2.2 (7.3) | −2.0 | −2.7 | 0, 0, −15.0, 0, +3.8 |
| L2 − L1 (DBLF) | OPA | −6.8 (16.6) | −2.0 | −2.0 | +13.6, −22.8, 0, −25.0, 0 |
| L2 − L1 (FirstFit) | Kitchen | −1.0 (5.4) | −1.3 | −3.3 | |
| L2 − L1 (FirstFit) | OPA | +0.3 (5.7) | +1.3 | −2.7 | |
| L2 − L1 (HM) | Kitchen | −0.5 (9.4) | −2.7 | −1.3 | |
| L2 − L1 (HM) | OPA | −4.3 (11.3) | −2.0 | −3.3 | |

The L1 − L0 / ORIENT comparisons are unchanged; see `paired.csv`.

**Interpretation.**
- With correct records, the contextual DET selector improves clearly at L3 in both scenarios and at L4 in OPA.
- The LLM is below DET at L3 in all 10 batches.
- At L4 and with IR-BPP the LLM − DET sign varies across batches.
- L2 does not improve on L1 for any heuristic.
- The L1 filter effect is unchanged.

Five batches per scenario: none of these is a confirmatory result.

## L2 trigger breakdown (`l2_breakdown.csv`; 150 object steps per scenario and heuristic)
| Scenario | Heuristic | ≥2 safe | Gap ≤ 0.05 | Gap ≤ 0.05 but < 5 cm apart | Calls | Chose B |
|---|---|---|---|---|---|---|
| Kitchen | DBLF | 89 | 56 | 49 | 7 | 2 |
| Kitchen | FirstFit | 78 | 45 | 34 | 11 | 5 |
| Kitchen | HM | 90 | 36 | 29 | 7 | 5 |
| OPA | DBLF | 99 | 77 | 71 | 6 | 5 |
| OPA | FirstFit | 96 | 36 | 28 | 8 | 6 |
| OPA | HM | 97 | 49 | 42 | 7 | 4 |

## Timing (`timing.csv`)
Per input object, including skipped objects and steps without a call; P95 uses numpy percentile, as in the manuscript.

**Caveat:** the reruns ran as 5 parallel jobs on one PC, so wall times, especially in OPA, are inflated and are not
comparable with Stage B. Calls per object and latency per call are reported separately:
- L2: 0.04–0.07 calls/object, mean latency 8–18 s per call.
- L3/L4/IR-BPP with LLM: 0.48–0.68 calls/object, mean latency 13–24 s per call.

**Tokens of the 60 LLM episodes:** 1.06M in and 1.27M out + thinking, about $22.

## Geometry audit (`geometry/`; new checkpoint prefix `v1_2_`)
Same independent audit as Stage B, applied to the rerun planner episodes (IR-BPP is not collision-checked by design).
- **Kitchen:** 31 of 35 rerun episodes audited (missing: seed 4 of L3/L4 DET/LLM). 0 containment failures,
  2 confirmed interpenetrations just above the 2 mm tolerance: FirstFit-L2 seed 0, 2.37 mm; L4-LLM seed 3, 2.19 mm.
- **OPA:** not yet audited. The OPA audit needs up to 20+ GB RAM per episode: one of the parallel audit processes was
  killed by the out-of-memory killer at 05:54, and the others were stopped with it. It is being rerun one process at a
  time and will be added to this folder.
The 90 unaffected episodes keep the audits reported with the earlier five-seed set.

## Files
| File | Contents |
|---|---|
| `episodes.csv` | 180 episodes with provenance |
| `batch_check.csv` | Batch check per scenario and seed |
| `table_main.csv` | Main table, mean and SD |
| `paired.csv` | Per-seed differences, mean and SD |
| `before_after_fix.csv` | v1 → v1.2 for the rerun configurations |
| `timing.csv` | Timing, calls, latency and tokens |
| `l2_breakdown.csv` | L2 trigger breakdown |
| `decisions.csv` | Every LLM decision |
| `raw/` | `fixed_v1_2_raw.jsonl` (90 reruns) and `unaffected_*` (90 unchanged records) |
| `geometry/` | Geometry audit |
