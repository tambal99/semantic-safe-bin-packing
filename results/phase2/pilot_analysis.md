# Phase 2 Stage B pilot: analysis

Scope as approved: Kitchen-Hard+YCB (`SEMPACK_STRESS=hard SEMPACK_KITCHEN_SHARP=ycb`) and OPA standard
(`SEMPACK_STRESS=standard`), seeds 0–2, 11 configurations per dataset and seed: 66 episodes, 18 of
them with the live LLM (`gemini-4-neon`). Protocol v2.2: collision validation on, all-neighbour
gating, floor clamp, shortlist policy v2, prompt labels v2 (FRAGILE at fragility > 0.7, value
shown), common final evaluation in the V-HACD simulation (`SEMPACK_SIM_GEOM=vhacd`).

**This is a pilot. With 3 seeds per cell no difference below is statistically established.** I
report signs (`n+ / n= / n−` over pairs) and means, not tests.

Files:
- `pilot_results.csv`: one row per episode.
- `pilot_paired.csv`: CTX_LLM − CTX_DET for each dataset × seed × level.
- `pilot_decisions.csv`: one row per contextual-selector decision.
- `pilot_aggregates.json`
- `candidate_diagnostics.jsonl`: one row per object step.
- `pilot_raw/`: the raw records.

All of them are produced by `audit/phase2/build_pilot_tables.py` from the raw records; no metric
is recomputed in the analysis.

## 1. Validity of the LLM episodes

- **Credit outage.** Gemini prepayment credits ran out in the middle of OPA seed 0
  META_L4_CTX_LLM (HTTP 402 `RESOURCE_EXHAUSTED`).
  - That episode had 7 of 18 decisions made by the fallback.
  - OPA seed 1 META_L3_CTX_LLM and META_L4_CTX_LLM ran entirely on the fallback.
  - These 3 records are **excluded**. They are kept unchanged in
    `pilot_raw/opa_INVALID_credit_exhausted_excluded.jsonl` for transparency.
  - After the credits were topped up, the 3 episodes were rerun live, together with the 3 OPA
    seed-2 LLM episodes that had not started.
  - The deterministic episodes are unaffected: they never call the API.
- **Final state.**
  - 18/18 LLM episodes are valid.
  - 323 LLM selector decisions, **0 fallbacks** and 0 silent fallbacks. An invalid or missing ID
    would have triggered the logged fallback, so there were none.
  - Each record has `llm_mode = live`. Each decision logs the prompt version (`contextual_v1`),
    prompt SHA-256, model, latency and tokens.
- **Identical shortlists.**
  - CTX_DET and CTX_LLM receive identical shortlists and identical structured records. Unit
    tests: `tests/test_selectors_phase2.py`.
  - Every LLM decision also logs the shadow choice of the contextual DET on the same records
    (`det_choice`, `det_step`).
  - The trajectories diverge after the first disagreement, so later steps are not paired at the
    decision level.

## 2. Paired comparison: CTX_LLM − CTX_DET

Planned metrics are taken at the planner's end of episode. Settled metrics come from the common
final simulation, where escaped objects count as failures.

- `Y_safe = N_compatible / n_input`; settled `Y_safe` uses retained objects only.
- `SCS_all = N_compatible / N_packed`.

Means of the pair differences, with signs over the pairs. Signs are given as `n+/n=/n−`, where
`+` means CTX_LLM is higher than CTX_DET.

