# Semantic Safety in Robotic 3D Bin Packing Through Multi-Level LLM Reasoning

Research code and archived results for the manuscript

> U. Tukhtapulatov, I. Atadjanov, A. Abdulali. *Semantic Safety in Robotic 3D Bin Packing Through
> Multi-Level LLM Reasoning.* Manuscript under review.

The repository reproduces the experiments of the revised manuscript. It is a faithful release of
the code used for the reported results, not a further development of the method.

## Abstract

Robotic 3D bin packing must arrange objects compactly and safely. We study a multi-level semantic
packing framework in which a language-based reasoning layer operates above heightmap-based
geometric candidate generation (Deepest-Bottom-Left-Fill, FirstFit and Heightmap scoring). Object
properties such as fragility, sharpness, rollability and load sensitivity guide placement
selection, and the LLM never produces geometrically unchecked poses: it can only choose among
feasible candidates. Five semantic-integration levels (L0–L4) are evaluated on stress-test
variants of YCB, IR-BPP-Kitchen and OPA-Pack, and compared with the learned packing policy
IR-BPP [5]. Physical stability is evaluated after packing in PyBullet.

## Architecture

```
objects (online order) ──► geometric candidate generation (heightmap, 2 cm grid, 24 rotations)
                              │  DBLF / FirstFit / HM scores
                              ▼
         L0  best geometric candidate
         L1  + semantic rotation filter + deterministic hard rules → first passing candidate
         L2  + LLM tie-break when the top-2 passing candidates are ambiguous
         L3  best passing candidate of each heuristic → LLM selects one
         L4  top-3 passing candidates of each heuristic → de-duplicate → LLM selects if spread out
                              ▼
                    placement (always a feasible candidate)
```

| Level | Candidates | Semantic rules | LLM use per placement |
|---|---|---|---|
| L0 | one heuristic, all 24 rotations | none | none |
| L1 | one heuristic, allowed rotations | hard rules (load, fragile support, sharp adjacency, rollable support) | none (cached property enrichment only) |
| L2 | one heuristic, top passing candidates | as L1 | only if \|s₁−s₂\| ≤ 0.05 and the candidates are ≥ 5 cm apart |
| L3 | best passing candidate of DBLF, FirstFit, HM | as L1 | if ≥ 2 distinct candidates remain (2 cm de-duplication) |
| L4 | top-3 passing candidates per heuristic (≤ 9) | as L1 | only if the de-duplicated candidates span ≥ 5 cm |

## Main contributions

- A packer-agnostic semantic layer that separates geometric feasibility (heuristics) from
  semantic safety (rules, LLM selection among feasible candidates).
- A graded set of integration levels (L0–L4) that isolates the effect of deterministic rules and
  of LLM selection.
- Stress-test benchmarks with biased sampling of hazardous object combinations and evaluation of
  semantic safety and physical stability as separate metrics.
- A comparison with, and a semantic plug-in for, the learned policy IR-BPP [5].

## Installation

Tested on Ubuntu 24.04, Python 3.11, CPU only (no GPU is needed; IR-BPP inference runs on CPU).

```bash
git clone --recurse-submodules <repository-url>
cd semantic-safe-bin-packing
python3.11 -m venv .venv
source .venv/bin/activate
pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
pip install -e .
python -m pytest -q          # runs without datasets and without an API key
```

Pinned versions (`requirements.txt`): numpy 2.4.4, scipy 1.17.1, trimesh 4.11.5, pybullet 3.2.7,
torch 2.11.0 (CPU), google-genai 1.73.1. Do not install `embreex`/`pyembree`: trimesh would use a
different ray caster than the one used for the reported experiments.

## Dataset preparation

Third-party datasets are not redistributed. See [data/README.md](data/README.md).

```bash
python scripts/setup_datasets.py --download-ycb      # official YCB server
python scripts/setup_datasets.py --download-opa      # Objaverse objects (pip install objaverse)
# IR-BPP kitchen objects: manual download, see data/README.md
python scripts/setup_datasets.py --check             # SHA-256 check against the manifest
```

The IR-BPP baseline additionally needs the IR-BPP source code (git submodule
`third_party/IR-BPP`, pinned commit) and the released pretrained weights
(`third_party/IR-BPP-weights/IR_BPP_Model/`, see [third_party/README.md](third_party/README.md)).

