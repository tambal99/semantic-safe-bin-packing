"""
Multi-level semantic packer (levels L0-L4).

Geometric candidate generation is a port of the heightmap packing logic of IR-BPP
(Zhao et al., ACM TOG 2023; https://github.com/alexfrom0815/IR-BPP):
  - dense 2D action grid (2 cm) over a 1 cm heightmap;
  - each rotated item mesh is ray-cast to obtain bottom/top height maps;
  - posZ of every grid cell is computed from the heightmap;
  - candidates are scored with the IR-BPP heuristics DBLF, FIRSTFIT and HM.

Semantic integration levels:
  L0: geometry only, all 24 axis-aligned rotations, best-scoring candidate.
  L1: semantic rotation filtering + deterministic hard rules (first passing candidate).
  L2: L1 + LLM tie-break when the top-2 passing candidates are ambiguous.
  L3: best passing candidate of DBLF, FIRSTFIT and HM; the LLM selects among them.
  L4: top-3 passing candidates per heuristic (up to 9); the LLM selects only if the
      de-duplicated candidates are spatially spread out.

Container fit: a rotation whose extent exceeds the container in X or Y
has no valid position (ENFORCE_CONTAINER_FIT, enabled in all reported experiments).
"""

import json
import os
import time
import numpy as np
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from ..schemas import Item, Container, Placement, Pose6D, PackingResult, PackingMetrics
from ..geometry.rotations import Rotations24
from ..evaluation.diagnostics import DIAG, ENABLED as DIAG_ENABLED, summarise_rule_scan

# Reject rotations whose X or Y extent exceeds the container.
# All experiments reported in the revised manuscript use True.
ENFORCE_CONTAINER_FIT = True

# Gate fix of protocol v2.1 (phase-0 rule audit): get_5side_context keeps ONE neighbour per side
# (the last placed); with ALL_SIDE_NEIGHBOURS the hard rules check EVERY neighbour within 2 cm on
# each side (context["<side>_all"]). The LLM prompt is unchanged (it shows one neighbour per side).
# Default off = the archived v1/v2 results.
ALL_SIDE_NEIGHBOURS = os.getenv("SEMPACK_GATE_ALL_NEIGHBOURS", "0") == "1"

# Planner fix of protocol v2.1 (phase-0 containment audit): the bottom height map is sampled by
# rays on a 1 cm grid; when every ray hits the object's underside above its lowest point,
# posZ = max((region - hmB) * mB) becomes negative and the object is planned below the floor
# (archived OPA/YCB placements down to -2.75 cm). With FLOOR_CLAMP, posZ >= 0.
FLOOR_CLAMP = os.getenv("SEMPACK_FLOOR_CLAMP", "0") == "1"

# Protocol v2.2 (Phase 2): solid collision validation of every candidate before it can be
# accepted or enter a shortlist (lazy, in ranking order). Solid proxies: geometry/solid.py.
COLLISION_CHECK = os.getenv("SEMPACK_COLLISION", "0") == "1"
COLLISION_TOL_M = float(os.getenv("SEMPACK_COLLISION_TOL", "0.002"))
# Two-stage narrow phase: voxel-proxy depth d_p <= GREY_LO -> accept; d_p >= GREY_HI -> reject;
# otherwise the exact sample-based GWN depth on the meshes decides. GREY_LO/GREY_HI are the
# declared defaults; the planned calibration (audit/phase2/validate_proxy.py) was NOT run before
# the Stage B pilot, and GREY_LO = 0 lets proxy false negatives through
# (results/phase2/geometry_audit.md §4).
# Prompt labels v2 (Phase 2, §4): the selector prompt marks a neighbour/support FRAGILE with the
# same threshold as the rules and SCS (fragility > 0.7) and always shows the numeric value.
# v1 (historical, archived L2/L3/L4 runs): FRAGILE when fragility > 0.5, no value.
PROMPT_LABELS_V2 = os.getenv("SEMPACK_PROMPT_LABELS", "v1") == "v2"
FRAGILE_LABEL_GT = 0.7 if PROMPT_LABELS_V2 else 0.5

# Shortlist policy v2 (Phase 2, §5.2): rank-based merge across heuristics (no raw-score comparison
# across heuristics), orientation-aware 2 cm de-duplication (first kept), fixed-order fallback.
SHORTLIST_V2 = os.getenv("SEMPACK_SHORTLIST", "v1") == "v2"
COLLISION_GREY_LO = float(os.getenv("SEMPACK_COLLISION_GREY_LO", "0.0"))
COLLISION_GREY_HI = float(os.getenv("SEMPACK_COLLISION_GREY_HI", "0.008"))


class CollisionChecker:
    """Placed solids of one container; rejects a candidate whose estimated penetration depth with
    any placed object exceeds COLLISION_TOL_M, or whose mesh box leaves the container.
    Boundary contact (depth <= tolerance) is allowed."""

    def __init__(self, container_size, tol: float = None):
        self.C = np.asarray(container_size, float)
        self.tol = COLLISION_TOL_M if tol is None else tol
        self.placed = []                     # (item_id, rotated proxy, xyz, world mesh)
        self.stats = {"checked": 0, "rejected_collision": 0, "rejected_container": 0, "time_s": 0.0,
                      "exact_calls": 0}

    def check(self, proxy, xyz, world_mesh_fn=None):
        """world_mesh_fn(): the candidate's world mesh, built only if an exact check is needed."""
        t0 = time.perf_counter()
        self.stats["checked"] += 1
        xyz = np.asarray(xyz, float)
        res = {"ok": True, "depth_m": 0.0, "partner": None, "reason": ""}
        if np.any(xyz < -1e-6) or np.any(xyz + proxy.extent > self.C + 1e-6):
            res.update(ok=False, reason="container")
            self.stats["rejected_container"] += 1
        else:
            from ..geometry.solid import pair_depth, exact_pair_depth
            cand_mesh = None
            for pid, pp, px, pm in self.placed:
                d = pair_depth(proxy, xyz, pp, px)
                if COLLISION_GREY_LO < d < COLLISION_GREY_HI and world_mesh_fn is not None and pm is not None:
                    if cand_mesh is None:
                        cand_mesh = world_mesh_fn()
                    self.stats["exact_calls"] += 1
                    d = exact_pair_depth(cand_mesh, pm)["depth"]
                if d > res["depth_m"]:
                    res["depth_m"], res["partner"] = d, pid
                if d > self.tol:
                    res.update(ok=False, reason="collision")
                    self.stats["rejected_collision"] += 1
                    break
        self.stats["time_s"] += time.perf_counter() - t0
        return res

    def add(self, item_id, proxy, xyz, world_mesh=None):
        self.placed.append((item_id, proxy, np.asarray(xyz, float), world_mesh))


def _side_neighbours(context: dict, side: str) -> list:
    if ALL_SIDE_NEIGHBOURS and f"{side}_all" in context:
        return context[f"{side}_all"]
    return [context[side]]


# ═══════════════════════════════════════════════════════════════
#  ITEM PROPERTIES
# ═══════════════════════════════════════════════════════════════

@dataclass
class ItemProperties:
    item_id: str
    fragility: float = 0.1
    max_load_kg: float = 10.0
    material: str = "plastic"
    can_be_base: bool = True
    prefers_upright: bool = False
    is_rollable: bool = False
    is_sharp: bool = False


def extract_properties_from_tags(item: Item) -> ItemProperties:
    tags_str = " ".join(t.lower() for t in item.tags)
    fragility = 0.1
    if "fragile" in tags_str or "glass" in tags_str:
        fragility = 0.9
    elif "hollow" in tags_str or "concave" in tags_str:
        fragility = 0.6
    max_load = 10.0
    if fragility > 0.7:
        max_load = 0.3
    elif fragility > 0.4:
        max_load = 2.0
    elif "stackable" in tags_str:
        max_load = 15.0
    material = "plastic"
    if "glass" in tags_str:
        material = "glass"
    elif "metal" in tags_str:
        material = "metal"
    elif "soft" in tags_str:
        material = "soft"
    return ItemProperties(
        item_id=item.id,
        fragility=fragility,
        max_load_kg=max_load,
        material=material,
        can_be_base=fragility < 0.5,
        prefers_upright=fragility > 0.5 or "tall" in tags_str,
        is_rollable="spherical" in tags_str or "rollable" in tags_str,
        is_sharp="sharp" in tags_str,
    )


def sync_tags_from_properties(item: Item, props: ItemProperties) -> None:
    """Add tags derived from the item properties (fragile, glass/ceramic, rollable)."""
    tags = set(t.lower() for t in item.tags)
    if props.fragility > 0.7:
        tags.add("fragile")
    if props.fragility > 0.4 and props.material in ("glass", "ceramic"):
        tags.add(props.material)
    if props.is_rollable:
        tags.add("rollable")
    item.tags = list(tags)


def build_all_properties(items: List[Item]) -> Dict[str, ItemProperties]:
    return {item.id: extract_properties_from_tags(item) for item in items}


# ═══════════════════════════════════════════════════════════════
#  IR-BPP RAY-CAST FUNCTIONS  (ported from IR-BPP/tools.py)
# ═══════════════════════════════════════════════════════════════

def _gen_rays(nx: int, ny: int, res_h: float, shift: float = 0.001):
    """Port of IR-BPP tools.gen_ray_origin_direction."""
    idx = np.arange(nx * ny).reshape((nx, ny))
    origin = np.zeros((nx, ny, 3))
    origin[:, :, 0] = idx // ny * res_h + shift
    origin[:, :, 1] = idx % ny * res_h + shift
    origin[:, :, 2] = -1000.0
    direction = np.zeros_like(origin)
    direction[:, :, 2] = 1.0
    return origin, direction


