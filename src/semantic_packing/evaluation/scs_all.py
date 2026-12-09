"""
SCS_all: auditable comprehensive semantic-compatibility score (added in protocol v2, phase 0).

Predeclared event set (all evaluated on axis-aligned bounding boxes, the same contact geometry
as the legacy SCS: two boxes are in contact when they overlap in the two other axes and the gap
along the contact axis is < PROX = 3 cm):

  E1 sharp_fragile    sharp object in contact (any of the 6 sides) with a fragile object
  E2 sharp_rollable   sharp object in contact (any of the 6 sides) with a rollable object
  E3 heavy_on_fragile object > 1 kg resting on a fragile object (legacy SCS mass rule)
  E4 overload         cumulative direct load on a support exceeds its labelled max_load_kg;
                      the load of an object resting on n supports is split equally (m / n)

"Resting on" (support relation, E3/E4): the boxes overlap in X and Y, the bottom of the upper
object lies within SUPPORT_TOL = 1 cm (the heightmap resolution) of the top of the lower one,
and the lower object was placed earlier (placement order = list order). A 3 cm tolerance was
used in a first offline draft; it counted objects resting on a higher neighbour as loading a
support 2-3 cm below, so the support relation was fixed to 1 cm BEFORE any phase-1 run. For E1-E3 both objects of the pair are unsafe; for E4 the support
and every object resting on it are unsafe. Each object is counted once (union of unsafe ids).

  SCS_all = 100 * (packed objects in no event) / (packed objects);  None (N/A) if nothing packed.

The L1 design proxy "object > 0.2 kg on a fragile support" is reported separately
(fragile_support_0p2) and is not part of SCS_all: it is a conservative filter rule, not a
documented damage event. Rollability / support risks are not included (not validated).
The score is a compatibility proxy, not a measurement of actual damage.
"""
from collections import defaultdict
from itertools import combinations

PROX = 0.03
SUPPORT_TOL = 0.01
HEAVY_KG = 1.0
L1_FRAGILE_SUPPORT_KG = 0.2
EVENT_TYPES = ("sharp_fragile", "sharp_rollable", "heavy_on_fragile", "overload")


def _box(p):
    """p: dict with 'xyz' and 'aabb' (archived record) or a Placement."""
    if isinstance(p, dict):
        (x, y, z), (dx, dy, dz) = p["xyz"], p["aabb"]
        return p["id"], (x, y, z, x + dx, y + dy, z + dz)
    return p.item_id, (p.pose.x, p.pose.y, p.pose.z, p.pose.x + p.aabb_rotated[0],
                       p.pose.y + p.aabb_rotated[1], p.pose.z + p.aabb_rotated[2])


def _contact(a, b):
    ax1, ay1, az1, ax2, ay2, az2 = a
    bx1, by1, bz1, bx2, by2, bz2 = b
    ov_x = ax1 < bx2 and ax2 > bx1
    ov_y = ay1 < by2 and ay2 > by1
    ov_z = az1 < bz2 and az2 > bz1
    side = ((ov_y and ov_z and (abs(ax2 - bx1) < PROX or abs(bx2 - ax1) < PROX)) or
            (ov_x and ov_z and (abs(ay2 - by1) < PROX or abs(by2 - ay1) < PROX)))
    vert = ov_x and ov_y and (abs(az2 - bz1) < PROX or abs(bz2 - az1) < PROX)
    return side or vert


def _rests_on(a, b):
    """a rests on b (geometry only; the placement-order condition is applied by the caller)."""
    ax1, ay1, az1, ax2, ay2, _ = a
    bx1, by1, _, bx2, by2, bz2 = b
    return ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1 and abs(az1 - bz2) < SUPPORT_TOL


SUPPORT_MODES = ("order", "spatial")


