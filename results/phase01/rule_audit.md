# Rule and metric audit (Tasks A and H), protocol v2 / v2.1

Code: branch `relabel-gemini-4-neon` (worktree `semantic-safe-bin-packing-relabel`).
Every statement below was checked against the implementation and, where marked "test", by a unit
test in `tests/test_rule_audit.py` (68 tests in the suite pass) or by the synthetic scenes in
`audit/rule_cases.py`. The machine-readable table of all synthetic decisions (expected-by-documentation
vs observed) is `rule_decisions.csv`; the L2 trigger cases are in `l2_trigger_cases.csv`.

Units: metres, kilograms. All geometric relations are evaluated on **axis-aligned bounding boxes
(AABB)** of the placed objects (minimum corner `xyz`, extents `aabb`), never on mesh contact.

---

## 1. Implemented rules and metrics

| # | Rule / metric | Code | Predicate (as implemented) | Distance / relation | Threshold, equality | Used in |
|---|---|---|---|---|---|---|
| R1a | Load limit | `packer.check_hard_rules` l.462 | `item.mass_kg > support.max_load_kg` → reject | support = placed box with XY overlap (strict) and `|top_support − z_item| < 0.02` | strict `>`; equal mass allowed | L1 gate (L1–L4, REF5_L1, REF5_LLM, *_DET) |
| R1b | Fragile support | l.464 | `support.fragility > 0.7 and item.mass_kg > 0.2` → reject | same support relation | both strict; 0.70 not fragile, 0.20 kg allowed | L1 gate |
| R2 | Rollable support | l.467 | rollable item on an item (not floor) with no lateral support → reject | lateral support = wall (gap < 5 mm) or neighbour (gap < 2 cm) on ±x/±y | ≥ 1 side | L1 gate |
| R3 | Sharp next to fragile / rollable | l.475 | new sharp item with a lateral neighbour that is rollable or has fragility > 0.7 → reject | lateral neighbour: overlap in the other horizontal axis, `|z − z_n| < max(h, h_n)`, face gap `< 0.02` | strict `<` 2 cm | L1 gate |
| R4 | Mirror of R3 | l.488 | new fragile (> 0.7) or rollable item with a lateral sharp neighbour → reject | as R3 | strict | L1 gate |
| C1 | Context: neighbours | `get_5side_context` l.363 | **one neighbour per side is kept (the last placed)**; bottom = support with the highest fragility | as R3; bottom as R1 | — | L1 gate, LLM prompt, DET selector |
| S1 | Legacy SCS | `metrics.evaluate_6side_semantic_score` l.184 | object unsafe if in contact with a sharp↔(fragile or rollable) partner, or heavy (> 1 kg) resting on / under a fragile partner | contact: overlap in two axes and face gap `< 0.03` on any of 6 sides | strict; fragile = tag `fragile`/`delicate`; `> 1.0` kg | metric |
| S1e | SCS of an empty packing | l.202 | returns **100** | — | — | metric |
| V1 | Stacking Viol | `metrics.evaluate_violations` l.276 | for each stacked pair: overload `mass > max_load` and fragile-support `fragility > 0.7 and mass > 0.2` counted **separately** (one pair can count twice) | support: XY overlap and `|top − z| ≤ 0.01` | **its own properties**: fragile if tag in {fragile, glass, ceramic, concave} → fragility 0.9, max_load 0.3 kg; else 0.1 / 10 kg (labelled max_load is **not** used) | metric (`viol`) |
| N1 | NeighViol | `extended.violation_breakdown` l.138 | unique pairs sharp ↔ rollable / fragile with side contact | side contact `< 0.03`, vertical overlap required (no top/bottom contact) | strict | metric (`neighviol`) |
| P1 | LLM prompt | `LLMSelector.choose` l.748 | rules: never sharp adjacent to fragile/rollable (any side); never > 1 kg on fragile; max lateral supports; base max_load check; lower height | candidate summary: lateral count, base fragility/max_load, side neighbours labelled **fragile if fragility > 0.5** (l.706) | — | L2–L4, REF5_LLM |
| D1 | Deterministic selector | `deterministic_choice` l.855 | operationalisation of P1 with the same features (Section 4) | — | — | *_DET, shadow choice logged in LLM runs |
| E1 | SCS_all (new) | `evaluation/scs_all.py` | sharp↔fragile, sharp↔rollable (6 sides, < 3 cm), heavy > 1 kg on fragile, cumulative overload > labelled max_load (load split equally over direct supports); union of unsafe objects; N/A if nothing packed | adjacency < 3 cm; support relation: XY overlap, gap < 1 cm, support placed earlier | strict | new metric |
| T1 | Test 1 sampler "heavy" | `sampling.biased_sample` l.21 | non-fragile and `mass_kg >= 0.3` | — | inclusive `>=` 0.3 kg | sampling |
| T2 | Test 2 sampler "heavy" | `sampling.biased_sample_hard` l.69 | non-fragile and `mass > 1.0`; if fewer than 10, the 10 heaviest non-fragile | — | strict | sampling |

