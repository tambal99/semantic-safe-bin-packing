"""
Additional evaluation outputs used in the revised manuscript.

The manuscript metrics (Viol, NeighViol, SCS) are computed by the functions in
``metrics.py``. This module adds:
  * evaluate_stability_detailed: the PyBullet stability check of
    ``metrics.evaluate_stability`` (same settings: convex hulls, real mass, 10 s at 240 Hz,
    2 cm threshold) that additionally returns per-object displacement, so that moved and
    fallen (fragile) objects can be counted. Its Stab value equals ``evaluate_stability``.
  * violation_breakdown: splits Viol into its two event types (overload, fragile support)
    and NeighViol into sharp-rollable / sharp-fragile pairs.
  * utilization (AABB-based), utilization_mesh (object volume / bin
    volume, the IR-BPP compactness measure) and aabb_overlap_fraction (diagnostic).
"""
import gc
import os
import tempfile

import numpy as np
from scipy.spatial.transform import Rotation as Rot

from . import metrics as paper_metrics
from ..geometry.mesh import TwoLevelGeometry
from ..geometry.rotations import Rotations24

# Common final evaluation geometry (Phase 2):
#   legacy : bug-compatible with metrics.evaluate_stability / archived results. The collision hull
#            is built from the ALREADY ROTATED mesh and the body is then given the rotation again
#            (double rotation for every non-identity orientation; found in Phase 2).
#   hull   : orientation applied once; convex hull per object.
#   vhacd  : orientation applied once; convex decomposition (PyBullet V-HACD, cached) so that
#            valid nesting in cavities is not turned into hull overlap (protocol v2.2).
SIM_GEOM = os.getenv("SEMPACK_SIM_GEOM", "legacy")
STAB_THRESHOLD = 0.02   # m, displacement threshold of the stability metric
FALL_DZ = 0.02          # m, drop in z counted as "fell" (fragile fall-rate proxy)


def _is_fragile(item):
    tags = " ".join(t.lower() for t in item.tags)
    return any(t in tags for t in ("fragile", "glass", "ceramic", "concave"))


def evaluate_stability_detailed(result, container, items):
    import pybullet as p
    import pybullet_data

    out = {"stab": 100.0, "n": 0, "per_object": []}
    if not result.placements:
        return out
    items_dict = {it.id: it for it in items}
    client = None
    try:
        client = p.connect(p.DIRECT)
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        p.setGravity(0, 0, -9.81)
        p.setTimeStep(1.0 / 240.0)
        w, d, h = container.size
        floor = p.createCollisionShape(p.GEOM_BOX, halfExtents=[w / 2, d / 2, 0.005])
        p.createMultiBody(0, floor, basePosition=[w / 2, d / 2, -0.005])
        t = 0.005
        sx = p.createCollisionShape(p.GEOM_BOX, halfExtents=[t, d / 2, h / 2])
        p.createMultiBody(0, sx, basePosition=[-t, d / 2, h / 2])
        p.createMultiBody(0, sx, basePosition=[w + t, d / 2, h / 2])
        sy = p.createCollisionShape(p.GEOM_BOX, halfExtents=[w / 2, t, h / 2])
        p.createMultiBody(0, sy, basePosition=[w / 2, -t, h / 2])
        p.createMultiBody(0, sy, basePosition=[w / 2, d + t, h / 2])

        bodies = []
        for pl in result.placements:
            it = items_dict.get(pl.item_id)
            if it is None:
                continue
            if SIM_GEOM in ("hull", "vhacd"):
                bodies.append(_create_body_fixed(p, pl, it))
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
            quat = Rot.from_matrix(pl.rotation_matrix).as_quat() if pl.rotation_matrix is not None else [0, 0, 0, 1]
            body = p.createMultiBody(it.mass_kg, shape, basePosition=center.tolist(),
                                     baseOrientation=quat)
            p.changeDynamics(body, -1, lateralFriction=0.5, rollingFriction=0.002,
                             spinningFriction=0.001, restitution=0.0)
            start_pos, _ = p.getBasePositionAndOrientation(body)
            bodies.append({'id': body, 'item_id': pl.item_id, 'start_pos': np.array(start_pos),
                           'verts': centered})

        init_pen = _initial_penetration(p, bodies)
        for _ in range(int(10.0 * 240)):
            p.stepSimulation()

        per = []
        for b in bodies:
            end, end_q = p.getBasePositionAndOrientation(b['id'])
            end = np.array(end)
            Rend = np.array(p.getMatrixFromQuaternion(end_q)).reshape(3, 3)
            vw = b['verts'] @ Rend.T + end           # settled convex hull (world frame)
            disp = float(np.linalg.norm(end - b['start_pos']))
            dz = float(b['start_pos'][2] - end[2])
            it = items_dict[b['item_id']]
            per.append({"item_id": b['item_id'], "disp_m": disp, "drop_m": dz,
                        "stable": disp < STAB_THRESHOLD,
                        "fell": dz > FALL_DZ,
                        "fragile": _is_fragile(it),
                        # settled pose bounds (convex hull), for post-settling containment / SCS_all
                        "settled_lo": [round(float(v), 5) for v in vw.min(0)],
                        "settled_hi": [round(float(v), 5) for v in vw.max(0)]})
        n = len(per)
        out = {"stab": 100.0 * sum(o["stable"] for o in per) / n if n else 100.0,
               "n": n, "per_object": per, "sim_geom": SIM_GEOM, "initial_penetration": init_pen}
        return out
    except Exception as e:  # same fallback semantics as metrics.evaluate_stability (0 stable)
        out = {"stab": 0.0, "n": len(result.placements), "per_object": [], "error": str(e)}
        return out
    finally:
        if client is not None:
            try:
                p.disconnect(client)
            except Exception:
                pass
        gc.collect()


