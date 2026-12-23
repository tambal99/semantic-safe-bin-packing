"""
Loader for the OPA-Pack-derived object set (OPA-Full-Stress).

The object classes and their property annotations follow OPA-Pack (Object-Property-Aware
Robotic Bin Packing, arXiv:2505.13339). The meshes are Objaverse objects selected by class
name (see scripts/setup_datasets.py and data/README.md); annotations.json holds the class
properties. Mesh units are detected per object and converted to metres; masses are
density x volume. Converted meshes are cached in <root>/_scaled_cache/.

    from semantic_packing.datasets.opa import OPALoader
    variants = OPALoader("data/opa_dataset", subset=None).load_variants_by_class()
"""

import os
import json
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional, Union

from ..schemas import Item
from ..geometry.extractor import GeometryExtractor


# density_level -> density_kg_m3 mapping
# 0: bread, donut (~100 kg/m³)
# 1: soft foods (~200 kg/m³)
# 2: fruits, candles (~400 kg/m³)
# 3: hollow glass: bottles, wine glasses (~700 kg/m³)
# 4: ceramics: mugs, plates (~1200 kg/m³)
# 5: steel: knife, skillet, tools (~7800 kg/m³)
DENSITY_MAP = {
    0: 100,
    1: 200,
    2: 400,
    3: 700,
    4: 1200,
    5: 7800,
}

# Subset name normalization: annotations.json uses these names,
# but the folder structure may differ (e.g., "hardware_and_stationery" vs "hardware")
SUBSET_FOLDER_MAP = {
    "kitchen": "kitchen",
    "hardware_and_stationery": "hardware_and_stationery",
    "hardware": "hardware_and_stationery",
    "daily_necessities": "daily_necessities",
    "daily": "daily_necessities",
}

# Upright-sensitive class names (must stay upright)
UPRIGHT_CLASSES = {
    "cup", "mug", "wine glass", "bottle", "vase", "candle",
    "glass", "jar", "pitcher", "jug",
}

# Rollable class names
ROLLABLE_CLASSES = {
    "apple", "orange", "tomato", "lemon", "fig", "strawberry",
    "ball", "orange", "peach", "plum",
}


# SEMPACK_OPA_PREP=v2 (OPA rerun, 24 Dec 2026). The original loader concatenated the GLB
# geometries without their scene-graph transforms, so the parts of 75 of the 342 GLBs were misplaced,
# 33 lost their proportions, and the up axis depended on the exporter. v2 assembles the scene with its
# node transforms (trimesh Scene.dump). It turns the glTF Y-up frame into the planner's Z-up frame,
# drops texture data and cleans the mesh (geometry.mesh.clean_mesh). Without the variable the loader
# is unchanged.
OPA_PREP = os.getenv("SEMPACK_OPA_PREP", "")
Y_UP_TO_Z_UP = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=float)


def load_glb_v2(path: str):
    import trimesh as _trimesh
    from ..geometry.mesh import clean_mesh
    sc = _trimesh.load(path, force="scene")
    parts = []
    for node in sc.graph.nodes_geometry:
        T, gname = sc.graph[node]
        g = sc.geometry[gname]
        if isinstance(g, _trimesh.Trimesh) and len(g.faces):
            parts.append(_trimesh.Trimesh(_trimesh.transform_points(g.vertices, T), g.faces, process=False))
    if not parts:
        raise ValueError(f"{path}: no triangle geometry")
    m = _trimesh.util.concatenate(parts)
    m.apply_transform(Y_UP_TO_Z_UP)
    m = clean_mesh(m)
    m.apply_translation(-m.bounds.mean(axis=0))
    return m


