# Protocol v2: Test 1 vs Test 2

This document explains what was changed relative to the manuscript protocol, which rules apply in Test 1 and Test 2, how the two tests differ, and why each change was made. The original manuscript results were not modified.

> **Superseded.** These intermediate protocol-v2 tests are not used in the revised manuscript
> (see `results/README.md`).

- Test 1 records: `results/v2/`
- Test 2 records: `results/v2_hard/`

---

## 1. What was changed relative to the manuscript (applies to both tests)

| Parameter | Changed? | What was done |
|---|---|---|
| Container geometry | **No** | 32 × 32 × 20 cm, as in the manuscript |
| Semantic labels | **Yes** | Re-labelled per object class by gemini-4-neon, then checked by hand |
| Object dimensions | **Yes** | Wrongly scaled objects rescaled to realistic sizes; objects that cannot fit shrunk to fit |
| Masses | **Yes** | Recomputed after rescaling and clipped to the realistic range of the class |
| Packing code, L1 rules, SCS metric, configurations, seeds | **No** | Unchanged |
| LLM | Model changed | gemini-4-neon, live calls, for every LLM decision (L2–L4, REF5_LLM) |

### 1.1 Why the changes were needed

1. **Oversized objects (bug in version 1).** When an object's footprint was larger than the container, `HeightmapSpace.get_valid_positions` capped the footprint at the container size instead of rejecting the pose. The packer then "fitted" objects that protruded through the container wall by up to 27.8 cm, while evaluation still used the full-size object. The container-fit check (`ENFORCE_CONTAINER_FIT`) later fixed the packer side, but the datasets still contained objects that cannot fit at all (for example a 59.8 cm hammer or a 45 cm key).
2. **Wrong scale in the source meshes.** Many OPA meshes and some YCB meshes have unrealistic sizes: a 45 cm key, a 45 cm plastic nut, a cutting board and a bread loaf of about 60 cm. Mass was tied to size, so masses were wrong too: lemons weighed several kilograms, and 132 OPA objects weighed more than 1 kg.
3. **Inconsistent semantic labels.**
   - Some objects were tagged `fragile` while their fragility score was ≤ 0.7, or the other way round.
   - In Kitchen, all 20 flat "boards" were tagged `sharp`. They are plain 12–16 cm slabs with no blades, points or cutting edges. The IR-BPP Kitchen set contains no knives at all: the `knife` / `fork` / `scissors` / `peeler` entries in the loader (`ir_bpp.py`, lines 72–77) never matched any mesh.
   - In OPA, 50 objects were tagged sharp, including many non-cutting items.

### 1.2 Labelling rules

- One label per object class (166 classes), produced by gemini-4-neon from a fixed prompt (`relabel_classes.txt`). Prompts, raw responses and token counts are stored in `class_labels.json`.
- Definitions:
  - `fragile` ⇔ fragility > 0.7, enforced for every object;
  - `sharp` = can cut or pierce;
  - `rollable` = can roll;
  - `glass` / `ceramic` are kept only on fragile objects.
- Manual corrections, each with its reason, are in `label_corrections.json`:
  - YCB Apple: not fragile (fragility 0.6, load 1.0 kg);
  - Kitchen lemon and egg: rollable;
  - YCB Power Drill: mass range 0.8–2.5 kg;
  - YCB Windex: mass range 0.5–1.1 kg;
  - YCB Bowl, Mug and Plate: uncertain whether ceramic or plastic, so the LLM labels were kept.
- Allowed rotations:
  - fragile objects: upright only;
  - rollable objects: upright plus 8 side poses;
  - all other objects: upright plus 4.

### 1.3 Size rules

- An object is rescaled only if its size differs from the realistic size range of its class by more than ×1.5. It is then scaled to the nearest bound of that range.
- If an object still does not fit the container, it is shrunk until it fits, with a 0.5 % margin.
- Kitchen geometry is not rescaled, because the IR-BPP policy (REF5) was trained at that scale.

