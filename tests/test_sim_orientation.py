"""Regression check: the common final simulation applies a planned NON-IDENTITY orientation once.

A 4 x 4 x 12 cm box is planned standing upright (90 deg about y). With the orientation applied
once the body occupies exactly the planned box (world AABB == planned AABB) and stays put.
The legacy path rotates the mesh and then gives the body the rotation again (180 deg in total):
the box is created lying down 4 cm above the floor and drops, which is the double-rotation defect.
"""
import numpy as np
import pytest

pytest.importorskip("pybullet")
trimesh = pytest.importorskip("trimesh")

from semantic_packing.evaluation import extended
from semantic_packing.schemas import Container, Item, PackingMetrics, PackingResult, Placement, Pose6D

R_Y90 = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])   # x -> -z, z -> x
EXT = np.array([0.12, 0.04, 0.04])                                     # unrotated box extents (m)
POSE = np.array([0.10, 0.10, 0.0])                                      # planned minimum corner


def _scene(tmp_path):
    mesh_path = str(tmp_path / "box.obj")
    trimesh.creation.box(extents=EXT).export(mesh_path)
    vol = float(np.prod(EXT))
    item = Item(id="box", mesh_path=mesh_path, volume_m3=vol, mass_kg=0.2, aabb=tuple(EXT),
                allowed_rot_ids=list(range(24)), tags=[], density_kg_m3=0.2 / vol, fill_ratio=1.0)
    planned_ext = np.abs(R_Y90) @ EXT                                  # (0.04, 0.04, 0.12)
    pl = Placement(item_id="box", container_id="bin", pose=Pose6D(*POSE, 0, 0, 0), rotation_idx=-1,
                   aabb_rotated=tuple(planned_ext), rotation_matrix=R_Y90)
    res = PackingResult(status="ok", placements=[pl], metrics=PackingMetrics(0, 0, 0, 0, 1, 1),
                        containers_used=["bin"], computation_time=0.0)
    return item, pl, res, planned_ext


@pytest.mark.parametrize("geom", ["hull", "vhacd"])
def test_fixed_body_matches_planned_pose(tmp_path, monkeypatch, geom):
    import pybullet as p
    monkeypatch.setenv("SEMPACK_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(extended, "SIM_GEOM", geom)
    item, pl, _, planned_ext = _scene(tmp_path)
    cid = p.connect(p.DIRECT)
    try:
        b = extended._create_body_fixed(p, pl, item)
        pos, quat = p.getBasePositionAndOrientation(b["id"])
        Rw = np.array(p.getMatrixFromQuaternion(quat)).reshape(3, 3)
        world = b["verts"] @ Rw.T + np.array(pos)                       # collision vertices, world
        assert np.allclose(Rw, R_Y90, atol=1e-6)                         # rotation applied once
        # hull = exact; V-HACD parts are slightly inflated (measured ~0.5-0.9 mm per side on this
        # box), one documented source of the initial proxy overlaps in the common simulation
        tol = 1e-4 if geom == "hull" else 1.5e-3
        assert np.allclose(world.min(0), POSE, atol=tol)
        assert np.allclose(world.max(0) - world.min(0), planned_ext, atol=2 * tol)
    finally:
        p.disconnect(cid)


@pytest.mark.parametrize("geom,should_move", [("hull", False), ("vhacd", False), ("legacy", True)])
def test_settling_fixed_vs_legacy(tmp_path, monkeypatch, geom, should_move):
    monkeypatch.setenv("SEMPACK_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(extended, "SIM_GEOM", geom)
    item, _, res, _ = _scene(tmp_path)
    out = extended.evaluate_stability_detailed(res, Container("bin", (0.32, 0.32, 0.20), 30.0), [item])
    moved = out["stab"] < 100.0
    assert moved == should_move, out
