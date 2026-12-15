> **Archived documentation of the previous release (protocol v1: 420 runs, `gemini-2.5-flash-lite`).**
> It does not describe the revised manuscript, whose evidence is in [`results/phase2/`](../../../results/phase2/);
> see the [main README](../../../README.md). Kept unchanged except for this note and the link paths.

# Semantic Safety in Robotic 3D Bin Packing Through Multi-Level LLM Reasoning

Research code and archived results for the manuscript

> U. Tukhtapulatov, I. Atadjanov, A. Abdulali. *Semantic Safety in Robotic 3D Bin Packing Through
> Multi-Level LLM Reasoning.* Manuscript under review.

Repository: https://github.com/tambal99/semantic-safe-bin-packing

This repository contains the code that produced the results of the revised manuscript, the archived
per-instance records of those runs, and scripts that regenerate every manuscript table offline. It
is a release of the evaluated implementation, not a further development of the method.

## Overview

A semantic layer operates above heightmap-based geometric candidate generation. The geometric layer
produces feasible placements and ranks them with one of three heuristics (DBLF, FirstFit,
Heightmap). Object properties (fragility, load capacity, sharpness, rollability) then restrict and
guide the choice among those candidates. The LLM never produces a pose: it can only choose among
candidates that are geometrically feasible and have passed the deterministic rules. Five
semantic-integration levels (L0–L4) are evaluated on stress-test variants of YCB, IR-BPP-Kitchen
and an OPA-Pack-derived object set, and compared with the learned packing policy IR-BPP [5].
Physical stability is evaluated separately, after planning, in PyBullet.

## Architecture

![Multi-level candidate selection architecture](../../figures/architecture.png)

Manuscript Figure 2 ([PDF](../../figures/architecture.pdf)). All levels share the same geometric
candidate generation; they differ in which information may influence the choice among feasible
candidates.

### Geometric candidates (all levels)

- Container 0.32 × 0.32 × 0.20 m. Heightmap at 1 cm resolution; candidate origins on a 2 cm
  action grid; 24 axis-aligned rotations, of which rotations with identical bounding-box extents
  (rounded to 1 mm) are evaluated once.
- A rotation whose horizontal extent exceeds the container is invalid (container-fit check).
- Ranking scores, lower is better, with `cx, cy` the action-grid indices and `z` the candidate
  height:
  - DBLF: `0.02·(cx + cy) + 100·z`
  - FirstFit: `cx + cy`, i.e. successive anti-diagonals of the grid; ties keep the stable
    generation order (rotation, then `cx`, then `cy`)
  - Heightmap (HM): `0.02·(cx + cy) + 100·Σ heights after placement` over the object's rectangular
    bounding-box cells
- Scores are rounded to six decimals before sorting.

### Levels

| Level | Candidates | Selection | LLM placement calls |
|---|---|---|---|
| L0 | one heuristic, all 24 rotations | best-ranked candidate | none |
| L1 | one heuristic, object-specific admissible rotations | best-ranked candidate that passes the hard rules | none |
| L2 | as L1 | the LLM compares the first two passing candidates only if they are ambiguous: \|s₁ − s₂\| ≤ 0.05 (raw score units of the heuristic; for FirstFit this means equal scores) **and** their positions are ≥ 5 cm apart; otherwise the first candidate is kept | only when ambiguous |
| L3 | best passing candidate of DBLF, FirstFit and HM | candidates closer than 2 cm are de-duplicated; the LLM selects if ≥ 2 distinct candidates remain | when ≥ 2 candidates remain |
| L4 | top-3 passing candidates of each heuristic (≤ 9) | positional de-duplication (< 2 cm; the candidate with the lower raw score is kept); if the remaining candidates span ≥ 5 cm (maximum pairwise distance), the LLM selects among all of them, otherwise the candidate with the lowest raw score is kept | when the candidates are spread out |

L4 performs positional de-duplication and a spread (diversity) check only; it does not cluster
candidates. Raw scores of different heuristics are not on a common scale, so the L4
de-duplication and fallback compare values with different units (a limitation stated in the
manuscript).

### Semantic rules (L1–L4)

At L1–L4 each object may only take its admissible orientations. These are assigned by the dataset
loaders from the object's tags (for example, fragile objects stay upright). A candidate is
rejected if it

