# Data

Third-party meshes are **not** included. This folder contains only files created for this work:

| File | Content |
|---|---|
| `annotations/llm_properties_cache.json` | frozen LLM property annotations (fragility, max. load, material): 584 entries covering every object of the three pools |
| `annotations/opa_annotations.json` | OPA-Pack class properties used by the OPA loader (copy to `opa_dataset/annotations.json`) |
| `annotations/dataset_manifest.json` | every mesh file used, with SHA-256 checksum (and Objaverse UID for OPA) |
| `splits/<dataset>.json` | the 10 stress-test instances per dataset: object ids in arrival order, frozen tags, masses |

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

## Semantic annotations

- YCB and IR-BPP: tag dictionaries in `src/semantic_packing/datasets/ycb.py` and `ir_bpp.py`.
- OPA: class properties in `annotations/opa_annotations.json`.
- All datasets: LLM property enrichment in `annotations/llm_properties_cache.json`.

Labels are frozen before any run; see `docs/methodology.md`.