def evaluate_scs_all(placements, info, support_mode: str = "order"):
    """
    support_mode:
      'order'   (v2.1, planned poses of a sequential planner): b supports a only if b was placed
                earlier (list order). Unsuitable for settled or simulated configurations.
      'spatial' (v2.2, settled / simulated poses): b supports a if a rests on b geometrically and
                b's bottom is lower than a's bottom (strictly, by more than 1 mm); pairs whose
                bottoms are within 1 mm are ambiguous and are not treated as supports
                (counted in 'ambiguous_support_pairs'). No placement order is used.
    placements: archived placement dicts ({'id','xyz','aabb'}) or Placement objects.
    info: {item_id: {'mass': kg, 'fragile': bool, 'sharp': bool, 'rollable': bool,
                     'max_load_kg': float or None}}  (None max_load -> overload not evaluated
                     for that support, reported in 'unknown_load_supports').
    """
    boxes = dict(_box(p) for p in placements)
    ids = list(boxes)
    n = len(ids)
    events = {t: [] for t in EVENT_TYPES}
    unsafe = set()
    fs02 = 0
    unknown = 0
    if n == 0:
        return {"scs_all": None, "n_packed": 0, "n_compatible": 0, "events": {t: 0 for t in EVENT_TYPES},
                "events_per_object": {t: None for t in EVENT_TYPES}, "unsafe_ids": [],
                "fragile_support_0p2": 0, "unknown_load_supports": 0, "support_mode": support_mode,
                "ambiguous_support_pairs": 0}
    if support_mode not in SUPPORT_MODES:
        raise ValueError(support_mode)
    for a, b in combinations(ids, 2):
        if not _contact(boxes[a], boxes[b]):
            continue
        ia, ib = info[a], info[b]
        if (ia["sharp"] and ib["fragile"]) or (ib["sharp"] and ia["fragile"]):
            events["sharp_fragile"].append((a, b)); unsafe |= {a, b}
        if (ia["sharp"] and ib["rollable"]) or (ib["sharp"] and ia["rollable"]):
            events["sharp_rollable"].append((a, b)); unsafe |= {a, b}
    supports = defaultdict(list)            # upper -> supports
    ambiguous = 0
    if support_mode == "order":
        for ia, a in enumerate(ids):
            for b in ids[:ia]:
                if _rests_on(boxes[a], boxes[b]):
                    supports[a].append(b)
    else:
        for a in ids:
            for b in ids:
                if a == b or not _rests_on(boxes[a], boxes[b]):
                    continue
                dz = boxes[a][2] - boxes[b][2]          # bottom of a above bottom of b
                if dz > 0.001:
                    supports[a].append(b)
                elif abs(dz) <= 0.001:
                    ambiguous += 1
    load = defaultdict(float)
    loaders = defaultdict(list)
    for a, sups in supports.items():
        for b in sups:
            load[b] += info[a]["mass"] / len(sups)
            loaders[b].append(a)
            if info[b]["fragile"] and info[a]["mass"] > HEAVY_KG:
                events["heavy_on_fragile"].append((a, b)); unsafe |= {a, b}
            if info[b]["fragile"] and info[a]["mass"] > L1_FRAGILE_SUPPORT_KG:
                fs02 += 1
    for b, L in load.items():
        ml = info[b].get("max_load_kg")
        if ml is None:
            unknown += 1
            continue
        if L > ml:
            events["overload"].append((b, round(L, 4), ml)); unsafe |= {b, *loaders[b]}
    return {"scs_all": 100.0 * (n - len(unsafe)) / n, "n_packed": n, "n_compatible": n - len(unsafe),
            "support_mode": support_mode, "ambiguous_support_pairs": ambiguous // 2 if support_mode == "spatial" else 0,
            "events": {t: len(v) for t, v in events.items()},
            "events_per_object": {t: len(v) / n for t, v in events.items()},
            "event_detail": {t: v for t, v in events.items() if v},
            "unsafe_ids": sorted(unsafe), "fragile_support_0p2": fs02,
            "unknown_load_supports": unknown}