| Dataset | Objects | Rescaled | Shrunk to fit | Objects with max dimension > 32 cm, before → after | Largest object, before → after |
|---|---|---|---|---|---|
| YCB | 98 | 7 | 2 | 5 → 0 | 45.2 → 31.8 cm |
| Kitchen | 120 | 0 | 0 | 0 → 0 | 21.7 → 21.7 cm |
| OPA | 342 | 179 | 36 | 77 → 0 | 59.8 → 31.8 cm |

### 1.4 Mass rules

- New mass = old mass × scale³, clipped to the realistic mass range of the class.
- Measured YCB masses are kept as they are.
- Objects heavier than 1 kg, before → after: YCB 1 → 1, Kitchen 2 → 2, OPA 132 → 33.

### 1.5 Effect on the labels (number of objects, old → new)

| Dataset | fragile | sharp | rollable | > 1 kg |
|---|---|---|---|---|
| YCB | 21 → 10 | 3 → 5 | 11 → 14 | 1 → 1 |
| Kitchen | 72 → 65 | 20 → 0 | 9 → 12 | 2 → 2 |
| OPA | 139 → 104 | 50 → 25 | 30 → 25 | 132 → 33 |

---

## 2. Rules that are the same in Test 1 and Test 2

- **Data:** corrected labels, sizes and masses from Section 1.
- **Container:** 32 × 32 × 20 cm.
- **L1 hard rules (unchanged from the manuscript):**
  - checks lateral neighbours within 2 cm;
  - fragile means fragility > 0.7;
  - load limits apply;
  - no object heavier than 0.2 kg placed directly on top of a fragile object (fragility > 0.7); this is a stacking rule only, it does not apply to side neighbours (corrected after the phase-0 rule audit, see results/phase01/rule_audit.md).
- **SCS metric (unchanged from the manuscript):**
  - checks all 6 sides within 3 cm;
  - a contact is unsafe if a sharp object touches a fragile one, or a heavy object (> 1 kg) rests on a fragile one.
- **Configurations (14):**
  - DBLF, FirstFit and HM, each at L0, L1 and L2;
  - META_L3 and META_L4;
  - REF5, REF5_L1 and REF5_LLM.
- **LLM levels:**
  - L2 asks the LLM about the top-2 safe candidates, but only when their score difference is ≤ 0.05 and they are at least 5 cm apart;
  - L3 asks the LLM to choose among the best safe candidate of each heuristic;
  - L4 takes the top-3 safe candidates of each heuristic, merges candidates closer than 2 cm, and asks the LLM when the candidates spread over at least 5 cm;
  - all LLM levels work only on candidates that already passed L1.
- **Runs:** seeds 0–9, 30 objects per batch, gemini-4-neon live.

---

## 3. What differs between Test 1 and Test 2

| | Test 1 (standard stress, as in the manuscript) | Test 2 (hard stress) |
|---|---|---|
| Sampler | `biased_sample` | `biased_sample_hard` (`SEMPACK_STRESS=hard`) |
| Hazard quotas per 30-object batch | 4 fragile, 3 heavy, 2 rollable, 2 sharp | 8 fragile, 6 sharp, 4 heavy, 4 rollable |
| Definition of "heavy" | the sampler's own heavy flag (from about 0.3 kg); does not match the SCS threshold of 1 kg | non-fragile objects heavier than 1 kg (the SCS threshold); if the pool has fewer than 10, its 10 heaviest non-fragile objects |
| Kitchen object pool | 120 IR-BPP Kitchen objects | the same 120 objects plus the YCB knife, fork and scissors (123 objects; `SEMPACK_KITCHEN_SHARP=ycb`) |
| Labels of the added tools | — | taken from the YCB labels: sharp, light (34–82 g) |
| Rest of the batch | random objects from the pool | random objects from the pool |

