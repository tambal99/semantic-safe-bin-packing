# Geometry audit: all 140 planner episodes of the five-seed v1.2 set

Same independent mesh audit as Stage B (`audit/phase2/geometry_audit.py`, tolerance 2 mm, classes as in
`results/phase2/geometry_audit.md`). 14 planner configurations x 5 seeds x 2 scenarios = 140 episodes.
IR-BPP configurations (REF5*) are not part of the planner collision check.

- `geometry_140_planner_episodes.csv`: one row per episode, with the checkpoint it comes from.
- `geometry_140_by_config.csv`: totals per scenario and configuration.
- `checkpoints/`: per-episode checkpoints.
  - The 7 configurations affected by the selector fix come only from the v1.2 rerun audits
    (`v1_2_geometry_kitchen_episodes.jsonl`, `v1_2_geometry_opa_all_episodes.jsonl`).
  - The 7 unaffected configurations come from the first five-seed audit, the existing OPA checkpoints,
    Stage B (`results/phase2/audit_raw/geometry_opa_part_dm`), and two audits run on 21 Dec 2026 for the
    episodes that had no per-episode checkpoint (8 OPA episodes, and 9 Kitchen Stage B DBLF L0/ORIENT/L1
    episodes of seeds 0-2, for which only the per-configuration Stage B summary existed).
  - Coverage: 140 of 140, 0 missing.

| Scenario | Episodes | Containment failures | Episodes with confirmed interpenetration (> 2 mm) | Confirmed pairs | Ambiguous pairs (open meshes) |
|---|---|---|---|---|---|
| Kitchen | 70 | 0 | 2: FirstFit-L2 s0 (2.37 mm), L4-LLM s3 (2.19 mm) | 2 | 0 |
| OPA | 70 | 0 | 8: DBLF-L0 s0 (6.94), DBLF-L2 s0 (5.95), FirstFit-L0 s0 (2.42), L4-DET s2 (5.90), ORIENT s3 (5.90), DBLF-L1 s3 (5.90), HM-L0 s3 (5.93), HM-L0 s4 (2.52) | 10 | 24 |
