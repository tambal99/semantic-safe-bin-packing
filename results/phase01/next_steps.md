# Phase 0/1 results and next steps

Protocol of the pilot: **v2.1** = v2 data + all-side-neighbour gate fix + planner floor clamp,
diagnostics on. Scenarios: IR-BPP-Kitchen-Hard+YCB and OPA standard, seeds 0–2, identical batches
across configurations (checked in `experiment_config.json`). 66 episodes, no INVALID episode, no
LLM fallback. Measured LLM cost **$5.70** (gemini-4-neon $5.68, Flash-Lite $0.02, list prices).

**Three seeds per pair cannot support significance claims.** Everything below is descriptive;
per-seed differences are in `pilot_summary.json` → `paired`.

## 1. What the pilot shows

### 1.1 At a fixed state, the LLM mostly does what its own prompt says (Task B, C)
Every LLM decision also logs the deterministic (DET) choice on the **same** shortlist.

| Policy (Neon) | decisions | LLM = DET | LLM = DET when DET is not tied | DET tied under all priorities |
|---|---|---|---|---|
| META_L3 Kitchen / OPA | 46 / 46 | 89 % / 85 % | 91 % / 90 % | 2 % / 15 % |
| META_L4 Kitchen / OPA | 41 / 52 | 85 % / 83 % | 89 % / 93 % | 32 % / 19 % |
| REF5_LLM Kitchen / OPA | 32 / 51 | 91 % / 90 % | 90 % / 96 % | 6 % / 12 % |
| META_L3 **Flash-Lite** Kitchen / OPA | 39 / 51 | 59 % / 63 % | 58 % / 67 % | 3 % / 16 % |

When Neon deviates, it picks on average slightly fewer lateral supports (−0.04 to −0.13); it never
chose a base whose `max_load` was exceeded when DET had avoided it. Flash-Lite deviates much more
often, also towards fewer lateral supports (−0.26).

### 1.2 Episode outcomes: no consistent difference LLM vs DET
Mean SCS_all (planned), LLM minus DET, three seeds:

| Pair | Kitchen-Hard+YCB | OPA standard |
|---|---|---|
| META_L3 − META_L3_DET | −0.6 (+0.9, −2.6, 0.0) | +1.0 (+23.8, −19.3, −1.6) |
| META_L4 − META_L4_DET | −1.3 (−8.4, −3.3, +8.0) | +4.6 (−4.4, +1.6, +16.5) |
| REF5_LLM − REF5_DET_MATCHED | −13.7 (−9.7, −31.4, 0.0) | +5.0 (−9.1, +18.4, +5.6) |

The signs flip between seeds and scenarios. A single differing decision changes the rest of the
episode, so the episode-level spread (±20–30 points) is much larger than the decision-level
difference (85–91 % agreement). Compactness (mesh utilisation) and packed count do not differ
consistently either. Some pairs are identical (difference 0.0) because the LLM chose like DET at every step.
Cost of the DET selector: $0, about 0.06 s per object (ours) against 5–9 s per object with the LLM.

### 1.3 Orientation does not explain the L1 safety gain
| Mean over 3 seeds | DBLF_L0 | DBLF_L0_ORIENT | DBLF_L1 |
|---|---|---|---|
| SCS_all Kitchen / OPA | 43.4 / 55.8 | 40.8 / 51.2 | 66.3 / 65.1 |
| Mesh utilisation % Kitchen / OPA | 45.2 / 49.2 | 51.0 / 51.0 | 38.7 / 45.4 |

Restricting rotations alone does not raise SCS_all; the semantic gate does (+25 / +14 points over
ORIENT), at a cost of 12 / 6 points of mesh utilisation.

### 1.4 Headroom for a selector (Task B)
- The selector is invoked on 46–97 % of objects (the REF5 shortlist yields ≥ 2 distinct candidates
  for 46 % of Kitchen objects and 86–88 % of OPA objects).
- In Kitchen-Hard+YCB, 31–42 % of objects have **no** rule-passing position: the container is
  saturated, and these objects are left unpacked.
- The L1 gate rejects, of all geometric candidates in Kitchen-Hard+YCB: fragile support 18 %, heavy/load
  14 %, sharp next to fragile 10 %, rollable 6 %; in OPA 2–4 % each. Bowls (80 %), boards (68 %) and the
  YCB fork (54 %) are rejected most often.