def _vhacd_parts(mesh_path, centred_mesh):
    """Convex parts (list of vertex arrays, centred object frame) of the cached V-HACD
    decomposition of the object mesh."""
    import hashlib
    import pybullet as p
    import trimesh
    root = os.path.join(os.getenv("SEMPACK_CACHE", "cache"),
                        "vhacd_v1_meshfix" if os.getenv("SEMPACK_MESH_FIX", "") == "1" else "vhacd_v1")
    os.makedirs(root, exist_ok=True)
    key = hashlib.sha256(open(mesh_path, "rb").read()).hexdigest()[:16]
    out = os.path.join(root, key + ".obj")
    if not os.path.exists(out):
        tag = f"{key}_{os.getpid()}"
        src, tmp_out = os.path.join(root, tag + "_in.obj"), os.path.join(root, tag + "_out.obj")
        m = centred_mesh
        if len(m.faces) > 200_000:
            from ..geometry.solid import _decimate
            m = _decimate(m, 200_000)
        m.export(src)
        p.vhacd(src, tmp_out, os.path.join(root, tag + ".log"), resolution=200000, depth=20,
                concavity=0.0025, maxNumVerticesPerCH=64)
        os.replace(tmp_out, out)                     # atomic: identical meshes in parallel workers
        os.unlink(src)
    parts, cur = [], []
    for line in open(out):
        if line.startswith("o ") and cur:
            parts.append(np.array(cur)); cur = []
        elif line.startswith("v "):
            cur.append([float(x) for x in line.split()[1:4]])
    if cur:
        parts.append(np.array(cur))
    return out, parts


def _create_body_fixed(p, pl, it):
    """Body with the placement orientation applied ONCE. Frame origin = object box centre (COM
    approximation, as in the legacy evaluation); world position chosen so that the rotated mesh's
    minimum corner is at the planned/recorded minimum corner."""
    geom = TwoLevelGeometry(it.mesh_path)
    m = geom.mesh.copy()
    c = (m.bounds[0] + m.bounds[1]) / 2.0
    m.apply_translation(-c)
    R = np.asarray(pl.rotation_matrix if pl.rotation_matrix is not None
                   else Rotations24.generate_rotations_24()[pl.rotation_idx], float)
    if SIM_GEOM == "vhacd":
        path, parts = _vhacd_parts(it.mesh_path, m)
        shape = p.createCollisionShape(p.GEOM_MESH, fileName=path)
        verts = np.vstack(parts)
    else:
        hull = m.convex_hull
        fd, path = tempfile.mkstemp(suffix=".obj")
        with os.fdopen(fd, "w") as f:
            for v in hull.vertices:
                f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
            for face in hull.faces:
                f.write(f"f {face[0]+1} {face[1]+1} {face[2]+1}\n")
        shape = p.createCollisionShape(p.GEOM_MESH, fileName=path, flags=p.URDF_INITIALIZE_SAT_FEATURES)
        os.unlink(path)
        verts = hull.vertices
    rv = m.vertices @ R.T
    base = np.array([pl.pose.x, pl.pose.y, pl.pose.z]) - rv.min(0)
    quat = Rot.from_matrix(R).as_quat()
    body = p.createMultiBody(it.mass_kg, shape, basePosition=base.tolist(), baseOrientation=quat.tolist())
    p.changeDynamics(body, -1, lateralFriction=0.5, rollingFriction=0.002, spinningFriction=0.001,
                     restitution=0.0)
    start_pos, _ = p.getBasePositionAndOrientation(body)
    return {'id': body, 'item_id': pl.item_id, 'start_pos': np.array(start_pos), 'verts': np.asarray(verts)}


