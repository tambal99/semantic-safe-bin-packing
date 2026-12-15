# Phase 2: reproduction

## Commits

| what | commit |
|---|---|
| Phase 0/1 baseline (v2.1), tag `phase1-v2.1` | `533d379` |
| Phase 2 code: collision validation, contextual selectors, shortlist v2, metrics, audit scripts, tests | `b1a664f` |
| Phase 2 results: this folder | `f31309a` |
| Fixes after the pilot: `init_pen_pairs` aggregation bug, orientation regression test, simulation validation | `cb43a6e` |
| Revised-manuscript release | tag `phase2-submission` |

The Stage B episodes were run from the working tree that became `b1a664f`. After the
runs, `src/` changed only in comments and whitespace (for example, a comment in `packer.py` now states
that the GREY_LO/GREY_HI calibration was not run). No logic changed. The scripts under `audit/phase2/` only read records and meshes.

No archived record (`*.jsonl`) was modified. Local absolute paths in run metadata and logs were
replaced by `$SEMPACK_DATA`, `$SEMPACK_CACHE`, `<REPO>` and similar placeholders; the manifest
hashes refer to the files as published.

## Environment

- **Software:**
  - Python 3.11.18
  - numpy 2.4.4, scipy 1.17.1, trimesh 4.11.5, rtree 1.4.1
  - torch 2.11.0+cu128 (GWN on GPU, with automatic CPU fallback on CUDA OOM)
  - open3d 0.19.0 (decimation for the exact check)
  - pybullet 3.2.7, google-genai 1.73.1
  - Extra packages on `PYTHONPATH`: python-fcl 0.7.0.11, transforms3d 0.4.2 (IR-BPP)
- **Hardware:** an RTX 3090 shared with other processes; 31 GB RAM.
- **Memory isolation.** Jobs run inside a systemd user slice so that an OOM cannot hit the IDE.

  ```
  systemctl --user set-property --runtime sempack.slice MemoryMax=22G MemorySwapMax=0
  systemd-run --user --slice=sempack.slice --scope -q -p MemoryMax=<cap> <command>
  ```

  Caps used: planners 8–11 G, geometry audit 6–8 G.

## Flags (protocol v2.2, Stage B)

```
SEMPACK_PROTOCOL=v2 SEMPACK_DIAG=1 SEMPACK_GATE_ALL_NEIGHBOURS=1 SEMPACK_FLOOR_CLAMP=1
SEMPACK_COLLISION=1            # solid collision validation (GREY_LO=0, GREY_HI=8 mm, TOL=2 mm)
SEMPACK_SHORTLIST=v2           # rank-based merge, orientation-aware 2 cm dedup, fixed-order fallback
SEMPACK_SIM_GEOM=vhacd         # common final simulation: V-HACD parts, orientation applied once
SEMPACK_PROMPT_LABELS=v2       # FRAGILE at fragility > 0.7 with numeric value
SEMPACK_DATA=<data root>  SEMPACK_CACHE=<cache root>  EGL_PLATFORM=surfaceless OMP_NUM_THREADS=2
IRBPP_ROOT=third_party/IR-BPP  IRBPP_WEIGHTS=third_party/IR-BPP-weights/IR_BPP_Model   # defaults
# Kitchen-Hard+YCB:  SEMPACK_STRESS=hard SEMPACK_KITCHEN_SHARP=ycb   --dataset ir_bpp_kitchen
# OPA standard:      SEMPACK_STRESS=standard                         --dataset opa
# live LLM only:     GEMINI_API_KEY in the environment (never written to a file)
```

## Commands

```bash
# one-off caches (proxies, V-HACD parts); both are content-addressed by mesh SHA-256
python audit/phase2/build_proxies.py
python audit/phase2/build_vhacd.py 6

# Stage B (per dataset). Deterministic configs:
python experiments/run_benchmark.py --dataset <ds> --seeds 0-2 --llm replay --out <dir> \
  --configs DBLF_L0,DBLF_L0_ORIENT,DBLF_L1,META_L3_CTX_DET,META_L4_CTX_DET,REF5,REF5_L1,REF5_CTX_DET
# LLM configs:
python experiments/run_benchmark.py --dataset <ds> --seeds 0-2 --llm live --llm-model gemini-4-neon \
  --out <dir> --configs META_L3_CTX_LLM,META_L4_CTX_LLM,REF5_CTX_LLM
```