| level | pairs | packed | SCS_all planned | Y_safe planned | SCS_all settled | Y_safe settled | retained mesh util | Stab | escaped |
|---|---|---|---|---|---|---|---|---|---|
| L3 | 6 | +1.67 (5/1/0) | −6.12 (2/0/4) | +0.56 (3/0/3) | −1.68 (2/0/4) | +1.67 (3/1/2) | −1.13 (4/0/2) | −6.51 (3/0/3) | +0.17 (2/3/1) |
| L4 | 6 | 0.00 (1/3/2) | +4.76 (4/1/1) | +3.33 (3/2/1) | +5.32 (4/0/2) | +1.11 (3/2/1) | **−9.04 (0/0/6)** | +0.55 (3/1/2) | +0.50 (4/1/1) |
| REF5 | 6 | +1.00 (4/0/2) | **+13.90 (5/0/1)** | **+11.67 (5/0/1)** | +8.14 (4/0/2) | +7.22 (4/2/0) | −1.34 (3/0/3) | −3.25 (2/0/4) | −0.33 (1/3/2) |
| all | 18 | +0.89 (10/4/4) | +4.18 (11/1/6) | +5.19 (11/2/5) | +3.93 (10/0/8) | +3.33 (10/5/3) | −3.83 (7/0/11) | −3.07 (8/1/9) | +0.11 (7/7/4) |

Per dataset (`pilot_aggregates.json` → `paired_mean_diff`):

