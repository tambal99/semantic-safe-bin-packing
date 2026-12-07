import numpy as np
import trimesh
from typing import Tuple, Optional


class GeometryExtractor:
    @staticmethod
    def load_mesh(path: str, smart_scale: bool = False) -> 'trimesh.Trimesh':
        """
        Load, clean and (optionally) normalize mesh scale.
        """
        try:
            # 1. Load
            # force=None allows trimesh to determine type itself (Scene or Mesh)
            mesh = trimesh.load(path, force=None)

            # Scene merge (if .glb loaded with multiple parts)
            if isinstance(mesh, trimesh.Scene):
                geometries = [m for m in mesh.geometry.values() if isinstance(m, trimesh.Trimesh)]
                if not geometries:
                    raise ValueError(f"File {path} is empty or contains no geometry")
                mesh = trimesh.util.concatenate(geometries)

            # 2. Geometry cleanup
            mesh.remove_unreferenced_vertices()
            mesh.process()
            try:
                mesh.fix_normals()
            except Exception:
                pass  # Sometimes fails on bad meshes, ignore

            # 3. Smart Scaling
            if smart_scale:
                mesh = GeometryExtractor._apply_smart_scaling(mesh)

            # 4. Centering (CRITICAL for rotation)
            # Shift so that geometric center is at (0,0,0)
            mesh.apply_translation(-mesh.bounds.mean(axis=0))

            return mesh
        except Exception as e:
            print(f"Mesh processing error {path}: {e}")
            # Return placeholder box so program does not crash completely
            box = trimesh.creation.box(extents=[0.1, 0.1, 0.1])
            return box

    @staticmethod
    def _apply_smart_scaling(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
        """
        Heuristic: Normalization to safe packing size (Target Normalization).
        Instead of guessing units (cm/mm), we bring strange objects to a standard.
        """
        try:
            extents = mesh.extents
            max_dim = np.max(extents)

            # === SETTINGS ===
            # If object is smaller than 5 cm or larger than 60 cm - consider its scale "broken"
            MIN_REASONABLE_SIZE = 0.05  # 5 cm
            MAX_REASONABLE_SIZE = 0.60  # 60 cm

            # What size to normalize to (e.g., 30 cm - average product size)
            TARGET_SIZE = 0.30

            scale_factor = 1.0

            # If dimensions are out of reasonable range
            if max_dim > MAX_REASONABLE_SIZE or max_dim < MIN_REASONABLE_SIZE:
                # Calculate coefficient so that longest side becomes TARGET_SIZE
                scale_factor = TARGET_SIZE / max_dim

                # Apply scale
                transform = np.eye(4)
                transform[:3, :3] *= scale_factor
                mesh.apply_transform(transform)

                print(f"   Scaling: original {max_dim:.2f} -> target {TARGET_SIZE}m (x{scale_factor:.4f})")

            return mesh

        except Exception as e:
            print(f"Scaling error: {e}")
            return mesh

    @staticmethod
    def mesh_volume_m3(mesh: 'trimesh.Trimesh') -> float:
        """
        Calculate exact volume in m³.
        If mesh is 'leaky', use Convex Hull.
        """
        try:
            if mesh.is_volume:
                vol = float(mesh.volume)
            else:
                # Fallback for open meshes (scans)
                vol = float(mesh.convex_hull.volume)

            return max(vol, 1e-6)  # Protection against zero volume
        except Exception:
            return 1e-6

    @staticmethod
    def aabb_sizes(mesh: 'trimesh.Trimesh') -> Tuple[float, float, float]:
        """Axis-aligned bounding box extents (width, depth, height) in metres."""
        return tuple(mesh.extents)