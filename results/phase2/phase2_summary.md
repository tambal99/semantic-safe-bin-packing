# Phase 2: summary

Branch `phase2`; baseline `phase1-v2.1` (`07b5413`). Decisions applied as approved:
- Option B, v2.1 baseline;
- no 70-seed campaign;
- the 0.2 kg veto kept;
- `gemini-4-neon` kept.

Commits and the exact commands are in `reproduction.md`.

## 1. Deliverables

| item | file(s) | status |
|---|---|---|
| Geometry audit, classes, rejection counts, overhead, examples | `geometry_audit.md`, `geometry_audit.csv`, `geometry_audit_summary.json`, `geometry_examples/`, `audit_raw/geometry_*` | done; residual defect found (§2.1) |
| IR-BPP validation | `ir_bpp_validation.md`, `audit_raw/irbpp_*`, `diag30_raw/`, `logs/` | done, including a 30 cm diagnostic |
| Rule / metric audit and tests | `rule_metric_audit.md`; `tests/test_metrics_phase2.py`, `tests/test_selectors_phase2.py` | done |
| Selector policy and code | `selector_config.json`; `src/semantic_packing/packing/{packer,context}.py` | done |
| Candidate diagnostics | `candidate_diagnostics.jsonl` (one row per object step, all 66 episodes) | done |
| Pilot results and raw data | `pilot_results.csv`, `pilot_paired.csv`, `pilot_decisions.csv`, `pilot_aggregates.json`, `pilot_raw/` | done, 66/66 valid episodes |
| Pilot analysis | `pilot_analysis.md` | done |
| Reproduction | `reproduction.md` | done |
| Simulation-geometry re-evaluation of the Phase 1 pilot | `sim_geometry_reeval_phase1_pilot.csv` | done (§3) |

Tests: 101 passed (`reproduction.md` explains the flag setting).

## 2. Main findings

### 2.1 Geometry (Priority 1, Task 3.1)

- **Collision validation works, with a residual defect.**
  - Before (Phase 1 pilot, no validation): 273 confirmed interpenetrations > 2 mm in 48 DBLF/META
    episodes. Every episode had at least one; the maximum was 47.7 mm.
  - After (Stage B): 3 in 42 episodes, one of them exactly at the tolerance.
- **Validation is busy.** It rejects 22–35 % of the candidates in Kitchen and 54–69 % in OPA.
- **Validation is costly in OPA.** It takes up to 94 % of the deterministic step time, about
  9 minutes per L4 episode.
- **The residual defect: voxel-proxy false negatives.**
  - The exact check runs only when the proxy depth is above 0 (`GREY_LO = 0`).
  - One watertight tub has a hollow proxy: 54 % of its mesh volume, because its voxel shell leaks.
    5 of 94 watertight meshes are below 80 %.
  - A fix is proposed in `geometry_audit.md` §4. It was **not** applied to the pilot.
- **Calibration not run.** The planned GREY_LO/GREY_HI calibration (`validate_proxy.py`) was
  **not run** before the pilot. The declared defaults were used.

### 2.2 IR-BPP (Priority 1, Task 3.2)

- **Runtime environment.** It is logged per record. It differs from the policy's training setup
  in wall height: 0.20 m against 0.30 m.
- **IR-BPP's own success flag** almost never fires: 1 in 522 attempts. The losses show up later.
  - **Kitchen:** 12–20 of about 65–75 packed objects per cell escape in the common simulation.
  - **OPA:** 9–18 objects per cell are already outside the walls (by up to 15 cm) at IR-BPP's end
    of episode.
- **30 cm diagnostic.**
  - It recovers most of the unplaced Kitchen objects: 88/90 attempted.
  - It does **not** reduce the OPA out-of-bin objects: 21 against 18. The 0.20 m container
    therefore does not explain IR-BPP's OPA results.
- **Tunnelling check** (exact audit of the end-of-episode poses):
  - Interpenetrations are ≤ 8 mm in Kitchen and ≤ 13 mm in OPA.
  - No object passes through another. There is no evidence of tunnelling.

### 2.3 Rules and metrics (Priority 2)

`rule_metric_audit.md` covers:
- the prompt FRAGILE label now matches the rules (> 0.7) and shows the value (flag
  `SEMPACK_PROMPT_LABELS=v2`);
- the L1 gate and SCS_all are documented as different definitions;
- SCS_all at settled poses uses spatial supports;
- `Y_safe = N_compatible / n_input` with explicit denominators, including fragile objects;
- synthetic tests.

### 2.4 Selectors (Priorities 3–4)

- **Shortlist policy v2** (`selector_config.json`):
  - rank-based merge across heuristics, with no raw-score comparison;
  - orientation-aware 2 cm de-duplication;
  - fixed-order fallback;
  - provenance logged per candidate.
  - L2 is kept as historical.