- **REF5 (LLM selecting among IR-BPP's top candidates).**
  - This is the most consistent effect: Kitchen SCS_all +20.6 (3/0/0), Y_safe +14.4 (3/0/0);
    OPA SCS_all +7.2, Y_safe +8.9 (2/0/1 each).
  - The cause: the contextual DET ties on all keys for 47/66 (Kitchen) and 21/61 (OPA) REF5
    decisions. In those cases it falls back to IR-BPP's own order. The LLM breaks those ties
    using the neighbourhood information (see §3).
- **L4.**
  - Safety is higher in 4/6 pairs: planned SCS_all +4.8, settled +5.3.
  - Retained mesh utilization is lower in **all 6 pairs**, by 9 pp on average.
  - In L4 the LLM trades space for safety.
- **L3.**
  - Mixed. The LLM packs more objects (5/1/0) but has lower planned SCS_all in all 3 OPA pairs
    (−17.1 on average). OPA Y_safe is −4.4, settled Y_safe +4.4.
  - The extra packed objects explain part of this. SCS_all has N_packed as its denominator, so
    every extra object placed next to an incompatible neighbour lowers it. Y_safe has a fixed
    denominator.
- **Stab.** Lower on average (−3.1, 8/1/9). Stab is chaotically sensitive in PyBullet: one moved
  object can change it by 5–7 pp (§5). I don't read the sign at n = 3.

## 3. Decision-level agreement with the shadow contextual DET

| dataset / config | LLM decisions | agree with DET | DET decisive (not tied) | agree when decisive | DET tied on all keys (order) | agree when tied |
|---|---|---|---|---|---|---|
| Kitchen META_L3 | 51 | 41 | 43 | 34 | 8 | 7 |
| Kitchen META_L4 | 40 | 24 | 22 | 17 | 18 | 7 |
| Kitchen REF5 | 65 | 49 | 25 | 20 | 40 | 29 |
| OPA META_L3 | 56 | 45 | 52 | 42 | 4 | 3 |
| OPA META_L4 | 50 | 33 | 38 | 25 | 12 | 8 |
| OPA REF5 | 61 | 49 | 37 | 32 | 24 | 17 |
| **all** | **323** | **241 (75 %)** | **217** | **170 (78 %)** | **106** | **71 (67 %)** |

Disagreements by the key on which DET decided:

| DET deciding key | agree / disagree |
|---|---|
| hazard_events | 27 / 2 |
| support_area | 52 / 7 |
| lateral | 64 / 27 |
| top_height | 27 / 11 |
| order (all tied) | 71 / 35 |

- **Hazard events.** The LLM almost never picks a candidate with more hazard events than DET's
  choice: 2 of 29 cases.
  - Kitchen s0 L3, `progresso_new_england_clam_chowder`: it chose full centred support over
    "no detected support".
  - OPA s0 L3, `Screwdriver_5cef5d36`: it chose support area 0.62 and 3 lateral supports, with a
    10 cm lower top.
  - Both reasons cite support and stability explicitly (`pilot_decisions.csv`).
- **Lexicographic order.** Most disagreements are on the lateral-support and top-height keys
  and on ties. There the LLM weighs criteria that DET orders strictly lexicographically.

## 4. Controls (means over 3 seeds; per-episode values in `pilot_results.csv`)

| dataset | config | packed / 30 | Y_safe planned | SCS_all planned | Y_safe settled | escaped | retained mesh util | Stab |
|---|---|---|---|---|---|---|---|---|
| Kitchen | DBLF_L0 | 21.7 | 27.8 | 38.7 | 28.9 | 2.7 | 40.3 | 86.1 |
| Kitchen | DBLF_L0_ORIENT | 22.0 | 18.9 | 25.1 | 24.4 | 3.0 | 39.8 | 78.6 |
| Kitchen | DBLF_L1 | 19.0 | 44.4 | 69.9 | 32.2 | 1.0 | 35.5 | 84.3 |
| Kitchen | META_L3_CTX_DET | 19.3 | 43.3 | 66.8 | 33.3 | 1.3 | 37.7 | 74.0 |
| Kitchen | META_L3_CTX_LLM | 20.3 | 48.9 | 71.7 | 32.2 | 1.3 | 37.4 | 70.8 |
| Kitchen | META_L4_CTX_DET | 19.0 | 48.9 | 76.7 | 37.8 | 2.0 | 39.7 | 64.4 |
| Kitchen | META_L4_CTX_LLM | 18.7 | 52.2 | 83.4 | 38.9 | 2.3 | 29.5 | 62.7 |
| Kitchen | REF5 | 24.7 | 30.0 | 36.5 | 22.2 | 6.7 | 40.3 | 49.6 |
| Kitchen | REF5_L1 | 22.7 | 47.8 | 62.9 | 28.9 | 5.0 | 39.1 | 38.1 |
| Kitchen | REF5_CTX_DET | 21.3 | 32.2 | 44.6 | 26.7 | 4.7 | 36.1 | 47.7 |
| Kitchen | REF5_CTX_LLM | 21.3 | 46.7 | 65.2 | 32.2 | 4.0 | 37.1 | 42.8 |
| OPA | DBLF_L0 | 18.0 | 38.9 | 63.8 | 35.6 | 2.0 | 37.2 | 51.7 |
| OPA | DBLF_L0_ORIENT | 17.7 | 33.3 | 57.2 | 28.9 | 1.0 | 40.1 | 72.3 |
| OPA | DBLF_L1 | 18.7 | 45.6 | 74.8 | 44.4 | 1.0 | 39.0 | 68.6 |
| OPA | META_L3_CTX_DET | 18.3 | 50.0 | 83.3 | 38.9 | 0.3 | 40.4 | 68.5 |
| OPA | META_L3_CTX_LLM | 20.7 | 45.6 | 66.2 | 43.3 | 0.7 | 38.6 | 58.7 |
| OPA | META_L4_CTX_DET | 19.0 | 52.2 | 83.0 | 46.7 | 0.3 | 41.6 | 63.1 |
| OPA | META_L4_CTX_LLM | 19.3 | 55.6 | 85.8 | 47.8 | 1.0 | 33.8 | 65.9 |
| OPA | REF5 | 15.3 | 32.2 | 61.1 | 32.2 | 0.3 | 20.0 | 19.9 |
| OPA | REF5_L1 | 16.0 | 34.4 | 64.1 | 37.8 | 0.3 | 22.6 | 70.9 |
| OPA | REF5_CTX_DET | 15.3 | 34.4 | 68.1 | 31.1 | 0.3 | 25.8 | 63.5 |
| OPA | REF5_CTX_LLM | 17.3 | 43.3 | 75.3 | 40.0 | 0.3 | 22.1 | 61.9 |

Observations, all descriptive:

- **The L1 gate** (hard veto of unsafe candidates) gives the largest single safety gain:
  - Kitchen DBLF_L0 → DBLF_L1: Y_safe 27.8 → 44.4. OPA: 38.9 → 45.6.
  - Kitchen REF5 → REF5_L1: 30.0 → 47.8.
  - It costs 2–3 packed objects per 30 in Kitchen.
- **Ranking on top of the gate.** The contextual selectors at L4 reach the highest planned Y_safe
  in both datasets (48.9–55.6). The gain over DBLF_L1 is about +4 to +10 pp, with 3 seeds.
- **Orientation search alone (DBLF_L0_ORIENT)** lowers Kitchen Y_safe (18.9 vs 27.8): more
  orientations lead to more hazardous adjacencies when nothing filters them.
- **IR-BPP (REF5) packs the most in Kitchen but loses the most in the common simulation**:
  - 20 of 74 packed objects escape in Kitchen REF5, against 3–9 for the DBLF/META planners.
  - In OPA, the 15 objects that IR-BPP leaves outside the bin by more than 5 mm already count as
    not packed (`ir_bpp_validation.md`).
- **Fragile denominators.**
  - Kitchen: 46 fragile objects in input. OPA: 34. Packed, retained, fell-in-bin and escaped
    counts per configuration are in `pilot_aggregates.json` and `pilot_results.csv`
    (`fragile_*`).
  - `fragile_support_0p2` counts fragile objects supporting more than 0.2 kg.
    - The gated DBLF/META planners keep it at 0.
    - The IR-BPP variants have nonzero counts in Kitchen even when gated: REF5_L1 7, REF5_CTX_DET
      12, REF5_CTX_LLM 6, REF5 19. Their placements are IR-BPP's end-of-episode poses, after its
      own in-loop settling, which can move objects onto fragile ones after the gate has run.
    - The ungated DBLF runs have 1–14.

## 5. Caveats that affect interpretation

1. **Only 3 seeds.** All effects above are pilot-level. The approved plan does not include the
   70-seed campaign.
2. **Stab uses the corrected simulation geometry (V-HACD, orientation applied once).**
   - It is therefore not comparable to the Stab values of the archived or manuscript runs. In
     those runs the legacy simulation applied each object's rotation twice
     (`phase2_summary.md` §3).
   - Stab is chaotically sensitive: identical placements can differ by one or two objects
     between PyBullet sessions.
3. **The geometry audit (`geometry_audit.md`) finds 3 interpenetrations > 2 mm in the 42 gated
   DBLF/META episodes.**
   - Kitchen s1 META_L3_CTX_DET: knife in ice-cream tub, 10.2 mm.
   - OPA s0 DBLF_L0: pliers and banana, 6.9 mm.
   - OPA s0 META_L4_CTX_LLM: 2.0 mm, at the tolerance.

   The first two are voxel-proxy false negatives. The episodes are kept in the pilot and flagged.
   For comparison, the Phase 1 pilot had 273 such cases in 48 episodes.
4. **The legacy `viol` / `neighviol` columns** are the archived metric definitions, kept for
   continuity only. The Phase 2 metrics (`scs_all`, `y_safe`, `events`) are the ones defined in
   `rule_metric_audit.md`.

## 6. Cost and time (live LLM)

- **Tokens**, over all 18 LLM episodes and 323 decisions:
  - input 592,334;
  - output 38,342;
  - thinking 609,788;
  - about 69k tokens per episode.
- **Latency.** Mean model latency is 14.9 s per decision (4,826 s in total).
- **Wall time per episode:**

  | | CTX_LLM | CTX_DET |
  |---|---|---|
  | Kitchen L3 | 247 s | 6 s |
  | Kitchen L4 | 266 s | 8 s |
  | OPA L3 | 856 s | 371 s |
  | OPA L4 | 804 s | 579 s |

  In OPA, collision validation dominates the deterministic time (`geometry_audit.md`).
- **Money.** No price is reported here: the run used Gemini prepaid credits and the per-token
  price was not recorded by the harness.
