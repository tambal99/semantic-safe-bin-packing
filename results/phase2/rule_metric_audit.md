# Rule / metric audit (Phase 2, Priority 2)

Code: `src/semantic_packing/packing/packer.py` (`check_hard_rules`, `get_5side_context`,
`context_to_text`), `src/semantic_packing/evaluation/scs_all.py`,
`src/semantic_packing/evaluation/phase2_metrics.py`.
Tests: `tests/test_metrics_phase2.py`, `tests/test_selectors_phase2.py`, `tests/test_rule_audit.py`.

## 1. Fragility label in the selector prompt (fixed, behind a flag)

| | v1 (historical, archived L2/L3/L4) | v2 (`SEMPACK_PROMPT_LABELS=v2`, Phase 2) |
|---|---|---|
| Neighbour/support labelled FRAGILE in the prompt | fragility > 0.5 | fragility > 0.7 (= L1 rules, SCS, tags) |
| Numeric fragility shown | no (only in the base description, 1 decimal) | yes, 2 decimals, for every neighbour |
| Matched legacy DET (`DET_FRAGILE_LABEL`) | 0.5 | follows the prompt (0.7) |
| Contextual prompt (`contextual_v1`) | n/a | fragile flag > 0.7 plus the numeric value |

With v1, objects with 0.5 < fragility ≤ 0.7 were shown as FRAGILE to the LLM but treated as non-fragile
by the rules and by SCS. v1 stays the default, so that archived runs replay exactly. Test:
`test_prompt_fragile_label_threshold`.

## 2. L1 gate vs SCS_all: definitions differ

| Aspect | L1 gate (`check_hard_rules`) | SCS_all (evaluation) |
|---|---|---|
| Sharp adjacency | 4 lateral sides, gap < 2 cm, all neighbours (v2.1 gate) | 6 sides **including vertical**, gap < 3 cm |
| Heavy on fragile | new object > **0.2 kg** on a fragile support (fragility > 0.7) | object > **1 kg** on a fragile object (E3); the 0.2 kg rule is reported separately (`fragile_support_0p2`) |
| Overload | **full** mass of the new object vs each support's max_load, **not cumulative**, ignores load already carried | **cumulative** direct load, mass split equally over the n supports (m/n), vs max_load (E4) |
| Support relation | box overlap in X–Y, bottom within **2 cm** of the support top | box overlap in X–Y, bottom within **1 cm** of the support top; `order` mode: the support was placed earlier; `spatial` mode: the support's bottom is > 1 mm lower |
| Rollable without lateral support | rule (on an item, no side contact) | not an event (not validated) |
| Unknown max_load | default `ItemProperties.max_load_kg = 10 kg` (treated as known) | `None`: overload not evaluated, counted in `unknown_load_supports` |
| Pose used | planned pose at decision time | planned pose (our planners) / settled pose (REF5, common evaluation) |

Consequences:
* The L1 gate is stricter than SCS_all for heavy-on-fragile (0.2 vs 1 kg) and for multi-support
  objects (full mass vs m/n).
* The L1 gate is weaker for vertical sharp contacts (sharp on fragile or fragile on sharp is only
  blocked if the 0.2 kg rule fires), for lateral gaps of 2–3 cm, and for cumulative overload.

Measured on the Phase 1 pilot (66 episodes, `results/phase01/pilot_raw.jsonl`). These are the residual
sharp events of the gated configurations, by geometric relation:

| Configuration | vertical | lateral < 2 cm | lateral 2–3 cm |
|---|---|---|---|
| DBLF_L0 (no gate) | 34 | 14 | 6 |
| DBLF_L1 | 23 | 0 | 9 |
| META_L3 | 36 | 0 | 15 |
| META_L3_DET | 26 | 0 | 4 |
| META_L4 | 19 | 0 | 11 |
| META_L4_DET | 19 | 0 | 7 |
| REF5_L1 | 32 | 10 | 4 |
| REF5_LLM | 28 | 14 | 5 |

* For our planners the gate leaves **no** lateral event closer than 2 cm. Every residual event comes
  from the definition mismatch (vertical contact or a gap of 2–3 cm), not from a gate failure.
* REF5 shows lateral events < 2 cm under the gate because the gate acts on the planned pose, while
  the evaluation uses the poses after IR-BPP's physics (objects move after acceptance).
* No overload or heavy-on-fragile event occurs in the gated planner configurations. In REF5 they
  appear after settling (2–7 overload events per 6 episodes).

**Not changed** (to keep the manuscript's L1 definition): the gate rules. The differences are
documented here and the selectors receive the SCS-aligned information instead. The contextual
records report 6-side neighbours within 3 cm, cumulative loads, the load split and unknown
properties (see `selector_config.json`).

## 3. SCS_all at settled poses: spatial supports (v2.2)

`evaluate_scs_all(..., support_mode="order"|"spatial")`:
* `order` (legacy v2.1, kept for planned poses of the sequential planners): b supports a only if
  b was placed earlier.
* `spatial` (settled/simulated poses): b supports a if a rests on b and b's bottom is more than
  1 mm lower. Bottoms within 1 mm form an ambiguous pair, which is not a support and is counted in
  `ambiguous_support_pairs`. An object that fell can therefore become a support for an object placed
  earlier, which placement order cannot represent.

Stage used for each family (`phase2_metrics.evaluate_phase2`):
* primary: our planners = planned poses (order); REF5 = IR-BPP end of episode (spatial, escaped
  objects excluded and counted as failures);
* common: all families at the poses after the common simulation (spatial, retained objects only).

## 4. Safe yield and denominators

* `Y_safe = N_compatible / n_input`, where `n_input` is the input batch size (30), not the number
  packed. Unpacked objects and objects that escaped count as not safe. Computed per episode.
* `y_safe_retained`: compatible objects among those retained in the container after the common
  simulation (settled hull inside the container ± 5 mm), divided by n_input.
* Fragile objects are reported with explicit denominators: `n_input`, `n_packed`, `n_retained`,
  `n_fell_in_bin`, `n_escaped`, `fall_rate_packed = (fell_in_bin + escaped) / n_packed`.
* Also reported: events per packed object, out-of-bin failures, wall time and LLM cost.

## 5. Synthetic tests (all passing)

`tests/test_metrics_phase2.py`: heavy threshold equality (1 kg exactly is not heavy), overload at
equality allowed and cumulative overload detected, load split over two supports, multiple hazardous
neighbours and vertical vs lateral contact, empty packing (SCS N/A, yield 0), a fallen object becomes
a support only in spatial mode, equal bottoms are ambiguous, yield counts the input batch and unpacked
objects, an escaped object is neither retained nor compatible, an IR-BPP end-stage escape is a failure.

`tests/test_selectors_phase2.py`: identical ordered shortlists and identical records for ctx LLM and
ctx DET (L3, L4); an invalid LLM ID falls back to contextual DET; the record lists every neighbour on a
side; support loads, negative margin and unknown capacity (unknown counted as a hazard, not as safe);
contextual DET priority order; prompt label threshold.
