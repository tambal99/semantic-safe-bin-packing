# Geometry audit: planner episodes of the ten-seed set (status 21 Dec 2026, 21:15)

Same independent mesh audit as before (`audit/phase2/geometry_audit.py`, tolerance 2 mm). 14 planner configurations
x 10 seeds x 2 scenarios = 280 episodes. IR-BPP configurations are not part of the planner collision check.

- `geometry_planner_episodes_s0_9.csv`: one row per audited episode.
  - Seeds 0–4 are taken from `../../five_seed_v1_2/geometry` (140/140).
  - Seeds 5–9 come from `geometry_s5_9_episodes.jsonl` (134/140).
- Seeds 5–9 were audited on two PCs with identical code (checked by md5).
- Some episodes were run through a wrapper that sets `solid.CP_CHUNK = 8` instead of 128. This only sets how many
  points go into one closest-point call; the result is identical and only peak memory changes.

**Not yet audited:** OPA seed 7 HM-L1, HM-L2, L3-DET, L3-LLM, L4-DET and L4-LLM.
- The seed 7 batch contains an object mesh with 4.7 million triangles. When it overlaps a neighbour, the exact
  distance computation needs more than 25 GB of memory with the default chunk, or several hours with the small chunk.
- The audit of these 6 episodes is still running on PC2.

| Scenario | Seeds | Episodes audited | Containment failures | Episodes with confirmed interpenetration (> 2 mm) | Confirmed pairs | Max (mm) | Ambiguous pairs |
|---|---|---|---|---|---|---|---|
| Kitchen | 5–9 | 70 | 0 | 1 (FirstFit-L2 s7, 2.08 mm) | 1 | 2.08 | 0 |
| Kitchen | 0–9 | 140 | 0 | 3 | 3 | 2.37 | 0 |
| OPA | 5–9 | 64 of 70 | 0 | 23 | 24 | 20.15 (DBLF-L0 s9) | 32 |
| OPA | 0–9 | 134 of 140 | 0 | 31 | 34 | 20.15 | 56 |

In OPA seeds 5–9, the same object pair often appears in several configurations of one batch: for example 5.05 mm in
five configurations of seed 5, and 8.05 mm in HM-L1 and HM-L2 of seed 8. Confirmed interpenetrations occur at every
level from L0 to L4. Per-pair rows (object ids and depths) are in the `rows` field of the checkpoint file.
