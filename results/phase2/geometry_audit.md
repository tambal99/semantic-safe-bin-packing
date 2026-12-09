# Geometry audit (Phase 2, Task 3.1)

Files:
- `geometry_audit.csv`: every pair deeper than 1 mm and every containment failure, for Stage B
  and for the Phase 1 pilot ("before"). 1,448 rows.
- `geometry_audit_summary.json`
- `audit_raw/`: per-part outputs with per-episode checkpoints.
- `geometry_examples/`

Script: `audit/phase2/geometry_audit.py`. It is independent of the planner's voxel proxy.

## 1. Method

- **Containment.** All transformed mesh vertices lie in [0, 0.32] × [0, 0.32] × [0, 0.20] m, with
  a tolerance of 1 µm.
- **Narrow phase.** For every pair of objects whose boxes overlap, an exact sample-based
  penetration depth is computed on the full meshes. The samples are the vertices plus 20,000 area
  samples of each surface.
  - Inside/outside is decided by the generalized winding number.
  - The depth is the distance to the other surface.
- **Classes.** The tolerance TOL = 2 mm was declared before the comparative runs.

  | class | condition |
  |---|---|
  | contact | depth ≤ 1 mm |
  | within_tolerance | 1 mm < depth ≤ 2 mm |
  | confirmed_penetration | depth > 2 mm, and both meshes have a well-defined solid (closed shell at voxel resolution, or an unambiguous GWN field) |
  | ambiguous_penetration | depth > 2 mm, and at least one mesh is open or GWN-ambiguous, so its interior is not defined (nesting into an open shell or a real overlap) |
  | untestable | none occurred: every mesh had either a closed shell or a GWN field |

- **Poses audited.**
  - DBLF/META: the planned poses.
  - REF5*: IR-BPP's end-of-episode poses (stage `settled_IR-BPP_end_of_episode`).

## 2. Before / after

**Before** = Phase 1 pilot, protocol v2.1, no collision validation. **After** = Stage B, protocol
v2.2, collision validation on. Each cell covers 3 seeds. Per-config rows are in the summary json.

Totals for the planners that the collision check applies to (DBLF_* and META_*):

| | episodes | box-overlapping pairs | confirmed > 2 mm | ambiguous > 2 mm | episodes with ≥ 1 confirmed | max confirmed |
|---|---|---|---|---|---|---|
| Kitchen, before (Phase 1 pilot) | 24 | 600 | **104** | 0 | **24/24** | 15.9 mm |
| Kitchen, after (Stage B) | 21 | 485 | **1** | 0 | 1/21 | 10.2 mm |
| OPA, before (Phase 1 pilot) | 24 | 1,052 | **169** | 127 | **24/24** | 47.7 mm |
| OPA, after (Stage B) | 21 | 710 | **2** | 5 | 2/21 | 6.9 mm |

- The confirmed interpenetrations per episode fall:
  - Kitchen: from 4.3 to 0.05.
  - OPA: from 7.0 to 0.10. OPA ambiguous cases fall from 5.3 to 0.24.
  - The episode sets are matched in dataset, seeds and planner family, but not object-by-object.
- The 3 remaining cases are analysed in §4. One of them sits exactly at the tolerance.
- **REF5 consistency check.** The collision check does not apply to REF5*. The deterministic REF5_L1
  episodes, which are identical in both runs, give identical audit rows before and after:
  - Kitchen: 174 pairs, 3 confirmed, max 7.9 mm.
  - OPA: 190 pairs, 1 confirmed, 5 ambiguous.

  The audit itself is therefore reproducible.

REF5* (Stage B; tunnelling check, see `ir_bpp_validation.md` §5):

| dataset | config | pairs | confirmed | ambiguous | max confirmed | outside > 1 µm (max) |
|---|---|---|---|---|---|---|
| Kitchen | REF5 / REF5_L1 / CTX_DET / CTX_LLM | 216 / 174 / 180 / 166 | 8 / 3 / 5 / 7 | 0 | 4.8 / 7.9 / 4.4 / 6.1 mm | 25–35 objects (2–13 mm) |
| OPA | REF5 / REF5_L1 / CTX_DET / CTX_LLM | 219 / 190 / 183 / 177 | 5 / 1 / 0 / 0 | 4 / 5 / 4 / 8 | 13.0 / 2.5 / – / – mm | 46–47 objects (103–151 mm) |

- **Kitchen.** IR-BPP's end-of-episode interpenetrations are ≤ 8 mm, consistent with PyBullet
  contact slop between convex hulls. They are not tunnelling.
- **OPA.**
  - One REF5 pair reaches 13 mm. That is larger than typical slop, but there is no
    object-through-object case.
  - The objects outside the walls by up to 15 cm are bodies pushed over or out during IR-BPP's
    episode. The common evaluation counts them as not packed.

## 3. Rejection counts and overhead of collision validation (Stage B)

Candidates are validated lazily, in ranking order, and the results are cached per (rotation,
position) across the heuristics of L3/L4. Source: `candidate_diagnostics.jsonl` (`coll_*`).

