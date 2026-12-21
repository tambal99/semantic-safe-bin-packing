# Ten-seed set (v1.2): 18 configurations × 2 scenarios × seeds 0–9 = 360 episodes

**Date:** 21 Dec 2026.
**Code:** `d04fefd` (selector records `contextual_v1.2`); later commits add only results.
**Model:** Gemini 4 Neon, unchanged settings.

## Contents
- Seeds 0–4 are the five-seed v1.2 set (`../five_seed_v1_2`, raw files referenced in `manifest.csv`, not copied).
- Seeds 5–9 are new:
  - The 9 configurations that use the contextual records were run with `d04fefd`:
    - DBLF/FirstFit/HM L2;
    - L3 and L4 with DET and with LLM;
    - IR-BPP rules + DET and rules + LLM.
  - The 9 unaffected configurations come from runs on the same code path. The selector fix does not touch them.
- Tables are produced by `audit/phase2/l2_extension_tables.py results/l2_eval/ten_seed 9 manifest.csv`:
  `episodes.csv`, `table_main.csv`, `paired.csv` (per seed, mean, SD), `paired_summary.md`, `batch_check.csv`,
  `timing.csv`, `l2_breakdown.csv`, `decisions.csv`.

## Checks
- 360/360 episodes, 0 missing, 0 duplicate (scenario, seed, configuration).
- For every scenario and seed, all 18 configurations used the same ordered 30-object batch (`batch_check.csv`: 20/20).
- 1,136 LLM decisions: 0 fallbacks, 0 retries, all `contextual_v1.2`, all `gemini-4-neon`.
- **Replaced episodes.** The prepaid Gemini credit ran out during OPA seed 9. Four episodes received HTTP 402 on
  every call and fell back to the deterministic choice: FirstFit-L2, HM-L2, L4-LLM and IR-BPP rules+LLM. They were
  discarded and rerun after the credit was topped up. The original records are kept in
  `raw/superseded_402_credits/`. OPA seed 9 DBLF-L2 and L3-LLM had finished before the credit ran out and have
  0 fallbacks.
- Wall times are inflated by parallel jobs; calls per object and latency per call are not affected.
- Seeds 3–4 overlap with the v1 development seeds.

## Paired differences over 10 batches (`paired_summary.md`)
| Scenario | Comparison | SCS_all mean (SD) | Y_safe mean | batches +/−/0 (SCS_all) |
|---|---|---|---|---|
| Kitchen | L1 - ORIENT (DBLF) | +30.3 (16.4) | +18.0 | 10/0/0 |
| Kitchen | L1 - L0 (DBLF) | +19.1 (11.8) | +10.3 | 9/1/0 |
| Kitchen | L1 - L0 (FirstFit) | +19.6 (15.2) | +11.3 | 9/1/0 |
| Kitchen | L1 - L0 (HM) | +29.9 (24.4) | +18.0 | 8/2/0 |
| Kitchen | L2 - L1 (DBLF) | -0.8 (7.2) | -1.3 | 2/3/5 |
| Kitchen | L2 - L1 (FirstFit) | -2.5 (6.1) | -2.0 | 4/3/3 |
| Kitchen | L2 - L1 (HM) | -2.2 (8.8) | -2.3 | 1/3/6 |
| Kitchen | L3 LLM - DET | -10.7 (10.4) | -6.3 | 1/8/1 |
| Kitchen | L4 LLM - DET | +4.4 (14.9) | +3.3 | 6/4/0 |
| Kitchen | IR-BPP rules+LLM - rules+DET | +4.1 (19.8) | +2.3 | 7/3/0 |
| Kitchen | IR-BPP rules - original | +15.7 (12.8) | +8.0 | 9/1/0 |
| OPA | L1 - ORIENT (DBLF) | +13.1 (16.5) | +8.0 | 8/0/2 |
| OPA | L1 - L0 (DBLF) | +23.4 (24.8) | +13.3 | 8/1/1 |
| OPA | L1 - L0 (FirstFit) | +24.0 (19.8) | +13.3 | 9/1/0 |
| OPA | L1 - L0 (HM) | +20.5 (15.1) | +11.0 | 10/0/0 |
| OPA | L2 - L1 (DBLF) | -5.9 (13.4) | -2.0 | 1/3/6 |
| OPA | L2 - L1 (FirstFit) | -1.4 (6.6) | +1.0 | 2/3/5 |
| OPA | L2 - L1 (HM) | -4.5 (10.2) | -1.7 | 1/3/6 |
| OPA | L3 LLM - DET | -5.5 (12.8) | -3.3 | 2/6/2 |
| OPA | L4 LLM - DET | -2.1 (13.8) | -0.7 | 3/4/3 |
| OPA | IR-BPP rules+LLM - rules+DET | -3.3 (29.7) | -2.7 | 3/6/1 |
| OPA | IR-BPP rules - original | +1.8 (14.9) | +2.0 | 5/4/1 |

**Seeds 0–4 compared with 5–9 (mean SCS_all difference, pp)**

| Comparison | Kitchen 0–4 | Kitchen 5–9 | OPA 0–4 | OPA 5–9 |
|---|---|---|---|---|
| L3 LLM − DET | −17.3 | −4.2 | −11.0 | +0.1 |
| L4 LLM − DET | +7.1 | +1.7 | −5.8 | +1.5 |
| IR-BPP rules+LLM − rules+DET | +10.3 | −2.2 | +4.8 | −11.4 |
| L2 − L1 (DBLF) | −2.2 | +0.6 | −6.8 | −5.0 |

The batch-to-batch spread is large. Several five-seed signs did not hold on seeds 5–9. With 10 batches per scenario,
the only consistent effects are:
- the deterministic rule filter (L1 − L0 and L1 − ORIENT);
- the IR-BPP rule filter in Kitchen;
- L3 LLM below L3 DET: 14 of 20 batches lower, 3 equal, 3 higher.

## Geometry
The geometry audit of the seed 5–9 planner episodes is running. It will be added to `geometry/`.
