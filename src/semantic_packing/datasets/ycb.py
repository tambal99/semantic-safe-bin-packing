"""
YCB object set loader (Calli et al., ICAR 2015; https://www.ycbbenchmarks.com/).

Masses, categories and semantic tags of the YCB objects are fixed in YCB_METADATA below
(frozen annotations used in all experiments). Meshes are read from
<root>/<object_id>/{poisson,tsdf}/textured.obj (or the .ply fallbacks listed in
``load_all_items``).

    from semantic_packing.datasets.ycb import YCBLoader
    items = YCBLoader("data/YCB_Dataset").load_all_items()
"""

import os
import json
import trimesh
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass

from ..schemas import Item
from ..geometry.extractor import GeometryExtractor


# YCB object metadata (real dimensions and masses)
# Extended version for full dataset (103 objects)
YCB_METADATA = {
    # === FOOD AND BEVERAGES ===
    '001_chips_can': {
        'name': 'Chips_Can',
        'mass_kg': 0.205,
        'category': 'food_can',
        'fragile': False,
        'tags': ['cylindrical', 'medium', 'stackable']
    },
    '002_master_chef_can': {
        'name': 'Master_Chef_Can',
        'mass_kg': 0.414,
        'category': 'food_can',
        'fragile': False,
        'tags': ['cylindrical', 'heavy', 'stackable']
    },
    '003_cracker_box': {
        'name': 'Cracker_Box',
        'mass_kg': 0.411,
        'category': 'food_box',
        'fragile': False,
        'tags': ['rectangular', 'medium', 'stackable']
    },
    '004_sugar_box': {
        'name': 'Sugar_Box',
        'mass_kg': 0.514,
        'category': 'food_box',
        'fragile': False,
        'tags': ['rectangular', 'medium', 'stackable']
    },
    '005_tomato_soup_can': {
        'name': 'Tomato_Soup_Can',
        'mass_kg': 0.349,
        'category': 'food_can',
        'fragile': False,
        'tags': ['cylindrical', 'medium', 'stackable']
    },
    '006_mustard_bottle': {
        'name': 'Mustard_Bottle',
        'mass_kg': 0.603,
        'category': 'bottle',
        'fragile': False,
        'tags': ['cylindrical', 'medium']
    },
    '007_tuna_fish_can': {
        'name': 'Tuna_Fish_Can',
        'mass_kg': 0.171,
        'category': 'food_can',
        'fragile': False,
        'tags': ['cylindrical', 'small', 'stackable']
    },
    '008_pudding_box': {
        'name': 'Pudding_Box',
        'mass_kg': 0.187,
        'category': 'food_box',
        'fragile': False,
        'tags': ['rectangular', 'small', 'stackable']
    },
    '009_gelatin_box': {
        'name': 'Gelatin_Box',
        'mass_kg': 0.097,
        'category': 'food_box',
        'fragile': False,
        'tags': ['rectangular', 'small', 'stackable']
    },
    '010_potted_meat_can': {
        'name': 'Potted_Meat_Can',
        'mass_kg': 0.370,
        'category': 'food_can',
        'fragile': False,
        'tags': ['rectangular', 'medium']
    },

    # === FRUITS ===
    '011_banana': {
        'name': 'Banana',
        'mass_kg': 0.066,
        'category': 'fruit',
        'fragile': True,
        'tags': ['curved', 'fragile', 'light']
    },
    '012_strawberry': {
        'name': 'Strawberry',
        'mass_kg': 0.018,
        'category': 'fruit',
        'fragile': True,
        'tags': ['small', 'fragile', 'light']
    },
    '013_apple': {
        'name': 'Apple',
        'mass_kg': 0.068,
        'category': 'fruit',
        'fragile': True,
        'tags': ['spherical', 'fragile', 'light']
    },
    '014_lemon': {
        'name': 'Lemon',
        'mass_kg': 0.029,
        'category': 'fruit',
        'fragile': True,
        'tags': ['small', 'fragile', 'light']
    },
    '015_peach': {
        'name': 'Peach',
        'mass_kg': 0.033,
        'category': 'fruit',
        'fragile': True,
        'tags': ['small', 'fragile', 'light']
    },
    '016_pear': {
        'name': 'Pear',
        'mass_kg': 0.049,
        'category': 'fruit',
        'fragile': True,
        'tags': ['small', 'fragile', 'light']
    },
    '017_orange': {
        'name': 'Orange',
        'mass_kg': 0.047,
        'category': 'fruit',
        'fragile': True,
        'tags': ['spherical', 'fragile', 'light']
    },
    '018_plum': {
        'name': 'Plum',
        'mass_kg': 0.025,
        'category': 'fruit',
        'fragile': True,
        'tags': ['small', 'fragile', 'light']
    },

    # === DISHWARE ===
    '019_pitcher_base': {
        'name': 'Pitcher',
        'mass_kg': 0.178,
        'category': 'dishware',
        'fragile': True,
        'tags': ['hollow', 'fragile', 'handle']
    },
    '021_bleach_cleanser': {
        'name': 'Bleach_Cleanser',
        'mass_kg': 1.131,
        'category': 'bottle',
        'fragile': False,
        'tags': ['cylindrical', 'heavy', 'tall']
    },
    '022_windex_bottle': {
        'name': 'Windex_Bottle',
        'mass_kg': 0.625,
        'category': 'bottle',
        'fragile': False,
        'tags': ['cylindrical', 'medium']
    },
    '023_wine_glass': {
        'name': 'Wine_Glass',
        'mass_kg': 0.133,
        'category': 'dishware',
        'fragile': True,
        'tags': ['hollow', 'fragile', 'glass']
    },
    '024_bowl': {
        'name': 'Bowl',
        'mass_kg': 0.147,
        'category': 'dishware',
        'fragile': True,
        'tags': ['hollow', 'fragile', 'stackable']
    },
    '025_mug': {
        'name': 'Mug',
        'mass_kg': 0.118,
        'category': 'dishware',
        'fragile': True,
        'tags': ['hollow', 'fragile', 'handle']
    },
    '026_sponge': {
        'name': 'Sponge',
        'mass_kg': 0.008,
        'category': 'cleaning',
        'fragile': False,
        'tags': ['soft', 'light', 'deformable']
    },
    '028_skillet_lid': {
        'name': 'Skillet_Lid',
        'mass_kg': 0.206,
        'category': 'cookware',
        'fragile': False,
        'tags': ['flat', 'circular', 'stackable']
    },
    '029_plate': {
        'name': 'Plate',
        'mass_kg': 0.279,
        'category': 'dishware',
        'fragile': True,
        'tags': ['flat', 'fragile', 'stackable']
    },
    '030_fork': {
        'name': 'Fork',
        'mass_kg': 0.034,
        'category': 'utensil',
        'fragile': False,
        'tags': ['elongated', 'light', 'sharp']
    },
    '031_spoon': {
        'name': 'Spoon',
        'mass_kg': 0.030,
        'category': 'utensil',
        'fragile': False,
        'tags': ['elongated', 'light']
    },
    '032_knife': {
        'name': 'Knife',
        'mass_kg': 0.029,
        'category': 'utensil',
        'fragile': False,
        'tags': ['elongated', 'light', 'sharp']
    },
    '033_spatula': {
        'name': 'Spatula',
        'mass_kg': 0.051,
        'category': 'utensil',
        'fragile': False,
        'tags': ['elongated', 'light']
    },

    # === TOOLS ===
    '035_power_drill': {
        'name': 'Power_Drill',
        'mass_kg': 0.895,
        'category': 'tool',
        'fragile': False,
        'tags': ['heavy', 'complex_shape', 'tool']
    },
    '036_wood_block': {
        'name': 'Wood_Block',
        'mass_kg': 0.729,
        'category': 'toy',
        'fragile': False,
        'tags': ['rectangular', 'heavy', 'stackable']
    },
    '037_scissors': {
        'name': 'Scissors',
        'mass_kg': 0.082,
        'category': 'tool',
        'fragile': False,
        'tags': ['sharp', 'elongated', 'tool']
    },
    '038_padlock': {
        'name': 'Padlock',
        'mass_kg': 0.160,
        'category': 'hardware',
        'fragile': False,
        'tags': ['metal', 'medium', 'compact']
    },
    '039_key': {
        'name': 'Key',
        'mass_kg': 0.012,
        'category': 'hardware',
        'fragile': False,
        'tags': ['small', 'light', 'elongated']
    },
    '040_large_marker': {
        'name': 'Large_Marker',
        'mass_kg': 0.016,
        'category': 'stationery',
        'fragile': False,
        'tags': ['cylindrical', 'light', 'elongated']
    },
    '041_small_marker': {
        'name': 'Small_Marker',
        'mass_kg': 0.009,
        'category': 'stationery',
        'fragile': False,
        'tags': ['cylindrical', 'light', 'small']
    },
    '042_adjustable_wrench': {
        'name': 'Adjustable_Wrench',
        'mass_kg': 0.253,
        'category': 'tool',
        'fragile': False,
        'tags': ['heavy', 'tool', 'elongated']
    },
    '043_phillips_screwdriver': {
        'name': 'Phillips_Screwdriver',
        'mass_kg': 0.097,
        'category': 'tool',
        'fragile': False,
        'tags': ['tool', 'elongated', 'medium']
    },
    '044_flat_screwdriver': {
        'name': 'Flat_Screwdriver',
        'mass_kg': 0.098,
        'category': 'tool',
        'fragile': False,
        'tags': ['tool', 'elongated', 'medium']
    },
    '046_plastic_bolt': {
        'name': 'Plastic_Bolt',
        'mass_kg': 0.007,
        'category': 'hardware',
        'fragile': False,
        'tags': ['small', 'light', 'cylindrical']
    },
    '047_plastic_nut': {
        'name': 'Plastic_Nut',
        'mass_kg': 0.003,
        'category': 'hardware',
        'fragile': False,
        'tags': ['small', 'light']
    },
    '048_hammer': {
        'name': 'Hammer',
        'mass_kg': 0.665,
        'category': 'tool',
        'fragile': False,
        'tags': ['heavy', 'tool', 'elongated']
    },
    '049_small_clamp': {
        'name': 'Small_Clamp',
        'mass_kg': 0.125,
        'category': 'tool',
        'fragile': False,
        'tags': ['tool', 'medium']
    },
    '050_medium_clamp': {
        'name': 'Medium_Clamp',
        'mass_kg': 0.193,
        'category': 'tool',
        'fragile': False,
        'tags': ['tool', 'medium']
    },
    '051_large_clamp': {
        'name': 'Large_Clamp',
        'mass_kg': 0.262,
        'category': 'tool',
        'fragile': False,
        'tags': ['tool', 'heavy']
    },
    '052_extra_large_clamp': {
        'name': 'Extra_Large_Clamp',
        'mass_kg': 0.390,
        'category': 'tool',
        'fragile': False,
        'tags': ['tool', 'heavy', 'large']
    },

    # === SPORTS ===
    '053_mini_soccer_ball': {
        'name': 'Mini_Soccer_Ball',
        'mass_kg': 0.123,
        'category': 'sports',
        'fragile': False,
        'tags': ['spherical', 'medium', 'rollable']
    },
    '054_softball': {
        'name': 'Softball',
        'mass_kg': 0.187,
        'category': 'sports',
        'fragile': False,
        'tags': ['spherical', 'medium', 'rollable']
    },
    '055_baseball': {
        'name': 'Baseball',
        'mass_kg': 0.148,
        'category': 'sports',
        'fragile': False,
        'tags': ['spherical', 'small', 'rollable']
    },
    '056_tennis_ball': {
        'name': 'Tennis_Ball',
        'mass_kg': 0.058,
        'category': 'sports',
        'fragile': False,
        'tags': ['spherical', 'small', 'rollable', 'light']
    },
    '057_racquetball': {
        'name': 'Racquetball',
        'mass_kg': 0.041,
        'category': 'sports',
        'fragile': False,
        'tags': ['spherical', 'small', 'rollable', 'light']
    },
    '058_golf_ball': {
        'name': 'Golf_Ball',
        'mass_kg': 0.046,
        'category': 'sports',
        'fragile': False,
        'tags': ['spherical', 'small', 'rollable', 'light']
    },

    # === TOYS AND MISCELLANEOUS ===
    '061_foam_brick': {
        'name': 'Foam_Brick',
        'mass_kg': 0.028,
        'category': 'toy',
        'fragile': False,
        'tags': ['rectangular', 'light', 'soft', 'stackable']
    },
    '062_dice': {
        'name': 'Dice',
        'mass_kg': 0.005,
        'category': 'toy',
        'fragile': False,
        'tags': ['small', 'light', 'cubic']
    },
    '076_timer': {
        'name': 'Timer',
        'mass_kg': 0.130,
        'category': 'misc',
        'fragile': False,
        'tags': ['compact', 'medium']
    },
    '077_rubiks_cube': {
        'name': 'Rubiks_Cube',
        'mass_kg': 0.089,
        'category': 'toy',
        'fragile': False,
        'tags': ['cubic', 'medium', 'compact']
    },
}


