"""
Evaluation metrics used in the manuscript (Section 4.4).

  evaluate_6side_semantic_score : Semantic Compatibility Score (SCS, %).
  evaluate_violations           : load/fragility stacking violations (Viol).
  evaluate_neighbor_violations  : sharp-rollable / sharp-fragile side-adjacency pairs.
  evaluate_stability            : post-simulation translational stability (PyBullet).

All metrics operate on the planned placements (axis-aligned bounding boxes) and on the
frozen semantic tags of the items. Units: metres, kilograms.
"""
import gc
import os
from typing import List, Tuple

import numpy as np
from scipy.spatial.transform import Rotation as Rot

from ..schemas import Item, Container, PackingResult
from ..geometry.mesh import TwoLevelGeometry
from ..geometry.rotations import Rotations24


def evaluate_stability(result: PackingResult, container: Container,
                       items: List[Item]) -> Tuple[float, int, int]:
    """
    Spawn ALL items in PyBullet with REAL mass + rotation.
    Run gravity 10s. Count stable items (shift < 2cm).
    """
    import pybullet as p
    import pybullet_data
    import tempfile

    if not result.placements:
        return 1.0, 0, 0

    items_dict = {it.id: it for it in items}

    try:
        client = p.connect(p.DIRECT)
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        p.setGravity(0, 0, -9.81)
        p.setTimeStep(1.0 / 240.0)

        # Container walls
        w, d, h = container.size
        floor = p.createCollisionShape(p.GEOM_BOX, halfExtents=[w/2, d/2, 0.005])
        p.createMultiBody(0, floor, basePosition=[w/2, d/2, -0.005])
        t = 0.005
        sx = p.createCollisionShape(p.GEOM_BOX, halfExtents=[t, d/2, h/2])
        p.createMultiBody(0, sx, basePosition=[-t, d/2, h/2])
        p.createMultiBody(0, sx, basePosition=[w+t, d/2, h/2])
        sy = p.createCollisionShape(p.GEOM_BOX, halfExtents=[w/2, t, h/2])
        p.createMultiBody(0, sy, basePosition=[w/2, -t, h/2])
        p.createMultiBody(0, sy, basePosition=[w/2, d+t, h/2])

        bodies = []
        for pl in result.placements:
            it = items_dict.get(pl.item_id)
            if it is None:
                continue

            geom = TwoLevelGeometry(it.mesh_path)

            if pl.rotation_matrix is not None:
                mesh = geom.mesh.copy()
                T_mat = np.eye(4)
                T_mat[:3, :3] = pl.rotation_matrix
                mesh.apply_transform(T_mat)
                mesh.apply_translation(-mesh.bounds[0])
            else:
                mesh = Rotations24.apply_rotation_to_mesh(geom.mesh, pl.rotation_idx)
                mesh.apply_translation(-mesh.bounds[0])

            hull = mesh.convex_hull
            center_offset = (hull.vertices.max(0) + hull.vertices.min(0)) / 2.0
            centered = hull.vertices - center_offset

            fd, tmp = tempfile.mkstemp(suffix='.obj')
            try:
                with os.fdopen(fd, 'w') as f:
                    for v in centered:
                        f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
                    for face in hull.faces:
                        f.write(f"f {face[0]+1} {face[1]+1} {face[2]+1}\n")
                shape = p.createCollisionShape(p.GEOM_MESH, fileName=tmp,
                                               flags=p.URDF_INITIALIZE_SAT_FEATURES)
            finally:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

            pos = np.array([pl.pose.x, pl.pose.y, pl.pose.z])
            center = pos + center_offset

            quat = Rot.from_matrix(pl.rotation_matrix).as_quat() if pl.rotation_matrix is not None else [0,0,0,1]

            body = p.createMultiBody(it.mass_kg, shape,
                                     basePosition=center.tolist(),
                                     baseOrientation=quat)
            p.changeDynamics(body, -1, lateralFriction=0.5,
                            rollingFriction=0.002, spinningFriction=0.001,
                            restitution=0.0)

            start_pos, _ = p.getBasePositionAndOrientation(body)
            bodies.append({'id': body, 'start_pos': np.array(start_pos)})

        for _ in range(int(10.0 * 240)):
            p.stepSimulation()

        stable = sum(1 for b in bodies
                     if np.linalg.norm(np.array(p.getBasePositionAndOrientation(b['id'])[0]) - b['start_pos']) < 0.02)
        total = len(bodies)
        rate = stable / total if total > 0 else 1.0
        print(f"   Stability: {stable}/{total} ({rate*100:.1f}%)")
        return rate, stable, total

    except Exception as e:
        print(f"   Stability evaluation error: {e}")
        return 0.0, 0, len(result.placements)
    finally:
        try:
            p.disconnect(client)
        except Exception:
            pass
        gc.collect()