- **Contextual selectors.**
  - Contextual DET and the contextual LLM receive the same structured records and identical
    shortlists (tested).
  - The LLM prompt is versioned (`contextual_v1`) and hashed.
  - A shadow DET choice is logged at every LLM decision.

### 2.5 Pilot (Priority 5, Stage B)

66 episodes: 2 datasets × 3 seeds × 11 configurations; 18 LLM episodes, 323 decisions, 0
fallbacks. Details are in `pilot_analysis.md`. Descriptively, with 3 seeds, as a pilot:

- **REF5 (LLM choosing among IR-BPP's candidates).**
  - CTX_LLM is safer than CTX_DET: planned SCS_all +13.9 pp, Y_safe +11.7 pp, 5 of 6 pairs.
  - Contextual DET ties on most REF5 decisions, and the LLM breaks those ties with neighbourhood
    information.
- **L4.**
  - Safer in 4 of 6 pairs (SCS_all +4.8 pp).
  - Retained mesh utilization is lower in **all 6** pairs (−9 pp).
- **L3.** Mixed: the LLM packs more objects but has lower SCS_all in OPA.
- **Agreement with the shadow DET.** 75 % overall. The LLM almost never overrides DET on the
  hazard-event key: 2 of 29 cases, both explained by support.
- **The L1 gate** remains the largest single safety gain in both datasets.

## 3. Finding for the supervisors: double rotation in the legacy stability simulation

**This concerns the archived and manuscript Stab values. I have not edited the manuscript or any
archived result.**

- **What happens.** `evaluate_stability_detailed` (legacy path) builds each body from the mesh that
  is *already* rotated into its placed orientation. It then also passes the same rotation as
  `baseOrientation` whenever `rotation_matrix` is set, which is the case for every record. Every
  non-identity rotation is therefore applied twice, and the simulated objects are mis-oriented
  relative to the planned packing.
- **Fix.** The corrected modes (`SEMPACK_SIM_GEOM=hull` or `vhacd`) apply the orientation once.
  The legacy mode is kept bit-identical for replay.
- **Re-evaluation of the Phase 1 pilot** with identical placements
  (`sim_geometry_reeval_phase1_pilot.csv`), mean Stab:

  | dataset | recorded | legacy (re-run) | hull, once | V-HACD, once |
  |---|---|---|---|---|
  | Kitchen | 41.3 | 41.0 | 57.5 | 65.7 |
  | OPA | 19.9 | 19.1 | 51.0 | 50.1 |

- **Reproducibility of the legacy re-run.** 59/66 records reproduce their recorded Stab exactly.
  The 7 that differ are IR-BPP records and differ by 1–2 objects.
- **Effect.** The legacy evaluation understates Stab substantially: by 16–25 pp in Kitchen and
  about 31 pp in OPA. All planners are affected, but not equally, because the number of rotated
  objects differs.
- **Open point.** In the corrected modes, about 16–22 pairs per episode start with an initial
  overlap > 2 mm in the simulation geometry.
  - Convex hulls and V-HACD parts are supersets of the meshes, so some overlap is expected.
  - This has not been fully analysed.
- **Request.** The supervisors should decide whether and how the manuscript's Stab results need to
  be revisited.
- **Stage B** uses the V-HACD mode throughout, so its Stab values are not comparable to the
  archived ones.

## 4. Incidents and deviations (reported, not hidden)

1. **Gemini credit outage.** HTTP 402 hit 3 OPA LLM episodes.
   - They were quarantined unchanged (`pilot_raw/opa_INVALID_credit_exhausted_excluded.jsonl`) and
     rerun live after the top-up.
   - All 18 LLM episodes in the analysis are fully live.
2. **Proxy table not written.** `solid_proxies.csv` was not produced. The batch builder was killed
   by the memory cap, and the proxies were then built lazily by the planner.
   - The 549 proxies built are in the content-addressed cache.
   - Their statistics are summarised in `geometry_audit.md` §4.
3. **Memory.**
   - Several analysis jobs were killed by memory caps. They ran inside an isolated systemd slice, so
     the IDE was not affected.
   - The geometry audit now checkpoints every episode.
   - No experimental episode was lost or altered by these kills.
4. **Legacy metric columns.** `viol` and `neighviol` in the records keep their archived definitions,
   for continuity only.

## 5. Recommended next steps

1. Fix the proxy (fill ∪ GWN interior, volume-ratio reliability flag, exact check for unreliable
   pairs). Then run `validate_proxy.py` to calibrate GREY_LO/GREY_HI, and add the tub case as a
   regression test.
2. Decide on the Stab double-rotation issue (§3) and analyse the initial overlaps of the corrected
   simulation.
3. If a larger campaign is approved, power it for the REF5 and L4 contrasts. Those are the only
   ones with a consistent sign in this pilot.