In both tests, quotas are capped by how many such objects the pool actually contains.

### 3.1 Why Test 2 was added

After the data was corrected, Test 1 became too weak to measure safety:

- In the manuscript protocol, many hazardous combinations existed only because of label and scale errors: boards tagged sharp, lemons weighing several kilograms.
- With correct labels, **Kitchen had no sharp objects at all**. Every one of our methods reached SCS ≈ 100 %, so the levels could not be told apart.
- In OPA, objects heavier than 1 kg dropped from about 12 to about 2 per batch, so the "heavy on fragile" rule almost never fired.

Test 1 therefore could no longer show whether the LLM helps avoid unsafe placements. Test 2 keeps the corrected data but puts more hazards into each batch. It also adds real sharp kitchen tools to Kitchen instead of calling boards sharp.

### 3.2 Hazardous objects per 30-object batch

Fragile / sharp / rollable / heavier than 1 kg, averaged over 10 seeds:

| Dataset | Manuscript | Test 1 | Test 2 |
|---|---|---|---|
| YCB | 9.7 / 2.1 / 4.6 / 0.3 | 5.6 / 2.9 / 5.5 / 0.2 | 8.2 / 5.0 / 6.3 / 0.7 |
| Kitchen | 16.1 / 7.4 / 3.8 / 0.5 | 16.0 / 0.0 / 4.9 / 0.3 | 14.7 / 3.0 / 5.1 / 0.8 |
| OPA | 13.1 / 5.8 / 4.3 / 12.3 | 9.7 / 3.6 / 3.5 / 2.1 | 11.5 / 5.0 / 4.6 / 3.0 |

### 3.3 Limitations of Test 2

- The IR-BPP policy never saw the knife, fork or scissors during training.
- Kitchen has only three sharp tools, so every Kitchen batch contains exactly 3 sharp objects.
- With realistic masses, objects heavier than 1 kg remain rare (at most 3 per batch), so the "heavy on fragile" part of SCS still fires rarely.

---

## 4. Results (10 seeds, paired Wilcoxon test, significance at p < 0.05)

| | Test 1 | Test 2 |
|---|---|---|
| SCS range | 75–100 % | 46–70 % (the test is harder) |
| L1 vs L0 | main safety gain: violations 0.8–6.6 → 0–0.6 | main safety gain: SCS +12–17 pp; Kitchen violations 4.5 → 0 |
| L2 vs L1 | no significant difference | no significant difference |
| L3/L4 vs best L1 | no significant SCS difference; significant stability and compactness gains only against FirstFit L1 | best SCS on every dataset (Kitchen L4 70.1 vs 66.1 %, OPA L3 68.0 vs 64.9 %, YCB L4 69.1 vs 68.6 %), none significant (p ≥ 0.2); stability of L4 vs FirstFit L1 on OPA 10.4 → 24.7 % (p < 0.01) |
| REF5_LLM vs REF5_L1 | OPA SCS 61.7 → 69.3 % (**p = 0.03, significant**); YCB 75.3 → 82.1 % (p = 0.13) | higher SCS on all three datasets (Kitchen 63.0 → 68.1 %, YCB 52.0 → 54.4 %, OPA 48.3 → 50.2 %); Kitchen stability 40.5 → 51.1 % (p = 0.11); none significant |
| Kitchen | SCS ≈ 100 % for all our methods (no sharp objects) | differences are measurable again |
| Invalid records | 0 | 1 (one of 1,667 LLM calls failed and fell back to candidate A: OPA, seed 4, FIRSTFIT_L2) |
| LLM cost (approx.) | ≈ $33.5 | ≈ $34 |

### Conclusion

In both tests, safety comes from the L1 rules. On top of them, the LLM gives a small SCS gain that is most visible on Kitchen with real sharp tools and when combined with IR-BPP. With 10 seeds, that gain is statistically significant only once: REF5_LLM on OPA in Test 1.