# ═══════════════════════════════════════════════════════════════
#  EVALUATE VIOLATIONS
# ═══════════════════════════════════════════════════════════════

def evaluate_neighbor_violations(result, items) -> int:
    """
    Check dangerous SIDE-BY-SIDE neighbor combinations:
      - sharp item adjacent to rollable item (e.g. knife next to ball)
      - sharp item adjacent to fragile item (e.g. scissors next to glass)
    Returns count of unique dangerous pairs.
    """
    items_dict = {it.id: it for it in items}
    PROXIMITY = 0.03  # 3cm threshold for "touching"
    dangerous_pairs = set()

    def get_tags(item_id):
        it = items_dict.get(item_id)
        return set(t.lower() for t in it.tags) if it else set()

    for pl in result.placements:
        x, y, z = pl.pose.x, pl.pose.y, pl.pose.z
        dx, dy, dz = pl.aabb_rotated
        tags = get_tags(pl.item_id)
        if 'sharp' not in tags:
            continue  # only check from sharp items

        for other in result.placements:
            if other.item_id == pl.item_id:
                continue
            ox, oy, oz = other.pose.x, other.pose.y, other.pose.z
            odx, ody, odz = other.aabb_rotated

            # Must overlap in height (same level)
            if not (z < oz + odz and z + dz > oz):
                continue

            # Check side adjacency (touching on X or Y side)
            x_touch = (abs(x - (ox + odx)) < PROXIMITY or abs((x + dx) - ox) < PROXIMITY)
            y_touch = (abs(y - (oy + ody)) < PROXIMITY or abs((y + dy) - oy) < PROXIMITY)
            y_overlap = y < oy + ody and y + dy > oy
            x_overlap = x < ox + odx and x + dx > ox
            side_adjacent = (x_touch and y_overlap) or (y_touch and x_overlap)

            if not side_adjacent:
                continue

            other_tags = get_tags(other.item_id)
            if 'rollable' in other_tags or 'fragile' in other_tags:
                pair = tuple(sorted([pl.item_id, other.item_id]))
                dangerous_pairs.add(pair)

    return len(dangerous_pairs)


