"""Phase 2 geometry regression tests (solid proxy, exact GWN depth, collision-validated planning)."""
import numpy as np
import pytest
import trimesh

from semantic_packing.geometry import solid
from semantic_packing.geometry.rotations import Rotations24
from semantic_packing.packing import packer as up
from semantic_packing.schemas import Container, Item

MM = 1e-3


@pytest.fixture(autouse=True)
def _cache(tmp_path, monkeypatch):
    monkeypatch.setenv("SEMPACK_CACHE", str(tmp_path / "cache"))
    solid._MEM.clear(); solid._CM.clear()


def box(ext, at=(0, 0, 0)):
    m = trimesh.creation.box(extents=ext)
    m.apply_translation(np.asarray(ext) / 2 + np.asarray(at))
    return m


def cup(outer=0.06, height=0.06, wall=0.006):
    """Open cup made of 5 overlapping closed boxes (several bodies, like Kitchen cup_0018)."""
    parts = [box((outer, outer, wall)),
             box((wall, outer, height)), box((wall, outer, height), (outer - wall, 0, 0)),
             box((outer, wall, height)), box((outer, wall, height), (0, outer - wall, 0))]
    return trimesh.util.concatenate(parts)


def proxy(m):
    return solid.build_proxy(m)


def depth_pair(ma, xa, mb, xb):
    pa, pb = proxy(ma), proxy(mb)
    ta = solid.placed_mesh(ma, np.eye(3), xa); tb = solid.placed_mesh(mb, np.eye(3), xb)
    return solid.pair_depth(pa, xa, pb, xb), solid.exact_pair_depth(ta, tb)["depth"]


# ───────── exact depth and proxy on analytic cases
def test_touching_boxes_are_contact():
    dp, de = depth_pair(box((.04, .04, .04)), (0, 0, 0), box((.04, .04, .04)), (.04, 0, 0))
    assert de <= 1 * MM and dp <= 1 * MM


def test_intersecting_boxes_depth():
    dp, de = depth_pair(box((.04, .04, .04)), (0, 0, 0), box((.04, .04, .04)), (.03, .005, .005))
    assert abs(de - 0.010) < 0.5 * MM            # exact: 1 cm overlap
    assert abs(dp - de) <= 2.5 * MM              # proxy within about one voxel


def test_thin_blade_buried_in_slab_is_detected():
    blade = box((.08, .02, .0015))               # thinner than one voxel
    dp, de = depth_pair(box((.06, .06, .03)), (0, 0, 0), blade, (.02, .02, .015))
    assert de > 0.010 and dp > 0.008


def test_object_in_cup_cavity_is_not_a_penetration():
    c = cup(); ball = trimesh.creation.icosphere(radius=0.015); ball.apply_translation(-ball.bounds[0])
    # resting on the cup floor, centred in the cavity
    dp, de = depth_pair(c, (0, 0, 0), ball, (0.015, 0.015, 0.006))
    assert de <= 1 * MM and dp <= 1 * MM
    # ray parity is unreliable on such multi-body meshes; GWN is not
    w = solid.gwn(c, np.array([[0.03, 0.03, 0.03]]))
    assert w[0] < 0.5


def test_object_through_cup_wall_is_a_penetration():
    c = cup(); rod = box((.03, .01, .01))
    dp, de = depth_pair(c, (0, 0, 0), rod, (0.045, 0.025, 0.03))   # crosses the +x wall
    assert de > 0.004 and dp > 0.002


def test_open_sheet_mesh_marked_shell_only_and_still_collides():
    tray = box((.08, .08, .02)); keep = tray.face_normals[:, 2] < 0.5      # drop the top faces
    sheet = trimesh.Trimesh(tray.vertices, tray.faces[keep], process=False)
    assert not sheet.is_watertight
    p = proxy(sheet)
    assert p.meta["interior_method"] == "gwn"
    assert p.meta["shell_only"] or (p.meta["gwn_ambiguous_frac"] or 0) > 0.01
    dp, de = depth_pair(sheet, (0, 0, 0), box((.02, .02, .02)), (0.07, 0.03, 0.005))  # through a wall
    assert dp > 0.002 and de > 0.002


def test_rotated_proxy_equals_proxy_of_rotated_mesh():
    m = trimesh.util.concatenate([box((.06, .02, .01)), box((.01, .02, .04))])   # L-shape
    p0 = proxy(m)
    for rid in (1, 5, 9, 17, 23):
        R = Rotations24.generate_rotations_24()[rid]
        a = p0.rotated(R)
        mr = solid.placed_mesh(m, R, (0, 0, 0))
        b = proxy(mr)
        assert np.allclose(a.extent, b.extent, atol=1e-9)
        assert a.occ.shape == b.occ.shape
        iou = (a.occ & b.occ).sum() / (a.occ | b.occ).sum()
        assert iou > 0.9


# ───────── planner integration
def _item(tmp_path, name, mesh, mass=0.2, rots=None, tags=()):
    path = tmp_path / f"{name}.obj"; mesh.export(str(path))
    return Item(id=name, mesh_path=str(path), volume_m3=float(mesh.volume), mass_kg=mass,
                aabb=tuple(mesh.extents), allowed_rot_ids=rots or [0], tags=list(tags),
                density_kg_m3=500.0, fill_ratio=0.5)