class YCBLoader:
    """
    YCB Dataset loader with correct dimensions and masses.
    """

    def __init__(self, dataset_root: str = "YCB_Dataset"):
        self.dataset_root = Path(dataset_root)

        if not self.dataset_root.exists():
            raise FileNotFoundError(
                f"Dataset not found: {self.dataset_root}\n"
                "See data/README.md for download instructions."
            )

        print(f"YCB Loader initialized: {self.dataset_root}")

    def load_all_items(self) -> List[Item]:
        """
        Load all objects from the dataset.
        """

        print(f"\n{'='*60}")
        print("Loading YCB Dataset")
        print(f"{'='*60}")

        items = []

        # Search for all objects
        for obj_dir in sorted(self.dataset_root.iterdir()):
            if not obj_dir.is_dir():
                continue

            obj_id = obj_dir.name

            # Search for mesh in different possible locations
            possible_paths = [
                obj_dir / "poisson" / "textured.obj",  # preferred mesh
                obj_dir / "tsdf" / "textured.obj",
                obj_dir / f"{obj_id}.ply",
                obj_dir / "poisson" / "nontextured.ply",
                obj_dir / "tsdf" / "nontextured.ply",
                obj_dir / "google_16k" / "nontextured.ply",
            ]
            ply_file = None
            for path in possible_paths:
                if path.exists():
                    ply_file = path
                    break

            if not ply_file:
                print(f"  {obj_id}: mesh not found")
                continue

            try:
                item = self._load_single_item(obj_id, ply_file)
                if item:
                    items.append(item)
                    print(f"  {item.id}")

            except Exception as e:
                print(f"  {obj_id}: {e}")

        print(f"\nLoaded: {len(items)} objects")

        return items

    def _load_single_item(self, obj_id: str, mesh_path: Path) -> Optional[Item]:
        """
        Load a single object.
        """

        # Get metadata (with smart fallback)
        if obj_id in YCB_METADATA:
            meta = YCB_METADATA[obj_id]
        else:
            # Smart property inference from name
            meta = self._infer_metadata_from_name(obj_id)

        # Load mesh (WITHOUT smart_scale - YCB is already in correct scale!)
        mesh = GeometryExtractor.load_mesh(str(mesh_path), smart_scale=False)

        # Geometry
        volume = GeometryExtractor.mesh_volume_m3(mesh)
        aabb = GeometryExtractor.aabb_sizes(mesh)

        # Density (back-calculated from known mass)
        density = meta['mass_kg'] / max(volume, 1e-6)

        # Allowed orientations
        allowed_rots = self._determine_rotations(meta)

        return Item(
            id=meta['name'],
            mesh_path=str(mesh_path),
            volume_m3=volume,
            mass_kg=meta['mass_kg'],
            aabb=aabb,
            allowed_rot_ids=allowed_rots,
            tags=[meta['category']] + meta['tags'],
            density_kg_m3=density,
            fill_ratio=0.8  # YCB objects are usually dense
        )

    def _determine_rotations(self, meta: Dict) -> List[int]:
        """
        Determine allowed orientations based on tags.
        """
        from ..geometry.rotations import Rotations24

        semantic = Rotations24.semantic_mapping()

        tags = meta.get('tags', [])

        # Fragile — upright only
        if meta.get('fragile', False):
            return semantic['upright']

        # Flat/rectangular — can lay down
        if 'stackable' in tags or 'rectangular' in tags:
            return semantic['upright'] + semantic['side'][:4]  # 4 side options

        # Cylindrical — can roll
        if 'cylindrical' in tags:
            return semantic['upright'] + semantic['side'][:8]

        # Everything else — upright by default
        return semantic['upright']

    def _infer_metadata_from_name(self, obj_id: str) -> Dict:
        """
        Smart inference of object properties from its name.

        Heuristics:
        - Name contains "glass", "bowl", "plate" → fragile
        - "can", "bottle" → cylinder
        - "box" → rectangular, stackable
        - "ball" → sphere, rollable
        - etc.
        """
        name = obj_id.lower()

        # === FRAGILE ITEMS ===
        fragile_keywords = [
            'glass', 'bowl', 'plate', 'mug', 'pitcher', 'wine',
            'cup', 'marble', 'dice'
        ]
        is_fragile = any(kw in name for kw in fragile_keywords)

        # === CATEGORIES ===
        category = 'unknown'
        if any(kw in name for kw in ['can', 'bottle', 'cleanser', 'windex']):
            category = 'container'
        elif any(kw in name for kw in ['box', 'package']):
            category = 'box'
        elif any(kw in name for kw in ['bowl', 'plate', 'mug', 'fork', 'spoon', 'knife', 'spatula']):
            category = 'dishware'
        elif any(kw in name for kw in ['drill', 'hammer', 'wrench', 'screwdriver', 'clamp']):
            category = 'tool'
        elif any(kw in name for kw in ['ball', 'soccer', 'baseball', 'tennis', 'golf']):
            category = 'sports'
        elif any(kw in name for kw in ['toy', 'airplane', 'lego', 'duplo', 'block']):
            category = 'toy'
        elif any(kw in name for kw in ['apple', 'banana', 'lemon', 'orange', 'strawberry', 'peach', 'pear', 'plum']):
            category = 'fruit'
        elif any(kw in name for kw in ['marker', 'rubiks', 'timer', 'key', 'padlock']):
            category = 'misc'

        # === TAGS ===
        tags = [category]

        # Shape
        if any(kw in name for kw in ['can', 'bottle', 'marker']):
            tags.append('cylindrical')
        elif any(kw in name for kw in ['box', 'block']):
            tags.extend(['rectangular', 'stackable'])
        elif any(kw in name for kw in ['ball', 'marble']):
            tags.extend(['spherical', 'rollable'])
        elif 'plate' in name or 'lid' in name:
            tags.extend(['flat', 'stackable'])

        # Size (from name)
        if any(kw in name for kw in ['small', 'mini', 'tiny']):
            tags.append('small')
            default_mass = 0.05
        elif any(kw in name for kw in ['large', 'extra_large', 'big']):
            tags.append('large')
            default_mass = 1.0
        else:
            tags.append('medium')
            default_mass = 0.3

        # Weight (heuristic)
        if any(kw in name for kw in ['drill', 'hammer', 'clamp', 'wrench']):
            tags.append('heavy')
            default_mass = 0.8
        elif is_fragile:
            tags.append('light')
            default_mass = 0.15

        # === MASS (estimate) ===
        # More accurate estimates based on category
        if category == 'tool':
            mass = 0.7
        elif category == 'sports':
            if 'golf' in name or 'tennis' in name:
                mass = 0.05
            elif 'soccer' in name:
                mass = 0.4
            else:
                mass = 0.15
        elif category == 'fruit':
            mass = 0.1
        elif 'can' in name:
            mass = 0.35
        elif 'bottle' in name:
            mass = 0.5
        else:
            mass = default_mass

        return {
            'name': obj_id.replace('_', ' ').title(),
            'mass_kg': mass,
            'category': category,
            'fragile': is_fragile,
            'tags': tags
        }


    def get_statistics(self) -> Dict:
        """
        Dataset statistics.
        """
        items = self.load_all_items()

        stats = {
            'total_objects': len(items),
            'total_volume': sum(i.volume_m3 for i in items),
            'total_mass': sum(i.mass_kg for i in items),
            'categories': {},
            'fragile_count': 0,
            'heavy_count': 0
        }

        for item in items:
            # Categories
            category = item.tags[0] if item.tags else 'unknown'
            stats['categories'][category] = stats['categories'].get(category, 0) + 1

            # Fragile
            if 'fragile' in ' '.join(item.tags).lower():
                stats['fragile_count'] += 1

            # Heavy (> 0.5 kg)
            if item.mass_kg > 0.5:
                stats['heavy_count'] += 1

        return stats


# === USAGE EXAMPLE ===