1. exceeds the load capacity of a supporting object;
2. places an object heavier than 0.2 kg on a support with enriched fragility > 0.7;
3. places a sharp object next to a fragile (fragility > 0.7) or rollable object, or a fragile or
   rollable object next to a sharp one;
4. places a rollable object on another object without at least one lateral support.

The rules use the local placement context: all bottom supports (2 cm height tolerance) and one
recorded neighbour or wall per lateral side (2 cm proximity; walls within 5 mm). The lateral
context keeps the last matching neighbour per side, so it is not an exhaustive neighbourhood
test. If no candidate passes, the object is skipped.

## Metrics

| Metric | Definition |
|---|---|
| **U** (AABB-based utilization) | Σ axis-aligned bounding-box volumes of the packed objects at their placed orientation / container volume, capped at 100 %. Used in Table 1 and in the index η. It includes the empty space around irregular objects, so it is not the fraction of the container filled with material. Record field `uti`. |
| **U_mesh** (mesh-based utilization) | Σ mesh volumes of the packed objects / container volume. Used for the IR-BPP comparison, because tilted IR-BPP poses have overlapping AABBs (their AABB-based U is about 98 %). Record field `uti_mesh`. |
| **Viol** (stacking violations) | events of two stacking checks on the planned poses: an object resting on a support whose estimated load capacity it exceeds, and an object heavier than 0.2 kg resting on a fragile support. Contacts: horizontal AABB overlap and 1 cm vertical tolerance. Capacity proxy: 0.3 kg for supports tagged fragile, glass, ceramic or concave, 10 kg otherwise. One pair can contribute two events. Adjacency is not part of Viol. |
| **NeighViol** | unique pairs of a sharp object side-adjacent (< 3 cm) to a rollable or fragile object. Reported in the full tables, not in the manuscript. |
| **SCS** (Semantic Compatibility Score) | percentage of packed objects without an unsafe local relation within 3 cm (sharp–fragile, sharp–rollable, object > 1 kg on a fragile object). Skipped objects are not in the denominator. |
| **Stab** (post-simulation translational stability) | all packed objects are placed in PyBullet (convex hulls, assigned masses) and simulated for 10 s at 240 Hz; percentage of objects displaced by < 2 cm. Rotation is not included. PyBullet is used only for evaluation; nothing is fed back to planning. |
| **Fragile fall rate** | per instance: fragile-tagged packed objects whose height drops by > 2 cm in that simulation, divided by the fragile-tagged packed objects; then the mean over instances. A proxy, not a breakage measurement. |
| **η** (baseline-normalized joint safety–compactness index) | η = (SCS_q / SCS_b(q)) · (U_q / U_b(q)), from configuration means over the ten seeds. b(q) is the L0 run of the same heuristic for L1/L2, and the L0 method with the highest mean U for L3/L4. A descriptive index, not an optimization objective. |
| **Runtime** | wall-clock time per processed object: candidate generation, rules and LLM calls including retries (for IR-BPP also network inference and in-loop simulation). The final stability simulation is excluded. |

The thresholds of the L1 filter and of the metrics differ; see
[docs/limitations.md](limitations.md).

## Datasets

| Dataset | Experimental pool | Provenance |
|---|---|---|
| YCB-Stress | 98 YCB objects with a usable mesh | YCB object set (Calli et al.); tags in the loader |
| IR-BPP-Kitchen-Stress | 120 irregular kitchen objects | kitchen set of IR-BPP (Zhao et al.); masses estimated from mesh volume |
| OPA-Full-Stress | 342 meshes in 69 classes (kitchen 143, hardware and stationery 100, daily necessities 99; 4–5 meshes per class) | class list and class properties from OPA-Pack (arXiv:2505.13339); meshes from Objaverse 1.0, not the original OPA-Pack meshes |

