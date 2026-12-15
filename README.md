# Semantic Safety in Robotic 3D Bin Packing Through Multi-Level LLM Reasoning

Research code and evidence for the **revised** manuscript

> U. Tukhtapulatov, I. Atadjanov, A. Abdulali. *Semantic Safety in Robotic 3D Bin Packing Through
> Multi-Level LLM Reasoning.* Manuscript under review (revision).

Repository: https://github.com/tambal99/semantic-safe-bin-packing (revision tag `phase2-submission`)

## Which results belong to the revised manuscript

The revised manuscript reports **only** the Stage B pilot in [`results/phase2/`](results/phase2/).
It is an exploratory, limited evaluation: 2 scenarios × 3 paired seeds × 11 configurations
= 66 episodes, all 18 LLM episodes run live. Everything else under `results/` is earlier work
that is kept for provenance and is **not** used by the revised manuscript. See
[`results/README.md`](results/README.md) for the status of every folder.

| Start here | Content |
|---|---|
| [`results/phase2/implementation_status.md`](results/phase2/implementation_status.md) | what was fixed, what is still open, commits and flags |
| [`results/phase2/pilot_analysis.md`](results/phase2/pilot_analysis.md) | analysis of the 66 episodes |
| [`results/phase2/geometry_audit.md`](results/phase2/geometry_audit.md) | containment and collision audit of the planned poses |
| [`results/phase2/simulation_validation.md`](results/phase2/simulation_validation.md) | orientation fix, V-HACD proxy overlaps and their limits |
| [`results/phase2/ir_bpp_validation.md`](results/phase2/ir_bpp_validation.md) | IR-BPP integration checks |
| [`results/phase2/reproduction.md`](results/phase2/reproduction.md) | environment, flags and commands |
| [`results/phase2/data_manifest.csv`](results/phase2/data_manifest.csv) | SHA-256 of raw records, tables, annotations, prompts, checkpoints |

## Method in brief

A semantic layer operates above heightmap-based geometric candidate generation (DBLF, FirstFit,
Heightmap). Hard rules (load capacity, heavy-on-fragile, sharp next to fragile or rollable,
rollable without lateral support) and object-specific admissible orientations restrict the
candidates; every candidate is additionally checked for collision against the placed meshes. The
LLM never produces a pose: at L3/L4 it only chooses among a shortlist of feasible, rule-passing
candidates, and a matched deterministic selector (contextual DET) receives the identical shortlist.

![Architecture (manuscript Figure 2)](docs/figures/architecture_v2.png)

Figure 2: [PDF](docs/figures/architecture_v2.pdf), source
[`docs/figures/make_architecture_v2.py`](docs/figures/make_architecture_v2.py).

| Level | Selection |
|---|---|
| L0 | best-ranked geometric candidate, all orientations (control `DBLF_L0_ORIENT`: L1 orientations only, no rules) |
| L1 | best-ranked candidate that passes the hard rules |
| L3 | best passing candidate of DBLF, FirstFit and HM; contextual DET or LLM selects |
| L4 | top-3 passing candidates per heuristic, rank-major merge, deduplication (< 2 cm and same orientation, keep first); selector runs if the candidates span ≥ 5 cm, else the first in merged order |
| IR-BPP | learned policy (Zhao et al., 2023) alone, with the rules, and with rules + contextual DET/LLM selection |

L2 was not rerun in the revision.

## Main outcomes (Stage B pilot, means over 3 seeds)

Generated from `results/phase2/pilot_results.csv` by `audit/phase2/make_manuscript_tables.py`.
SCS_all: share of packed objects without an unsafe relation; Y_safe: safe packed objects per 30
input objects; U_mesh: mesh utilisation of retained objects.

| Configuration | Kitchen SCS_all | Kitchen Y_safe | OPA SCS_all | OPA Y_safe |
|---|---|---|---|---|
| L0 DBLF | 38.7 | 27.8 | 63.8 | 38.9 |
| L0 DBLF, L1 orientations | 25.1 | 18.9 | 57.2 | 33.3 |
| L1 DBLF | 69.9 | 44.4 | 74.8 | 45.6 |
| L3 contextual DET / LLM | 66.8 / 71.7 | 43.3 / 48.9 | 83.3 / 66.2 | 50.0 / 45.6 |
| L4 contextual DET / LLM | 76.7 / 83.4 | 48.9 / 52.2 | 82.9 / 85.8 | 52.2 / 55.6 |
| IR-BPP / + rules | 36.5 / 62.9 | 30.0 / 47.8 | 61.1 / 64.1 | 32.2 / 34.4 |

Most of the gain comes from the deterministic rules (L0 orientation control → L1). The LLM
contribution over the matched DET selector depends on the level and scenario and is negative for
L3 on OPA; with three seeds none of these differences is statistically resolved. Settled
(post-simulation) values are diagnostic only, because the V-HACD proxies overlap initially in every
episode ([`simulation_validation.md`](results/phase2/simulation_validation.md)).