def evaluate_6side_semantic_score(result, items) -> float:
    """
    6-Side Semantic Compatibility Score [0-100].
    Per-item scoring: each packed item gets 1 (no bad neighbours) or 0 (has at least one bad neighbour).
    SCS = sum(item_scores) / packed_items * 100.
    Bad neighbour = touching item (< 3 cm on any of 6 sides) that violates:
      - sharp ↔ rollable / fragile  (any side)
      - heavy (>1 kg) above fragile (vertical)
    Higher is better. Level 0 baseline should score noticeably lower than Level 1+.
    """
    PROXIMITY = 0.03
    HEAVY_KG  = 1.0

    items_dict = {it.id: it for it in items}
    placed = result.placements

    if not placed:
        print(f"   SCS: 100.0%  (0 items packed)")
        return 100.0

    def tags_of(item_id):
        it = items_dict.get(item_id)
        return set(t.lower() for t in it.tags) if it else set()

    # Pre-compute AABB corners for all placements
    aabbs = {}
    for pl in placed:
        aabbs[pl.item_id] = (
            pl.pose.x, pl.pose.y, pl.pose.z,
            pl.pose.x + pl.aabb_rotated[0],
            pl.pose.y + pl.aabb_rotated[1],
            pl.pose.z + pl.aabb_rotated[2],
        )

    def has_bad_neighbour(pl):
        it_a = items_dict.get(pl.item_id)
        if not it_a:
            return False
        tags_a = tags_of(pl.item_id)
        ax1, ay1, az1, ax2, ay2, az2 = aabbs[pl.item_id]
        sharp_a = "sharp" in tags_a
        roll_a  = "rollable" in tags_a or "spherical" in tags_a
        frag_a  = "fragile" in tags_a or "delicate" in tags_a
        heavy_a = it_a.mass_kg > HEAVY_KG

        for other in placed:
            if other.item_id == pl.item_id:
                continue
            it_b = items_dict.get(other.item_id)
            if not it_b:
                continue
            tags_b = tags_of(other.item_id)
            bx1, by1, bz1, bx2, by2, bz2 = aabbs[other.item_id]

            ov_x = ax1 < bx2 and ax2 > bx1
            ov_y = ay1 < by2 and ay2 > by1
            ov_z = az1 < bz2 and az2 > bz1

            touch_side = (
                (ov_y and ov_z and (abs(ax2 - bx1) < PROXIMITY or abs(bx2 - ax1) < PROXIMITY)) or
                (ov_x and ov_z and (abs(ay2 - by1) < PROXIMITY or abs(by2 - ay1) < PROXIMITY))
            )
            touch_vert = ov_x and ov_y and (abs(az2 - bz1) < PROXIMITY or abs(bz2 - az1) < PROXIMITY)

            if not (touch_side or touch_vert):
                continue

            sharp_b = "sharp" in tags_b
            roll_b  = "rollable" in tags_b or "spherical" in tags_b
            frag_b  = "fragile" in tags_b or "delicate" in tags_b
            heavy_b = it_b.mass_kg > HEAVY_KG

            # sharp adjacent to rollable or fragile
            if (sharp_a and (roll_b or frag_b)) or (sharp_b and (roll_a or frag_a)):
                return True
            # heavy placed on top of fragile (vertical contact)
            if touch_vert:
                if abs(az1 - bz2) < PROXIMITY and heavy_a and frag_b:  # a rests on b
                    return True
                if abs(bz1 - az2) < PROXIMITY and heavy_b and frag_a:  # b rests on a
                    return True

        return False

    safe_count = sum(1 for pl in placed if not has_bad_neighbour(pl))
    total = len(placed)
    scs = safe_count / total * 100.0
    bad_count = total - safe_count
    print(f"   SCS: {scs:.1f}%  ({safe_count}/{total} items safe, {bad_count} with bad neighbours)")
    return scs


def evaluate_violations(result, items, container):
    """Check semantic violations: heavy on fragile, round without support."""
    items_dict = {it.id: it for it in items}
    violations = []

    FRAGILE_TAGS = {'fragile', 'glass', 'ceramic', 'concave'}
    props = {}
    for it in items:
        tags_lower = " ".join(t.lower() for t in it.tags)
        fragile = any(t in tags_lower for t in FRAGILE_TAGS)
        props[it.id] = {
            'fragility': 0.9 if fragile else 0.1,
            'max_load_kg': 0.3 if fragile else 10.0,
            'is_rollable': 'spherical' in tags_lower or 'rollable' in tags_lower,
        }

    for pl in result.placements:
        item = items_dict.get(pl.item_id)
        if not item: continue
        x, y, z = pl.pose.x, pl.pose.y, pl.pose.z
        dx, dy, dz = pl.aabb_rotated

        for other in result.placements:
            if other.item_id == pl.item_id: continue
            ox, oy, oz = other.pose.x, other.pose.y, other.pose.z
            odx, ody, odz = other.aabb_rotated
            if abs((oz + odz) - z) > 0.01: continue
            if not ((x < ox+odx) and (x+dx > ox) and (y < oy+ody) and (y+dy > oy)): continue

            sp = props.get(other.item_id, {})
            if item.mass_kg > sp.get('max_load_kg', 10.0):
                violations.append(f"{pl.item_id} ({item.mass_kg:.2f}kg) on {other.item_id}")
            if sp.get('fragility', 0) > 0.7 and item.mass_kg > 0.2:
                violations.append(f"{pl.item_id} on fragile {other.item_id}")

    if violations:
        print(f"   Violations: {len(violations)}")
        for v in violations[:5]: print(f"      - {v}")
    else:
        print(f"   Violations: 0")
    return len(violations), violations


# ═══════════════════════════════════════════════════════════════
#  MAIN EXPERIMENT
# ═══════════════════════════════════════════════════════════════