def _shot_mesh(mesh, ray_o: np.ndarray, ray_d: np.ndarray, nx: int, ny: int):
    """
    Port of IR-BPP tools.shot_item.
    Ray-casts mesh to get bottom (hmB) and top (hmH) height maps.

    Returns:
        hmH : (nx, ny) top surface heights
        hmB : (nx, ny) bottom surface heights
        mH  : (nx, ny) mask where top ray hit
        mB  : (nx, ny) mask where bottom ray hit
    """
    mesh = mesh.copy()
    mesh.apply_translation(-mesh.bounding_box.vertices[0])

    ro = ray_o[:nx, :ny].reshape(-1, 3).copy()
    rd = ray_d[:nx, :ny].reshape(-1, 3).copy()

    # Bottom rays: shoot upward from below
    hmB = np.zeros(nx * ny)
    mB = np.zeros(nx * ny)
    _, idx_rayB, locsB = mesh.ray.intersects_id(
        ray_origins=ro, ray_directions=rd,
        return_locations=True, multiple_hits=False)
    if len(idx_rayB):
        hmB[idx_rayB] = locsB[:, 2]
        mB[idx_rayB] = 1
    else:
        mB[:] = 1  # no surface found → treat as open bottom

    # Top rays: shoot downward from above
    ro2 = ro.copy()
    rd2 = rd.copy()
    ro2[:, 2] *= -1   # flip to above
    rd2[:, 2] *= -1   # shoot downward
    hmH = np.zeros(nx * ny)
    mH = np.zeros(nx * ny)
    _, idx_rayH, locsH = mesh.ray.intersects_id(
        ray_origins=ro2, ray_directions=rd2,
        return_locations=True, multiple_hits=False)
    if len(idx_rayH):
        hmH[idx_rayH] = locsH[:, 2]
        mH[idx_rayH] = 1
    else:
        hmH[:] = mesh.extents[2]
        mH[:] = 1

    return hmH.reshape(nx, ny), hmB.reshape(nx, ny), mH.reshape(nx, ny), mB.reshape(nx, ny)


# ═══════════════════════════════════════════════════════════════
#  HEIGHTMAP SPACE  (port of IR-BPP environment/physics0/space.py)
# ═══════════════════════════════════════════════════════════════

class HeightmapSpace:
    """
    IR-BPP Space logic.

    Uses a 2D heightmap + dense grid to:
      1. Compute posZ for every (rotation, X, Y) grid cell
      2. Score positions using IR-BPP exact formulas
      3. Update heightmap after each placement
    """

    def __init__(self, bin_dim, resolution_act: float = 0.02, resolution_h: float = 0.01):
        self.bin_dim = np.array(bin_dim)
        self.res_h = resolution_h
        self.res_act = resolution_act
        self.step = int(round(resolution_act / resolution_h))

        # Fine grid (heightmap resolution)
        self.nx_h = int(np.ceil(bin_dim[0] / resolution_h))
        self.ny_h = int(np.ceil(bin_dim[1] / resolution_h))
        # Coarse grid (action resolution)
        self.nx_a = int(np.ceil(bin_dim[0] / resolution_act))
        self.ny_a = int(np.ceil(bin_dim[1] / resolution_act))

        self.heightmap = np.zeros((self.nx_h, self.ny_h))
        self._ray_o, self._ray_d = _gen_rays(self.nx_h, self.ny_h, resolution_h)

        # Precompute grid coordinates for scoring (IR-BPP uses these)
        idx = np.arange(self.nx_a * self.ny_a).reshape((self.nx_a, self.ny_a))
        self.cx = idx // self.ny_a
        self.cy = idx % self.ny_a

    def get_valid_positions(self, rotated_meshes: List[Tuple]):
        """
        Port of IR-BPP Space.get_possible_position().

        For each rotation, for each (X, Y) grid cell:
          posZ = max((heightmap_region - item_bottom) * bottom_mask)
          valid if posZ + item_height <= bin_height

        Args:
            rotated_meshes: list of (rot_id, trimesh.Trimesh)

        Returns:
            pos_z : {rot_id: (nx_a, ny_a) array of Z positions}
            valid  : {rot_id: (nx_a, ny_a) binary array}
            shots  : {rot_id: (hmH, hmB, mH, mB, bsize)}
        """
        pos_z, valid, shots = {}, {}, {}

        for rot_id, mesh in rotated_meshes:
            bsize = np.round(mesh.extents, 6)
            # The footprint is capped to the grid size; oversized rotations are invalidated
            # below when ENFORCE_CONTAINER_FIT is set.
            nx_o = max(1, min(int(np.ceil(bsize[0] / self.res_h)), self.nx_h))
            ny_o = max(1, min(int(np.ceil(bsize[1] / self.res_h)), self.ny_h))
            nx_oa = max(1, min(int(np.ceil(bsize[0] / self.res_act)), self.nx_a))
            ny_oa = max(1, min(int(np.ceil(bsize[1] / self.res_act)), self.ny_a))

            hmH, hmB, mH, mB = _shot_mesh(mesh, self._ray_o, self._ray_d, nx_o, ny_o)
            shots[rot_id] = (hmH, hmB, mH, mB, bsize)

            pz = np.full((self.nx_a, self.ny_a), 1e3)
            vm = np.zeros((self.nx_a, self.ny_a))

            max_X = self.nx_a - nx_oa + 1
            max_Y = self.ny_a - ny_oa + 1

            for X in range(max(1, max_X)):
                for Y in range(max(1, max_Y)):
                    if X >= max_X or Y >= max_Y:
                        break
                    c_x, c_y = X * self.step, Y * self.step
                    region = self.heightmap[c_x:c_x + nx_o, c_y:c_y + ny_o]
                    if region.shape != hmB.shape:
                        continue
                    posZ = float(np.max((region - hmB) * mB))
                    if FLOOR_CLAMP and posZ < 0.0:
                        posZ = 0.0
                    pz[X, Y] = posZ
                    if np.round(posZ + bsize[2] - self.bin_dim[2], 6) <= 0:
                        vm[X, Y] = 1

            pos_z[rot_id] = pz
            valid[rot_id] = vm

        if ENFORCE_CONTAINER_FIT:
            for rot_id, sh in shots.items():
                bsize = sh[4]
                if bsize[0] > self.bin_dim[0] + 1e-6 or bsize[1] > self.bin_dim[1] + 1e-6:
                    valid[rot_id] = valid[rot_id] * 0

        return pos_z, valid, shots

    def score_all(self, method: str, pos_z: dict, valid: dict, shots: dict) -> List[Tuple]:
        """
        Port of IR-BPP Space.get_heuristic_action() — returns ALL valid candidates sorted.

        IR-BPP exact formulas:
          DBLF      : (cx + cy) * res_act + 100 * posZ
          FIRSTFIT  : (cx + cy)
          HM        : (cx + cy) * res_act + 100 * sum(heightmap_after_placement)
          MINZ      : posZ (not used in the experiments)

        Returns:
            list of (score, rot_id, lx, ly) sorted ascending (lower = better)
        """
        INF = 1e6
        all_candidates = []

        for rot_id, pz in pos_z.items():
            vm = valid[rot_id]
            if not vm.any():
                continue

            if method == 'MINZ':
                sc = pz.copy()

            elif method == 'DBLF':
                sc = (self.cx + self.cy) * self.res_act + 100.0 * pz

            elif method == 'FIRSTFIT':
                sc = (self.cx + self.cy).astype(float)

            elif method == 'HM':
                sc = (self.cx + self.cy) * self.res_act
                sc = sc.astype(float)
                hmH, hmB, mH, mB, bsize = shots[rot_id]
                nx_o = max(1, int(np.ceil(bsize[0] / self.res_h)))
                ny_o = max(1, int(np.ceil(bsize[1] / self.res_h)))
                for X in range(self.nx_a):
                    for Y in range(self.ny_a):
                        if vm[X, Y] == 0:
                            continue
                        c_x, c_y = X * self.step, Y * self.step
                        region = self.heightmap[c_x:c_x + nx_o, c_y:c_y + ny_o]
                        if region.shape == hmH.shape:
                            hm_prime = np.maximum(hmH + pz[X, Y], region)
                            sc[X, Y] += float(np.sum(hm_prime)) * 100.0
            else:
                raise ValueError(f"Unknown scoring method: {method}")

            sc = np.round(sc, 6)
            for X in range(self.nx_a):
                for Y in range(self.ny_a):
                    if vm[X, Y] == 1:
                        all_candidates.append((sc[X, Y], rot_id, X, Y))

        all_candidates.sort(key=lambda c: c[0])
        return all_candidates

    def update(self, rot_id: int, lx: int, ly: int, posZ: float, shots: dict):
        """Update heightmap after placement. Port of Space.place_item_trimesh()."""
        hmH, hmB, mH, mB, bsize = shots[rot_id]
        nx_o = max(1, int(np.ceil(bsize[0] / self.res_h)))
        ny_o = max(1, int(np.ceil(bsize[1] / self.res_h)))
        c_x, c_y = lx * self.step, ly * self.step
        region = self.heightmap[c_x:c_x + nx_o, c_y:c_y + ny_o]
        if region.shape == hmH.shape:
            # Only raise heightmap where the item has actual material (mH=1).
            # Without this mask, cells outside non-rectangular items (spheres, cups, etc.)
            # get inflated to posZ, forcing subsequent items to float above empty space.
            new_heights = np.maximum(region, hmH + posZ)
            self.heightmap[c_x:c_x + nx_o, c_y:c_y + ny_o] = np.where(mH > 0, new_heights, region)

    def to_xyz(self, lx: int, ly: int, posZ: float) -> Tuple[float, float, float]:
        return float(lx * self.res_act), float(ly * self.res_act), float(posZ)


# ═══════════════════════════════════════════════════════════════
#  5-SIDE CONTEXT (for hard rules + LLM prompt)
# ═══════════════════════════════════════════════════════════════