Pool sizes are the objects available to the loaders, not the number packed per trial. Each trial
samples 30 objects with the stress-test procedure: at least 4 fragile, 3 heavy non-fragile
(≥ 0.3 kg), 2 rollable or spherical and 2 sharp objects, then random filling and shuffling. For
OPA, one mesh per class is drawn first. Seeds are 0–9, and all configurations of a seed receive
the same object sequence. Details, including how overlapping categories are handled:
[data/README.md](../../../data/README.md) and
[docs/methodology.md](methodology.md#stress-test-sampling).

Third-party meshes are not redistributed. The repository contains the frozen annotations, a
SHA-256 manifest of every mesh (with Objaverse UIDs) and the sampled instances (`data/splits/`).

## Installation

Tested on Ubuntu 24.04, Python 3.11, CPU only.

```bash
git clone --recurse-submodules https://github.com/tambal99/semantic-safe-bin-packing.git
cd semantic-safe-bin-packing
python3.11 -m venv .venv
source .venv/bin/activate
pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
pip install -e .
python -m pytest -q          # no datasets and no API key needed
```

Pinned versions (`requirements.txt`): numpy 2.4.4, scipy 1.17.1, trimesh 4.11.5, pybullet 3.2.7,
torch 2.11.0 (CPU), google-genai 1.73.1. Do not install `embreex`/`pyembree`: trimesh would then
use a different ray caster than the one used for the reported experiments.

## Reproducing the manuscript

There are three modes, from cheapest to most expensive (details in
[docs/reproducibility.md](reproducibility.md)):

| Mode | Command | Needs | What it does |
|---|---|---|---|
| 1. Regenerate tables from the archive | `python experiments/reproduce_paper.py --offline` | nothing | aggregates the archived records into all tables and Figures 4 and 6, and checks them against the archived tables and every value against the manuscript |
| 2. Replay with cached LLM responses | `python experiments/reproduce_paper.py --replay` | datasets, IR-BPP code and weights | re-runs all 420 runs, answers LLM choices from the archived responses, and compares every record with the archive |
| 3. New experiments | `python experiments/run_benchmark.py ... --llm live` | datasets, IR-BPP, API key | makes new LLM requests; LLM levels reproduce only statistically |

Mode 1 regenerates the following from `results/benchmark/*.jsonl` (archived copies in
`results/manuscript/`):

| Manuscript item | Output |
|---|---|
| Table 1 (stress-test results) | `table1_cross_dataset.{csv,tex}` |
| Table 2 (safety–compactness index η) | `table2_cost_benefit.{csv,tex}` |
| Comparison with IR-BPP | `table_irbpp_comparison.{csv,tex}` |
| Time per processed object (mean, P95) | `table_runtime.{csv,tex}` |
| Fragile-object fall rate | `table_fragile_fall_rate.{csv,tex}` |
| Figure 4 (SCS by reasoning level) | `fig4_scs_by_level.{pdf,png}` |
| Figure 6 (η by reasoning level) | `fig6_eta_index.{pdf,png}` |
| all values next to the published ones | `comparison.csv` |

Mode 1 also writes the full tables with standard deviations, NeighViol and runtime components
(`table_benchmark`, `table_runtime`, `table_stability`, archived in `results/benchmark/tables/`).
To generate only the manuscript items, run `python scripts/manuscript_tables.py`.

Mode 2 was run for this release: all 420 archived records were reproduced identically, and all
1,672 archived LLM prompts were matched exactly. It takes several hours on one CPU; OPA takes the
longest and needs up to about 10 GB RAM per process.

Two manuscript figures are not generated from this archive. Figure 5 (qualitative examples) was
produced under the initial experimental protocol. Figure 2 is the authors' drawing
(`docs/figures/`).

### Dataset preparation (modes 2 and 3)

```bash
python scripts/setup_datasets.py --download-ycb      # official YCB server
python scripts/setup_datasets.py --download-opa      # Objaverse objects (pip install objaverse)
# IR-BPP kitchen objects: manual download, see data/README.md
python scripts/setup_datasets.py --check             # SHA-256 check against the manifest
```

The IR-BPP baseline also needs the IR-BPP source code (git submodule `third_party/IR-BPP`, pinned
commit) and the released pretrained weights (see [third_party/README.md](../../../third_party/README.md)).

### Running individual configurations

```bash
python examples/quickstart.py      # 8 synthetic objects, L0 and L1, no data or key needed

# deterministic configurations
python experiments/run_benchmark.py --dataset ir_bpp_kitchen --configs DBLF_L0,DBLF_L1 --seeds 0
# an LLM level, answered from the archived responses (default: --llm replay)
python experiments/run_benchmark.py --dataset ycb --configs META_L3 --seeds 0-9
# an LLM level with new API requests (needs GEMINI_API_KEY)
python experiments/run_benchmark.py --dataset opa --configs META_L4 --seeds 0-9 --llm live
```

Datasets: `ycb`, `ir_bpp_kitchen`, `opa`. Configurations: `DBLF_L0`, `FIRSTFIT_L0`, `HM_L0`,
`DBLF_L1`, `FIRSTFIT_L1`, `HM_L1`, `DBLF_L2`, `FIRSTFIT_L2`, `HM_L2`, `META_L3`, `META_L4`, `REF5`,
`REF5_L1`, `REF5_LLM` (or `all`). New results go to `results/new/<dataset>/`, never into
`results/benchmark/`.

## IR-BPP comparison

`REF5`, `REF5_L1` and `REF5_LLM` run IR-BPP [5] (Zhao et al., ACM TOG 2023;
https://github.com/alexfrom0815/IR-BPP, commit `0951c4c`) on the same object sequences. It uses
its released online policies: `kitchen_online.pt` for IR-BPP-Kitchen and `general_online.pt` for
YCB and OPA. There are three variants:
- IR-BPP alone;
- with our L1 rules (the highest-Q rule-passing candidate);
- with L1 rules plus LLM selection among up to three rule-passing candidates.

The IR-BPP code and weights are used unmodified, without retraining. The setting differs from
IR-BPP's own: the bin is 0.20 m high instead of 0.30 m, objects can be skipped, poses are
planar-stable with eight yaw rotations, and physics runs in the loop. Settled poses are not
checked against the container bounds. See
[docs/methodology.md](methodology.md#ir-bpp-baseline) and
[docs/limitations.md](limitations.md).

## LLM configuration

- Model `gemini-2.5-flash-lite` (Google Gemini API, `google-genai`), API-default generation
  parameters (temperature not set), one user message per call, no system prompt. The first
  submission used `gemini-2.5-flash`, which is no longer available to new API projects.
- Prompt templates: [prompts/](../../../prompts); recorded requests and responses:
  [prompts/examples.md](../../../prompts/examples.md). Every placement-selection prompt and answer of the
  archived runs is stored in the records (`llm_decisions`).
- Object properties are frozen before any run (`data/annotations/llm_properties_cache.json`);
  no property request is made during the experiments.
- The API key is read only from the environment (`GEMINI_API_KEY`, see `.env.example`).

## Excerpt of the archived results

Mean ± standard deviation over the 10 seeds. U is AABB-based (manuscript Table 1); U_mesh is
mesh-based (IR-BPP comparison). The complete tables are in `results/manuscript/` and
`results/benchmark/tables/`.

| Dataset | Configuration | U (%) | U_mesh (%) | Viol ↓ | SCS (%) ↑ | Stab (%) ↑ |
|---|---|---|---|---|---|---|
| YCB-Stress | L0 DBLF | 78.9 ± 10.6 | 39.9 ± 4.4 | 1.5 ± 1.6 | 74.6 ± 11.5 | 44.2 ± 11.9 |
| YCB-Stress | L1 DBLF | 72.0 ± 13.0 | 36.8 ± 4.6 | 0.5 ± 1.0 | 84.0 ± 7.5 | 58.0 ± 10.5 |
| YCB-Stress | L3 Meta-Agent | 72.9 ± 11.2 | 36.8 ± 4.5 | 0.6 ± 1.0 | 88.8 ± 9.6 | 41.3 ± 13.3 |
| YCB-Stress | IR-BPP [5] | – | 41.1 ± 4.1 | 0.8 ± 1.1 | 75.5 ± 8.9 | 35.5 ± 15.9 |
| IR-BPP-Kitchen-Stress | L0 DBLF | 70.0 ± 3.1 | 45.5 ± 4.3 | 4.5 ± 3.4 | 30.7 ± 16.8 | 30.4 ± 11.3 |
| IR-BPP-Kitchen-Stress | L1 DBLF | 63.5 ± 6.3 | 39.6 ± 4.9 | 0.6 ± 1.4 | 47.5 ± 18.8 | 42.5 ± 14.6 |
| IR-BPP-Kitchen-Stress | L3 Meta-Agent | 62.7 ± 10.9 | 40.5 ± 6.4 | 0.6 ± 1.0 | 42.2 ± 18.7 | 44.0 ± 8.7 |
| IR-BPP-Kitchen-Stress | IR-BPP [5] | – | 57.7 ± 6.3 | 8.6 ± 6.2 | 26.1 ± 10.3 | 47.5 ± 17.5 |
| OPA-Full-Stress | L0 DBLF | 80.2 ± 13.8 | 43.5 ± 11.4 | 1.6 ± 2.6 | 56.5 ± 12.7 | 19.8 ± 5.4 |
| OPA-Full-Stress | L1 DBLF | 67.0 ± 12.7 | 34.5 ± 7.2 | 0.3 ± 0.7 | 67.3 ± 20.8 | 28.8 ± 9.6 |
| OPA-Full-Stress | L3 Meta-Agent | 64.5 ± 13.9 | 33.7 ± 8.7 | 0.2 ± 0.4 | 73.5 ± 17.8 | 27.6 ± 9.5 |
| OPA-Full-Stress | IR-BPP [5] | – | 34.0 ± 8.8 | 1.1 ± 2.8 | 54.4 ± 20.6 | 22.7 ± 9.3 |

AABB-based U is not reported for IR-BPP because its tilted, simulated poses have overlapping
AABBs. With ten seeds per dataset, most differences among L1–L4 are not resolved. The level with
the highest mean SCS differs between datasets, and additional LLM involvement does not
consistently improve on L1.

## Repository structure

```
src/semantic_packing/
  packing/packer.py            heightmap candidate generation, hard rules, LLM selector, L0-L4
  baselines/ir_bpp_adapter.py  IR-BPP [5] on our instances (+ L1 rules / LLM plug-in)
  datasets/                    YCB, IR-BPP kitchen and OPA-derived loaders; stress-test sampling
  evaluation/                  metrics (U, U_mesh, Viol, NeighViol, SCS, stability), timing
  llm/replay.py                offline replay of archived LLM responses
  experiment.py                experiment protocol (labels, sampling, configurations, records)
experiments/                   run_benchmark.py, reproduce_paper.py
scripts/                       manuscript_tables.py, generate_tables.py, verify_reproduction.py,
                               setup_datasets.py
configs/experiment.yaml        protocol parameters (checked against the code by the tests)
prompts/                       prompt templates and recorded request/response examples
data/                          frozen annotations, dataset manifest (SHA-256), sampled instances
results/benchmark/             archived per-instance records, run metadata, full tables
results/manuscript/            manuscript tables and Figures 4/6 regenerated from the archive
docs/                          methodology, reproducibility, limitations, Figure 2
third_party/                   IR-BPP (submodule), compatibility shim, weights location
tests/                         unit, regression and reproduction tests (no data needed)
```

## Limitations

See [docs/limitations.md](limitations.md). In short:
- semantic metrics refer to planned poses; physical stability is evaluated only after planning,
  and there is no replanning or recovery when an object moves;
- the L1 filter and the metrics use different tolerances and property sources;
- IR-BPP settled poses are not checked against the container bounds;
- the compared methods differ in orientations, physics and bin height;
- the OPA object set is reconstructed from Objaverse, and part of the annotations are LLM
  estimates;
- the hosted LLM is not deterministic;
- the prompt that produced the YCB/IR-BPP binary tags was not recovered;
- the results rest on 10 instances per dataset.

## Citation

If you use this code, please cite the manuscript (see [CITATION.cff](../../../CITATION.cff)). Publication
details will be added after acceptance.

## License and acknowledgments

The code in this repository is released under the [MIT License](../../../LICENSE). Datasets, model weights
and archived third-party material are not covered by this license. Third-party components keep
their own licenses (see [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md)):
- IR-BPP (MIT License, © 2026 Hang Zhao);
- YCB object set (CC BY 4.0);
- Objaverse objects (per-object licenses);
- OPA-Pack class definitions (arXiv:2505.13339).

The geometric candidate generation is a port of the heightmap logic of IR-BPP.
