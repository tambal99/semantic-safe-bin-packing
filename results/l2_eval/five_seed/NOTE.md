# Five-seed set: 18 configurations x 2 scenarios x seeds 0–4 (180 episodes), manuscript 6160519

**Date:** 20 Dec 2026.
**Code:** commit `50483e8` (main) plus `audit/phase2/l2_extension_tables.py`, the script that builds these tables.
**Protocol:** v2.2 (Stage B), unchanged; run flags as in `results/l2_eval/first_delivery/settings/run_job.sh`.
**Model:** `gemini-4-neon`, with the same contextual records and prompt (`contextual_v1`) for every LLM configuration.

## Provenance
The `episodes.csv` columns `source`, `machine`, `batch_group` and `overlaps_v1_dev_seeds` record where each episode came from:

| Episodes | Source |
|---|---|
| 66 | Stage B pilot, seeds 0–2 (unchanged records) |
| 6 | DBLF-L2, seeds 0–2 (first delivery) |
| 108 | New runs |

The new runs are:
- seeds 3–4 for the 11 Stage B configurations and DBLF-L2;
- FirstFit/HM L0, L1 and L2 for seeds 0–4.

Of the new episodes, 50 ran on a second, identical PC. A rerun of a saved episode there (DBLF_L1, Kitchen, seed 0) reproduced the
placements and all metrics exactly. Only per-object settling displacements in PyBullet differed, by about 0.02 mm.

Seeds 3–4 were also used, under the earlier v1 protocol, in the development runs of the original submission
(overlaps with development data). Seeds 0–2 are the pilot batches.

## Checks
- **Batches.** For every scenario and seed, all 18 configurations used the same ordered 30-object batch
  (`batch_check.csv`: 10/10).
- **Completeness.** 180/180 episodes; no duplicates, no missing or invalid runs, no exclusions.
- **Model calls.** 0 fallbacks and 0 retries in all LLM configurations.

## Main table (`table_main.csv`; mean over 5 seeds)
- **Planned:** SCS_all, Y_safe.
- **Settled:** Y_safe, retained U_mesh, retained objects.
- **Fragile:** falls and escapes as counts over packed fragile objects.
- **SD:** in the CSV.

## Paired differences (`paired.csv`; mean over 5 batches, percentage points; SD and per-seed values in the CSV)
| Comparison | Kitchen SCS / Y_safe / settled Y_safe | OPA SCS / Y_safe / settled Y_safe |
|---|---|---|
| L1 − ORIENT (DBLF) | +31.9 / +18.7 / +2.7 | +17.4 / +11.3 / +12.7 |
| L1 − L0 (DBLF) | +25.7 / +14.7 / +2.7 | +15.9 / +8.7 / +11.3 |
| L1 − L0 (FirstFit) | +19.6 / +13.3 / +0.7 | +23.3 / +14.0 / +5.3 |
| L1 − L0 (HM) | +28.4 / +18.0 / +10.0 | +16.6 / +7.3 / +4.7 |
| L2 − L1 (DBLF) | −2.2 / −2.0 / −2.7 | −1.8 / 0.0 / +0.7 |
| L2 − L1 (FirstFit) | −1.0 / −1.3 / −3.3 | +0.3 / +1.3 / −3.3 |
| L2 − L1 (HM) | −0.5 / −2.7 / −1.3 | −4.5 / −2.7 / −4.0 |
| L3 LLM − DET | +2.9 / +3.3 / +2.0 | −10.3 / −4.0 / −0.7 |
| L4 LLM − DET | −1.3 / −1.3 / +6.7 | −1.4 / −1.3 / +2.7 |
| IR-BPP rules+LLM − rules+DET | +14.3 / +10.0 / +7.3 | +0.8 / +4.0 / +2.7 |
| IR-BPP rules − original | +16.3 / +8.0 / +6.0 | −2.7 / 0.0 / +2.0 |

**Interpretation, given five batches:**
- The semantic filter (L1) has the largest and most consistent effect, for all three heuristics.
- L2 changes little for any heuristic.
- LLM vs DET differences are mixed in sign, except IR-BPP rules+LLM in Kitchen.

None of these is a confirmatory result.

## Why L2 rarely calls the model (`l2_breakdown.csv`; 150 object steps per scenario and heuristic)
| Scenario | Heuristic | ≥2 safe | Gap ≤ 0.05 | Gap ≤ 0.05 but < 5 cm apart | Calls | Chose B |
|---|---|---|---|---|---|---|
| Kitchen | DBLF | 89 | 56 | 49 | 7 | 2 |
| Kitchen | FirstFit | 78 | 45 | 34 | 11 | 5 |
| Kitchen | HM | 90 | 36 | 29 | 7 | 5 |
| OPA | DBLF | 96 | 75 | 68 | 7 | 4 |
| OPA | FirstFit | 96 | 36 | 28 | 8 | 7 |
| OPA | HM | 94 | 45 | 39 | 6 | 1 |

All three heuristics behave the same way. Most score-close pairs are adjacent positions (< 5 cm apart), so the
separation condition, not the score gap, limits L2 calls.

## Timing (`timing.csv`)
Per input object, including skipped objects and steps without a call. P95 uses the numpy linear percentile, as in
the manuscript.

| Scenario | L2 calls per object | Latency per call (mean / P95) |
|---|---|---|
| Kitchen | 0.047 (DBLF), 0.073 (FirstFit), 0.047 (HM) | 8–13 s / 10–31 s |
| OPA | 0.047, 0.053, 0.040 | 10–18 s / 17–36 s |

**Caveat.** The new runs ran 3–5 jobs in parallel on two PCs that shared a GPU for the exact collision check. Their wall
times, especially in OPA, are inflated and not directly comparable with the Stage B timings. Calls per object and call
latency are not affected.

**Tokens (all LLM configurations, 180 episodes, including the Stage B seeds 0–2):** 1.05M in and 1.22M out + thinking,
about $21 at $3 / $15 per 1M tokens.

## Geometry audit (`geometry/`; the same independent audit as Stage B)
- **Kitchen, all 46 new planner episodes** (DBLF / META / FirstFit / HM; IR-BPP is not collision-checked by design):
  0 containment failures, 1 confirmed interpenetration (FirstFit-L2, 2.37 mm, just above the 2 mm tolerance).
- **OPA, new planner episodes:** the audit is slow on OPA meshes (5–20 min per episode). 8 of 46 are complete:
  0 containment failures, 0 confirmed and 4 ambiguous (open-mesh) cases. The rest will be in the 10-seed delivery.

## Files
| File | Contents |
|---|---|
| `episodes.csv` | 180 rows with provenance |
| `batch_check.csv` | Batch check per scenario and seed |
| `table_main.csv` | Main table, mean and SD |
| `paired.csv` | Per-seed differences, mean and SD |
| `timing.csv` | Timing, calls, latency and tokens |
| `l2_breakdown.csv` | L2 trigger breakdown |
| `decisions.csv` | Every LLM decision |
| `geometry/` | Geometry audit |
| `raw/` | Run records of the 108 new episodes |
