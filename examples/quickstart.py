"""
Minimal example without datasets or API key: pack eight synthetic objects with L0 (geometry
only) and L1 (deterministic semantic rules) and compare the semantic metrics.

  python examples/quickstart.py
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from semantic_packing.schemas import Item, Container                          # noqa: E402
from semantic_packing.packing.packer import UnifiedPacker, LLMSelector         # noqa: E402
from semantic_packing.evaluation import metrics, extended                     # noqa: E402

OBJECTS = [  # id, extents (m), mass (kg), tags
    ("wine_glass", (0.08, 0.08, 0.15), 0.25, ["glass", "fragile"]),
    ("plate", (0.20, 0.20, 0.03), 0.40, ["ceramic", "fragile"]),
    ("cast_iron_pan", (0.24, 0.24, 0.05), 2.00, ["metal"]),
    ("canned_food", (0.08, 0.08, 0.11), 0.45, ["metal", "cylindrical"]),
    ("kitchen_knife", (0.25, 0.04, 0.02), 0.15, ["sharp", "metal"]),
    ("scissors", (0.18, 0.07, 0.02), 0.10, ["sharp"]),
    ("orange", (0.08, 0.08, 0.08), 0.20, ["spherical"]),
    ("cereal_box", (0.19, 0.07, 0.20), 0.50, ["rectangular", "stackable"]),
]


def make_items(folder):
    items = []
    for oid, ext, mass, tags in OBJECTS:
        path = Path(folder) / f"{oid}.obj"
        trimesh.creation.box(extents=ext).export(str(path))
        vol = float(np.prod(ext))
        items.append(Item(id=oid, mesh_path=str(path), volume_m3=vol, mass_kg=mass, aabb=ext,
                          allowed_rot_ids=list(range(24)), tags=list(tags),
                          density_kg_m3=mass / vol, fill_ratio=0.8))
    return items


def main():
    container = Container(id="Box", size=(0.32, 0.32, 0.20), payload_limit_kg=100.0)
    with tempfile.TemporaryDirectory() as tmp:
        LLMSelector.CACHE_FILE = str(Path(tmp) / "properties.json")   # no LLM, no cached properties
        for level in (0, 1):
            items = make_items(tmp)
            res = UnifiedPacker("DBLF", level, None).pack_items(items, container)
            viol, _ = metrics.evaluate_violations(res, items, container)
            scs = metrics.evaluate_6side_semantic_score(res, items)
            print(f"\nL{level} DBLF: packed {len(res.placements)}/{len(items)}, Viol={viol}, SCS={scs:.1f}%, "
                  f"U={100 * extended.utilization(res, items, container):.1f}%")
            for p in res.placements:
                print(f"   {p.item_id:14s} at ({p.pose.x:.2f}, {p.pose.y:.2f}, {p.pose.z:.2f}) m, rotation {p.rotation_idx}")


if __name__ == "__main__":
    main()
