import numpy as np
import trimesh

from semantic_packing.geometry.rotations import Rotations24
from semantic_packing.packing import packer as up


def test_24_distinct_proper_rotations():
    rots = Rotations24.generate_rotations_24()
    assert len(rots) == 24
    for R in rots:
        assert np.allclose(R @ R.T, np.eye(3)) and np.isclose(np.linalg.det(R), 1.0)
    assert len({tuple(np.round(R, 6).ravel()) for R in rots}) == 24


def _valid(space, extents):
    mesh = trimesh.creation.box(extents=extents)
    mesh.apply_translation(-mesh.bounds[0])
    _, valid, _ = space.get_valid_positions([(0, mesh)])
    return valid[0]


def test_container_fit_rejects_oversized_footprint(container):
    assert up.ENFORCE_CONTAINER_FIT is True
    space = up.HeightmapSpace(container.size)
    assert _valid(space, (0.10, 0.10, 0.05)).any()
    assert not _valid(space, (0.40, 0.10, 0.05)).any()      # larger than the bin in X
    assert not _valid(space, (0.10, 0.33, 0.05)).any()      # larger than the bin in Y
    assert not _valid(space, (0.10, 0.10, 0.25)).any()      # taller than the bin


def test_candidates_stay_inside_container(container):
    space = up.HeightmapSpace(container.size)
    ext = (0.12, 0.08, 0.05)
    mesh = trimesh.creation.box(extents=ext)
    mesh.apply_translation(-mesh.bounds[0])
    pos_z, valid, shots = space.get_valid_positions([(0, mesh)])
    for method in ("DBLF", "FIRSTFIT", "HM"):
        cands = space.score_all(method, pos_z, valid, shots)
        assert cands
        for _, rot, lx, ly in cands:
            x, y, z = space.to_xyz(lx, ly, pos_z[rot][lx, ly])
            assert x >= 0 and y >= 0 and z >= 0
            assert x + ext[0] <= container.size[0] + 1e-9 and y + ext[1] <= container.size[1] + 1e-9


def test_heightmap_update_stacks_items(container):
    space = up.HeightmapSpace(container.size)
    mesh = trimesh.creation.box(extents=(0.32, 0.32, 0.05))
    mesh.apply_translation(-mesh.bounds[0])
    pos_z, valid, shots = space.get_valid_positions([(0, mesh)])
    space.update(0, 0, 0, 0.0, shots)
    pos_z, valid, _ = space.get_valid_positions([(0, mesh)])
    assert np.isclose(pos_z[0][0, 0], 0.05)