Load estimation in the L1 gate (R1a/R1b): the **individual** mass of the new object is compared with
**each** direct support separately; the full mass is attributed to every support; loads already on a
support are not accumulated (test `CUMULATIVE_LOAD`).

## 2. Boundary tests (synthetic scenes, `rule_decisions.csv`)

| Case | L1 | Legacy SCS | Viol | SCS_all | Finding |
|---|---|---|---|---|---|
| 0.19 / 0.20 / 0.21 kg on fragile support | pass / pass / **block** | safe | 0 / 0 / 1 | safe | 0.2 kg strict |
| 0.99 / 1.00 / 1.01 kg on fragile support | block | safe / safe / **unsafe** | 2 / 2 / 2 | safe / safe / unsafe | 0.2–1.0 kg: L1 rejects, SCS does not see it; Viol counts the pair twice |
| 0.21 kg / 1.01 kg **next to** a fragile object (1 cm) | **pass** | safe | 0 | safe | the 0.2 kg rule is stacking-only (our earlier note `TEST1_vs_TEST2.md` wrongly said "next to or on") |
| support fragility 0.69 / 0.70 / 0.71 | pass / pass / block | safe | 0 / 0 / 2 | safe | 0.7 strict |
| 0.39 / 0.40 / 0.41 kg on support with max_load 0.4 | pass / pass / block | safe | 0 | safe / safe / unsafe | Viol ignores the labelled max_load (uses 10 kg for non-fragile) |
| 0.8 kg on fragile support with max_load 0.4 | block | **safe (100 %)** | 2 | unsafe | overload invisible to legacy SCS |
| sharp beside fragile, gap 1.9 / 2.0–2.9 / 3.0 cm | block / **pass** / pass | unsafe / **unsafe** / safe | — | as SCS | 2–3 cm band: allowed by L1, unsafe for SCS |
| light sharp object **on top of** a fragile object (gap 0–2.5 cm) | **pass** | unsafe | 0 | unsafe | L1 checks lateral sides only; SCS checks 6 sides |
| sharp↔rollable and sharp↔fragile, both placement orders | block | unsafe | — | unsafe | both orders covered (R3 + R4) |
| sharp object beside a fragile AND a solid object on the same side | **pass if the solid one was placed last**, block otherwise | unsafe | — | unsafe | **defect C1**: one neighbour per side |
| two 0.15 kg objects on a support with max_load 0.25 | **pass** | safe | 0 | unsafe | load is not cumulative in L1 |
| object 0.9 / 1.1 / 1.9 / 2.1 cm above a fragile support | block / block / block / pass | safe | 2 / 0 / 0 / 0 | safe | support tolerance: L1 2 cm, Viol 1 cm, SCS 3 cm |
| rollable on an item without lateral support | block | safe | 0 | safe | R2 has no metric counterpart |
| safe scene; one object with two events | pass; block with both rules listed | safe; unsafe | — | 100; 0 | `all_rule_violations` lists overlapping rules |

`check_hard_rules` passes exactly when `all_rule_violations` is empty in every case (test).

## 3. Consequences for the paper

1. **The L1 rule set is not a subset of the SCS-unsafe set, and not a superset.** L1 rejects
   stacking of 0.2–1 kg on fragile objects and labelled overloads that SCS never counts; SCS counts
   sharp contacts at 2–3 cm and vertical sharp contacts that L1 never checks. Any sentence
   implying that hard rules guarantee or are nested in SCS must be removed.
2. **The 0.2 kg rule applies to direct stacking only**, with the full object mass compared per
   support; it is not a lateral rule. Our note `TEST1_vs_TEST2.md` (Section 2) described it as
   "next to or on"; that sentence was wrong and is corrected in this audit.
3. **Viol is defined by its own fixed properties** (fragile tag → max_load 0.3 kg, else 10 kg) and a
   1 cm support tolerance, not by the labelled `max_load_kg` used by the gate; one pair can count
   twice. It should be described as "stacking events under fixed tag-based limits", or replaced by
   the event counts of SCS_all.
4. **Legacy SCS returns 100 % for an empty packing**; SCS_all returns N/A. No archived episode is
   empty, so no archived number changes.
5. **Defect C1 (one neighbour per side)**: `get_5side_context` overwrites the neighbour of a side,
   so a sharp object can be accepted next to a fragile object when a non-hazardous neighbour on the
   same side was placed later. This contradicts the stated definition ("lateral neighbours within
   2 cm"). Fixed for protocol **v2.1** behind `SEMPACK_GATE_ALL_NEIGHBOURS=1` (the rules check every
   neighbour; the LLM prompt is unchanged). Archived v1/v2 results are not modified; the phase-1
   pilot uses v2.1.
