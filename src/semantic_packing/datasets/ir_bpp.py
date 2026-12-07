"""
Loader for the IR-BPP kitchen object set (Zhao et al., ACM TOG 2023; dataset released with
https://github.com/alexfrom0815/IR-BPP). Used for IR-BPP-Kitchen-Stress.

Structure:
  ir_bpp/kitchen/
    ├── id2shape.pt          — maps int ID → shape name
    ├── test_sequence.pt     — pre-built test sequences
    ├── shape_vhacd/
    │   ├── objects/*.obj    — convex decomposed meshes
    │   ├── concave/*.obj    — bowls, cups, mugs
    │   └── board/*.obj      — flat boards
    └── pointCloud/          — not used (for RL agent)

Each .obj is one orientation of one shape.
Shape name pattern: "gd_mushroom_poisson_005_scaled.obj.smoothed"
Orientation suffix: "_0", "_1", "_2" etc.
"""

import os
import trimesh
import numpy as np
import torch
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from ..schemas import Item
from ..geometry.rotations import Rotations24


# ═══════════════════════════════════════════════════════════════
#  CATEGORY INFERENCE FROM FILENAME
# ═══════════════════════════════════════════════════════════════

# Known categories and their properties
KITCHEN_CATEGORIES = {
    # Fruits & food
    'apple':      {'category': 'fruit',     'fragile': True,  'tags': ['spherical', 'fragile', 'light']},
    'pear':       {'category': 'fruit',     'fragile': True,  'tags': ['fragile', 'light']},
    'orange':     {'category': 'fruit',     'fragile': True,  'tags': ['spherical', 'fragile', 'light']},
    'lemon':      {'category': 'fruit',     'fragile': True,  'tags': ['small', 'fragile', 'light']},
    'lime':       {'category': 'fruit',     'fragile': True,  'tags': ['small', 'fragile', 'light']},
    'avocado':    {'category': 'fruit',     'fragile': True,  'tags': ['fragile', 'light']},
    'egg':        {'category': 'food',      'fragile': True,  'tags': ['fragile', 'light', 'spherical']},
    'mushroom':   {'category': 'food',      'fragile': True,  'tags': ['fragile', 'light', 'complex_shape']},

    # Cans & containers
    'can':        {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'soup':       {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'tomato':     {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'spam':       {'category': 'can',       'fragile': False, 'tags': ['rectangular', 'stackable']},
    'hunts':      {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'campbells':  {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'progresso':  {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'hersheys':   {'category': 'can',       'fragile': False, 'tags': ['rectangular', 'stackable']},
    'sauerkraut': {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},
    'chopped':    {'category': 'can',       'fragile': False, 'tags': ['cylindrical', 'stackable']},

    # Bottles
    'v8':         {'category': 'bottle',    'fragile': False, 'tags': ['cylindrical', 'tall']},
    'vanilla':    {'category': 'bottle',    'fragile': False, 'tags': ['cylindrical', 'tall']},
    'icing':      {'category': 'bottle',    'fragile': False, 'tags': ['cylindrical']},
    'marmelade':  {'category': 'bottle',    'fragile': False, 'tags': ['cylindrical']},
    'advil':      {'category': 'bottle',    'fragile': False, 'tags': ['small', 'cylindrical']},

    # Dishware — ceramic: fragile, concave, ceramic (all used in FRAGILE_TAGS for violation check)
    'bowl':       {'category': 'dishware',  'fragile': True,  'tags': ['hollow', 'fragile', 'concave', 'ceramic']},
    'cup':        {'category': 'dishware',  'fragile': True,  'tags': ['hollow', 'fragile', 'concave', 'ceramic']},
    'mug':        {'category': 'dishware',  'fragile': True,  'tags': ['hollow', 'fragile', 'handle', 'ceramic']},

    # Kitchen utensils (sharp)
    'knife':      {'category': 'utensil',   'fragile': False, 'tags': ['sharp', 'flat']},
    'scissors':   {'category': 'utensil',   'fragile': False, 'tags': ['sharp', 'complex_shape']},
    'fork':       {'category': 'utensil',   'fragile': False, 'tags': ['sharp', 'flat']},
    'spatula':    {'category': 'utensil',   'fragile': False, 'tags': ['flat']},
    'peeler':     {'category': 'utensil',   'fragile': False, 'tags': ['sharp', 'small']},

    # Misc
    'ball':       {'category': 'sports',    'fragile': False, 'tags': ['spherical', 'rollable']},
    'softball':   {'category': 'sports',    'fragile': False, 'tags': ['spherical', 'rollable']},
    'baseball':   {'category': 'sports',    'fragile': False, 'tags': ['spherical', 'rollable']},
    'tennis':     {'category': 'sports',    'fragile': False, 'tags': ['spherical', 'rollable']},
    'marble':     {'category': 'sports',    'fragile': False, 'tags': ['spherical', 'small', 'rollable']},
    'rubber_duck':{'category': 'toy',       'fragile': False, 'tags': ['soft', 'light', 'complex_shape']},
    'rubik':      {'category': 'toy',       'fragile': False, 'tags': ['rectangular', 'small']},
    'camera':     {'category': 'electronics','fragile': True, 'tags': ['fragile', 'complex_shape']},
    'light_bulb': {'category': 'electronics','fragile': True, 'tags': ['fragile', 'glass']},
    'toilet_paper':{'category': 'household','fragile': False, 'tags': ['cylindrical', 'soft', 'light']},
    # Boards have sharp corners/edges — can damage adjacent fragile/rollable items
    'board':      {'category': 'board',     'fragile': False, 'tags': ['flat', 'rectangular', 'stackable', 'sharp']},
    'squeakin':   {'category': 'toy',       'fragile': False, 'tags': ['soft', 'light']},

    # BigBird items not matched by shorter keywords above
    'haagen':     {'category': 'food',      'fragile': True,  'tags': ['fragile', 'delicate']},
    'cookie_dough':{'category': 'food',     'fragile': True,  'tags': ['fragile', 'delicate']},
    'almonds':    {'category': 'food',      'fragile': False, 'tags': ['small', 'light']},
    'honey_roasted':{'category': 'food',    'fragile': False, 'tags': ['small', 'light']},
}


def infer_category(filename: str) -> Dict:
    """Infer object category and properties from filename."""
    name_lower = filename.lower()

    for keyword, props in KITCHEN_CATEGORIES.items():
        if keyword in name_lower:
            return props

    # Default: unknown medium object
    return {
        'category': 'unknown',
        'fragile': False,
        'tags': ['medium']
    }


def extract_shape_name(filename: str) -> str:
    """Extract clean shape name from .obj filename.

    Examples:
        'gd_mushroom_poisson_005_scaled.obj.smoothed_0.obj' → 'mushroom_005'
        '005_tomato_soup_can_0.obj' → 'tomato_soup_can'
        'modelNet_bowl_0002_0.obj' → 'bowl_0002'
        'board_0.obj' → 'board'
    """
    name = Path(filename).stem  # remove .obj

    # Remove common suffixes
    for suffix in ['_scaled.obj.smoothed', '_scaled.obj', '_scaled']:
        name = name.replace(suffix, '')

    # Remove orientation suffix (_0, _1, etc.) — last part after _
    parts = name.split('_')
    if parts and parts[-1].isdigit():
        orientation = parts[-1]
        name = '_'.join(parts[:-1])

    # Clean prefixes
    for prefix in ['gd_', 'bigbird_', 'kit_', 'modelNet_', 'shapeNet_']:
        if name.startswith(prefix):
            name = name[len(prefix):]

    # Remove long hash suffixes (shapeNet)
    clean_parts = []
    for part in name.split('_'):
        if len(part) > 20:  # hash
            continue
        clean_parts.append(part)
    name = '_'.join(clean_parts) if clean_parts else name

    return name


# ═══════════════════════════════════════════════════════════════
#  IR-BPP LOADER
# ═══════════════════════════════════════════════════════════════

class IRBPPLoader:
    """Loads IR-BPP Kitchen dataset as Item objects."""

    # Default density for mass estimation (plastic-like)
    DEFAULT_DENSITY = 500.0  # kg/m³

    def __init__(self, dataset_root: str, subset: str = "kitchen"):
        """
        Args:
            dataset_root: path to ir_bpp/ directory
            subset: 'kitchen', 'abc', 'blockout', 'cube_discrete'
        """
        self.dataset_root = Path(dataset_root) / subset
        self.subset = subset

        if not self.dataset_root.exists():
            raise FileNotFoundError(f"Dataset not found: {self.dataset_root}")

        self.shape_dirs = self._find_shape_dirs()
        self.id2shape = self._load_id2shape()

        print(f"IRBPPLoader: {subset} ({self.dataset_root})")
        print(f"   Shape dirs: {list(self.shape_dirs.keys())}")

    def _find_shape_dirs(self) -> Dict[str, Path]:
        """Find all shape_vhacd subdirectories."""
        vhacd_root = self.dataset_root / "shape_vhacd"
        dirs = {}

        if not vhacd_root.exists():
            return dirs

        # Check if files are directly in shape_vhacd or in subdirs
        has_subdirs = any(p.is_dir() for p in vhacd_root.iterdir())

        if has_subdirs:
            for subdir in sorted(vhacd_root.iterdir()):
                if subdir.is_dir():
                    dirs[subdir.name] = subdir
        else:
            dirs['all'] = vhacd_root

        return dirs

    def _load_id2shape(self) -> Optional[Dict]:
        """Load id2shape.pt mapping."""
        pt_path = self.dataset_root / "id2shape.pt"
        if pt_path.exists():
            try:
                data = torch.load(pt_path, map_location='cpu', weights_only=False)
                print(f"   id2shape: {len(data)} entries")
                return data
            except Exception as e:
                print(f"   id2shape load failed: {e}")
        return None

    def load_all_items(self, max_per_category: int = 50) -> List[Item]:
        """Load all objects from the dataset.

        Groups orientations of the same shape — picks orientation _0 (canonical).
        """
        print(f"\n{'='*60}")
        print(f"Loading IR-BPP {self.subset}")
        print(f"{'='*60}")

        items = []
        seen_shapes = set()

        for dir_name, dir_path in self.shape_dirs.items():
            cat_count = 0

            for obj_file in sorted(dir_path.glob("*.obj")):
                if cat_count >= max_per_category:
                    break

                # Extract shape name and check if we already have it
                shape_name = extract_shape_name(obj_file.name)

                # Only take canonical orientation (_0) — but NOT for the board/ directory,
                # where board_N.obj are distinct shapes (not orientation variants of board_0).
                if dir_name != 'board':
                    stem = obj_file.stem
                    parts = stem.split('_')
                    if parts and parts[-1].isdigit() and parts[-1] != '0':
                        continue  # skip non-canonical orientations
                else:
                    # For boards, use the full stem as unique shape_name so each board loads
                    shape_name = obj_file.stem  # e.g. 'board_3'

                if shape_name in seen_shapes:
                    continue
                seen_shapes.add(shape_name)

                try:
                    item = self._load_single_item(shape_name, obj_file, dir_name)
                    if item:
                        items.append(item)
                        cat_count += 1
                except Exception as e:
                    print(f"  {obj_file.name}: {e}")

        print(f"\nLoaded: {len(items)} objects from {self.subset}")
        return items

    def _load_single_item(self, shape_name: str, mesh_path: Path,
                          category_dir: str) -> Optional[Item]:
        """Load a single object as an Item."""

        # Load mesh
        mesh = trimesh.load(str(mesh_path), force='mesh')

        if mesh.is_empty:
            return None

        # Normalize: shift min corner to origin
        mesh.apply_translation(-mesh.bounds[0])

        # Get dimensions
        volume = float(mesh.volume) if mesh.is_watertight else float(mesh.convex_hull.volume)
        aabb = tuple(mesh.extents)

        # Skip tiny or huge objects
        max_dim = max(aabb)
        if max_dim < 0.005 or max_dim > 1.0:
            return None

        # Infer properties from filename
        props = infer_category(mesh_path.name)

        # Estimate mass from volume and density
        density = self.DEFAULT_DENSITY
        if props['category'] in ['can', 'bottle']:
            density = 800.0
        elif props['category'] in ['fruit', 'food']:
            density = 600.0
        elif props['category'] == 'sports':
            density = 300.0
        elif props['category'] == 'toy':
            density = 200.0
        elif props['category'] == 'board':
            density = 700.0

        mass = max(volume * density, 0.01)  # at least 10g

        # Determine rotations
        semantic = Rotations24.semantic_mapping()
        if props['fragile']:
            allowed_rots = semantic['upright']
        elif 'stackable' in props['tags'] or 'rectangular' in props['tags']:
            allowed_rots = semantic['upright'] + semantic['side'][:4]
        elif 'cylindrical' in props['tags']:
            allowed_rots = semantic['upright'] + semantic['side'][:8]
        elif 'spherical' in props['tags']:
            allowed_rots = list(range(24))  # all orientations
        else:
            allowed_rots = semantic['upright'] + semantic['side'][:4]

        # Clean item ID
        item_id = f"{shape_name}"

        # Ensure fill_ratio is in valid range
        fill_ratio = min(max(volume / (aabb[0] * aabb[1] * aabb[2] + 1e-10), 0.1), 1.0)

        tags = [props['category']] + props['tags']

        return Item(
            id=item_id,
            mesh_path=str(mesh_path),
            volume_m3=volume,
            mass_kg=mass,
            aabb=aabb,
            allowed_rot_ids=allowed_rots,
            tags=tags,
            density_kg_m3=density,
            fill_ratio=fill_ratio
        )

    def get_statistics(self) -> Dict:
        """Dataset statistics."""
        items = self.load_all_items()

        stats = {
            'total_objects': len(items),
            'total_volume_L': sum(i.volume_m3 * 1000 for i in items),
            'total_mass_kg': sum(i.mass_kg for i in items),
            'categories': {},
            'fragile_count': 0,
        }

        for item in items:
            cat = item.tags[0] if item.tags else 'unknown'
            stats['categories'][cat] = stats['categories'].get(cat, 0) + 1
            if 'fragile' in ' '.join(item.tags).lower():
                stats['fragile_count'] += 1

        return stats


# ═══════════════════════════════════════════════════════════════
#  USAGE
# ═══════════════════════════════════════════════════════════════