@pytest.fixture
def coll_on(monkeypatch):
    monkeypatch.setattr(up, "COLLISION_CHECK", True)
    monkeypatch.setattr(up, "FLOOR_CLAMP", True)


def _pack(items, level=0, C=(0.32, 0.32, 0.20), orient_only=False):
    return up.UnifiedPacker("DBLF", level, orient_only=orient_only).pack_items(
        items, Container(id="Box", size=C, payload_limit_kg=100))


def test_touching_stack_is_accepted(coll_on, tmp_path):
    res = _pack([_item(tmp_path, f"b{i}", box((.30, .30, .05))) for i in range(3)])
    assert [round(p.pose.z, 3) for p in res.placements] == [0.0, 0.05, 0.10]


def test_oversized_footprint_is_never_placed(coll_on, tmp_path, monkeypatch):
    monkeypatch.setattr(up, "ENFORCE_CONTAINER_FIT", False)    # the original defect path
    res = _pack([_item(tmp_path, "long", box((.40, .05, .05)))])
    assert res.placements == []


def test_empty_candidate_set_returns_no_placement(coll_on, tmp_path):
    res = _pack([_item(tmp_path, "big", box((.30, .30, .18))), _item(tmp_path, "b2", box((.30, .30, .05)))], level=1)
    assert [p.item_id for p in res.placements] == ["big"]


def test_no_planned_penetration_with_heightmap_miss(coll_on, tmp_path):
    """A slab with a thin downward spike between the 1 cm rays (heightmap misses it). Placed on a
    floor slab, the heightmap would let the spike sink into the slab; collision validation must
    reject that candidate."""
    slab = box((.30, .30, .02))
    top = box((.10, .10, .01), (0, 0, .006))
    spike = box((.0015, .0015, .006), (.0055, .0055, 0))
    obj = trimesh.util.concatenate([top, spike]); obj.apply_translation(-obj.bounds[0])
    A = solid.placed_mesh(slab, np.eye(3), (0, 0, 0))

    def planned_depth():
        res = _pack([_item(tmp_path, "slab", slab), _item(tmp_path, "spiky", obj)], orient_only=True)
        P = {p.item_id: p for p in res.placements}
        if "spiky" not in P:
            return None
        B = solid.placed_mesh(obj, np.eye(3), (P["spiky"].pose.x, P["spiky"].pose.y, P["spiky"].pose.z))
        return solid.exact_pair_depth(A, B)["depth"]

    up.COLLISION_CHECK = False
    try:
        assert planned_depth() > 0.004          # the defect: spike sinks into the slab
    finally:
        up.COLLISION_CHECK = True
    # every slab-top candidate sinks the spike and there is no other admissible pose: the object
    # is left unpacked (rejected), never accepted with a penetration
    d = planned_depth()
    assert d is None or d <= up.COLLISION_TOL_M


def test_negative_floor_rejected_without_clamp(tmp_path, monkeypatch):
    monkeypatch.setattr(up, "COLLISION_CHECK", True)
    monkeypatch.setattr(up, "FLOOR_CLAMP", False)
    c = up.CollisionChecker((0.32, 0.32, 0.20))
    p = proxy(box((.05, .05, .05)))
    assert not c.check(p, (0.0, 0.0, -0.003))["ok"]
    assert c.check(p, (0.0, 0.0, 0.0))["ok"]


@pytest.mark.parametrize("geom", ["hull", "vhacd"])
def test_common_sim_applies_orientation_once(tmp_path, monkeypatch, geom):
    """Phase-2 defect: the legacy stability simulation rotated every non-identity placement twice.
    With the fixed geometry modes the simulated body starts where it was planned."""
    import pybullet as p
    from semantic_packing.evaluation import extended as E
    from semantic_packing.schemas import Placement, Pose6D
    monkeypatch.setattr(E, "SIM_GEOM", geom)
    m = box((.10, .04, .02)); path = tmp_path / "bx.obj"; m.export(str(path))
    it = Item(id="bx", mesh_path=str(path), volume_m3=8e-5, mass_kg=0.1, aabb=(.1, .04, .02),
              allowed_rot_ids=list(range(24)), tags=[], density_kg_m3=1250, fill_ratio=1)
    R = Rotations24.generate_rotations_24()[5]
    ext = np.abs(R) @ np.array([.10, .04, .02])
    pl = Placement(item_id="bx", container_id="Box", pose=Pose6D(.05, .05, 0, 0, 0, 0), rotation_idx=5,
                   aabb_rotated=tuple(ext), rotation_matrix=R)
    cid = p.connect(p.DIRECT)
    try:
        b = E._create_body_fixed(p, pl, it)
        lo, hi = p.getAABB(b["id"])
        margin = 0.003                                        # PyBullet collision margin
        assert np.all(np.abs(np.array(lo) - [.05, .05, 0]) < margin)
        assert np.all(np.abs(np.array(hi) - ([.05, .05, 0] + ext)) < margin)
    finally:
        p.disconnect(cid)