### 1.5 Model comparison (Task G)
Flash-Lite on META_L3: SCS_all 71.1 vs Neon 63.7 (Kitchen) and 82.2 vs 66.6 (OPA), cost $0.005 vs
$0.87–1.01 per three episodes, latency 0.6–1.2 s vs 6.5–15.8 s per call. But in Kitchen it packs fewer
objects (17.3 vs 20.7), which raises SCS by itself, and it follows the prompt priorities less often
(Section 1.1). With three seeds this is **not** evidence that the cheaper model is safer.

### 1.6 Physics
SCS_all on the settled poses differs from the planned poses by −25 to +13 points (mostly lower) and is much noisier
(objects move after release; stability 13–53 %). Both are reported; planned-pose SCS_all is the
decision-level metric, settled SCS_all the physical check.

## 2. Phase-0 findings that affect the paper (details in `rule_audit.md`)
1. L1 hard rules ⊄ SCS and SCS ⊄ L1: no wording may suggest one guarantees the other.
2. 0.2 kg is a stacking-only rule (our `TEST1_vs_TEST2.md` was corrected).
3. Gate defect "one neighbour per side": fixed in v2.1; archived v1/v2 results used the old gate.
4. Planner defect "below the floor" (OPA ≤ 2.75 cm, YCB ≤ 0.41 cm, 58 of 13,820 placements): fixed in v2.1;
   0 cases in the pilot.
5. Viol uses fixed tag-based load limits, not the labelled `max_load`; legacy SCS misses overloads and
   returns 100 for empty packings → SCS_all added (archived values: `scs_all_archived*.csv`).
6. The prompt does not show sharpness/rollability of neighbours or of the item, and calls 0.5 < fragility
   ≤ 0.7 "fragile" (40 OPA objects); L4 compares raw scores across heuristics.
7. INVALID episode rerun: same outcome; archived numbers stand.
8. Dataset naming: "IR-BPP-Kitchen-Hard+YCB"; OPA = 342 meshes, not 1,032 OPA-Pack objects; container 20 cm high.

## 3. Recommendation
The LLM selector does not show an advantage over a free deterministic rule derived from the same prompt.
Either (a) report the LLM as one implementation of the selection priorities, with the DET selector as a
matched control and the safety gain attributed to the gate, or (b) give the LLM information the rules
cannot use (neighbour sharpness, object geometry, images) and test that against DET. Option (a) needs
no new LLM runs.

## 4. Decisions needed from you
1. **Which framing (3a or 3b)?** 3b needs a prompt change and new runs.
2. **Confirmatory run size.** To detect a difference of ~5 SCS points with a per-pair SD of ~15, about 70
   pairs per scenario are needed. Cost estimate (Neon, ~$0.30 per LLM episode): 3 LLM policies × 2
   scenarios × 70 seeds ≈ **$125**, about 10 h on 3 processes; DET and ORIENT controls cost nothing.
   A no-LLM alternative: fixed-state evaluation only (agreement and per-decision features on stored
   states) — about $15 for 500 decisions.
3. **v2.1 for the paper?** The gate and floor fixes change L1–L4 behaviour; the main tables would have
   to be rerun (no LLM needed for L0/L1/DET; LLM configs as in item 2) or the defects disclosed as
   limitations of the archived protocol.
4. **Task D:** confirm that the gate thresholds stay unchanged (no validated alternative exists).
5. **Commit:** all phase-0/1 code is uncommitted on branch `relabel-gemini-4-neon`.

## 5. Files
`rule_audit.md`, `rule_decisions.csv`, `l2_trigger_cases.csv`, `preprocessing_manifest.csv`,
`annotation_agreement.json`, `mesh_map.json`, `containment_audit*.csv/json`, `scs_all_archived*.csv`,
`candidate_diagnostics.jsonl` (1,980 objects), `pilot_summary.json`, `pilot_results.csv`, `pilot_raw.jsonl`,
`pilot/` (raw run folders), `invalid_rerun/`, `experiment_config.json`. Code: `audit/*.py`,
`tests/test_rule_audit.py` (68 tests pass), changes in `packer.py`, `scs_all.py`, `diagnostics.py`,
`experiment.py`, `ir_bpp_adapter.py`.