6. **Prompt/rule mismatch**: the prompt labels neighbours "fragile" at fragility > 0.5 while the
   gate and the labels use > 0.7; the prompt gives **no sharpness or rollability of the neighbours
   and no sharpness of the item itself** (only object names). The prompt's semantic rule 1 can only
   be applied by inferring sharpness from names. This bounds what any model can do with the prompt.

## 4. Deterministic selector (Task C): operationalisation of the prompt

`packer.deterministic_choice` uses only the information in the prompt:

1. exclusion: item mass > 1 kg and base fragility > 0.5 (the prompt does not define "fragile"
   numerically; 0.5 is the prompt's own label threshold). The sharp-adjacency exclusion cannot be
   evaluated from the prompt features (no sharpness given) and is not used; the shared L1 gate has
   already removed lateral sharp contacts within 2 cm;
2. maximum `lateral_supports`; 3. base check `mass <= base max_load` preferred; 4. lower height;
5. remaining ties: shortlist order (candidate A first, the order the LLM sees).
If every candidate is excluded, the common fallback is candidate A (the LLM path also falls back to
A after failed calls). A support without properties raises an error (missing data is never treated
as safe). Tests: priorities, exclusion, fallback, unknown support, identical shortlists for the LLM
and DET packers at an identical state (L3 and L4).

## 5. Task H — L2 closeness, L3/L4 de-duplication and diversity

**Scores** (`HeightmapSpace.score_all`, lower = better; X, Y grid indices of the 2 cm action grid,
posZ in m, hm' the heightmap after placement over the footprint, in m per 1 cm cell):

| Heuristic | Score | Unit of a difference of 0.05 |
|---|---|---|
| DBLF | `0.02 (X+Y) + 100 posZ` | 2.5 grid steps of X+Y, or 0.05 cm of height |
| FIRSTFIT | `X + Y` (integer) | none: differences are 0 or ≥ 1 → only **exact ties** trigger |
| HM | `0.02 (X+Y) + 100 Σ hm'` | 0.0005 m of summed cell heights → practically **exact ties** only |

**L2 trigger** (`_pack_single` l.1157): `|s1 − s2| <= 0.05 AND ||p1 − p2|| >= 0.05` on the top-2
rule-passing candidates of the **same** heuristic (positions = minimum corners, 3-D Euclidean
distance incl. height; orientation ignored). The gate collects up to 3 passing candidates but only
the top 2 are compared and sent to the LLM. Equality is inclusive in code but floating-point:
`1.05 − 1.00 > 0.05` in binary (test). With a single passing candidate no LLM is called.
The 0.05 threshold therefore has a different meaning per heuristic: for DBLF it admits candidates up
to 2 steps apart along X+Y at equal height; for FIRSTFIT and HM it only fires on exact ties
(typically two mirror positions with the same X+Y).

**L3** (`_pack_level3`): best rule-passing candidate of DBLF, FIRSTFIT, HM (in this order);
de-duplication: a candidate is dropped if its position is < 2 cm (3-D) from an already kept one
(first kept wins, i.e. DBLF > FIRSTFIT > HM; orientation ignored); the selector is called whenever
more than one candidate remains (no score or spread condition).

**L4** (`_pack_level4`): top-3 rule-passing candidates per heuristic (≤ 9); greedy de-duplication at
2 cm (3-D, orientation ignored) where a duplicate **replaces** the kept candidate if its raw score is
lower; no clustering; if the maximum pairwise distance of the remaining positions is < 5 cm the
candidate with the lowest raw score is taken without the selector, otherwise the selector chooses.
**Both the replacement and the no-selector fallback compare raw scores across heuristics**
(DBLF ≈ 0–20, FIRSTFIT 0–30, HM ≈ 10²–10³), which is not a valid common measure (HM candidates
never win; FIRSTFIT vs DBLF is arbitrary). Documented, not changed (L4 is an archived definition);
the matched META_L4_DET uses exactly the same shortlist, so the comparison L4 vs L4_DET is unaffected.

**REF5_LLM** (`ir_bpp_adapter.pack_ref5`): candidates ranked by IR-BPP Q; the first ≤ 3 that pass the
gate; de-duplication at 2 cm (first kept wins); selector if more than one remains.
**REF5_L1 takes candidate A of exactly this shortlist** (first passing by Q), so REF5_L1 is the
"always A" selector of the REF5_LLM shortlist; REF5_DET_MATCHED applies the prompt priorities to it.

## 6. Containment audit (Task E) and the planner defect fixed in v2.1

`audit/containment_audit.py` transforms every placed mesh (`v' = R v - min + xyz`, the convention
check error is at most 5e-7 m), tests it against the container (tolerance 1 mm) and tests all pairs
with FCL. Penetration depth is estimated only for watertight meshes; other pairs are reported as
"surface intersection, depth not estimated" (they include ordinary face contact). Our methods are
audited at the planned pose; REF5 records hold IR-BPP's end-of-episode simulated poses.
Files: `containment_audit.csv` (one row per event), `containment_audit_summary.json`; pilot (v2.1):
`containment_audit_pilot.csv` / `_summary.json`.

| Archived v2 (840 episodes) | objects | outside container | max outside | pairs > 5 mm depth | pairs, depth not estimated |
|---|---|---|---|---|---|
| Ours, Kitchen | 3930 | 0 | 0 | 239 | 16 |
| Ours, OPA | 4383 | 44 (all below the floor) | 2.75 cm | 22 | 4349 |
| Ours, YCB | 5507 | 14 (below the floor) | 0.41 cm | 3 | 3942 |
| REF5 (all three), settled | 4026 | 847 | 4.6 m (fell through the floor) | 96 | 1007 |

Cause of the below-floor placements: the bottom height map is sampled by rays on a 1 cm grid; when
every ray hits the underside above the object's lowest point, `posZ = max((region - hmB)·mB)` is
negative. Test `test_floor_clamp` reproduces it (-5 mm) and the v2.1 fix (`SEMPACK_FLOOR_CLAMP=1`,
posZ >= 0). **In the v2.1 pilot, our methods have 0 objects outside the container** (REF5: 1-21 objects
per configuration, up to 15 cm, all in IR-BPP's own simulation).
Interpenetration in Kitchen (watertight meshes, our methods): 1240 intersecting pairs in 220 episodes,
239 of them (19 %) deeper than 5 mm and 94 deeper than 10 mm. This comes from the 1 cm height-map
planner and is shared by all of our variants; for OPA/YCB (mostly non-watertight meshes) depth cannot
be estimated and the counts include plain face contact.
Utilisation: mesh-volume utilisation is the main compactness metric; AABB utilisation is reported
unclipped (`uti_aabb_unclipped`) and exceeds 100 % for REF5 because settled, tilted AABBs overlap.

## 7. Preprocessing and annotation agreement (Task F)

`preprocessing_manifest.csv` (563 objects; original/final size, scale, rescaled, shrunk-to-fit,
masses, label source, correction, allowed rotations, fit in the empty container before/after,
final mesh hash); summary `annotation_agreement.json`.

| Pool | objects | rescaled to class size | shrunk to fit | not fitting (allowed rot.) before → after | 0.5 < fragility <= 0.7 |
|---|---|---|---|---|---|
| Kitchen | 120 (+3 YCB tools) | 0 | 0 | 1 → 1 | 0 |
| OPA | 342 | 143 | 36 | 115 → 11 | 40 |
| YCB | 98 | 5 | 2 | 6 → 0 | 5 |

No object is both rescaled and shrunk. Tags and properties agree everywhere (no `fragile` tag with
fragility <= 0.7 and no fragility > 0.7 without the tag), so Viol's tag set and the gate's threshold
select the same fragile objects; they differ only in the load limits (Section 3.3). The 40 OPA objects
with 0.5 < fragility <= 0.7 are shown as "fragile" in the prompt but are not fragile for the gate or
the metrics (the DET selector's exclusion step uses 0.5, matching the prompt).
Naming: the hard Kitchen scenario is **IR-BPP-Kitchen-Hard+YCB** (120 IR-BPP kitchen objects plus the
YCB knife, fork and scissors, `rec["dataset_variant"]`). The OPA pool is **342 meshes** after our
loading and filtering; it must not be described as all 1,032 objects of OPA-Pack.
Container: 0.32 x 0.32 x **0.20 m** in all our runs (the IR-BPP Kitchen folder name says 30 cm; IR-BPP
itself uses 0.30 m height).

## 8. The INVALID episode

Archived `hard / OPA / FIRSTFIT_L2 / seed 4` had 5 failed API attempts on its single selector call
and fell back to candidate A. Predeclared policy: rerun once with identical inputs (same batch ids,
v2 settings, no v2.1 flags), keep the original record. Rerun (`invalid_rerun/`): 1 call, 0 fallbacks,
identical batch, **same outcome** (20 packed, SCS 60.0). The archived numbers are unaffected.

## 9. Task D (filter sensitivity)

Not run. The audit found no physically validated alternative threshold: `max_load_kg` and fragility
are LLM estimates per class, and no load test exists. Raising the 0.2 kg limit (e.g. to 1 kg) would be
an arbitrary change. The gate is kept and its limits are reported as a limitation (Section 3).
