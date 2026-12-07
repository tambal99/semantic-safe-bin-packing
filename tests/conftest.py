import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from semantic_packing.schemas import Item, Container, Placement, Pose6D  # noqa: E402


@pytest.fixture
def container():
    return Container(id="Box", size=(0.32, 0.32, 0.20), payload_limit_kg=100.0)


@pytest.fixture
def make_item(tmp_path):
    """Create an Item backed by a box mesh written to a temporary .obj file."""
    def _make(item_id, extents, mass=0.5, tags=(), rot_ids=None):
        path = tmp_path / f"{item_id}.obj"
        trimesh.creation.box(extents=extents).export(str(path))
        vol = float(np.prod(extents))
        return Item(id=item_id, mesh_path=str(path), volume_m3=vol, mass_kg=mass,
                    aabb=tuple(extents), allowed_rot_ids=list(rot_ids if rot_ids is not None else range(24)),
                    tags=list(tags), density_kg_m3=mass / vol, fill_ratio=0.8)
    return _make


def place(item_id, xyz, aabb):
    return Placement(item_id=item_id, container_id="Box", pose=Pose6D(*xyz, 0, 0, 0),
                     rotation_idx=0, aabb_rotated=tuple(aabb))
