# Recorded contextual_v1 calls (verbatim from the Stage B raw records)

## OPA-Full-Stress, seed 2, META_L3_CTX_LLM, item Fork_047d421f, 2 candidates

model_version=gemini-4-neon, attempt=1, latency=5.019 s, tokens in/out/thinking=662/107/449, prompt_sha256_16=3fc29ba77aea0719, contextual DET choice=A (support_area)

### Prompt

```text
You choose ONE placement for an object in a robotic bin-packing task.
Every candidate below has already passed geometric feasibility (no collision, fully inside the bin)
and the mandatory safety rules, so any choice is admissible. Choose the candidate that gives the best
overall result for the packed bin. Relevant goals (they can conflict - weigh them using the data):
- Semantic safety: a sharp object should not touch (within 3 cm, any side including above/below)
  a fragile object (fragility > 0.7) or a rollable object; an object heavier than 1 kg should not rest
  on a fragile object; the total load on a support should stay within its estimated capacity
  (remaining_margin_kg < 0 means the estimate is exceeded).
- Physical stability: larger support area, centre well inside the support region, lateral support.
- Compactness: a lower top height leaves room for the objects that follow.
All properties are estimates, not measurements; geometric relations are approximated with bounding
boxes. A null value means unknown - do not assume it is safe.

OBJECT: {"id":"Fork_047d421f","mass_kg":0.08,"material":"metal","fragility":0.05,"fragile":false,"sharp":true,"rollable":false,"load_capacity_kg_estimate":15.0,"admissible_rotations":8}

CANDIDATES: {"A":{"source":"DBLF","rank":1,"rot_id":1,"pose_min_corner_m":[0.24,0.24,0.0],"bottom_z_m":0.0,"top_z_m":0.109,"packing_max_height_after_m":0.175,"neighbours":[],"lateral_supports":{"count":0,"sides":{}},"support":{"type":"floor","supports":[],"support_area_ratio":1.0,"centre_margin_m":0.032},"approximations":"box-based contacts; centre of mass = box centre; equal load sharing"},"B":{"source":"FIRSTFIT","rank":1,"rot_id":1,"pose_min_corner_m":[0.22,0.0,0.015],"bottom_z_m":0.015,"top_z_m":0.124,"packing_max_height_after_m":0.175,"neighbours":[],"lateral_supports":{"count":1,"sides":{"-y":{"by":"wall","gap_m":0.0}}},"support":{"type":"none_detected","supports":[],"support_area_ratio":0.0,"centre_margin_m":null},"approximations":"box-based contacts; centre of mass = box centre; equal load sharing"}}

Reply ONLY with JSON: {"choice": "<candidate ID>", "reason": "<one sentence citing the data>"}
```

### Response

```json
{"choice": "A", "reason": "Candidate A rests directly on the floor with full support (support_area_ratio 1.0, centre_margin_m 0.032) and a lower top_z_m (0.109 m vs 0.124 m), whereas Candidate B has no detected support (support_area_ratio 0.0, centre_margin_m null) at bottom_z_m 0.015 m."}
```

## OPA-Full-Stress, seed 2, META_L4_CTX_LLM, item Tomato_0419bd83, 4 candidates

model_version=gemini-4-neon, attempt=1, latency=7.46 s, tokens in/out/thinking=1145/100/735, prompt_sha256_16=f3d732886932c331, contextual DET choice=A (lateral)

### Prompt

```text
You choose ONE placement for an object in a robotic bin-packing task.
Every candidate below has already passed geometric feasibility (no collision, fully inside the bin)
and the mandatory safety rules, so any choice is admissible. Choose the candidate that gives the best
overall result for the packed bin. Relevant goals (they can conflict - weigh them using the data):
- Semantic safety: a sharp object should not touch (within 3 cm, any side including above/below)
  a fragile object (fragility > 0.7) or a rollable object; an object heavier than 1 kg should not rest
  on a fragile object; the total load on a support should stay within its estimated capacity
  (remaining_margin_kg < 0 means the estimate is exceeded).
- Physical stability: larger support area, centre well inside the support region, lateral support.
- Compactness: a lower top height leaves room for the objects that follow.
All properties are estimates, not measurements; geometric relations are approximated with bounding
boxes. A null value means unknown - do not assume it is safe.

OBJECT: {"id":"Tomato_0419bd83","mass_kg":0.08,"material":"organic","fragility":0.85,"fragile":true,"sharp":false,"rollable":true,"load_capacity_kg_estimate":0.2,"admissible_rotations":4}

CANDIDATES: {"A":{"source":"DBLF","rank":1,"rot_id":3,"pose_min_corner_m":[0.0,0.0,0.0],"bottom_z_m":0.0,"top_z_m":0.085,"packing_max_height_after_m":0.175,"neighbours":[],"lateral_supports":{"count":2,"sides":{"-x":{"by":"wall","gap_m":0.0},"-y":{"by":"wall","gap_m":0.0}}},"support":{"type":"floor","supports":[],"support_area_ratio":1.0,"centre_margin_m":0.012},"approximations":"box-based contacts; centre of mass = box centre; equal load sharing"},"B":{"source":"HM","rank":1,"rot_id":3,"pose_min_corner_m":[0.0,0.02,0.0],"bottom_z_m":0.0,"top_z_m":0.085,"packing_max_height_after_m":0.175,"neighbours":[],"lateral_supports":{"count":1,"sides":{"-x":{"by":"wall","gap_m":0.0}}},"support":{"type":"floor","supports":[],"support_area_ratio":1.0,"centre_margin_m":0.012},"approximations":"box-based contacts; centre of mass = box centre; equal load sharing"},"C":{"source":"FIRSTFIT","rank":2,"rot_id":0,"pose_min_corner_m":[0.0,0.02,0.096],"bottom_z_m":0.096,"top_z_m":0.181,"packing_max_height_after_m":0.181,"neighbours":[{"relation":"above","gap_m":-0.026,"contact_area_cm2":16.2,"id":"Bowl_31cfa404","known":true,"fragility":0.85,"fragile":true,"sharp":false,"rollable":false,"material":"ceramic","max_load_kg":1.0},{"relation":"above","gap_m":-0.03,"contact_area_cm2":1.6,"id":"Pen_392270b6","known":true,"fragility":0.3,"fragile":false,"sharp":false,"rollable":false,"material":"plastic","max_load_kg":2.0}],"lateral_supports":{"count":1,"sides":{"-x":{"by":"wall","gap_m":0.0}}},"support":{"type":"none_detected","supports":[],"support_area_ratio":0.0,"centre_margin_m":null},"approximations":"box-based contacts; centre of mass = box centre; equal load sharing"},"D":{"source":"HM","rank":2,"rot_id":3,"pose_min_corner_m":[0.0,0.04,0.0],"bottom_z_m":0.0,"top_z_m":0.085,"packing_max_height_after_m":0.175,"neighbours":[],"lateral_supports":{"count":1,"sides":{"-x":{"by":"wall","gap_m":0.0}}},"support":{"type":"floor","supports":[],"support_area_ratio":1.0,"centre_margin_m":0.012},"approximations":"box-based contacts; centre of mass = box centre; equal load sharing"}}

Reply ONLY with JSON: {"choice": "<candidate ID>", "reason": "<one sentence citing the data>"}
```

### Response

```json
{"choice": "A", "reason": "Candidate A provides full floor support (support_area_ratio 1.0, centre_margin_m 0.012), the lowest height (top_z_m 0.085, packing_max_height_after_m 0.175), no neighbouring hazards, and the most lateral stability with 2 wall supports (-x and -y) for this rollable, fragile tomato."}
```