`run_benchmark` resumes: completed (seed, config) pairs in `<dir>` are skipped. The OPA runs were
split over three output directories (`opa_a`, `opa_b`, `opa_c`) for parallelism. They were
concatenated into `pilot_raw/opa_standard_raw.jsonl`; the three run metadata files are kept as
`pilot_raw/opa_standard_meta_{a,b,c}.json`.

**Invalid episodes.** The 3 episodes corrupted by the Gemini credit outage were moved, unchanged,
to `pilot_raw/opa_INVALID_credit_exhausted_excluded.jsonl` and rerun live after the top-up
(`pilot_analysis.md` §1).

## Analysis and audits

```bash
P=results/phase2/pilot_raw
python audit/phase2/build_pilot_tables.py results/phase2 $P/kitchen_hard_ycb_raw.jsonl $P/opa_standard_raw.jsonl
python audit/phase2/geometry_audit.py $P/kitchen_hard_ycb_raw.jsonl results/phase2/audit_raw/geometry_kitchen
python audit/phase2/geometry_audit.py $P/opa_standard_raw.jsonl     results/phase2/audit_raw/geometry_opa
python audit/phase2/geometry_audit.py results/phase01/pilot_raw.jsonl results/phase2/audit_raw/geometry_phase1_pilot
python audit/phase2/irbpp_validation.py results/phase2/audit_raw/irbpp_stageB $P/kitchen_hard_ycb_raw.jsonl $P/opa_standard_raw.jsonl
python audit/phase2/reeval_sim.py results/phase01/pilot_raw.jsonl results/phase2/sim_geometry_reeval_phase1_pilot.csv legacy,hull,vhacd
# V-HACD proxy inflation vs the planner meshes (simulation_validation.md §3):
python -I audit/phase2/vhacd_inflation.py $SEMPACK_CACHE/vhacd_v1 $SEMPACK_CACHE/relabel_meshes results/phase2/vhacd_inflation.json
# 30 cm container diagnostic for IR-BPP (deterministic):
SEMPACK_CONTAINER_H=0.30 python experiments/run_benchmark.py --dataset <ds> --configs REF5 --seeds 0-2 --llm replay --out <dir>
```

## Tests

```bash
# in a clean shell: do NOT export the protocol flags above
PYTHONPATH=src:tests python -m pytest tests -q        # 106 passed (101 + 5 in test_sim_orientation.py)
```

- The Phase 1 tests in `tests/test_rule_audit.py` compare the legacy and v2.1 behaviour by
  setting module constants themselves. They assume the default (unset) values of
  `SEMPACK_GATE_ALL_NEIGHBOURS`, `SEMPACK_FLOOR_CLAMP` and the DET priorities.
- With the Stage B flags exported, 3 of them fail (`test_one_neighbour_per_side_legacy_and_v21_fix`,
  `test_det_priorities`, `test_floor_clamp`). This is expected and not a code defect.

The Phase 2 tests are `tests/test_geometry_phase2.py`, `tests/test_metrics_phase2.py` and
`tests/test_selectors_phase2.py`.

## Determinism notes

- **Deterministic configs** reproduce exactly given the same caches and `--llm replay`.
- **Stab** (PyBullet) is chaotically sensitive to the contact state:
  - Calling `performCollisionDetection` before stepping changes trajectories (warm start). The
    penetration diagnostic therefore uses `getClosestPoints` instead.
  - With the legacy geometry, 59 of 66 Phase 1 pilot records reproduce their recorded Stab
    exactly. The 7 that differ are all IR-BPP (REF5*) records and differ by 1–2 objects each.
    The likely cause is that, in the original runs, IR-BPP's own PyBullet session ran in the same
    process before the evaluation. This was not verified further.
- **LLM episodes** are not bit-reproducible. The full prompts, prompt hashes, choices, reasons,
  latencies and token counts of every decision are in the raw records (`llm_decisions`).
