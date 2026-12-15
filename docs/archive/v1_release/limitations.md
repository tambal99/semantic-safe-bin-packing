> **Archived documentation of the previous release (protocol v1: 420 runs, `gemini-2.5-flash-lite`).**
> It does not describe the revised manuscript, whose evidence is in [`results/phase2/`](../../../results/phase2/);
> see the [main README](../../../README.md). Kept unchanged except for this note and the link paths.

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
   axis-aligned poses before simulation. Physical stability is evaluated separately in PyBullet,
   after the complete packing has been planned, and an object that falls after placement is not
   counted as a semantic violation. Fragile-object falls are reported separately (fragile fall
   rate: a height drop of more than 2 cm, a proxy that does not establish breakage).

4. **No physics during planning and no recovery (L0–L4).** Stability enters planning only through
   the heightmap support computation and the rollable-support rule. There is no online physical
   check, no automatic replanning and no recovery when an object is displaced or falls; the
   framework does not guarantee damage-free execution. Stab measures translation only (rotation is
   not included).

5. **Small sample.** Each dataset has 10 instances. The differences among L1–L4 are mostly not
   statistically resolved, and the level with the highest mean SCS differs between datasets.
   Additional LLM involvement does not consistently improve on L1, and the experiments do not
   isolate the LLM effect from candidate-pool diversity.

6. **L4 compares raw scores of different heuristics.** L4 de-duplication and its no-LLM fallback
   keep the candidate with the lower raw score, although the DBLF, FirstFit and HM scores are not
   on a common scale.

7. **Rounding.** The manuscript tables were rounded from the 3-decimal values of the archived
   tables. For three values at a rounding boundary this differs by 0.1 from rounding the
   unrounded mean (see `scripts/manuscript_tables.py`).

## LLM

8. **Hosted model, nondeterministic responses.** The revised experiments use
   `gemini-2.5-flash-lite` with the API-default temperature. The first submission used
   `gemini-2.5-flash`, which is no longer available to new API projects; the prompts are
   unchanged. The same prompt can receive a different answer, and the hosted model version can
   change, so LLM levels reproduce only statistically. Exact reproduction is possible only with
   the archived responses (`--llm replay`). LLM decisions also depend on the prompt design and on
   the candidate summaries given to the model.

9. **Frozen property annotations** (`data/annotations/llm_properties_cache.json`, 584 entries):
   - 491 entries were generated with `gemini-2.5-flash` for the first submission and are unchanged;
   - 93 entries were added with `gemini-2.5-flash-lite` in the pilot runs of 2026-12-04:
     92 OPA-Full-Stress objects and 1 YCB object (`Skillet_Lid`);
   - none of these 93 entries influences the archived results: the 92 OPA objects are not sampled
     in seeds 0-9, and `Skillet_Lid` (YCB seed 0) is never placed in any configuration, so its
     properties never reach the rule check, an LLM prompt or a metric. Its entry (fragility 0.1,
     metal) adds no tag, so it does not change the sampling categories either;
   - this was checked against the archived records (`batch_ids`, `placements`, `llm_decisions`),
     not only against the documentation;
   - all property values (fragility, maximum load, material) are LLM estimates, not physical
     measurements.

10. **Offline tag prompt unavailable.** The binary semantic tags of YCB and IR-BPP objects in the
    loaders were produced offline with an LLM. The prompt used for that was not recovered; the
    resulting tags are frozen in the loaders and in `data/splits/`. OPA tags come from the OPA-Pack
    class annotations.

## Data

11. **OPA object set.**
    - OPA-Full-Stress uses the OPA-Pack class list and class properties (arXiv:2505.13339) with 342
      meshes taken from Objaverse by class name. It is not the original OPA-Pack mesh set. The exact
      Objaverse UIDs are listed in `data/annotations/dataset_manifest.json`.
    - Mesh units are detected heuristically; 15 objects had no plausible unit and were scaled to a
      0.3 m maximum dimension.
    - Masses are density class × mesh volume, clipped to a plausible range.

12. **IR-BPP kitchen masses** are estimated as mesh volume × a category-dependent density
    (200–800 kg/m³, default 500 kg/m³), since IR-BPP provides no masses.

13. **Mesh loading fallback.** `GeometryExtractor.load_mesh` replaces an unreadable mesh with a
    0.1 m cube and prints a warning. This did not occur in the archived runs.

## IR-BPP baseline

14. **Not IR-BPP's own setting.**
    - Released checkpoints only, no retraining.
    - Bin height 0.20 m instead of 0.30 m.
    - `general_online.pt` is used for YCB and OPA.
    - Skipped objects (IR-BPP would end the episode).
    - IR-BPP orientations (planar-stable pose × 8 Z-rotations) differ from our 24 axis-aligned
      rotations.
    - IR-BPP simulates every placement (in-loop physics) and objects can move before the next
      decision; L0–L4 plan without physics. Its timings include that simulation.
    - Its tilted poses have overlapping AABBs, so its AABB-based U is not comparable; the
      comparison uses U_mesh.
    - Semantic metrics are computed on AABBs of the final poses for all methods.

15. **Settled poses are not checked against the container.** IR-BPP placements are simulated. A
    settled pose can extend beyond the container (e.g. resting on the rim) and is still counted as
    packed. This mainly affects YCB and OPA, and can overstate U_mesh and the packed-object count
    of IR-BPP there.

16. **Semantic plug-in on simulated poses.** For `REF5_L1`/`REF5_LLM` the rules are checked on the
    candidate pose before simulation. The settled pose can differ, so these configurations can show
    violations.

## Runtime

17. Runtime depends on the machine (single CPU thread) and on API latency. The archived timings
    come from one workstation (Intel i7-10700, 32 GB RAM, Linux, Python 3.11).

18. **Mean above the 95th percentile.** For IR-BPP-Kitchen L2 HM+LLM the mean time per object
    (0.23 s) exceeds the 95th percentile (0.10 s). Of its 300 processed objects, 2 took 21.7 s and
    23.6 s (`063-a_marbles`, seed 0; `bowl_83_`, seed 5). Each was a single successful LLM call
    without retry or rate-limit wait, and its response was unusually long: about 6,700 output
    tokens, while the median single-call response of L2–L4 has 43 tokens and 95 % have fewer than
    400. These two objects account for about 67 % of the configuration's total time. Only 13 of
    the 300 objects needed an LLM call, so two slow calls lie above the 95th percentile and raise
    the mean. Such long responses are rare (18 of 1,208 single-call decisions exceed 3,000 output
    tokens). The measured values are reported unchanged. No other configuration has a mean above
    its 95th percentile.