def get_5side_context(position, aabb_rotated, placements: List[Placement],
                      item_properties: dict, container: Container) -> dict:
    x, y, z = position
    dx, dy, dz = aabb_rotated
    cx, cy, cz = container.size

    context = {
        "bottom": {"type": "floor", "item_id": None, "fragile": False},
        "neg_x": {"type": "empty", "item_id": None, "distance": x},
        "pos_x": {"type": "empty", "item_id": None, "distance": cx - (x + dx)},
        "neg_y": {"type": "empty", "item_id": None, "distance": y},
        "pos_y": {"type": "empty", "item_id": None, "distance": cy - (y + dy)},
    }

    wall_t = 0.005
    if x < wall_t:          context["neg_x"] = {"type": "wall", "item_id": None, "distance": 0}
    if x + dx > cx - wall_t: context["pos_x"] = {"type": "wall", "item_id": None, "distance": 0}
    if y < wall_t:          context["neg_y"] = {"type": "wall", "item_id": None, "distance": 0}
    if y + dy > cy - wall_t: context["pos_y"] = {"type": "wall", "item_id": None, "distance": 0}

    proximity = 0.02
    bottom_supports = []

    for placed in placements:
        px, py, pz = placed.pose.x, placed.pose.y, placed.pose.z
        pdx, pdy, pdz = placed.aabb_rotated
        overlap_x = (x < px + pdx) and (x + dx > px)
        overlap_y = (y < py + pdy) and (y + dy > py)

        if overlap_x and overlap_y and abs((pz + pdz) - z) < 0.02:
            props = item_properties.get(placed.item_id, ItemProperties(placed.item_id))
            bottom_supports.append({
                "type": "item", "item_id": placed.item_id,
                "fragile": props.fragility > FRAGILE_LABEL_GT,
                "fragility": props.fragility,
                "max_load_kg": props.max_load_kg,
            })

        def _set(side, dist):
            nb = {"type": "item", "item_id": placed.item_id, "distance": dist}
            context[side] = nb                                   # last placed (legacy)
            context.setdefault(f"{side}_all", []).append(nb)     # every neighbour (v2.1 gate)

        if overlap_y and abs(pz - z) < max(dz, pdz):
            if abs((px + pdx) - x) < proximity:
                _set("neg_x", abs((px + pdx) - x))
            if abs((x + dx) - px) < proximity:
                _set("pos_x", abs((x + dx) - px))
        if overlap_x and abs(pz - z) < max(dz, pdz):
            if abs((py + pdy) - y) < proximity:
                _set("neg_y", abs((py + pdy) - y))
            if abs((y + dy) - py) < proximity:
                _set("pos_y", abs((y + dy) - py))

    if bottom_supports:
        worst = max(bottom_supports, key=lambda s: s["fragility"])
        context["bottom"] = worst
        context["bottom_all"] = bottom_supports

    return context


def context_to_text(context: dict, item_properties: dict) -> str:
    lines = []
    names = {"bottom": "Bottom", "neg_x": "Left", "pos_x": "Right",
             "neg_y": "Front", "pos_y": "Back"}
    for key, label in names.items():
        info = context[key]
        if info["type"] == "floor":
            lines.append(f"  {label}: FLOOR")
        elif info["type"] == "wall":
            lines.append(f"  {label}: WALL")
        elif info["type"] == "item":
            item_id = info["item_id"]
            props = item_properties.get(item_id, ItemProperties(item_id))
            frag = " FRAGILE" if props.fragility > FRAGILE_LABEL_GT else ""
            if PROMPT_LABELS_V2:
                lines.append(f"  {label}: {item_id}{frag} (fragility: {props.fragility:.2f}, "
                             f"max_load: {props.max_load_kg:.1f}kg)")
            else:
                lines.append(f"  {label}: {item_id}{frag} (max_load: {props.max_load_kg:.1f}kg)")
        else:
            lines.append(f"  {label}: EMPTY ({info.get('distance', 0) * 100:.0f}cm)")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
#  HARD RULES  (Level 1+)
# ═══════════════════════════════════════════════════════════════

def check_hard_rules(item: Item, item_props: ItemProperties,
                     context: dict, item_properties: dict) -> Tuple[bool, str]:
    tags_str = " ".join(t.lower() for t in item.tags)

    # Rule 1: heavy item on fragile support
    bottom_list = context.get("bottom_all", [])
    if not bottom_list and context["bottom"]["type"] == "item":
        bottom_list = [context["bottom"]]

    for bottom in bottom_list:
        if bottom.get("type") != "item":
            continue
        sup = item_properties.get(bottom["item_id"], ItemProperties(bottom["item_id"]))
        if item.mass_kg > sup.max_load_kg:
            return False, f"HEAVY: {item.id} ({item.mass_kg:.2f}kg) > {bottom['item_id']} ({sup.max_load_kg:.1f}kg)"
        if sup.fragility > 0.7 and item.mass_kg > 0.2:
            return False, f"FRAGILE: {item.id} on {bottom['item_id']}"

    # Rule 2: rollable item needs at least 1 lateral support if placed on another item
    # (floor placement is always fine — container walls prevent rolling)
    if item_props.is_rollable:
        sides = sum(1 for s in ["neg_x", "pos_x", "neg_y", "pos_y"]
                    if context[s]["type"] in ("wall", "item"))
        if context["bottom"]["type"] == "item" and sides < 1:
            return False, f"ROLL: {item.id} may roll (no lateral support)"

    # Rule 3: sharp item must not be adjacent to rollable or fragile neighbors
    if "sharp" in tags_str:
        for side in ["neg_x", "pos_x", "neg_y", "pos_y"]:
            for neighbor in _side_neighbours(context, side):
                if neighbor["type"] != "item":
                    continue
                nid = neighbor["item_id"]
                nprops = item_properties.get(nid, ItemProperties(nid))
                if nprops.is_rollable:
                    return False, f"SHARP_ROLL: {item.id} (sharp) adjacent to {nid} (rollable)"
                if nprops.fragility > 0.7:
                    return False, f"SHARP_FRAGILE: {item.id} (sharp) adjacent to {nid} (fragile)"

    # Rule 4 (mirror of Rule 3): fragile/rollable item next to an already-placed sharp neighbor.
    # evaluate_violations checks both directions — we must too, or L3 gets post-hoc violations.
    if item_props.fragility > 0.7 or item_props.is_rollable:
        for side in ["neg_x", "pos_x", "neg_y", "pos_y"]:
            for neighbor in _side_neighbours(context, side):
                if neighbor["type"] != "item":
                    continue
                nid = neighbor["item_id"]
                nprops = item_properties.get(nid, ItemProperties(nid))
                if nprops.is_sharp:
                    return False, f"SHARP_ADJ: {nid} (sharp) adjacent to {item.id} (fragile/rollable)"

    return True, "OK"


def all_rule_violations(item: Item, item_props: ItemProperties,
                        context: dict, item_properties: dict) -> List[str]:
    """Every hard rule a candidate triggers (diagnostics; same predicates as check_hard_rules,
    which stops at the first). Rule codes: HEAVY, FRAGILE, ROLL, SHARP_ROLL, SHARP_FRAGILE,
    SHARP_ADJ. check_hard_rules passes  <=>  this list is empty."""
    out = []
    tags_str = " ".join(t.lower() for t in item.tags)
    bottom_list = context.get("bottom_all", [])
    if not bottom_list and context["bottom"]["type"] == "item":
        bottom_list = [context["bottom"]]
    for bottom in bottom_list:
        if bottom.get("type") != "item":
            continue
        sup = item_properties.get(bottom["item_id"], ItemProperties(bottom["item_id"]))
        if item.mass_kg > sup.max_load_kg:
            out.append("HEAVY")
        if sup.fragility > 0.7 and item.mass_kg > 0.2:
            out.append("FRAGILE")
    if item_props.is_rollable:
        sides = sum(1 for s in ["neg_x", "pos_x", "neg_y", "pos_y"]
                    if context[s]["type"] in ("wall", "item"))
        if context["bottom"]["type"] == "item" and sides < 1:
            out.append("ROLL")
    if "sharp" in tags_str:
        for side in ["neg_x", "pos_x", "neg_y", "pos_y"]:
            for nb in _side_neighbours(context, side):
                if nb["type"] != "item":
                    continue
                npr = item_properties.get(nb["item_id"], ItemProperties(nb["item_id"]))
                if npr.is_rollable:
                    out.append("SHARP_ROLL")
                if npr.fragility > 0.7:
                    out.append("SHARP_FRAGILE")
    if item_props.fragility > 0.7 or item_props.is_rollable:
        for side in ["neg_x", "pos_x", "neg_y", "pos_y"]:
            for nb in _side_neighbours(context, side):
                if nb["type"] != "item":
                    continue
                npr = item_properties.get(nb["item_id"], ItemProperties(nb["item_id"]))
                if npr.is_sharp:
                    out.append("SHARP_ADJ")
    return sorted(set(out))


# ═══════════════════════════════════════════════════════════════
#  LLM SELECTOR  (Level 2 + 3)
# ═══════════════════════════════════════════════════════════════

class _RateLimiter:
    """Token-bucket: at most max_calls per 60-second window."""
    def __init__(self, max_calls=12):
        self._max = max_calls
        self._calls = []

    def wait(self):
        now = time.time()
        self._calls = [t for t in self._calls if now - t < 60]
        if len(self._calls) >= self._max:
            sleep_for = 60 - (now - self._calls[0]) + 1
            print(f"  Rate limit: waiting {sleep_for:.0f}s...")
            time.sleep(sleep_for)
            self._calls = [t for t in self._calls if time.time() - t < 60]
        self._calls.append(time.time())


# Shared across all LLMSelector instances so sequential experiments don't burst.
# Tier 1 Postpay = 2000 RPM; 100 is a safe ceiling that avoids 429.
_GLOBAL_RL = _RateLimiter(max_calls=100)


