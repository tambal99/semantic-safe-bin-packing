> **Archived documentation of the previous release (protocol v1: 420 runs, `gemini-2.5-flash-lite`).**
> It does not describe the revised manuscript, whose evidence is in [`results/phase2/`](../../../results/phase2/);
> see the [main README](../../../README.md). Kept unchanged except for this note and the link paths.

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
- `llm_stats`, `llm_fallbacks`, `llm_silent_fallbacks` (see below); IR-BPP runs also have
  `ref5_info`.

The run protocol: container 0.32 × 0.32 × 0.20 m, 30 objects, container fit enforced, labels
frozen once per object, `gemini-2.5-flash-lite` with API-default parameters. Tables generated
from the archive: `results/benchmark/tables/` (full tables) and `results/manuscript/` (manuscript
tables and Figures 4 and 6).

### LLM counters in the records

| Field | Meaning |
|---|---|
| `llm_stats.calls` | placement-selection calls with at least two candidates |
| `llm_decisions` | one entry per successful call (prompt, choice, reason) |
| `llm_silent_fallbacks` | `calls − len(llm_decisions)`: decisions replaced by candidate A after a failed call. A value > 0 marks the run INVALID. It is 0 in all 420 archived records. |
| `llm_fallbacks` | historical name, kept for compatibility. It counts failed attempts that raised a non-quota exception (API/network error, unparsable reply) and were retried; it does not count fallback decisions. Quota errors (HTTP 429) are retried without being counted. The archive contains 34 such attempts (YCB 13, IR-BPP-Kitchen 11, OPA 10), each followed by a successful attempt. |

Retried attempts add to the measured runtime of the affected objects.

### Run metadata

`results/benchmark/run_metadata.json` is the metadata written by the original runs, one entry per
run batch (`ycb_a`, `ycb_b`, `kitchen`, `opa_a`, `opa_b`, `opa_c`; the batches were merged into
one file per dataset). Its values are archived unchanged, except that the absolute path of the
Python interpreter in `command` was replaced by `python`.

The archived experiments were executed on 2026-12-04 with the authors' experiment harness
(`results/revision/code/harness.py` in their working tree; not part of this repository, whose
released equivalent is `experiments/run_benchmark.py`), for example

```
python results/revision/code/harness.py --dataset IR-BPP-Kitchen-Stress --seeds 0-9 --configs all \
    --enforce-fit --out results/revision/full/kitchen --llm-model gemini-2.5-flash-lite
```

That harness is not part of this repository. Its experiment logic was moved into
`src/semantic_packing/experiment.py` and `experiments/run_benchmark.py`; the replay of all 420
records (mode 2 below) shows that the move did not change any result. The currently supported
commands that correspond to the historical runs are

| Historical run | Supported command |
|---|---|
| exact re-execution with the archived LLM answers | `python experiments/run_benchmark.py --dataset ir_bpp_kitchen --seeds 0-9 --configs all --llm replay` |
| re-execution with new LLM requests | `python experiments/run_benchmark.py --dataset ir_bpp_kitchen --seeds 0-9 --configs all --llm live` |

(datasets `ycb`, `ir_bpp_kitchen`, `opa`). The container-fit check (`--enforce-fit` in the harness)
is always on in this repository. Metadata of new runs is written next to their records and
records `llm_mode`.

To identify a published number: the dataset, configuration and seed are fields of the record; the
sampled objects are `batch_ids` (also `data/splits/<dataset>.json`); the algorithm version is the
code of this repository (release tag); the metrics are fields of the record; the aggregation script
is `scripts/generate_tables.py`.

## Three modes of reproduction

| Mode | Computes | Needs | Exactness |
|---|---|---|---|
| 1. Regenerate tables from archived results | aggregation only; no packing, no LLM | nothing | exact |
| 2. Replay with cached LLM responses | all packing runs and metrics; LLM answers taken from the archive | datasets, IR-BPP | exact (verified: 420/420) |
| 3. New experiments | everything, with new LLM requests | datasets, IR-BPP, API key | deterministic configurations exact; LLM configurations statistical |

### 1. Tables from archived results (exact, minutes)

```bash
python experiments/reproduce_paper.py --offline
```

Regenerates every table and figure from the archived records into `results/generated/`:

- the full tables (`scripts/generate_tables.py`), checked to be byte-identical to
  `results/benchmark/tables/`;
- the manuscript tables and Figures 4 and 6 (`scripts/manuscript_tables.py`): Table 1, Table 2
  (index η with the baseline rule of the manuscript), the IR-BPP comparison, the runtime table
  (mean and 95th percentile per object) and the fragile fall rate. They are checked to be
  identical to `results/manuscript/`, and every value is compared with the published value
  (`results/manuscript/published_values.json`; result per value in `comparison.csv`).

Result for this release: 471 of 471 published values are reproduced (132 in Table 1, 96 in
Table 2, 90 in the IR-BPP table, 84 in the runtime table, 42 in the fall-rate table, plus the 15
bar labels of Figure 4 and the 12 cell values of Figure 6). Three of them lie at a rounding
boundary: the manuscript rounded the 3-decimal archived value (Table 1, OPA L3 U: 64.4498 →
64.450 → 64.5; fall rate OPA L1 HM 25.250 → 25.2 and Kitchen L2 DBLF+LLM 13.8501 → 13.850 → 13.8).

This mode needs no dataset, no IR-BPP and no API key, and it is part of the test suite.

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
