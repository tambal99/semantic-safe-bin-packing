# Implementation status for the submission (2026-12-14)

**Decision: deadline fallback.** The remaining collision correction cannot be completed and
validated today: it needs a fix of the proxy false negatives, the missing GREY_LO/GREY_HI
calibration and a matched rerun of all 66 episodes. The manuscript therefore reports the existing
66-episode Stage B pilot as an **exploratory, limited evaluation**. This choice is subject to the
co-authors' agreement. No new benchmark was started, and no result was rerun or replaced.

## Code identity

| item | value |
|---|---|
| Repository | `semantic-safe-bin-packing-relabel`, branch `phase2` (local) |
| Code that produced the Stage B episodes | `ec7c8d5` (working tree at run time; afterwards only a comment changed in `packer.py`) |
| Stage B results | `3f2c9fd` |
| Submission fixes (aggregation bug, regression test, simulation validation) | `008bdb6` |
| This status, manifest, prompts | the commit that adds this file |
| Public repository | `github.com/tambal99/semantic-safe-bin-packing`. `main` is at `4d62a5f` and does **not** yet contain Phase 1/2: nothing has been pushed (see §4) |
| IR-BPP | upstream commit `0951c4c`; pretrained checkpoints `kitchen_*` (Kitchen) and `general_*` (OPA); hashes in `data_manifest.csv` |
| LLM | `gemini-4-neon` (live), prompt `contextual_v1`, API-default sampling, up to 5 attempts, predeclared fallback to contextual DET |

Flags for every Stage B episode (`selector_config.json`):

```
SEMPACK_PROTOCOL=v2  SEMPACK_GATE_ALL_NEIGHBOURS=1  SEMPACK_FLOOR_CLAMP=1  SEMPACK_COLLISION=1
SEMPACK_SHORTLIST=v2 SEMPACK_PROMPT_LABELS=v2       SEMPACK_SIM_GEOM=vhacd SEMPACK_DIAG=1
defaults: SEMPACK_COLLISION_TOL=0.002 SEMPACK_COLLISION_GREY_LO=0.0 SEMPACK_COLLISION_GREY_HI=0.008 SEMPACK_CONTAINER_H=0.20
```

## Status of each correction

| correction | status | evidence |
|---|---|---|
| Oversized-footprint acceptance (footprint truncated without changing the mesh) | **completed, tested** | orientations exceeding the horizontal extents are invalidated; exact containment audit of all DBLF/META planned poses in Phase 1 and Stage B: **0** containment failures (`geometry_audit.csv`) |
| Annotation isolation, Gemini 4 Neon class labels and corrections, rescaling, mass clipping (data v2) | **completed** (Phase 0/1, tag `phase1-v2.1`) | `data/annotations_v2/*`, `results/phase01/preprocessing_manifest.csv`, hashes in `data_manifest.csv` |
| All-side-neighbour gate (one recorded neighbour per side → all neighbours) | **completed, tested** | `SEMPACK_GATE_ALL_NEIGHBOURS=1`; `tests/test_rule_audit.py` |
| Floor clamp (planned poses below the floor, up to 2.75 cm in archived OPA runs) | **completed, tested** | `SEMPACK_FLOOR_CLAMP=1`; `test_floor_clamp`; 0 cases in the pilots |
| Numerical collision validation of every candidate (voxel proxy + exact GWN in a grey zone, TOL 2 mm) | **completed, tested, with a known residual defect** | before: 273 confirmed > 2 mm in 48 episodes; Stage B: 3 in 42 (`geometry_audit.md`) |
| Proxy false negatives (`GREY_LO = 0` lets a proxy depth of 0 through) | **outstanding** | knife/tub 10.18 mm (hollow proxy, 54 % of the mesh volume); pliers/banana 6.94 mm (proxy depth 0); orange/paint brush about 2 mm (at the tolerance). 5 of 94 watertight proxies are below 80 % of the mesh volume. A fix is proposed in `geometry_audit.md` §4, not applied |
| GREY_LO/GREY_HI calibration (`validate_proxy.py`) | **not run** | declared defaults were used |
| Rank-major shortlist merge, orientation-aware deduplication, fixed-order fallback (L3/L4 v2) | **completed, tested** | `SEMPACK_SHORTLIST=v2`; `tests/test_selectors_phase2.py` |
| Contextual candidate records; matched contextual DET and LLM selectors | **completed, tested** | identical records and shortlists for DET and LLM (`test_selectors_phase2.py`) |
| Selection LLM changed to Gemini 4 Neon | **completed** | 18 live episodes, 323 decisions, 0 fallbacks |
| Legacy double rotation in the physics evaluation | **completed, tested** | hull/vhacd paths apply the orientation once; `tests/test_sim_orientation.py` (non-identity rotation; legacy fails as expected) |
| Common final simulation with V-HACD proxies | **completed, with a known limitation** | initial proxy overlaps > 2 mm in all 66 episodes, max 20.4 mm (`simulation_validation.md`) |
| `init_pen_pairs` aggregation (constant 3) | **fixed** (`008bdb6`) | values equal the supervisors' audited CSV for all 66 episodes |
| SCS_all, safe yield, retained mesh utilisation, fragile fall/escape accounting | **completed, tested** | `tests/test_metrics_phase2.py`; `rule_metric_audit.md` |
| `solid_proxies.csv` (per-object proxy table) | **not produced** | its build ran out of memory; the 5/94 figure comes from the audit |

Tests: **106 passed** in a clean environment (`reproduction.md`).

## Evidence actually reported in the revised manuscript

- Stage B pilot: 2 scenarios (Kitchen-Hard+YCB, OPA-standard), seeds 0–2, 30 input objects, 32 × 32 × 20 cm bin.
- 11 configurations per scenario, 66 episodes in total; all 18 LLM episodes live with no fallback.
- Levels covered: L0, L1, L3 and L4, with a DBLF orientation-only control and four IR-BPP configurations. **L2 was not rerun.**
- Raw records: `pilot_raw/*.jsonl` (excluded invalid episodes are kept separately and documented).
- Tables: `pilot_results.csv`, `pilot_aggregates.json`, `pilot_paired.csv`, `pilot_decisions.csv`.
- Prompts: `prompts/contextual_v1_template.txt` and `prompts/contextual_v1_examples.md` (verbatim recorded calls).
- Runtime: `timing.objects[].total_s` in the raw records (object-step time, including skips).
- Manifest: `data_manifest.csv` (SHA-256 of the raw files, tables, annotations, prompts and checkpoints).

## What remains before the claims can be stronger

1. Fix the proxy false negatives and run the calibration.
2. Rerun all configurations on matched seeds from one frozen commit, then re-audit.
3. Replace or shrink the V-HACD proxies (or attribute the initial overlaps per pair) before
   using settled outcomes as physical-stability evidence.
4. **Public release.** Pushing `phase2` (or a release tag) to the public repository is needed
   before the Code Availability statement is true for Phase 2. It has not been done and needs the
   authors' approval. The git history was scanned: it contains no API keys. The exposed keys
   should still be revoked.