# Contextual L2 trigger (Eqs. 19-21). L2_EPS only absorbs floating-point error, so that a
# score gap of exactly 0.05 and a distance of exactly 5 cm trigger a call.
L2_TAU_SCORE = 0.05
L2_TAU_DIST = 0.05
L2_EPS = 1e-9


def l2_trigger(score_gap: float, dist_m: float) -> bool:
    return score_gap <= L2_TAU_SCORE + L2_EPS and dist_m >= L2_TAU_DIST - L2_EPS


class LLMSelector:
    CACHE_FILE = "llm_properties_cache.json"

    def __init__(self, llm_config=None):
        self.client = None
        self.model = "gemini-2.5-flash"
        self.stats = {'calls': 0, 'fallbacks': 0, 'enrichments': 0}
        self.decision_log = []   # saved prompts + choices for every LLM call
        self._props_cache = self._load_cache()
        self._rl = _GLOBAL_RL

        if llm_config and llm_config.get('client') is not None:
            # Injected client (offline replay of archived LLM responses, see llm/replay.py)
            self.client = llm_config['client']
            self.model = llm_config.get('model', self.model)
        elif llm_config and llm_config.get('api_key'):
            try:
                import google.genai as genai
                self.client = genai.Client(api_key=llm_config['api_key'])
                self.model = llm_config.get('model', self.model)
                print(f"  LLM: {self.model}")
            except Exception as e:
                print(f"  LLM init failed: {e}")

    def _load_cache(self):
        try:
            with open(self.CACHE_FILE, 'r') as f:
                return json.load(f)
        except:
            return {}

    def _save_cache(self):
        with open(self.CACHE_FILE, 'w') as f:
            json.dump(self._props_cache, f, indent=2)

    def enrich_properties(self, items: List[Item],
                          properties: Dict[str, ItemProperties]) -> Dict[str, ItemProperties]:
        """Enrich item properties via LLM (batch, cached)."""
        if not self.client:
            return properties

        uncached = [it for it in items if it.id not in self._props_cache]

        # Apply cached results first
        for item in items:
            if item.id in self._props_cache:
                c = self._props_cache[item.id]
                if item.id in properties:
                    properties[item.id].fragility = c.get('fragility', properties[item.id].fragility)
                    properties[item.id].max_load_kg = c.get('max_load_kg', properties[item.id].max_load_kg)
                    properties[item.id].material = c.get('material', properties[item.id].material)

        if not uncached:
            print(f"  All {len(items)} items from LLM cache")
            return properties

        desc = "\n".join([
            f"- {it.id}: mass={it.mass_kg:.2f}kg, "
            f"size={it.aabb[0]:.2f}x{it.aabb[1]:.2f}x{it.aabb[2]:.2f}m, tags={it.tags}"
            for it in uncached
        ])
        prompt = f"""You are a physics engineer analyzing items for a packing robot.
For each item, determine physical properties.

ITEMS:
{desc}

Reply STRICTLY in JSON array:
[{{"id": "name", "fragility": 0.0-1.0, "max_load_kg": number, "material": "type"}}]

Rules: Glass/ceramic fragility>0.8 max_load<0.5. Metal cans fragility<0.2 max_load 5-10."""

        for attempt in range(5):
            try:
                self._rl.wait()
                resp = self.client.models.generate_content(model=self.model, contents=prompt)
                text = resp.text.strip()
                if "```json" in text: text = text.split("```json")[1].split("```")[0]
                elif "```" in text: text = text.split("```")[1].split("```")[0]
                data = json.loads(text.strip())
                for obj in data:
                    iid = obj.get("id", "")
                    if iid in properties:
                        properties[iid].fragility = obj.get("fragility", properties[iid].fragility)
                        properties[iid].max_load_kg = obj.get("max_load_kg", properties[iid].max_load_kg)
                        properties[iid].material = obj.get("material", properties[iid].material)
                    self._props_cache[iid] = obj
                self._save_cache()
                self.stats['enrichments'] += 1
                print(f"  LLM enriched {len(data)} items")
                return properties
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    wait = 30 + attempt * 15
                    print(f"  API quota (attempt {attempt+1}/5). Waiting {wait}s...")
                    time.sleep(wait)
                else:
                    print(f"  LLM enrich failed: {e}")
                    break
        return properties

    @staticmethod
    def _build_candidate_summary(i: int, pl, sc, ctx: dict,
                                 method: str, item_properties: dict) -> Tuple[str, int]:
        """
        Build a concise, physics-rich summary for one candidate.
        Returns (text, lateral_count).
        """
        # Count lateral supports (walls + touching items on 4 sides)
        lateral = sum(1 for s in ["neg_x", "pos_x", "neg_y", "pos_y"]
                      if ctx[s]["type"] in ("wall", "item"))

        # Base description
        bottom = ctx["bottom"]
        if bottom["type"] == "floor":
            base_desc = "FLOOR"
        elif bottom["type"] == "item":
            bid = bottom.get("item_id", "?")
            bprops = item_properties.get(bid, ItemProperties(bid))
            base_desc = f"ON {bid} (fragility={bprops.fragility:.1f}, max_load={bprops.max_load_kg:.1f}kg)"
        else:
            base_desc = "UNKNOWN"

        # Side summary
        side_map = {"neg_x": "L", "pos_x": "R", "neg_y": "F", "pos_y": "B"}
        sides = []
        for key, label in side_map.items():
            info = ctx[key]
            if info["type"] == "wall":
                sides.append(f"{label}:WALL")
            elif info["type"] == "item":
                nid = info["item_id"]
                nprops = item_properties.get(nid, ItemProperties(nid))
                tag = "fragile" if nprops.fragility > FRAGILE_LABEL_GT else "solid"
                if PROMPT_LABELS_V2:
                    sides.append(f"{label}:{nid}({tag}, fragility {nprops.fragility:.2f})")
                else:
                    sides.append(f"{label}:{nid}({tag})")
            else:
                dist_cm = info.get("distance", 0) * 100
                sides.append(f"{label}:EMPTY({dist_cm:.0f}cm)")

        height_cm = pl.pose.z * 100
        label = chr(65 + i)
        text = (f"Candidate {label} [{method}]  lateral_supports={lateral}/4  base={base_desc}"
                f"  height={height_cm:.1f}cm\n"
                f"  Sides: {' | '.join(sides)}\n")
        return text, lateral

    def choose(self, candidates_to_eval: List[Tuple], item: Item,
               item_properties: dict, log_prefix: str = "LLM") -> Optional[Placement]:
        """
        Ask LLM to choose between physically distinct placement candidates.

        candidates_to_eval: list of (Placement, score, context, method_name)
        """
        if not candidates_to_eval:
            return None
        if not self.client or len(candidates_to_eval) == 1:
            return candidates_to_eval[0][0]

        self.stats['calls'] += 1
        item_props = item_properties.get(item.id, ItemProperties(item.id))

        cand_text = ""
        lateral_counts = []
        for i, cand_tuple in enumerate(candidates_to_eval):
            pl, sc, ctx = cand_tuple[0], cand_tuple[1], cand_tuple[2]
            method = cand_tuple[3] if len(cand_tuple) > 3 else "Algorithm"
            summary, lat = self._build_candidate_summary(i, pl, sc, ctx, method, item_properties)
            cand_text += summary + "\n"
            lateral_counts.append(lat)

        prompt = f"""You are a physics-aware bin packing robot. Select the SAFEST and most STABLE placement.

ITEM: {item.id}  size={item.aabb[0]:.3f}x{item.aabb[1]:.3f}x{item.aabb[2]:.3f}m | mass={item.mass_kg:.2f}kg | material={item_props.material} | fragility={item_props.fragility:.2f} | rollable={item_props.is_rollable}

{cand_text}
SELECTION RULES (apply strictly in this order):
1. SEMANTIC SAFETY (highest priority — eliminates candidates):
   - NEVER place a sharp item adjacent (any side) to a fragile or rollable item.
   - NEVER place a heavy item (mass > 1kg) directly on top of a fragile item.
   - Eliminate any candidate that violates these rules before comparing others.
2. STABILITY (most important for remaining candidates):
   - Prefer the candidate with the highest lateral_supports count (walls + touching items).
   - More lateral supports = less chance of tipping under gravity = better stability.
   - Stacking on a solid non-fragile item (fragility < 0.3) is FINE and often more stable than floor placement.
3. BASE SAFETY: if base is ON-ITEM, verify that item.mass_kg <= base max_load_kg. If not, prefer alternative.
4. HEIGHT: last tiebreaker — prefer lower placement height (more compact = more stable overall).

Reply ONLY JSON: {{"choice": "A", "reason": "one sentence explaining the deciding rule"}}"""

        from .context import transient_api_error, TRANSIENT_MAX_WAITS
        attempt, transient = 0, 0
        while attempt < 5:
            try:
                self._rl.wait()
                resp = self.client.models.generate_content(model=self.model, contents=prompt)
                model_version = getattr(resp, "model_version", None)
                text = resp.text.strip()
                if "```" in text:
                    text = (text.split("```json")[-1].split("```")[0]
                            if "```json" in text else text.split("```")[1].split("```")[0])
                result = json.loads(text.strip())
                choice = result.get("choice", "A").upper()
                reason = result.get("reasoning", result.get("reason", ""))
                idx = ord(choice) - ord('A')
                if 0 <= idx < len(candidates_to_eval):
                    print(f"    LLM ({log_prefix}) -> {choice}: {reason}")
                    det = deterministic_choice(candidates_to_eval, item, item_properties)
                    self.decision_log.append({
                        "item_id": item.id,
                        "prompt": prompt,
                        "choice": choice,
                        "reason": reason,
                        "n_candidates": len(candidates_to_eval),
                        # shadow deterministic selector on the SAME shortlist;
                        # does not influence the decision
                        "det_choice": chr(65 + det["index"]), "det_step": det["deciding_step"],
                        "det_tied_all": det["tied_under_all_priorities"],
                        "model_version": model_version if isinstance(model_version, str) else None,
                        "attempt": attempt + 1, "transient_waits": transient,
                    })
                    return candidates_to_eval[idx][0]
                break
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    wait = 30 + attempt * 15
                    print(f"    LLM quota (attempt {attempt+1}/5), waiting {wait}s...")
                    time.sleep(wait)
                    attempt += 1
                elif transient_api_error(e) and transient < TRANSIENT_MAX_WAITS:
                    transient += 1
                    self.stats['transient_waits'] = self.stats.get('transient_waits', 0) + 1
                    print(f"    LLM unavailable, waiting ({transient}/{TRANSIENT_MAX_WAITS}): {str(e)[:60]}")
                    time.sleep(min(60, 10 + 5 * transient))
                else:
                    self.stats['fallbacks'] += 1
                    print(f"    LLM error (attempt {attempt+1}/5): {e}")
                    if attempt < 4:
                        time.sleep(2 * (attempt + 1))
                        attempt += 1
                    else:
                        break

        return candidates_to_eval[0][0]