def _initial_penetration(p, bodies, tol=0.002):
    """Penetration between bodies in the SIMULATION geometry before the first step."""
    # getClosestPoints does not touch the contact cache / warm starting (performCollisionDetection
    # does, and changed the subsequent trajectory: legacy Stab must stay bit-identical)
    worst = {}
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            cps = p.getClosestPoints(bodies[i]['id'], bodies[j]['id'], 0.0)
            d = min([c[8] for c in cps] or [0.0])
            if d < 0:
                worst[(bodies[i]['item_id'], bodies[j]['item_id'])] = d
    return {"pairs_gt_tol": sum(1 for v in worst.values() if -v > tol),
            "max_depth_m": round(float(-min(worst.values())), 5) if worst else 0.0, "tol_m": tol}


def violation_breakdown(result, items):
    """Paper Viol split by type + NeighViol split by pair type."""
    n_viol, msgs = paper_metrics.evaluate_violations(result, items, None)
    fragile_support = sum(1 for m in msgs if " on fragile " in m)
    overload = n_viol - fragile_support

    items_dict = {it.id: it for it in items}
    PROX = 0.03

    def tags(i):
        it = items_dict.get(i)
        return set(t.lower() for t in it.tags) if it else set()

    sharp_roll, sharp_frag = set(), set()
    for pl in result.placements:
        if 'sharp' not in tags(pl.item_id):
            continue
        x, y, z = pl.pose.x, pl.pose.y, pl.pose.z
        dx, dy, dz = pl.aabb_rotated
        for o in result.placements:
            if o.item_id == pl.item_id:
                continue
            ox, oy, oz = o.pose.x, o.pose.y, o.pose.z
            odx, ody, odz = o.aabb_rotated
            if not (z < oz + odz and z + dz > oz):
                continue
            x_touch = abs(x - (ox + odx)) < PROX or abs((x + dx) - ox) < PROX
            y_touch = abs(y - (oy + ody)) < PROX or abs((y + dy) - oy) < PROX
            y_ov = y < oy + ody and y + dy > oy
            x_ov = x < ox + odx and x + dx > ox
            if not ((x_touch and y_ov) or (y_touch and x_ov)):
                continue
            ot = tags(o.item_id)
            pair = tuple(sorted([pl.item_id, o.item_id]))
            if 'rollable' in ot:
                sharp_roll.add(pair)
            if 'fragile' in ot:
                sharp_frag.add(pair)
    neigh = len(sharp_roll | sharp_frag)
    return {"viol": n_viol, "viol_overload": overload, "viol_fragile_support": fragile_support,
            "neighviol": neigh, "neigh_sharp_rollable": len(sharp_roll),
            "neigh_sharp_fragile": len(sharp_frag)}


def utilization(result, items, container):
    """AABB volume of packed items / container volume, capped at 1."""
    items_dict = {it.id: it for it in items}
    real_vol = 0.0
    for p in result.placements:
        if p.item_id in items_dict:
            if getattr(p, 'aabb_rotated', None):
                real_vol += p.aabb_rotated[0] * p.aabb_rotated[1] * p.aabb_rotated[2]
            else:
                real_vol += items_dict[p.item_id].volume_m3
    return min(real_vol / container.volume(), 1.0)


def utilization_mesh(result, items, container):
    """Added metric (IR-BPP's own 'ratio'): sum of packed object volumes / bin volume.
    Unlike the AABB proxy it is not inflated by tilted or nested placements, so it is
    the fair compactness measure when comparing with IR-BPP (whose simulated poses are
    often non-axis-aligned)."""
    items_dict = {it.id: it for it in items}
    vol = sum(items_dict[p.item_id].volume_m3 for p in result.placements if p.item_id in items_dict)
    return vol / container.volume()


def aabb_overlap_fraction(result, container):
    """Sum of pairwise AABB intersection volumes / bin volume (diagnostic)."""
    import itertools
    P = result.placements
    if len(P) < 2:
        return 0.0
    lo = np.array([[p.pose.x, p.pose.y, p.pose.z] for p in P])
    hi = lo + np.array([p.aabb_rotated for p in P])
    tot = 0.0
    for i, j in itertools.combinations(range(len(P)), 2):
        d = np.clip(np.minimum(hi[i], hi[j]) - np.maximum(lo[i], lo[j]), 0, None)
        tot += float(d.prod())
    return tot / container.volume()
