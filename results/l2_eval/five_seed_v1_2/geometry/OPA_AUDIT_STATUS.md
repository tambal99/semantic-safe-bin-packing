# OPA geometry audit status (21 Dec 2026, 10:25)
Same independent audit as Stage B (tolerance 2 mm); IR-BPP episodes are not collision-checked by design.

| Set | Audited | Containment failures | Confirmed interpenetrations | Ambiguous (open meshes) |
|---|---|---|---|---|
| Unaffected OPA planner episodes (`unaffected_checkpoints/`) | 18 of 26 | 0 | 4 pairs in 2 episodes: HM-L0 seed 3 (max 5.93 mm), FirstFit-L0 seed 0 (2.42 mm) | 10 |
| Rerun v1.2 OPA planner episodes (`v1_2_geometry_opa_partial_episodes.jsonl`) | 18 of 35 | 0 | 1 pair: DBLF-L2 seed 0 (5.95 mm; the same pair as in the first delivery) | 2 |

Remaining: 17 rerun episodes (running) and 8 unaffected episodes (queued). Complete results will replace this file.
