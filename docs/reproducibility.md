# Reproducibility

## What is archived

`results/benchmark/<dataset>.jsonl` holds one JSON record per instance (seed 0–9) and
configuration (14) for each dataset, 420 records in total. These are the runs reported in the
revised manuscript. Each record contains:

- `dataset`, `seed`, `config`, `enforce_fit`, `llm_model` (in the metadata, see below);
- `batch_ids`: the sampled objects in arrival order; `item_tags`, `item_mass`: frozen labels;
- `placements`: object id, minimum-corner position, AABB extents, rotation index and matrix;
- metrics: `uti`, `uti_mesh`, `num`, `failed`, `viol` (+ breakdown), `neighviol` (+ breakdown),
  `scs`, `stab`, `stab_detail.per_object` (displacement, stable, fell, fragile);
- `timing`: per-object runtime components, LLM calls and tokens;
- `llm_decisions`: every LLM request (exact prompt) with the model's choice and reason;
- `llm_stats`, `llm_fallbacks`, `llm_silent_fallbacks`; IR-BPP runs also have `ref5_info`.

The run protocol: container 0.32 × 0.32 × 0.20 m, 30 objects, container fit enforced, labels
frozen once per object, `gemini-2.5-flash-lite` with API-default parameters. The tables and
figures generated from the archive are in `results/benchmark/tables/`.

To identify a published number: the dataset, configuration and seed are fields of the record; the
sampled objects are `batch_ids` (also `data/splits/<dataset>.json`); the algorithm version is the
code of this repository (release tag); the metrics are fields of the record; the aggregation script
is `scripts/generate_tables.py`.

## Three levels of reproduction

### 1. Tables from archived results (exact, minutes)

```bash
python experiments/reproduce_paper.py --offline
```

Regenerates every table and figure from the archived records into `results/generated/` and checks
that the tables are byte-identical to `results/benchmark/tables/`. This needs no dataset, no
IR-BPP and no API key. It is also part of the test suite.

### 2. Exact replay with cached LLM responses (hours)

```bash
python experiments/reproduce_paper.py --replay            # all datasets, seeds 0-9
python experiments/reproduce_paper.py --replay --datasets ir_bpp_kitchen --seeds 0
```

Needs the datasets (`scripts/setup_datasets.py --check` must pass), the IR-BPP submodule and the
weights, but no API key.

- Deterministic configurations (L0, L1, REF5, REF5_L1) are recomputed from scratch.
- In LLM configurations (L2–L4, REF5_LLM), every candidate-selection prompt is answered with the
  archived choice for exactly that prompt (`llm/replay.py`). A prompt that is not in the archive
  means that the replay has diverged; the run is then marked INVALID.
- `scripts/verify_reproduction.py` compares each new record with the archived one: object ids,
  tags, placements (position, rotation, extents), all metrics, per-object stability and the
  sequence of LLM choices.

Verification of this repository: all 420 archived records were replayed with the code of this
repository in a clean environment (Python 3.11.18, packages from `requirements.txt`, CPU) and
compared with the archive. Result: 420 of 420 records identical (YCB 140, IR-BPP-Kitchen 140,
OPA 140); all 1,672 archived LLM prompts were matched exactly (0 replay mismatches, 0 INVALID runs).

### 3. New experiments with a live LLM (statistical)

```bash
export GEMINI_API_KEY=...
python experiments/run_benchmark.py --dataset ycb --configs all --seeds 0-9 --llm live --out results/new/ycb_live
```

New LLM responses differ from the archived ones (hosted model, sampling at API-default
temperature). Deterministic configurations stay identical; LLM configurations are reproducible
only statistically. The archived run made 1,672 candidate-selection calls in total
(0.96 M input and 0.36 M output tokens, about US$ 0.24 at `gemini-2.5-flash-lite` list prices at the time).

## Determinism notes

- Deterministic parts: sampling (seeded `random`/`numpy`), heightmap packing, rules, metrics,
  PyBullet stability (DIRECT mode, fixed time step), IR-BPP inference (CPU, eval mode, seeded).
- Ray casting uses trimesh's pure-Python ray caster. Installing `embreex` switches trimesh to Embree
  and can change candidate heights.
- IR-BPP mesh cache file names contain Python's per-process string hash. This affects only cache
  file names, not results.
- Runtime values depend on the machine and on API latency. They are archived, not reproduced.

## Relation to the originally submitted results

The first submission was run with an earlier protocol. In that protocol semantic tags were updated
in place on objects shared across datasets and configurations, and objects larger than the
container footprint could be placed. The revised manuscript uses the protocol of this repository
(frozen labels, container fit enforced), so its numbers differ from the first submission.
