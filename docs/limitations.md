# Known limitations

These are properties of the implementation used for the reported results. They are documented,
not changed, so that the code matches the manuscript.

## Method and evaluation

1. **The L1 filter and the metrics are not identical.** The hard-rule filter and the evaluation
   use different tolerances and property sources:
   - neighbourhood radius: 2 cm in the filter vs. 3 cm in NeighViol/SCS;
   - fragility: from the LLM-enriched properties (fragility > 0.7) in the filter vs. from the
     frozen tags in Viol (fragile, glass, ceramic, concave) and SCS (fragile, delicate);
   - neighbours: the 5-side context keeps only the last neighbour found per side, while the
     metrics check all neighbours.

   As a result, L1–L4 still show some violations (e.g. Viol 0.1–0.8 per instance), and the filter
   reduces the metrics but does not eliminate them.

2. **Viol covers support events only.** Viol counts overload and heavy-on-fragile events; one pair
   can contribute two events. Sharp/rollable adjacency is reported separately (NeighViol) and in SCS.

3. **Semantic metrics use planned poses.** Viol, NeighViol and SCS are computed on the planned
   axis-aligned poses before simulation. Physical stability is evaluated separately in PyBullet, and
   an object that falls after placement is not counted as a semantic violation. Fragile-object
   falls are reported in the stability table.

4. **No physics during planning (L0–L4).** Stability enters planning only through the heightmap
   support computation and the rollable-support rule.

5. **Small sample.** Each dataset has 10 instances. The differences among L1–L4 are mostly not
   statistically resolved, and the level with the highest mean SCS differs between datasets.

## LLM

6. **Hosted model.** The revised experiments use `gemini-2.5-flash-lite`. The first submission used
   `gemini-2.5-flash`, which is no longer available to new API projects. The prompts are unchanged.
   New requests return different responses, so LLM levels reproduce only statistically; exact
   reproduction uses the archived responses (`--llm replay`).

7. **Frozen property annotations** (`data/annotations/llm_properties_cache.json`, 584 entries):
   - 491 entries were generated with `gemini-2.5-flash` for the first submission and are unchanged;
   - 93 entries were added with `gemini-2.5-flash-lite` in the pilot runs of 2026-12-04:
     92 OPA-Full-Stress objects and 1 YCB object (`Skillet_Lid`);
   - none of these 93 entries influences the archived results: the 92 OPA objects are not sampled
     in seeds 0-9, and `Skillet_Lid` (YCB seed 0) is never placed in any configuration, so its
     properties never reach the rule check, an LLM prompt or a metric.

8. **Offline tag prompt unavailable.** The binary semantic tags of YCB and IR-BPP objects in the
   loaders were produced offline with an LLM. The prompt used for that is not available; the
   resulting tags are frozen in the loaders and in `data/splits/`.

## Data

9. **OPA object set.**
   - OPA-Full-Stress uses the OPA-Pack class list and class properties (arXiv:2505.13339) with 342
     meshes taken from Objaverse by class name. It is not the original OPA-Pack mesh set. The exact
     Objaverse UIDs are listed in `data/annotations/dataset_manifest.json`.
   - Mesh units are detected heuristically; 15 objects had no plausible unit and were scaled to a
     0.3 m maximum dimension.
   - Masses are density class × mesh volume, clipped to a plausible range.

10. **IR-BPP kitchen masses** are estimated as mesh volume × a category-dependent density
    (200–800 kg/m³, default 500 kg/m³), since IR-BPP provides no masses.

11. **Mesh loading fallback.** `GeometryExtractor.load_mesh` replaces an unreadable mesh with a
    0.1 m cube and prints a warning. This did not occur in the archived runs.

## IR-BPP baseline

12. **Not IR-BPP's own setting.**
    - Released checkpoints only, no retraining.
    - Bin height 0.20 m instead of 0.30 m.
    - `general_online.pt` is used for YCB and OPA.
    - Skipped objects (IR-BPP would end the episode).
    - IR-BPP orientations (planar-stable pose × 8 Z-rotations) differ from our 24 axis-aligned
      rotations.

13. **Settled poses are not checked against the container.** IR-BPP placements are simulated. A
    settled pose can extend beyond the container (e.g. resting on the rim) and is still counted as
    packed. This mainly affects YCB and OPA, and can overstate U and Num of IR-BPP there.

14. **Semantic plug-in on simulated poses.** For `REF5_L1`/`REF5_LLM` the rules are checked on the
    candidate pose before simulation. The settled pose can differ, so these configurations can show
    violations.

## Runtime

15. Runtime depends on the machine (single CPU thread) and on API latency. The archived timings
    come from one workstation.