## Quick start

```bash
python examples/quickstart.py
```

Packs eight synthetic objects with L0 and L1 and prints the placements and semantic metrics
(no dataset, no API key).

## Running individual methods

```bash
# deterministic configurations, offline
python experiments/run_benchmark.py --dataset ir_bpp_kitchen --configs DBLF_L0,DBLF_L1 --seeds 0
# an LLM level, replaying the archived LLM responses (offline, exact)
python experiments/run_benchmark.py --dataset ycb --configs META_L3 --seeds 0-9
# an LLM level with new API requests (statistical reproduction; needs GEMINI_API_KEY)
python experiments/run_benchmark.py --dataset opa --configs META_L4 --seeds 0-9 --llm live
```

Datasets: `ycb`, `ir_bpp_kitchen`, `opa`. Configurations: `DBLF_L0`, `FIRSTFIT_L0`, `HM_L0`,
`DBLF_L1`, `FIRSTFIT_L1`, `HM_L1`, `DBLF_L2`, `FIRSTFIT_L2`, `HM_L2`, `META_L3`, `META_L4`, `REF5`,
`REF5_L1`, `REF5_LLM` (or `all`). Results go to `results/new/<dataset>/` (never into
`results/benchmark/`). Every record contains the sampled objects, frozen tags, placements (position,
rotation), all metrics, timings and the logged LLM prompts and choices.

## Reproducing manuscript results

Three levels of reproduction are supported (details: [docs/reproducibility.md](docs/reproducibility.md)):

| Level | Command | Needs | Result |
|---|---|---|---|
| 1. Tables from archived results | `python experiments/reproduce_paper.py --offline` | nothing | identical tables and figures in `results/generated/` |
| 2. Exact replay | `python experiments/reproduce_paper.py --replay` | datasets, IR-BPP | all runs recomputed; LLM choices from the archive; per-instance comparison |
| 3. New LLM requests | `run_benchmark.py --llm live` | datasets, IR-BPP, API key | statistically comparable results |

Level 2 was verified for this release: all 420 archived records were reproduced identically.
It takes several hours on one CPU (OPA-Full-Stress dominates; up to ~10 GB RAM per process).

## IR-BPP comparison

