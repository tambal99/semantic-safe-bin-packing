"""Regression tests for the OPA rerun preparation (24 Dec 2026): mesh cleaning, decimation check,
GLB scene assembly and fixed batches."""
import json

import numpy as np
import pytest
import trimesh

from semantic_packing.geometry import mesh as gm
from semantic_packing.geometry import solid
from semantic_packing.datasets import opa
from semantic_packing import experiment as ex
from semantic_packing.schemas import Item


def test_clean_mesh_removes_duplicate_and_opposite_faces():
    b = trimesh.creation.box(extents=(0.1, 0.2, 0.3))
    dup = trimesh.Trimesh(b.vertices, np.vstack([b.faces] * 5 + [b.faces[:, ::-1]]), process=False)
    # duplicated faces with opposite orientation cancel in the winding number
    w_dup = solid.gwn(dup, np.array([[0.0, 0.0, 0.0]]))[0]
    c = gm.clean_mesh(dup)
    assert len(c.faces) == len(b.faces)
    assert c.is_watertight and c.volume > 0
    assert abs(solid.gwn(c, np.array([[0.0, 0.0, 0.0]]))[0] - 1.0) < 1e-6
    assert abs(w_dup - 1.0) > 0.5


def test_decimation_rejected_when_box_changes(monkeypatch):
    monkeypatch.setattr(solid, "MESH_FIX", True)
    s = trimesh.creation.icosphere(subdivisions=5, radius=0.05)
    out = solid._decimate(s, 500)
    assert solid.DECIMATION_LOG[-1]["faces_in"] == len(s.faces)
    if solid.DECIMATION_LOG[-1]["accepted"]:
        assert np.abs(out.bounds - s.bounds).max() <= solid.DECIM_TOL_M
    else:
        assert out is s
    # a decimation that removes a far part changes the box -> rejected
    far = trimesh.creation.box(extents=(0.001, 0.001, 0.001))
    far.apply_translation((0.3, 0, 0))
    both = trimesh.util.concatenate([s, far])
    out2 = solid._decimate(both, 20)
    assert not solid.DECIMATION_LOG[-1]["accepted"] and out2 is both


def test_load_glb_v2_applies_node_transforms_and_z_up(tmp_path):
    sc = trimesh.Scene()
    a = trimesh.creation.box(extents=(0.02, 0.10, 0.02))         # tall along glTF Y (up)
    T = np.eye(4); T[:3, 3] = (0.0, 0.10, 0.0)                    # second part stacked above
    sc.add_geometry(a, node_name="a", geom_name="a")
    sc.add_geometry(a.copy(), node_name="b", geom_name="b", transform=T)
    p = tmp_path / "x.glb"
    sc.export(str(p))
    m = opa.load_glb_v2(str(p))
    ext = np.round(m.extents, 4)
    assert np.allclose(ext, (0.02, 0.02, 0.20), atol=1e-4), ext   # assembled, Y-up -> Z-up
    # the old loader ignores the node transforms: both parts coincide
    old = trimesh.util.concatenate(list(trimesh.load(str(p), force="scene").geometry.values()))
    assert old.extents.max() < 0.11


def _item(i):
    return Item(id=i, mesh_path="", volume_m3=1e-4, mass_kg=0.1, aabb=(0.1, 0.1, 0.1),
                allowed_rot_ids=[0], tags=[], density_kg_m3=1000.0, fill_ratio=0.75)


def test_fixed_batch_file(tmp_path, monkeypatch):
    pool = {"a": [_item("A_1"), _item("A_2")], "b": [_item("B_1")]}
    f = tmp_path / "b.json"
    f.write_text(json.dumps({"OPA-Full-Stress": {"3": ["B_1", "A_2"]}}))
    monkeypatch.setattr(ex, "BATCH_FILE", str(f))
    assert [it.id for it in ex.sample_batch(pool, 3, "OPA-Full-Stress")] == ["B_1", "A_2"]
    f.write_text(json.dumps({"OPA-Full-Stress": {"3": ["B_9"]}}))
    with pytest.raises(KeyError):
        ex.sample_batch(pool, 3, "OPA-Full-Stress")


def test_transient_api_error_classification():
    from semantic_packing.packing.context import transient_api_error
    assert transient_api_error(Exception("503 UNAVAILABLE. {'error': {'code': 503}}"))
    assert not transient_api_error(Exception("400 INVALID_ARGUMENT"))
    assert not transient_api_error(ValueError("Expecting value: line 1 column 1"))