**Known open issues** (details in `implementation_status.md`): proxy false negatives in the collision
check (3 confirmed penetrations > 2 mm remain in 42 audited episodes), GREY_LO/GREY_HI calibration
not run, V-HACD initial overlaps in the final simulation.

## Installation

Tested on Ubuntu 24.04, Python 3.11.

```bash
git clone --recurse-submodules https://github.com/tambal99/semantic-safe-bin-packing.git
cd semantic-safe-bin-packing && git checkout phase2-submission
python3.11 -m venv .venv && source .venv/bin/activate
pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
pip install -e .
PYTHONPATH=src:tests python -m pytest tests -q     # 106 passed; no data, no API key, no protocol flags exported
```

`requirements.txt` includes the packages of the Phase 2 collision check (`rtree`, `open3d`) and of
the IR-BPP baseline (`python-fcl`, `transforms3d`). The Stage B runs used the CUDA build of torch
2.11.0 for the exact collision check (with automatic CPU fallback, which was used whenever the GPU ran out of memory); the CPU
build is sufficient for the tests. Do not install `embreex`/`pyembree`.

## Reproducing the revised results

1. **Tables from the archived records (no data needed):**

   ```bash
   python audit/phase2/make_manuscript_tables.py results/phase2 <out_dir>
   ```

   writes `table_phase2_outcomes.tex`, `table_phase2_paired.tex`, `table_phase2_runtime.tex`
   (committed in `results/phase2/manuscript_tables/`; CI checks that they and the pilot tables are
   rebuilt identically from the raw records).
   `pilot_results.csv` itself is rebuilt from the raw records with `audit/phase2/build_pilot_tables.py`.

2. **Datasets (protocol v2):** download the meshes (`scripts/setup_datasets.py`, IR-BPP kitchen
   objects manually, see [data/README.md](data/README.md)); the v2 class labels and manual
   corrections are frozen in [`data/annotations_v2/`](data/annotations_v2/) (produced once by
   `scripts/relabel_classes.py`, prompt [`prompts/relabel_classes.txt`](prompts/relabel_classes.txt)).

3. **Episodes:** flags and the exact `run_benchmark.py` commands for the deterministic (`--llm replay`)
   and live LLM configurations are in [`results/phase2/reproduction.md`](results/phase2/reproduction.md).
   Deterministic configurations reproduce exactly; live LLM episodes do not, but every prompt,
   answer, latency and token count is stored in the raw records (`llm_decisions`).

## LLM

- Selection model `gemini-4-neon` (Google Gemini API, `google-genai` 1.73.1), API-default sampling,
  prompt `contextual_v1` ([template](results/phase2/prompts/contextual_v1_template.txt),
  [recorded calls](results/phase2/prompts/contextual_v1_examples.md)), up to 5 attempts, predeclared
  fallback to contextual DET (0 fallbacks in the pilot).
- The API key is read only from the environment (`GEMINI_API_KEY`, see `.env.example`).

## IR-BPP

IR-BPP (Zhao et al., ACM TOG 2023; https://github.com/alexfrom0815/IR-BPP, commit `0951c4c`) is
used unmodified with its released checkpoints: `kitchen` for Kitchen, `general` for OPA (see
[third_party/README.md](third_party/README.md); hashes in `data_manifest.csv`).

## Repository structure

```
src/semantic_packing/        packer (candidates, rules, collision validation, L0-L4 selectors),
                             IR-BPP adapter, dataset loaders (+ v2 relabel), metrics, simulation
experiments/run_benchmark.py episode runner (all configurations)
audit/phase2/                Phase 2 tables, geometry/IR-BPP/simulation audits, proxy builders
tests/                       unit and regression tests (incl. test_sim_orientation.py)
data/annotations_v2/         frozen v2 class labels and manual corrections
prompts/                     relabel prompt (v2) and prompts of the previous release
results/phase2/              EVIDENCE OF THE REVISED MANUSCRIPT
results/phase01/             data v2 preparation and rule audit (input to phase2)
results/ (other folders)     superseded earlier experiments, see results/README.md
docs/figures/                Figure 2 (architecture_v2.*)
docs/archive/v1_release/     documentation of the previous release (protocol v1)
```

## Earlier versions

The previous public release (protocol v1: 420 runs, `gemini-2.5-flash-lite`, Tables 1–2, index η;
the original submission used `gemini-2.5-flash`) is still
runnable with the protocol flags unset; its documentation is in
[`docs/archive/v1_release/`](docs/archive/v1_release/README.md) and its archive in
`results/benchmark/` and `results/manuscript/`. Those results are superseded and are not
reported in the revised manuscript.

## Citation, license

Please cite the manuscript ([CITATION.cff](CITATION.cff)). Code: [MIT License](LICENSE). Datasets,
model weights and third-party material keep their own licenses
([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)): IR-BPP (MIT), YCB (CC BY 4.0), Objaverse
(per-object licenses), OPA-Pack class definitions (arXiv:2505.13339). The geometric candidate
generation is a port of the heightmap logic of IR-BPP.
