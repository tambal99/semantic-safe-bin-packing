# OPA object identity and mesh preparation review (23 Dec 2026)

This review answers the corresponding author's OPA diagnostics of 22 Dec. No packing run and no score were used to make
any decision below. Placements and results are unchanged.

## 1. Where the class labels came from

`robot/dataset_loader/opa_dataset_downloader.py` built OPA-Full-Stress as follows:
- `download_from_objaverse` scans the Objaverse 1.0 metadata `name` of every object.
- It assigns an object to an OPA class when the lower-cased name equals the class name, or contains it as a separate
  word (`cat in name.split()`).
- It downloads the first five matches per class.
- Every mesh then inherits the class properties (`data/annotations/opa_annotations.json`).

There was no curated category (such as Objaverse-LVIS), no visual check and no check of the description. The labels
therefore come from a **name lookup**, not from a source mapping.

A name that matches two classes produced the same UID in both: 3 UIDs occur twice among the 342 manifest entries.
- The Apple Watch stand is both `apple` and `watch`.
- `b6838aaf…` is both `level` and `watch`.
- A spray bottle is both `bottle` and `spray bottle`.

The name lookup explains several cases:
- "Office building in Seireitei from BLEACH" became `bleach`.
- "Clark Fork Canyon" became `fork`.
- "Apple Watch Stand" became `apple`.
- The Tanum rock-carving "Fig" scans became `fig`.

## 2. Inspection of the 201 sampled IDs (`identity_review_201.csv`)

- **Scope.** All 201 distinct IDs that occur in the ten OPA batches, in the order of the authors' worksheet.
- **Method.** Each object was assembled with its GLB scene transforms (`trimesh.Scene.dump`) and rendered. The render
  was compared with the source title and with the Objaverse-LVIS category, where the UID has one (local
  `lvis-annotations.json.gz`).
- **Decisions.**
  - `keep`: the object is the class.
  - `keep_fix_assembly`: the object is the class, but its parts are misplaced in the prepared OBJ (section 3).
  - `replace`: the object is not the class.
  - `unresolved`: the render and title are not conclusive; a second reviewer should look at the source page.

| Decision | IDs | Batch slots (sum over seeds) | Seeds with at least one |
|---|---|---|---|
| replace | 42 | 65 | all 10 (0-9) |
| unresolved | 23 | 34 | all 10 |
| keep_fix_assembly | 30 | 43 | all 10 |
| keep | 106 | — | — |

- **Priority IDs.** Of the 30 priority IDs of the authors' screen, 29 are `replace`. The remaining one,
  `Tomato_0419bd83` ("Bob the Tomato", a cartoon tomato with a detached flat part), is `unresolved`.
- **Beyond the priority list.** Among the 171 other IDs, 13 more are `replace`, for example:
  - `Notebook_a5483e74`: a laptop, not a paper notebook;
  - `Bowl_31cfa404`: the Rose Bowl stadium;
  - `Fork_047d421f`: a forklift (LVIS `forklift`);
  - `Pot_d75e06c3`: a plant pot.

Seeds per ID are those of the authors' worksheet. Slot counts are per ordered batch, before the 18 configurations.

## 3. Mesh preparation: GLB scene transforms are ignored

`GeometryExtractor.load_mesh` concatenates `scene.geometry.values()` without the scene-graph node transforms. Results
over all 342 OPA GLBs (`assembly_342.csv`):
- 212 are multi-part.
- In 75, the parts have different node transforms, so the prepared OBJ places parts at the wrong relative positions.
  In 73 of these, the displacement is more than 5 % of the object size; 42 of the 75 are among the 201 sampled IDs.
- 33 have a non-uniform global scale. Ignoring it changes the proportions.
- 88 have a root rotation that is not axis-aligned. Ignoring it tilts the object relative to its intended frame.

Kitchen (IR-BPP OBJ files) and YCB are not affected: they have no scene graph.

## 4. Effect on planning (not only on the audit)

Bleach_18bf5a07 in OPA s7 HM-L1/HM-L2, at the accepted pose:

| Pair | Planner voxel proxy (mm) | Grey zone 0-8 mm → planner exact check (mm) | v2 audit at the same pose (mm) |
|---|---|---|---|
| Candle | 4.00 | 0.00 (decimated fragment) | 5.76 |
| Soap | 2.90 | 0.00 (decimated fragment) | 2.95 |

- The planner's second-stage exact check used the same broken decimated Bleach mesh, so both placements were accepted.
  With a correct mesh, both would have been rejected (tolerance 2 mm).
- The planner also computes the winding number on uncleaned meshes. 29 of 262 placed meshes contain duplicate faces, so
  it may have accepted other overlaps.
- The v2 cleaning and decimation checks apply only to the retrospective audit (`audit/phase2/geometry_audit_v2.py`).
  Planner code, proxy caches and archived decisions are unchanged.
- v1 and v2 checkpoints are kept separately:
  - v1: `results/l2_eval/ten_seed/geometry`, `results/l2_eval/five_seed_v1_2/geometry`;
  - v2: `results/l2_eval/ten_seed/geometry_v2/raw`.

## 5. Proposed corrections (for agreement before any run)

**Manifest.** Replace the 42 `replace` IDs. Decide the 23 `unresolved` IDs after a second look at the source pages.
Replacements stay within the same class, chosen without reference to scores, by these criteria:
1. The UID is in the matching Objaverse-LVIS category.
2. A single object.
3. Visual check of the transform-assembled mesh.
4. Mesh cleaning as in audit v2; decimation only if the extents match.
5. Physical attributes (mass, sharpness, fragility, rollability, load) checked separately.

LVIS categories exist for 37 of the 43 classes that need a replacement. The LVIS UIDs available outside the current pool
are listed in `replacement_pools.csv`. Bleach, cigarettes, level, ruler, saw and spray bottle have no LVIS category;
for them, a name search with manual visual verification is proposed.

**Preparation.**
- Assemble GLBs with scene transforms.
- Remove duplicate and degenerate faces before proxies and exact checks.
- Reject decimations whose extents differ by more than 1 mm.
- Rebuild the proxy caches.

**Runs.** Every OPA batch (seeds 0-9) contains at least one `replace` ID, and the preparation change affects every
multi-part mesh. All 18 matched configurations would therefore be repeated on all ten OPA batches, with the same order
and seeds; this means 180 OPA episodes.

Kitchen inputs are unchanged by these corrections. Kitchen episodes need a rerun only if the cleaning is also applied
to the planner's exact check, because 7 Kitchen meshes contain a single duplicated face each.