class OPALoader:
    """
    OPA-Pack Dataset loader.
    Loads GLB meshes from the OPA dataset with proper tags and mass estimation.
    """

    def __init__(
        self,
        dataset_root: str = "dataset_loader/opa_dataset",
        subset: Optional[str] = None,
        max_per_class: Optional[int] = 1,
    ):
        self.dataset_root = Path(dataset_root)
        self.subset = subset
        self.max_per_class = max_per_class

        if not self.dataset_root.exists():
            raise FileNotFoundError(
                f"OPA dataset not found: {self.dataset_root}"
            )

        annotations_path = self.dataset_root / "annotations.json"
        if not annotations_path.exists():
            raise FileNotFoundError(
                f"annotations.json not found: {annotations_path}"
            )

        with open(annotations_path, "r") as f:
            self.annotations = json.load(f)

        self.objects = self.annotations.get("objects", {})

        # Cache dir for pre-scaled meshes (so TwoLevelGeometry loads correct scale)
        self._cache_dir = self.dataset_root / "_scaled_cache"
        self._cache_dir.mkdir(exist_ok=True)
        print(f"OPA Loader initialized: {self.dataset_root} "
              f"(subset={subset}, max_per_class={max_per_class})")

    def load_all_items(self) -> List[Item]:
        print(f"\n{'='*60}")
        print("Loading OPA Dataset")
        if self.subset:
            print(f"   Subset: {self.subset}")
        print(f"{'='*60}")

        items = []

        for class_name, props in self.objects.items():
            # Filter by subset if specified
            if self.subset is not None:
                obj_subset = props.get("subset", "")
                # Normalize subset names for comparison
                requested = SUBSET_FOLDER_MAP.get(self.subset, self.subset)
                actual = SUBSET_FOLDER_MAP.get(obj_subset, obj_subset)
                if requested != actual:
                    continue

            # Find GLB files for this class
            glb_files = self._find_glb_files(class_name, props)
            if not glb_files:
                print(f"  {class_name}: no GLB files found")
                continue

            # Load up to max_per_class variants (None = all)
            limit = self.max_per_class if self.max_per_class is not None else len(glb_files)
            loaded = 0
            for glb_path in glb_files[:limit]:
                try:
                    item = self._load_single_item(class_name, glb_path, props)
                    if item:
                        items.append(item)
                        suffix = f" ({glb_path.name[:8]}...)" if self.max_per_class != 1 else ""
                        print(f"  {item.id}{suffix}")
                        loaded += 1
                except Exception as e:
                    print(f"  {class_name} ({glb_path.name[:8]}...): {e}")

            if loaded == 0:
                print(f"   {class_name}: all GLB variants failed")

        print(f"\nOPA: Loaded {len(items)} items")
        return items

    def load_variants_by_class(self) -> Dict[str, List[Item]]:
        """
        Load ALL GLB variants for each class.
        Returns dict: class_name -> [Item_variant1, Item_variant2, ...]
        Use this instead of load_all_items() when you want per-seed model diversity.
        """
        print(f"\n{'='*60}")
        print("Loading OPA Dataset (all variants per class)")
        if self.subset:
            print(f"   Subset: {self.subset}")
        print(f"{'='*60}")

        orig_max = self.max_per_class
        self.max_per_class = None  # load all GLB files per class

        variants: Dict[str, List[Item]] = {}

        for class_name, props in self.objects.items():
            if self.subset is not None:
                obj_subset = props.get("subset", "")
                requested = SUBSET_FOLDER_MAP.get(self.subset, self.subset)
                actual = SUBSET_FOLDER_MAP.get(obj_subset, obj_subset)
                if requested != actual:
                    continue

            glb_files = self._find_glb_files(class_name, props)
            if not glb_files:
                print(f"  {class_name}: no GLB files found")
                continue

            class_items = []
            for glb_path in glb_files:
                try:
                    item = self._load_single_item(class_name, glb_path, props)
                    if item:
                        class_items.append(item)
                        print(f"  {item.id}  ({glb_path.name[:16]})")
                except Exception as e:
                    print(f"  {class_name} ({glb_path.name[:8]}...): {e}")

            if class_items:
                variants[class_name] = class_items
            else:
                print(f"   {class_name}: all GLB variants failed")

        self.max_per_class = orig_max
        total = sum(len(v) for v in variants.values())
        print(f"\nOPA: Loaded {total} variants across {len(variants)} classes")
        return variants

    def _find_glb_files(self, class_name: str, props: Dict) -> List[Path]:
        """Find GLB files for a given class."""
        obj_subset = props.get("subset", "")
        # Try exact subset folder name first, then normalized
        subset_candidates = [obj_subset, SUBSET_FOLDER_MAP.get(obj_subset, obj_subset)]

        # Class name may have spaces -> folder uses underscores
        folder_name = class_name.replace(" ", "_")

        for subset_folder in subset_candidates:
            class_dir = self.dataset_root / subset_folder / folder_name
            if class_dir.exists() and class_dir.is_dir():
                glb_files = sorted(class_dir.glob("*.glb"))
                if glb_files:
                    return glb_files

        return []

    def _detect_unit_scale(self, max_dim_native: float) -> tuple:
        """
        Detect what unit the GLB author used (m, dm, cm, mm) by checking
        which unit puts the object's max dimension in a physically plausible
        range for packable household items: 3cm–60cm.

        Uses bounding box max (more reliable than volume for non-watertight meshes).
        Returns (linear_scale_factor, unit_name).
        """
        TARGET_MIN = 0.03  # 3 cm
        TARGET_MAX = 0.60  # 60 cm

        for lin_factor, unit in [(1.0, 'm'), (0.1, 'dm'), (0.01, 'cm'), (0.001, 'mm')]:
            max_dim_m = max_dim_native * lin_factor
            if TARGET_MIN <= max_dim_m <= TARGET_MAX:
                return lin_factor, unit

        # Fallback: smart_scale (normalize to 0.3m)
        return None, 'smart_scale'

    def _load_single_item(
        self, class_name: str, glb_path: Path, props: Dict
    ) -> Optional[Item]:
        """Load a single GLB item and convert to Item schema."""
        import trimesh as _trimesh

        density_level = props.get("density_level", 2)
        density_kg_m3 = DENSITY_MAP.get(density_level, 400)

        # Load raw mesh (no scaling yet) to detect units from bounding box
        if OPA_PREP == "v2":
            raw = load_glb_v2(str(glb_path))
        else:
            raw = GeometryExtractor.load_mesh(str(glb_path), smart_scale=False)
        max_dim_native = raw.extents.max()

        scale_factor, unit = self._detect_unit_scale(max_dim_native)

        if scale_factor is not None:
            # Apply detected unit conversion (native → meters)
            raw.apply_scale(scale_factor)
            raw.apply_translation(-raw.bounds[0])
            mesh = raw
        elif OPA_PREP == "v2":
            mesh = GeometryExtractor._apply_smart_scaling(raw)
            mesh.apply_translation(-mesh.bounds[0])
        else:
            # Fallback: smart_scale to 0.3m max
            mesh = GeometryExtractor.load_mesh(str(glb_path), smart_scale=True)

        # Geometry after correct scaling
        volume = GeometryExtractor.mesh_volume_m3(mesh)
        aabb = GeometryExtractor.aabb_sizes(mesh)

        # Mass = density × volume (now in m³), clamped to physical range
        mass = volume * density_kg_m3
        mass = max(0.005, min(5.0, mass))
        # Keep density consistent with actual mass/volume to avoid schemas.py warning
        density_kg_m3 = mass / max(volume, 1e-9)

        # Tags
        tags = self._props_to_tags(class_name, props)

        # Allowed rotations
        allowed_rots = self._determine_rotations(class_name, tags)

        # Item ID
        item_id = class_name.replace(" ", "_").title()
        if self.max_per_class != 1:
            item_id = f"{item_id}_{glb_path.stem[:8]}"

        print(f"   [{unit}] {class_name}: {aabb[0]:.3f}×{aabb[1]:.3f}×{aabb[2]:.3f}m  {mass:.3f}kg")

        # Save pre-scaled mesh so TwoLevelGeometry loads correct scale (smart_scale=False)
        cached_path = self._cache_dir / f"{item_id}.obj"
        if not cached_path.exists():
            mesh.export(str(cached_path))

        return Item(
            id=item_id,
            mesh_path=str(cached_path),
            volume_m3=volume,
            mass_kg=mass,
            aabb=aabb,
            allowed_rot_ids=allowed_rots,
            tags=tags,
            density_kg_m3=density_kg_m3,
            fill_ratio=0.75,
        )

    def _props_to_tags(self, class_name: str, props: Dict) -> List[str]:
        """Convert OPA properties to tag list."""
        tags = []

        # Subset tag
        subset = props.get("subset", "")
        if subset == "kitchen":
            tags.append("kitchen")
        elif subset in ("hardware_and_stationery",):
            tags.append("hardware")
        elif subset == "daily_necessities":
            tags.append("daily_necessity")

        # Direct boolean flags
        if props.get("sharp"):
            tags.append("sharp")
        if props.get("fragile"):
            tags.append("fragile")
            tags.append("delicate")
        if props.get("soft"):
            tags.append("soft")
        if props.get("edible"):
            tags.append("edible")
        if props.get("household_chemicals"):
            tags.append("household_chemicals")
        if props.get("medicine"):
            tags.append("medicine")
        if props.get("ignition_item"):
            tags.append("ignition_item")
        if props.get("flammable_item"):
            tags.append("flammable_item")

        # Density-derived tags
        density_level = props.get("density_level", 2)
        if density_level >= 4:
            tags.append("heavy")

        # Shape/behavior tags from class name
        name_lower = class_name.lower()
        if name_lower in ROLLABLE_CLASSES:
            tags.append("rollable")

        return tags

    def _determine_rotations(self, class_name: str, tags: List[str]) -> List[int]:
        """Determine allowed orientations based on class name and tags."""
        from ..geometry.rotations import Rotations24

        semantic = Rotations24.semantic_mapping()
        name_lower = class_name.lower()

        # Fragile upright-sensitive objects (cup, mug, wine glass, bottle, vase)
        if name_lower in UPRIGHT_CLASSES:
            return semantic["upright"]

        # Other fragile objects — upright only
        if "fragile" in tags or "delicate" in tags:
            return semantic["upright"]

        # Sharp/heavy tools — can lay on side
        if "sharp" in tags or "heavy" in tags:
            return semantic["upright"] + semantic["side"][:4]

        # Rollable spherical objects
        if "rollable" in tags:
            return semantic["upright"] + semantic["side"][:8]

        # Soft objects — any orientation
        if "soft" in tags:
            return semantic["upright"] + semantic["side"][:4]

        # Default: upright
        return semantic["upright"]


# === USAGE EXAMPLE ===