# ═══════════════════════════════════════════════════════════════
#  DETERMINISTIC SELECTOR  (matched control for the LLM selector)
# ═══════════════════════════════════════════════════════════════

# Operationalisation of the LLM selection prompt (LLMSelector.choose), using ONLY the candidate
# information the prompt gives the LLM (lateral_supports, base fragility / max_load, height,
# side neighbours labelled fragile/solid, item mass):
#   1. semantic exclusion: "heavy item (mass > 1 kg) directly on top of a fragile item".
#      The prompt does not define "fragile" numerically; it labels neighbours fragile when
#      fragility > 0.5, so a base with fragility > 0.5 counts as fragile here.
#      The sharp-adjacency exclusion cannot be evaluated from the prompt features: the prompt
#      states neither the item's nor the neighbours' sharpness (only names). It is therefore
#      not used; the shared L1 gate has already removed sharp-fragile / sharp-rollable lateral
#      contacts within 2 cm for every shortlisted candidate.
#   2. stability: maximise lateral_supports (walls + touching items on 4 sides);
#   3. base safety: if the base is an item, prefer item.mass_kg <= base max_load_kg;
#   4. height: prefer the lower placement height (z);
#   5. remaining ties: the shortlist order (candidate A first; the same order the LLM sees).
# If rule 1 excludes every candidate, the common fallback is candidate A (the LLM path also
# falls back to candidate A). Unknown support properties are NOT treated as safe: a base item
# missing from item_properties raises an error.
DET_FRAGILE_LABEL = FRAGILE_LABEL_GT      # follows the prompt label (0.5 v1 / 0.7 v2)
DET_HEAVY_KG = 1.0


def candidate_features(cand_tuple, item: Item, item_properties: dict) -> dict:
    pl, ctx = cand_tuple[0], cand_tuple[2]
    lateral = sum(1 for s in ["neg_x", "pos_x", "neg_y", "pos_y"] if ctx[s]["type"] in ("wall", "item"))
    b = ctx["bottom"]
    if b["type"] == "item":
        if b["item_id"] not in item_properties:
            raise KeyError(f"unknown support properties for {b['item_id']}")
        bp = item_properties[b["item_id"]]
        base = {"on_item": True, "base_id": b["item_id"], "base_fragility": bp.fragility,
                "base_max_load": bp.max_load_kg}
    else:
        base = {"on_item": False, "base_id": None, "base_fragility": None, "base_max_load": None}
    excluded = bool(base["on_item"] and item.mass_kg > DET_HEAVY_KG
                    and base["base_fragility"] > DET_FRAGILE_LABEL)
    base_ok = (not base["on_item"]) or item.mass_kg <= base["base_max_load"]
    return {"lateral": lateral, **base, "excluded": excluded, "base_ok": base_ok,
            "height": round(float(pl.pose.z), 6),
            "xyz": [round(float(pl.pose.x), 4), round(float(pl.pose.y), 4), round(float(pl.pose.z), 4)],
            "method": cand_tuple[3] if len(cand_tuple) > 3 else None}


def deterministic_choice(candidates_to_eval, item: Item, item_properties: dict) -> dict:
    """Index of the candidate chosen by the prompt priorities + which priority decided."""
    feats = [candidate_features(c, item, item_properties) for c in candidates_to_eval]
    pool = [i for i, f in enumerate(feats) if not f["excluded"]]
    if not pool:
        return {"index": 0, "deciding_step": "fallback_all_excluded", "tied_under_all_priorities": False,
                "features": feats}
    step = "exclusion" if len(pool) == 1 else None
    for name, key in (("lateral", lambda i: -feats[i]["lateral"]),
                      ("base_ok", lambda i: 0 if feats[i]["base_ok"] else 1),
                      ("height", lambda i: feats[i]["height"])):
        if len(pool) == 1:
            break
        best = min(key(i) for i in pool)
        new = [i for i in pool if key(i) == best]
        if len(new) < len(pool) and step is None and len(new) == 1:
            step = name
        pool = new
    tied = len(pool) > 1
    return {"index": pool[0], "deciding_step": step or ("order_tiebreak" if tied else "exclusion"),
            "tied_under_all_priorities": tied, "features": feats}


class DeterministicSelector(LLMSelector):
    """Drop-in replacement for LLMSelector.choose (same shortlist, same trigger, same fallback);
    property enrichment reads the frozen property cache only (never calls an API)."""

    def __init__(self, llm_config=None):
        super().__init__(None)
        self.model = "deterministic-prompt-priorities"

    def __bool__(self):
        return True

    def enrich_properties(self, items, properties):
        missing = [it.id for it in items if it.id not in self._props_cache]
        if missing:
            raise KeyError(f"frozen properties missing for {missing[:5]} (no defaults are assumed)")
        for it in items:
            c = self._props_cache[it.id]
            if it.id in properties:
                properties[it.id].fragility = c.get('fragility', properties[it.id].fragility)
                properties[it.id].max_load_kg = c.get('max_load_kg', properties[it.id].max_load_kg)
                properties[it.id].material = c.get('material', properties[it.id].material)
        return properties

    def choose(self, candidates_to_eval, item, item_properties, log_prefix="DET"):
        if not candidates_to_eval:
            return None
        if len(candidates_to_eval) == 1:
            return candidates_to_eval[0][0]
        self.stats['calls'] += 1
        d = deterministic_choice(candidates_to_eval, item, item_properties)
        self.decision_log.append({"item_id": item.id, "choice": chr(65 + d["index"]),
                                  "reason": f"deterministic: decided by {d['deciding_step']}",
                                  "n_candidates": len(candidates_to_eval),
                                  "det_choice": chr(65 + d["index"]), "det_step": d["deciding_step"],
                                  "det_tied_all": d["tied_under_all_priorities"],
                                  "features": d["features"]})
        return candidates_to_eval[d["index"]][0]


# ═══════════════════════════════════════════════════════════════
#  UNIFIED PACKER
# ═══════════════════════════════════════════════════════════════

