# Results: which folder is which

Only `phase2/` is the evidence of the revised manuscript. The other folders are kept unchanged for
provenance; they must not be mixed with the Phase 2 numbers (different data, LLM, flags and
metrics).

| Folder / file | Status | Content |
|---|---|---|
| `phase2/` | **revised manuscript** | Stage B pilot: 66 episodes (Kitchen-Hard+YCB and OPA-standard, seeds 0–2, 11 configurations), geometry/IR-BPP/simulation audits, prompts, data manifest. Flags: protocol v2.2 (`phase2/selector_config.json`). |
| `phase01/` | input to `phase2/` | Phase 0/1: data v2 preprocessing manifest, annotation agreement, rule audit, containment audit, Phase 1 pilot (tag `phase1-v2.1`). Its pilot numbers are superseded by `phase2/`. |
| `v2/`, `v2_hard/`, `v2_REPORT.md`, `TEST1_vs_TEST2.md` | superseded | first protocol-v2 runs (relabelled data, `gemini-4-neon`, standard and hard stress sampling) before the collision validation, shortlist v2 and contextual selectors existed. Not used in the revised manuscript. |
| `benchmark/`, `manuscript/` | superseded (first submission) | 420 runs with `gemini-2.5-flash-lite` and the first-submission data, Tables 1–2, index η. Documentation: `../docs/archive/README_first_submission.md`. Not used in the revised manuscript. |
