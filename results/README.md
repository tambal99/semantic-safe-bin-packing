# Results: which folder is which

Only `phase2/` is the evidence of the revised manuscript. The other folders are kept for provenance (records unchanged; local paths in run metadata were
replaced by placeholders); they must not be mixed with the Phase 2 numbers (different data, LLM, flags and
metrics).

| Folder / file | Status | Content |
|---|---|---|
| `phase2/` | **revised manuscript** | Stage B pilot: 66 episodes (Kitchen-Hard+YCB and OPA-standard, seeds 0–2, 11 configurations), geometry/IR-BPP/simulation audits, prompts, data manifest. Flags: protocol v2.2 (`phase2/selector_config.json`). |
| `l2_eval/` | **revision extension (in progress)** | Contextual L2 (`DBLF_L2_CTX_LLM`) on the six Stage B batches, paired with the saved DBLF_L1 episodes (`l2_eval/first_delivery/NOTE.md`). The 66 Stage B episodes are unchanged. `l2_eval/five_seed/`: all 18 configurations (incl. FirstFit/HM L0-L2) x 2 scenarios x seeds 0-4 (180 episodes). Seeds 5-9 will be added here. `l2_eval/five_seed_v1_2/`: the same 180 episodes after the selector-record fix (90 rerun with contextual_v1.2 + 90 unaffected); supersedes `five_seed/` for the contextual configurations. |
| `phase01/` | input to `phase2/` | Phase 0/1: data v2 preprocessing manifest, annotation agreement, rule audit, containment audit, Phase 1 pilot (tag `phase1-v2.1`). Its pilot numbers are superseded by `phase2/`. |
| `v2/`, `v2_hard/`, `TEST1_vs_TEST2.md` | superseded | first protocol-v2 runs (relabelled data, `gemini-4-neon`, standard and hard stress sampling) before the collision validation, shortlist v2 and contextual selectors existed. Not used in the revised manuscript. |
| `benchmark/`, `manuscript/` | superseded (previous release, protocol v1) | 420 runs with `gemini-2.5-flash-lite` and the v1 data, Tables 1–2, index η (the original submission used `gemini-2.5-flash`). Documentation: `../docs/archive/v1_release/`. Not used in the revised manuscript. |