class UnifiedPacker:
    """
    Semantic-integration levels L0-L4 on top of heightmap candidate generation.

    Level 0: one heuristic (DBLF, FIRSTFIT or HM), all 24 rotations, no rules
    Level 1: + object-specific allowed rotations + deterministic hard rules
    Level 2: + LLM tie-break between the top-2 passing candidates when they are ambiguous
             (|s1 - s2| <= 0.05 and >= 5 cm apart)
    Level 3: + LLM chooses among the best passing candidate of DBLF, FIRSTFIT and HM
    Level 4: + top-3 passing candidates per heuristic, 2 cm de-duplication; LLM only if the
             remaining candidates span >= 5 cm, otherwise the lowest raw score
    """

    ROTATIONS = Rotations24.generate_rotations_24()

    def __init__(self, scoring_method: str = "DBLF",
                 experiment_level: int = 0,
                 llm_config: Dict = None,
                 selector: str = "llm",
                 orient_only: bool = False):
        """selector='det': DeterministicSelector instead of the LLM (*_DET configs).
        orient_only (level 0 only): use the object's admissible (L1) rotations, no hard rules,
        no LLM (DBLF_L0_ORIENT control)."""
        self.scoring_method = scoring_method
        self.experiment_level = experiment_level
        self.orient_only = orient_only
        if experiment_level == 0:
            self.llm = None
        elif selector == "det":
            self.llm = DeterministicSelector()
        elif selector in ("ctx_llm", "ctx_det"):
            from .context import make_contextual_selectors
            CL, CD = make_contextual_selectors(LLMSelector, DeterministicSelector)
            self.llm = CL(llm_config) if selector == "ctx_llm" else CD()
        else:
            self.llm = LLMSelector(llm_config)
        self.selector_kind = selector
        # Contextual L2 (DBLF_L2_CTX_*): same records, prompt and model settings as the
        # contextual L3/L4 selectors; A/B = first two safe candidates in heuristic order.
        self._l2_ctx = experiment_level == 2 and selector in ("ctx_llm", "ctx_det")
        self.stats = {'hard_blocks': 0, 'llm_calls': 0, 'llm_fallbacks': 0,
                      'llm_diverged': 0, 'llm_contested': 0}

    def get_llm_decisions(self):
        """Return the list of LLM decision dicts recorded during the last pack_items call."""
        return self.llm.decision_log if self.llm else []

    def pack_items(self, items: List[Item], container: Container) -> PackingResult:
        start = time.time()

        item_properties = build_all_properties(items)
        for item in items:
            sync_tags_from_properties(item, item_properties[item.id])

        # Level 1+: LLM enriches properties before packing
        if self.experiment_level > 0 and self.llm:
            item_properties = self.llm.enrich_properties(items, item_properties)
            for item in items:
                sync_tags_from_properties(item, item_properties[item.id])

        self._tags_all = {it.id: set(t.lower() for t in it.tags) for it in items}
        self._mass_of = {it.id: float(it.mass_kg) for it in items}
        label = f"{self.scoring_method} (Level {self.experiment_level})"
        print(f"\n  [{label}] Packing {len(items)} items...")

        space = HeightmapSpace(container.size)
        self._coll = CollisionChecker(container.size) if COLLISION_CHECK else None
        self._coll_rejects = []

        # Lazy mesh loading: one item at a time to limit memory use
        from ..geometry.mesh import TwoLevelGeometry

        placements: List[Placement] = []
        total_weight = 0.0

        for item in items:
            item_props = item_properties.get(item.id, ItemProperties(item.id))

            # Load geometry for THIS item only
            try:
                geom = TwoLevelGeometry(item.mesh_path)
            except Exception as e:
                print(f"  Mesh load failed for {item.id}: {e}")
                continue
            geometries = {item.id: geom}  # single-item dict for API compat

            DIAG.begin(item_id=item.id, mass_kg=item.mass_kg, fragility=item_props.fragility,
                       max_load_kg=item_props.max_load_kg, tags=sorted(item.tags),
                       n_placed_before=len(placements))
            _t0 = time.perf_counter()
            placement, shots_used = self._pack_single(
                item, item_props, container, space, placements, geometries, item_properties
            )
            DIAG.set(placed=placement is not None, step_s=round(time.perf_counter() - _t0, 3),
                     final_xyz=([round(placement.pose.x, 4), round(placement.pose.y, 4),
                                 round(placement.pose.z, 4)] if placement else None))

            if placement:
                placements.append(placement)
                if self._coll is not None:
                    from ..geometry.solid import placed_mesh
                    xyz_p = (placement.pose.x, placement.pose.y, placement.pose.z)
                    self._coll.add(item.id, self._rot_proxy(placement.rotation_idx), xyz_p,
                                   placed_mesh(self._cur_cmesh, self.ROTATIONS[placement.rotation_idx], xyz_p))
                # Update heightmap using the shots computed for this placement
                if shots_used is not None:
                    space.update(placement.rotation_idx,
                                 int(round(placement.pose.x / space.res_act)),
                                 int(round(placement.pose.y / space.res_act)),
                                 placement.pose.z, shots_used)
                total_weight += item.mass_kg

            # Free mesh memory immediately after this item is packed
            del geom, geometries
            if hasattr(item, '_geometry_cache'):
                del item._geometry_cache

        if self.llm:
            self.stats['llm_calls'] = self.llm.stats.get('calls', 0)
            self.stats['llm_fallbacks'] = self.llm.stats.get('fallbacks', 0)

        items_dict = {it.id: it for it in items}
        real_vol = sum(items_dict[p.item_id].volume_m3
                       for p in placements if p.item_id in items_dict)

        metrics = PackingMetrics(
            volume_utilization=min(real_vol / container.volume(), 1.0),
            weight_utilization=total_weight / container.payload_limit_kg,
            stability_score=0.0,
            num_violations=0,
            total_items=len(items),
            packed_items=len(placements),
        )

        self._last_space = space

        return PackingResult(
            status="completed",
            placements=placements,
            metrics=metrics,
            containers_used=[container.id],
            computation_time=time.time() - start,
            algorithm_used=label,
        )

    def _pack_single(self, item: Item, item_props: ItemProperties,
                     container: Container, space: HeightmapSpace,
                     placements: List[Placement], geometries: dict,
                     item_properties: dict) -> Tuple[Optional[Placement], Optional[dict]]:
        """Pack one item. Returns (Placement, shots_dict) or (None, None)."""

        # Build list of (rot_id, rotated_mesh) for allowed rotations
        geom = geometries[item.id]
        if self.experiment_level == 0 and not self.orient_only:
            allowed = list(range(24))
        else:
            allowed = list(item.allowed_rot_ids)

        # Deduplicate rotations by bounding box extents (identical AABB → same result)
        seen_extents = set()
        rotated_meshes = []
        mesh_by_rot = {}
        for rot_id in allowed:
            rm = Rotations24.apply_rotation_to_mesh(geom.mesh, rot_id)
            ext = tuple(np.round(rm.extents, 3))
            if ext in seen_extents:
                continue
            seen_extents.add(ext)
            rotated_meshes.append((rot_id, rm))
            mesh_by_rot[rot_id] = rm

        if DIAG_ENABLED:
            B = np.array(container.size)
            DIAG.set(n_allowed_rot=len(allowed), n_rot_unique_extents=len(rotated_meshes),
                     fits_empty_container=any(bool(np.all(np.round(m.extents, 6) <= B + 1e-6))
                                              for _, m in rotated_meshes))

        if not rotated_meshes:
            return None, None

        if getattr(self, "_coll", None) is not None:
            from ..geometry.solid import proxy_for, collision_mesh_for
            self._cur_proxy = proxy_for(item.mesh_path, geom.mesh)
            self._cur_cmesh = collision_mesh_for(item.mesh_path, geom.mesh)
            self._cur_rot_proxies = {}
            self._cur_coll_before = dict(self._coll.stats)

        # Level 3: each method produces its best candidate → LLM picks
        if self.experiment_level == 3:
            return self._pack_level3(item, item_props, container, space,
                                     placements, rotated_meshes, mesh_by_rot, item_properties)

        # Level 4: each method produces top-3 candidates → up to 9 total →
        #          deduplicate → spread check → LLM only if spread out
        if self.experiment_level == 4:
            return self._pack_level4(item, item_props, container, space,
                                     placements, rotated_meshes, mesh_by_rot, item_properties)

        # Compute valid positions for all rotations (IR-BPP heightmap)
        pos_z, valid, shots = space.get_valid_positions(rotated_meshes)
        self._diag_scan(item, item_props, space, pos_z, valid, shots, placements,
                        item_properties, container)

        if not any(v.any() for v in valid.values()):
            return None, None

        # Score all positions using IR-BPP formula
        candidates = space.score_all(self.scoring_method, pos_z, valid, shots)

        if not candidates:
            return None, None

        # Level 0: take best IR-BPP candidate directly, no rules
        if self.experiment_level == 0:
            for sc, rot_id, lx, ly in candidates:
                posZ = pos_z[rot_id][lx, ly]
                if not self._geom_ok(rot_id, space.to_xyz(lx, ly, posZ)):
                    continue
                aabb = tuple(shots[rot_id][4])  # bsize from shots
                DIAG.set(shortlist_n=1, trigger="none (level 0: best geometric candidate)")
                self._diag_coll()
                return self._make_placement(item, rot_id, lx, ly, posZ, aabb, space), shots
            self._diag_coll()
            return None, None

        # Level 1+: iterate candidates, apply hard rules, keep first passing
        passing = []
        for sc, rot_id, lx, ly in candidates:
            posZ = pos_z[rot_id][lx, ly]
            x, y, z = space.to_xyz(lx, ly, posZ)
            aabb = tuple(shots[rot_id][4])  # bsize stored in shots
            ctx = get_5side_context((x, y, z), aabb, placements, item_properties, container)
            ok, reason = check_hard_rules(item, item_props, ctx, item_properties)
            if not ok:
                self.stats['hard_blocks'] += 1
                continue
            if not self._geom_ok(rot_id, (x, y, z)):
                continue
            passing.append((sc, rot_id, lx, ly, posZ, aabb, ctx))
            if self.experiment_level == 1:
                break  # Level 1: first passing candidate
            if len(passing) >= (2 if self._l2_ctx else 3):
                break  # Level 2: A and B (contextual L2) / top-3 (legacy L2)

        self._diag_coll()
        if not passing:
            return None, None

        if self.experiment_level == 1:
            sc, rot_id, lx, ly, posZ, aabb, ctx = passing[0]
            DIAG.set(shortlist_n=1, trigger="none (level 1: first passing candidate)")
            return self._make_placement(item, rot_id, lx, ly, posZ, aabb, space), shots

        if self._l2_ctx:
            return self._level2_ctx(passing, item, item_properties, space, shots,
                                    placements, container)

        # Level 2 (legacy, archived v1 runs): LLM tie-break when top-2 ambiguous
        eval_candidates = []
        for sc, rot_id, lx, ly, posZ, aabb, ctx in passing:
            pl = self._make_placement(item, rot_id, lx, ly, posZ, aabb, space)
            eval_candidates.append((pl, sc, ctx, self.scoring_method))

        if len(eval_candidates) < 2:
            return eval_candidates[0][0], shots

        top1, top2 = eval_candidates[0], eval_candidates[1]
        score_diff = abs(top1[1] - top2[1])
        pos1 = np.array([top1[0].pose.x, top1[0].pose.y, top1[0].pose.z])
        pos2 = np.array([top2[0].pose.x, top2[0].pose.y, top2[0].pose.z])
        dist = np.linalg.norm(pos1 - pos2)

        if score_diff <= 0.05 and dist >= 0.05:
            print(f"    Level 2 ambiguity (diff={score_diff:.3f}, dist={dist*100:.1f}cm). Asking LLM...")
            chosen = self.llm.choose(eval_candidates[:2], item, item_properties, "Tie-Break")
        else:
            chosen = eval_candidates[0][0]

        return chosen, shots

    def _pack_level3(self, item: Item, item_props: ItemProperties,
                     container: Container, space: HeightmapSpace,
                     placements: List[Placement], rotated_meshes: List[Tuple],
                     mesh_by_rot: dict, item_properties: dict
                     ) -> Tuple[Optional[Placement], Optional[dict]]:
        """
        Level 3: Run DBLF, FIRSTFIT, HM separately → best passing from each →
        LLM picks the strategy.
        """
        pos_z, valid, shots = space.get_valid_positions(rotated_meshes)
        self._diag_scan(item, item_props, space, pos_z, valid, shots, placements,
                        item_properties, container)

        if not any(v.any() for v in valid.values()):
            return None, None

        method_candidates = []
        for method in ["DBLF", "FIRSTFIT", "HM"]:
            scored = space.score_all(method, pos_z, valid, shots)
            for sc, rot_id, lx, ly in scored:
                posZ = pos_z[rot_id][lx, ly]
                x, y, z = space.to_xyz(lx, ly, posZ)
                aabb = tuple(shots[rot_id][4])
                ctx = get_5side_context((x, y, z), aabb, placements, item_properties, container)
                ok, _ = check_hard_rules(item, item_props, ctx, item_properties)
                if ok and self._geom_ok(rot_id, (x, y, z)):
                    pl = self._make_placement(item, rot_id, lx, ly, posZ, aabb, space)
                    pl._prov = {"source": method, "rank": 1, "raw_score": float(sc), "rot": int(rot_id),
                                "cell": [int(lx), int(ly)]}
                    method_candidates.append((pl, sc, ctx, method))
                    break  # best passing candidate per method

        self._diag_coll()
        if not method_candidates:
            return None, None

        if SHORTLIST_V2:
            unique = self._dedup_v2(method_candidates)
        else:
            # Remove duplicates (different methods → same physical position)
            unique = []
            seen_pos = []
            for cand in method_candidates:
                pos = np.array([cand[0].pose.x, cand[0].pose.y, cand[0].pose.z])
                if not any(np.linalg.norm(pos - sp) < 0.02 for sp in seen_pos):
                    unique.append(cand)
                    seen_pos.append(pos)
        self._set_selector_state(placements, container, item_properties)

        self._diag_shortlist(method_candidates, unique, item, item_properties,
                             invoked=bool(self.llm and len(unique) > 1),
                             reason=("selector: >1 distinct best-per-heuristic candidates"
                                     if len(unique) > 1 else "single distinct candidate"))
        if self.llm and len(unique) > 1:
            self.stats['llm_contested'] += 1
            dblf_pos = np.array([unique[0][0].pose.x, unique[0][0].pose.y, unique[0][0].pose.z])
            n_log = len(self.llm.decision_log)
            chosen = self.llm.choose(unique, item, item_properties, "Strategy")
            self._diag_selection(unique, chosen, n_log)
            chosen_pos = np.array([chosen.pose.x, chosen.pose.y, chosen.pose.z])
            if np.linalg.norm(chosen_pos - dblf_pos) > 0.02:
                self.stats['llm_diverged'] += 1
        else:
            chosen = unique[0][0]

        return chosen, shots

    def _pack_level4(self, item: Item, item_props: ItemProperties,
                     container: Container, space: HeightmapSpace,
                     placements: List[Placement], rotated_meshes: List[Tuple],
                     mesh_by_rot: dict, item_properties: dict
                     ) -> Tuple[Optional[Placement], Optional[dict]]:
        """
        Level 4: Expanded Meta-Agent.

        Each algorithm (DBLF, FIRSTFIT, HM) contributes its top-3 passing
        candidates → up to 9 total.

        After position deduplication (2 cm threshold, keep lower score):
          - If the maximum pairwise distance of the unique candidates is < 5 cm
            → pick the one with the best (lowest) score — no LLM needed.
          - If candidates are spatially spread out
            → LLM chooses from the diverse set.
        """
        TOP_K             = 3     # candidates per algorithm
        MIN_SPREAD_M      = 0.05  # 5 cm — below this spread no LLM is needed

        pos_z, valid, shots = space.get_valid_positions(rotated_meshes)
        self._diag_scan(item, item_props, space, pos_z, valid, shots, placements,
                        item_properties, container)

        if not any(v.any() for v in valid.values()):
            return None, None

        # ── Step 1: collect top-K passing candidates per algorithm ──────────
        all_candidates = []
        for method in ["DBLF", "FIRSTFIT", "HM"]:
            scored = space.score_all(method, pos_z, valid, shots)
            found = 0
            for sc, rot_id, lx, ly in scored:
                posZ = pos_z[rot_id][lx, ly]
                x, y, z = space.to_xyz(lx, ly, posZ)
                aabb = tuple(shots[rot_id][4])
                ctx = get_5side_context(
                    (x, y, z), aabb, placements, item_properties, container
                )
                ok, _ = check_hard_rules(item, item_props, ctx, item_properties)
                if ok and self._geom_ok(rot_id, (x, y, z)):
                    pl = self._make_placement(item, rot_id, lx, ly, posZ, aabb, space)
                    pl._prov = {"source": method, "rank": found + 1, "raw_score": float(sc),
                                "rot": int(rot_id), "cell": [int(lx), int(ly)]}
                    all_candidates.append((pl, sc, ctx, method))
                    found += 1
                    if found >= TOP_K:
                        break

        self._diag_coll()
        if not all_candidates:
            return None, None

        self._set_selector_state(placements, container, item_properties)
        if SHORTLIST_V2:
            return self._level4_v2(all_candidates, item, item_properties, shots, MIN_SPREAD_M)

        # ── Step 2: deduplicate by position (2 cm), keep lower score ────────
        unique: List[Tuple] = []
        seen_pos: List[np.ndarray] = []
        for cand in all_candidates:
            pos = np.array([cand[0].pose.x, cand[0].pose.y, cand[0].pose.z])
            dup_idx = next(
                (i for i, sp in enumerate(seen_pos)
                 if np.linalg.norm(pos - sp) < 0.02),
                None
            )
            if dup_idx is None:
                unique.append(cand)
                seen_pos.append(pos)
            else:
                # Replace if this candidate has a better (lower) score
                if cand[1] < unique[dup_idx][1]:
                    unique[dup_idx] = cand
                    seen_pos[dup_idx] = pos

        if len(unique) == 1:
            self._diag_shortlist(all_candidates, unique, item, item_properties, invoked=False,
                                 reason="single distinct candidate after 2 cm de-duplication")
            return unique[0][0], shots

        # ── Step 3: spread check (no clustering is performed) ───────────────
        positions = np.array(seen_pos)
        max_pairwise = 0.0
        for i in range(len(positions)):
            for j in range(i + 1, len(positions)):
                d = float(np.linalg.norm(positions[i] - positions[j]))
                if d > max_pairwise:
                    max_pairwise = d

        if max_pairwise < MIN_SPREAD_M:
            # All candidates in the same region → best score wins, skip LLM
            best = min(unique, key=lambda c: c[1])
            self._diag_shortlist(all_candidates, unique, item, item_properties, invoked=False,
                                 reason=f"spread {max_pairwise*100:.1f} cm < 5 cm: lowest raw score",
                                 spread_m=max_pairwise)
            return best[0], shots

        # ── Step 4: spread-out candidates → LLM decides ─────────────────────
        self._diag_shortlist(all_candidates, unique, item, item_properties, invoked=bool(self.llm),
                             reason=f"spread {max_pairwise*100:.1f} cm >= 5 cm", spread_m=max_pairwise)
        if self.llm:
            self.stats['llm_contested'] += 1
            best_pos = np.array([unique[0][0].pose.x,
                                 unique[0][0].pose.y,
                                 unique[0][0].pose.z])
            n_log = len(self.llm.decision_log)
            chosen = self.llm.choose(unique, item, item_properties, "Strategy")
            self._diag_selection(unique, chosen, n_log)
            chosen_pos = np.array([chosen.pose.x, chosen.pose.y, chosen.pose.z])
            if np.linalg.norm(chosen_pos - best_pos) > 0.02:
                self.stats['llm_diverged'] += 1
            return chosen, shots

        # No LLM available → best score
        best = min(unique, key=lambda c: c[1])
        return best[0], shots

    def _level2_ctx(self, passing, item, item_properties, space, shots, placements, container):
        """Contextual L2 (Algorithm 1, Eqs. 19-21): A, B = first two safe candidates in the
        heuristic order; the selector is called only if |psi(A) - psi(B)| <= 0.05 (raw score
        units) AND the distance between their rotated-bounding-box minimum corners >= 0.05 m.
        Otherwise A is placed without a call."""
        cands = []
        for sc, rot_id, lx, ly, posZ, aabb, ctx in passing[:2]:
            pl = self._make_placement(item, rot_id, lx, ly, posZ, aabb, space)
            pl._prov = {"source": self.scoring_method, "rank": len(cands) + 1, "raw_score": float(sc),
                        "rot": int(rot_id), "cell": [int(lx), int(ly)]}
            cands.append((pl, sc, ctx, self.scoring_method))
        if len(cands) == 1:
            DIAG.set(l2_n_safe=1, l2_trigger=False, l2_reason="only A", selector_invoked=False,
                     shortlist_n=1, trigger="none (L2: single safe candidate)", chosen_index=0)
            return cands[0][0], shots
        (pa, sa, _, _), (pb, sb, _, _) = cands
        gap = abs(float(sa) - float(sb))
        dist = float(np.linalg.norm(np.array([pa.pose.x, pa.pose.y, pa.pose.z]) -
                                    np.array([pb.pose.x, pb.pose.y, pb.pose.z])))
        trig = l2_trigger(gap, dist)
        DIAG.set(l2_n_safe=2, l2_score_gap=round(gap, 6), l2_dist_m=round(dist, 4), l2_trigger=trig,
                 l2_reason=("ambiguous" if trig else
                            ("score gap > 0.05" if gap > L2_TAU_SCORE + L2_EPS else "distance < 0.05 m")),
                 shortlist_n=2, chosen_index=0, selector_invoked=bool(trig and self.llm),
                 trigger=f"L2 gap={gap:.4f} dist={dist*100:.1f}cm -> {'call' if trig else 'A'}")
        if not trig or not self.llm:
            return pa, shots
        self._set_selector_state(placements, container, item_properties)
        self._diag_shortlist(cands, cands, item, item_properties, invoked=True,
                             reason=f"L2 gap={gap:.4f} dist={dist*100:.1f}cm")
        DIAG.set(l2_trigger=True)
        self.stats['llm_contested'] += 1
        n_log = len(self.llm.decision_log)
        chosen = self.llm.choose(cands, item, item_properties, "L2")
        self._diag_selection(cands, chosen, n_log)
        new = self.llm.decision_log[n_log:]
        DIAG.set(l2_attempts=(new[-1].get("attempt") if new else None),
                 l2_fallback=bool(new and new[-1].get("fallback")))
        return chosen, shots

    def _level4_v2(self, all_candidates, item, item_properties, shots, min_spread):
        """L4 with shortlist policy v2: rank-major merge (rank 1 of DBLF, FIRSTFIT, HM, then rank 2,
        ...), orientation-aware first-kept de-duplication, positional spread rule unchanged (5 cm),
        fixed-order fallback (first candidate of the merged order) instead of the cross-heuristic
        raw-score minimum."""
        order = {"DBLF": 0, "FIRSTFIT": 1, "HM": 2}
        merged = sorted(all_candidates, key=lambda c: (c[0]._prov["rank"], order[c[3]]))
        unique = self._dedup_v2(merged)
        if len(unique) == 1:
            self._diag_shortlist(merged, unique, item, item_properties, invoked=False,
                                 reason="single distinct candidate after de-duplication")
            return unique[0][0], shots
        P = np.array([[c[0].pose.x, c[0].pose.y, c[0].pose.z] for c in unique])
        spread = max(float(np.linalg.norm(P[i] - P[j])) for i in range(len(P)) for j in range(i + 1, len(P)))
        if spread < min_spread:
            self._diag_shortlist(merged, unique, item, item_properties, invoked=False,
                                 reason=f"spread {spread*100:.1f} cm < 5 cm: fixed-order fallback (first)",
                                 spread_m=spread)
            return unique[0][0], shots
        self._diag_shortlist(merged, unique, item, item_properties, invoked=bool(self.llm),
                             reason=f"spread {spread*100:.1f} cm >= 5 cm", spread_m=spread)
        if not self.llm:
            return unique[0][0], shots
        self.stats['llm_contested'] += 1
        n_log = len(self.llm.decision_log)
        chosen = self.llm.choose(unique, item, item_properties, "Strategy")
        self._diag_selection(unique, chosen, n_log)
        return chosen, shots

    # ── shortlist policy v2 ────────────────────────────────────────────────
    def _same_orientation(self, ra, rb) -> bool:
        """Rotation equivalence: same rotation id, or (with solid proxies) identical rotated
        occupancy grids, i.e. the rotations are indistinguishable at 2 mm for this object
        (object symmetry). Without proxies only identical rotation ids are equivalent."""
        if ra == rb:
            return True
        if getattr(self, "_coll", None) is None:
            return False
        a, b = self._rot_proxy(ra), self._rot_proxy(rb)
        return a.occ.shape == b.occ.shape and bool(np.array_equal(a.occ, b.occ))

    def _dedup_v2(self, ordered):
        """First-kept de-duplication: a candidate is a duplicate of a kept one if the positions
        (minimum corners, 3-D) are < 2 cm apart AND the orientations are equivalent."""
        unique = []
        for c in ordered:
            pos = np.array([c[0].pose.x, c[0].pose.y, c[0].pose.z])
            dup = any(np.linalg.norm(pos - np.array([u[0].pose.x, u[0].pose.y, u[0].pose.z])) < 0.02
                      and self._same_orientation(c[0].rotation_idx, u[0].rotation_idx) for u in unique)
            if not dup:
                unique.append(c)
        return unique

    def _set_selector_state(self, placements, container, item_properties):
        if self.llm is not None and hasattr(self.llm, "state"):
            tags = {p.item_id: set(t.lower() for t in getattr(self, "_tags_of", {}).get(p.item_id, []))
                    for p in placements}
            self.llm.state = (placements, container, getattr(self, "_tags_all", {}),
                              getattr(self, "_mass_of", {}))

    # ── collision validation (v2.2) ────────────────────────────────────────
    def _rot_proxy(self, rot_id):
        rp = self._cur_rot_proxies.get(rot_id)
        if rp is None:
            rp = self._cur_proxy.rotated(self.ROTATIONS[rot_id])
            self._cur_rot_proxies[rot_id] = rp
        return rp

    def _geom_ok(self, rot_id, xyz) -> bool:
        """True if collision validation is off or the candidate passes it. Results are cached
        per (rotation, position) so that the three heuristics of L3/L4 share them."""
        if getattr(self, "_coll", None) is None:
            return True
        key = (int(rot_id), round(float(xyz[0]), 4), round(float(xyz[1]), 4), round(float(xyz[2]), 5))
        cache = self.__dict__.setdefault("_geom_cache", {})
        if cache.get("_item") is not self._cur_proxy:
            cache.clear(); cache["_item"] = self._cur_proxy
        if key not in cache:
            from ..geometry.solid import placed_mesh
            r = self._coll.check(self._rot_proxy(rot_id), xyz,
                                 lambda: placed_mesh(self._cur_cmesh, self.ROTATIONS[rot_id], xyz))
            cache[key] = r["ok"]
            if not r["ok"]:
                self._coll_rejects.append({"rot": int(rot_id), "xyz": [round(float(v), 4) for v in xyz],
                                           "reason": r["reason"], "depth_mm": round(r["depth_m"] * 1000, 2),
                                           "partner": r["partner"]})
        return cache[key]

    def _diag_coll(self):
        if not DIAG_ENABLED or getattr(self, "_coll", None) is None:
            return
        b, a = self._cur_coll_before, self._coll.stats
        DIAG.set(coll_checked=a["checked"] - b["checked"],
                 coll_rejected_collision=a["rejected_collision"] - b["rejected_collision"],
                 coll_rejected_container=a["rejected_container"] - b["rejected_container"],
                 coll_time_s=round(a["time_s"] - b["time_s"], 4),
                 coll_exact_calls=a["exact_calls"] - b["exact_calls"],
                 coll_rejects=self._coll_rejects[-20:])
        self._coll_rejects = []

    # ── diagnostics helpers (no effect on decisions) ──────────────────────
    def _diag_scan(self, item, item_props, space, pos_z, valid, shots, placements,
                   item_properties, container):
        if not DIAG_ENABLED:
            return
        res, per_rot, uniq = [], {}, set()
        for rot_id, vm in valid.items():
            xs, ys = np.nonzero(vm)
            per_rot[int(rot_id)] = int(len(xs))
            aabb = tuple(shots[rot_id][4])
            for lx, ly in zip(xs, ys):
                posZ = float(pos_z[rot_id][lx, ly])
                x, y, z = space.to_xyz(int(lx), int(ly), posZ)
                uniq.add((int(lx), int(ly), round(z, 3)))
                ctx = get_5side_context((x, y, z), aabb, placements, item_properties, container)
                res.append(((int(rot_id), int(lx), int(ly)),
                            all_rule_violations(item, item_props, ctx, item_properties)))
        DIAG.set(geom_per_rotation=per_rot, n_geom_unique_positions=len(uniq),
                 **summarise_rule_scan(res))

    def _diag_shortlist(self, raw, unique, item, item_properties, invoked, reason, spread_m=None):
        if not DIAG_ENABLED:
            return
        det = deterministic_choice(unique, item, item_properties) if len(unique) > 1 else None
        if len(unique) > 1 and self.llm is not None and hasattr(self.llm, "state") and self.llm.state is not None:
            from .context import build_records, contextual_det_choice
            obj, recs = build_records(unique, item, item_properties, self.llm.state)
            cdet = contextual_det_choice(obj, recs)
            DIAG.set(ctx_records=recs, ctx_object=obj, ctx_det_index=cdet["index"],
                     ctx_det_step=cdet["deciding_step"], ctx_det_tied_all=cdet["tied_under_all_priorities"],
                     ctx_det_keys=cdet["keys"])
        DIAG.set(shortlist_raw=[getattr(c[0], "_prov", None) for c in raw],
                 shortlist_kept=[getattr(c[0], "_prov", None) for c in unique],
                 shortlist_policy="v2" if SHORTLIST_V2 else "v1")
        DIAG.set(shortlist_before_dedup=len(raw), shortlist_n=len(unique),
                 shortlist=[{**candidate_features(c, item, item_properties), "score": float(c[1])}
                            for c in unique],
                 spread_m=spread_m, trigger=reason, selector_invoked=invoked,
                 det_index=(det["index"] if det else 0),
                 det_step=(det["deciding_step"] if det else "single"),
                 det_tied_all=(det["tied_under_all_priorities"] if det else False),
                 chosen_index=0)

    def _diag_selection(self, unique, chosen, n_log_before):
        if not DIAG_ENABLED:
            return
        idx = next((i for i, c in enumerate(unique) if c[0] is chosen), None)
        new_log = self.llm.decision_log[n_log_before:] if self.llm else []
        DIAG.set(chosen_index=idx, selector_logged=bool(new_log),
                 selector_reason=(new_log[-1].get("reason") if new_log else "fallback to candidate A"),
                 selector_fallback=not new_log)

    def _make_placement(self, item: Item, rot_id: int,
                        lx: int, ly: int, posZ: float,
                        aabb_rotated: tuple, space: HeightmapSpace) -> Placement:
        x, y, z = space.to_xyz(lx, ly, posZ)
        return Placement(
            item_id=item.id,
            container_id="Box",
            pose=Pose6D(x, y, z, 0, 0, 0),
            rotation_idx=rot_id,
            aabb_rotated=aabb_rotated,
            rotation_matrix=self.ROTATIONS[rot_id],
        )