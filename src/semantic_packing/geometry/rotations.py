import numpy as np
from typing import List, Dict
from itertools import permutations, product
import trimesh


class Rotations24:
    """Class for generating 24 discrete orientations (orthogonal rotations)."""

    _cached_rotations = None

    @staticmethod
    def generate_rotations_24() -> List[np.ndarray]:
        """
        Generates a list of 24 3x3 rotation matrices.
        Guarantees these are rotations (det=1), not reflections.
        """
        if Rotations24._cached_rotations is not None:
            return Rotations24._cached_rotations

        rotations = []

        # Iterate all axis permutations (x, y, z) -> (y, z, x) etc.
        for p in permutations([0, 1, 2]):
            # Iterate all sign combinations (1, -1)
            for signs in product([-1, 1], repeat=3):
                matrix = np.zeros((3, 3))
                matrix[0, p[0]] = signs[0]
                matrix[1, p[1]] = signs[1]
                matrix[2, p[2]] = signs[2]

                # IMPORTANT: Determinant must be +1.
                # If -1, it's a mirror reflection (impossible for a rigid body).
                if np.isclose(np.linalg.det(matrix), 1.0):
                    rotations.append(matrix)

        # Sort: Identity matrix (no rotation) should be first.
        # Identity has trace = 3. Sort by descending trace.
        rotations.sort(key=lambda m: -np.trace(m))

        Rotations24._cached_rotations = rotations
        return rotations

    @staticmethod
    def apply_rotation_to_mesh(mesh: trimesh.Trimesh, rotation_idx: int) -> trimesh.Trimesh:
        """
        Applies rotation by index (0-23) to a copy of the mesh.
        """
        rotations = Rotations24.generate_rotations_24()

        # If index is out of range, return original
        if rotation_idx < 0 or rotation_idx >= len(rotations):
            return mesh.copy()

        R_mat = rotations[rotation_idx]

        # Create 4x4 transformation matrix
        T = np.eye(4)
        T[:3, :3] = R_mat

        # Copy and rotate
        rotated_mesh = mesh.copy()
        rotated_mesh.apply_transform(T)

        return rotated_mesh

    @staticmethod
    def semantic_mapping() -> Dict[str, List[int]]:
        """
        Returns a mapping: which indices belong to 'upright' (vertical),
        'upside_down' (inverted), and 'side' (on its side).
        """
        rotations = Rotations24.generate_rotations_24()

        upright_ids = []
        upside_down_ids = []

        # "Up" vector in the object's local coordinate system (Z)
        local_up = np.array([0, 0, 1])

        for i, matrix in enumerate(rotations):
            # Where does the Z vector point after rotation?
            rotated_vec = matrix @ local_up

            # If Z points up (z > 0.9)
            if rotated_vec[2] > 0.9:
                upright_ids.append(i)
            # If Z points down (z < -0.9)
            elif rotated_vec[2] < -0.9:
                upside_down_ids.append(i)

        # All others are "on side"
        all_ids = set(range(24))
        side_ids = list(all_ids - set(upright_ids) - set(upside_down_ids))

        return {
            "upright": sorted(upright_ids),  # Usually 0, 1, 2, 3 (rotation around Z)
            "side": sorted(side_ids),  # 16 side options
            "upside_down": sorted(upside_down_ids)  # 4 upside-down options
        }