`REF5`, `REF5_L1` and `REF5_LLM` run IR-BPP [5] (Zhao et al., ACM TOG 2023;
https://github.com/alexfrom0815/IR-BPP, commit `0951c4c`) with its released online location
policies (`kitchen_online.pt` for IR-BPP-Kitchen, `general_online.pt` for YCB and OPA) on the same
instances, alone, with our L1 rules, and with L1 rules plus LLM selection among the top-3
rule-passing candidates. The IR-BPP code and weights are used unmodified. Differences from the
original IR-BPP setting (bin height 0.20 m instead of 0.30 m, skipped objects, pose selection for
YCB/OPA) are listed in [docs/methodology.md](docs/methodology.md#ir-bpp-baseline).

```bash
python experiments/run_benchmark.py --dataset ir_bpp_kitchen --configs REF5,REF5_L1,REF5_LLM --seeds 0-9
```

## LLM configuration

- Model `gemini-2.5-flash-lite` (Google Gemini API, `google-genai`), API-default generation
  parameters, no system prompt. The original manuscript experiments used `gemini-2.5-flash`,
  which is no longer available to new API projects.
- Exact prompt templates: [prompts/](prompts/); real requests and responses: [prompts/examples.md](prompts/examples.md).
- Object properties are frozen: `data/annotations/llm_properties_cache.json` (LLM property
  enrichment cached for every object). No property request is made during the experiments.
- API key only via the environment (`GEMINI_API_KEY`, see `.env.example`).

## Experimental results

Archived per-instance results of the revised manuscript: `results/benchmark/*.jsonl`
(3 datasets × 10 seeds × 14 configurations). Tables and figures generated from them:
`results/benchmark/tables/`. Excerpt (mean ± std over 10 instances; U_mesh: object volume / bin
volume; Viol: load/fragility stacking violations; SCS: Semantic Compatibility Score; Stab:
objects displaced < 2 cm in PyBullet):

| Dataset | Configuration | U_mesh (%) | Viol ↓ | SCS (%) ↑ | Stab (%) ↑ |
|---|---|---|---|---|---|
| YCB | L0 DBLF | 39.9 ± 4.4 | 1.5 ± 1.6 | 74.6 ± 11.5 | 44.2 ± 11.9 |
| YCB | L1 DBLF | 36.8 ± 4.6 | 0.5 ± 1.0 | 84.0 ± 7.5 | 58.0 ± 10.5 |
| YCB | L3 | 36.8 ± 4.5 | 0.6 ± 1.0 | 88.8 ± 9.6 | 41.3 ± 13.3 |
| YCB | IR-BPP [5] | 41.1 ± 4.1 | 0.8 ± 1.1 | 75.5 ± 8.9 | 35.5 ± 15.9 |
| IR-BPP-Kitchen | L0 DBLF | 45.5 ± 4.3 | 4.5 ± 3.4 | 30.7 ± 16.8 | 30.4 ± 11.3 |
| IR-BPP-Kitchen | L1 DBLF | 39.6 ± 4.9 | 0.6 ± 1.4 | 47.5 ± 18.8 | 42.5 ± 14.6 |
| IR-BPP-Kitchen | L3 | 40.5 ± 6.4 | 0.6 ± 1.0 | 42.2 ± 18.7 | 44.0 ± 8.7 |
| IR-BPP-Kitchen | IR-BPP [5] | 57.7 ± 6.3 | 8.6 ± 6.2 | 26.1 ± 10.3 | 47.5 ± 17.5 |
| OPA-Full | L0 DBLF | 43.5 ± 11.4 | 1.6 ± 2.6 | 56.5 ± 12.7 | 19.8 ± 5.4 |
| OPA-Full | L1 DBLF | 34.5 ± 7.2 | 0.3 ± 0.7 | 67.3 ± 20.8 | 28.8 ± 9.6 |
| OPA-Full | L3 | 33.7 ± 8.7 | 0.2 ± 0.4 | 73.5 ± 17.8 | 27.6 ± 9.5 |
| OPA-Full | IR-BPP [5] | 34.0 ± 8.8 | 1.1 ± 2.8 | 54.4 ± 20.6 | 22.7 ± 9.3 |

All 14 configurations per dataset, runtime and stability tables: `results/benchmark/tables/`.

## Repository structure

```
src/semantic_packing/
  packing/packer.py          heightmap candidate generation, hard rules, LLM selector, L0-L4
  baselines/ir_bpp_adapter.py  IR-BPP [5] on our instances (+ L1 / LLM plug-in)
  datasets/                  YCB, IR-BPP kitchen and OPA-derived loaders; stress-test sampling
  evaluation/                metrics (SCS, Viol, NeighViol, stability, utilization), timing
  llm/replay.py              offline replay of archived LLM responses
  experiment.py              experiment protocol (labels, sampling, configurations, records)
experiments/                 run_benchmark.py, reproduce_paper.py
scripts/                     generate_tables.py, verify_reproduction.py, setup_datasets.py
configs/experiment.yaml      all protocol parameters (checked against the code by the tests)
prompts/                     exact prompt templates and real request/response examples
data/                        frozen annotations, dataset manifest (SHA-256), per-seed instances
results/benchmark/           archived per-instance results and generated tables/figures
docs/                        methodology, reproducibility, limitations
third_party/                 IR-BPP (submodule), compatibility shim, weights location
tests/                       unit, regression and reproduction tests (no data needed)
```

## Known limitations

See [docs/limitations.md](docs/limitations.md). In short: the L1 hard-rule filter and the
evaluation metrics use different neighbourhood tolerances and property sources, so L1–L4 still
show a small number of violations; semantic metrics are computed on planned poses, while physical
stability is evaluated separately; LLM levels depend on a hosted model whose versions change; the
OPA object set is reconstructed from Objaverse; results are based on 10 instances per dataset.

## Citation

If you use this code, please cite the manuscript (see [CITATION.cff](CITATION.cff)). Publication
details will be added after acceptance.

## License and acknowledgments

The code in this repository is released under the [MIT License](LICENSE).
Datasets, model weights and archived third-party material are not covered by this license.
Third-party components keep their own licenses (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)):
IR-BPP (MIT License, © 2026 Hang Zhao), YCB object set (CC BY 4.0), Objaverse objects (per-object
licenses), OPA-Pack class definitions (arXiv:2505.13339). The geometric candidate generation is a
port of the heightmap logic of IR-BPP.