| dataset | config | candidates checked | rejected (collision) | rejected (container) | exact calls | collision time, s (3 episodes) | share of step time | objects with every checked candidate rejected |
|---|---|---|---|---|---|---|---|---|
| Kitchen | DBLF_L0 | 83 | 18 (22 %) | 0 | 48 | 4 | 36 % | 1 |
| Kitchen | DBLF_L0_ORIENT | 97 | 31 (32 %) | 0 | 50 | 5 | 56 % | 1 |
| Kitchen | DBLF_L1 | 79 | 22 (28 %) | 0 | 49 | 5 | 57 % | 1 |
| Kitchen | META_L3_CTX_DET | 193 | 68 (35 %) | 0 | 124 | 13 | 74 % | 6 |
| Kitchen | META_L3_CTX_LLM | 189 | 55 (29 %) | 0 | 118 | 9 | 1 %* | 3 |
| Kitchen | META_L4_CTX_DET | 417 | 117 (28 %) | 0 | 233 | 18 | 81 % | 1 |
| Kitchen | META_L4_CTX_LLM | 428 | 110 (26 %) | 0 | 262 | 18 | 2 %* | 1 |
| OPA | DBLF_L0 | 162 | 108 (67 %) | 0 | 110 | 224 | 42 % | 4 |
| OPA | DBLF_L0_ORIENT | 131 | 78 (60 %) | 0 | 102 | 184 | 64 % | 3 |
| OPA | DBLF_L1 | 183 | 127 (69 %) | 0 | 125 | 348 | 77 % | 2 |
| OPA | META_L3_CTX_DET | 350 | 220 (63 %) | 0 | 253 | 943 | 90 % | 2 |
| OPA | META_L3_CTX_LLM | 385 | 240 (62 %) | 0 | 282 | 1,480 | 59 %* | 1 |
| OPA | META_L4_CTX_DET | 837 | 477 (57 %) | 0 | 589 | 1,572 | 94 % | 2 |
| OPA | META_L4_CTX_LLM | 831 | 452 (54 %) | 0 | 593 | 1,254 | 53 %* | 3 |

\* For the LLM configurations the step time includes the model latency.

Reading:
- **Kitchen.** About 1 in 4 candidates the heightmap planner proposes is a real interpenetration.
- **OPA.** About 1 in 2 to 2 in 3.
- The cost is dominated by the exact check on large OPA meshes: up to about 9 minutes per OPA
  episode at L4. In Kitchen it is negligible.

## 4. The remaining interpenetrations in gated planners: root cause

| case | depth | proxy depth | planner's exact depth | why it passed |
|---|---|---|---|---|
| Kitchen s1 META_L3_CTX_DET: `ycb_Knife` blade inside `haagen_dazs_cookie_dough` | 10.2 mm | **0** | not called | voxel proxy of the tub is hollow (below) |
| OPA s0 DBLF_L0: `Pliers` into `Banana` | 6.9 mm | **0** | not called (6.9 mm when forced) | proxy false negative |
| OPA s0 META_L4_CTX_LLM: `Orange` against `Paint_Brush` | 2.0 mm | 3.7 mm | 1.92 mm on the decimated mesh | at the tolerance: the planner's decimated mesh gives 1.92 mm, the full mesh 2.00 mm |

- **The real defect: proxy false negatives.**
  - The two-stage narrow phase accepts a candidate without the exact check when the voxel-proxy
    depth is 0 (`GREY_LO = 0`).
  - When the proxy misses material, an interpenetration passes unchecked.
- **The tub case.** The tub mesh is watertight, but its voxel shell leaks above an internal
  partition. As a result, `binary_fill_holes` fills only the bottom compartment (3.6 cm), and the
  knife blade sits in the unfilled part.
  - `geometry_examples/after_stageB_knife_in_icecream_tub.png` shows the sections.
  - Only the handle is cut by these sections. The deepest blade vertex is marked.
- **Scale of the problem.**
  - Among the 94 proxies of watertight meshes, 5 have a proxy volume below 80 % of the mesh volume
    (minimum 33 %). The tub is at 54 %.
  - For open meshes, the GWN interior cannot be checked this way.
- **Not done.** `audit/phase2/validate_proxy.py` (calibration of GREY_LO / GREY_HI against the
  exact check) was **not run** before the pilot. The thresholds used are the declared defaults:
  GREY_LO = 0, GREY_HI = 8 mm.

**Proposed fix (not applied to the pilot; it would change the planner for the next runs):**
- Build the interior as the union of `binary_fill_holes(shell)` and GWN > 0.5 for every mesh.
- Mark a proxy as unreliable when its volume is below about 0.9 × the mesh volume (watertight
  meshes).
- For unreliable pairs, use the exact check whenever the boxes overlap.
- Calibrate GREY_LO / GREY_HI with `validate_proxy.py` on sampled candidate pairs before any
  comparative run.

## 5. Examples

- `geometry_examples/before_cup0018_mushroom013.png`: before (no collision validation), a cup and
  a mushroom interpenetrating. The run and seed are in the figure title.
- `geometry_examples/after_stageB_knife_in_icecream_tub.png`: Stage B (after), the remaining
  Kitchen case from §4.

## 6. Regression tests

`tests/test_geometry_phase2.py` covers:
- touching vs intersecting boxes;
- a thin blade buried in a slab, which must be detected;
- an object inside a cup cavity (not a penetration) vs an object through the cup wall (a
  penetration);
- an open sheet marked shell-only that still collides;
- rotated proxy = proxy of the rotated mesh;
- a touching stack accepted;
- oversized footprint never placed;
- empty candidate set;
- no planned penetration when the heightmap misses an overhang;
- negative floor rejected without clamp;
- the common simulation applying the orientation once (`hull`, `vhacd`).

The hollow-proxy case found here is not yet a test. It should become one together with the fix
above.
