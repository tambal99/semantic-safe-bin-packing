# Data

Third-party meshes are **not** included. This folder contains only files created for this work:

| File | Content |
|---|---|
| `annotations/llm_properties_cache.json` | frozen LLM property annotations (fragility, max. load, material): 584 entries covering every object of the three pools (491 from the first submission with `gemini-2.5-flash`, 93 added with `gemini-2.5-flash-lite`: 92 OPA, 1 YCB; see `docs/archive/v1_release/limitations.md`) |
| `annotations/opa_annotations.json` | OPA-Pack class properties used by the OPA loader (copy to `opa_dataset/annotations.json`) |
| `annotations/dataset_manifest.json` | every mesh file used, with SHA-256 checksum (and Objaverse UID for OPA) |
| `splits/<dataset>.json` | previous release (protocol v1) only: the 10 stress-test instances per dataset: object ids in arrival order, frozen tags, masses |
| `annotations_v2/class_labels.json` | **revised evaluation (protocol v2):** class labels from `gemini-4-neon`, with prompts and raw responses (`scripts/relabel_classes.py`, prompt `prompts/relabel_classes.txt`) |
| `annotations_v2/label_corrections.json` | **revised evaluation:** manual label corrections with reasons |

The revised evaluation (`results/phase2/`) uses `annotations_v2/` with rescaling and mass clipping (per-object result: `results/phase01/preprocessing_manifest.csv`); its sampled instances are stored in the raw records (`results/phase2/pilot_raw/`).

## Expected layout

```
data/
├── YCB_Dataset/<object_id>/{poisson,tsdf,google_16k}/...      98 objects with a mesh
├── ir_bpp/kitchen/{shape_vhacd/,pointCloud/,id2shape.pt,...}   120 objects
└── opa_dataset/{annotations.json,kitchen/,hardware_and_stationery/,daily_necessities/}  342 meshes
```

Set `SEMPACK_DATA` to use another location. `python scripts/setup_datasets.py --check` verifies all
files against the manifest. It also reports extra meshes: the loaders read every mesh present, so
extra objects would change the object pool and therefore the sampled instances.

## Sources

| Dataset | Source | How to obtain | License |
|---|---|---|---|
| YCB object set (Calli et al., ICAR 2015) | https://www.ycbbenchmarks.com/ | `python scripts/setup_datasets.py --download-ycb` (official server; Berkeley `poisson`/`tsdf` meshes, Google 16k meshes for 3 objects) | CC BY 4.0 |
| IR-BPP kitchen set (Zhao et al., ACM TOG 2023) | https://github.com/alexfrom0815/IR-BPP (dataset link in its README) | download the `kitchen` dataset and place it as `data/ir_bpp/kitchen/` | distributed by the IR-BPP authors; no separate dataset license stated, therefore not redistributed here |
| OPA-Pack-derived set | class list and properties: OPA-Pack (arXiv:2505.13339); meshes: Objaverse 1.0 | `pip install objaverse; python scripts/setup_datasets.py --download-opa` (downloads exactly the UIDs in the manifest and records each object's license in `opa_dataset/objaverse_licenses.json`) | per-object Creative Commons licenses (Objaverse) |

The OPA loader converts each mesh to metres on first use and caches it in
`data/opa_dataset/_scaled_cache/`.

## Experimental object pools

| Dataset | Objects available to the loader | Notes |
|---|---|---|
| YCB-Stress | 98 | YCB objects for which a usable mesh exists (Berkeley `poisson`/`tsdf`, Google 16k for 3 objects) |
| IR-BPP-Kitchen-Stress | 120 | the IR-BPP kitchen set; masses = mesh volume × category density (200–800 kg/m³) |
| OPA-Full-Stress | 342 meshes, 69 classes | kitchen 143 meshes, hardware and stationery 100, daily necessities 99; 4–5 meshes per class |

The counts are the entries of `annotations/dataset_manifest.json` and equal the `freeze.n_objects`
values in `results/benchmark/run_metadata.json`. They are the pools available to the loaders, not
the number of objects packed in a trial and not the size of the source benchmarks.

**OPA-Pack and Objaverse.** OPA-Full-Stress is derived from OPA-Pack (arXiv:2505.13339) but does
not use its meshes. From OPA-Pack it takes the 69 object classes, their grouping into three
subsets and the per-class semantic properties (`annotations/opa_annotations.json`). For each class,
4–5 meshes were taken from Objaverse 1.0 by class name; their UIDs, files and SHA-256 checksums are
in the manifest. Every mesh of a class inherits the class properties. Mesh units are detected
heuristically and masses are density class × mesh volume (see `docs/archive/v1_release/limitations.md`). Per seed,
the sampler first draws one mesh per class, so a trial sees at most one mesh of each class.

**Sampling.** The stress-test sampling procedure (quotas, overlapping categories, seeds, object
order) is described in `docs/archive/v1_release/methodology.md`. The resulting 10 instances per dataset are stored in
`splits/<dataset>.json` and are identical to the `batch_ids` of the archived records (checked by
the tests).

## Semantic annotations

- YCB and IR-BPP: tag dictionaries in `src/semantic_packing/datasets/ycb.py` and `ir_bpp.py`.
- OPA: class properties in `annotations/opa_annotations.json`.
- All datasets: LLM property enrichment in `annotations/llm_properties_cache.json`.

Labels are frozen before any run; see `docs/archive/v1_release/methodology.md`.
