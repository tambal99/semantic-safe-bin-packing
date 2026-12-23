"""Shared structured candidate representation and information-matched selectors (Phase 2, §6).

Both selectors of a matched pair receive the SAME ordered shortlist (already geometrically
validated and passing the mandatory L1 gate) and the SAME per-candidate records built here from
the frozen object properties and the current placements:

  object      dims (rotated box), mass, material, fragility (number) and fragile flag (> 0.7,
              the gate/annotation threshold), sharp, rollable, estimated load capacity,
              admissible orientations, the candidate pose
  neighbours  ALL placed objects whose box is within NEIGH_M (3 cm) on any of the 6 sides
              (relation, face gap, contact-face overlap area, and their properties)
  supports    direct supports (box below within 1 cm, XY overlap): contact area, load already
              carried (equal split over each upper object's supports, placement order), load added
              by the candidate (equal split), remaining margin; null if capacity unknown
  geometry    bottom/top height, resulting maximum height of the packing, source heuristic and
              within-heuristic rank, lateral support directions/distances (walls < 5 mm,
              objects < 2 cm), support-area ratio and the margin of the box centre inside the
              support region (APPROXIMATION: box centre used as centre of mass; support region =
              convex hull of the support contact rectangles)
Unknown values are None, never replaced by safe defaults. Box-based relations are approximations
of the true mesh contact (documented in selector_config.json).

The contextual deterministic selector (contextual_det_choice) uses only these records. The
contextual LLM prompt gives the same records, states the safety requirements and objectives and
lets the model trade them off; it asks only for a candidate ID and a reason.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import List, Optional

import numpy as np

NEIGH_M = 0.03          # neighbourhood reported to the selectors (= SCS_all adjacency)
LATERAL_OBJ_M = 0.02    # lateral support by an object (L1 definition)
WALL_M = 0.005          # lateral support by a wall (L1 definition)
SUPPORT_TOL = 0.01      # direct support relation (= SCS_all)
FRAGILE_GT = 0.7        # fragile flag (gate / annotations)
HEAVY_KG = 1.0


def _box(pl):
    x, y, z = pl.pose.x, pl.pose.y, pl.pose.z
    dx, dy, dz = pl.aabb_rotated
    return np.array([x, y, z]), np.array([x + dx, y + dy, z + dz])


def _overlap_len(a1, a2, b1, b2):
    return max(0.0, min(a2, b2) - max(a1, b1))


def _props(pid, item_properties, tags_of):
    p = item_properties.get(pid)
    if p is None:
        return {"id": pid, "known": False}
    t = tags_of.get(pid, set())
    return {"id": pid, "known": True, "fragility": None if p.fragility is None else round(float(p.fragility), 2),
            "fragile": None if p.fragility is None else bool(p.fragility > FRAGILE_GT),
            "sharp": bool(p.is_sharp or "sharp" in t), "rollable": bool(p.is_rollable or "rollable" in t),
            "material": p.material, "max_load_kg": None if p.max_load_kg is None else round(float(p.max_load_kg), 2)}


def _existing_loads(placements, masses):
    """Load (kg) already carried by each placed object: equal split over supports, placement order.
    A missing mass makes the load unknown (NaN), never zero."""
    load = {}
    boxes = [(_box(p), p) for p in placements]
    for i, ((lo_a, hi_a), pa) in enumerate(boxes):
        sups = []
        for (lo_b, hi_b), pb in boxes[:i]:
            if (_overlap_len(lo_a[0], hi_a[0], lo_b[0], hi_b[0]) > 0 and _overlap_len(lo_a[1], hi_a[1], lo_b[1], hi_b[1]) > 0
                    and abs(lo_a[2] - hi_b[2]) < SUPPORT_TOL):
                sups.append(pb.item_id)
        m = masses.get(pa.item_id)
        for s in sups:
            load[s] = load.get(s, 0.0) + (m / len(sups) if m is not None else float("nan"))
    return load


def _polygon_margin(pt, rects):
    """Signed distance of pt to the boundary of the convex hull of the rectangles' corners."""
    pts = np.array([[x, y] for (x1, y1, x2, y2) in rects for x, y in ((x1, y1), (x1, y2), (x2, y1), (x2, y2))])
    if len(pts) < 3:
        return None
    from scipy.spatial import ConvexHull, QhullError
    try:
        h = ConvexHull(pts)
    except QhullError:
        return None
    # hull equations: n.x + d <= 0 inside
    d = -(h.equations[:, :2] @ np.asarray(pt) + h.equations[:, 2])
    return float(d.min())


def candidate_record(pl, item, item_props, placements, item_properties, container, tags_of,
                     masses, prov=None) -> dict:
    lo, hi = _box(pl)
    C = np.asarray(container.size, float)
    rec = {"id": None, "source": (prov or {}).get("source"), "rank": (prov or {}).get("rank"),
           "rot_id": int(pl.rotation_idx), "pose_min_corner_m": [round(float(v), 3) for v in lo],
           "bottom_z_m": round(float(lo[2]), 3), "top_z_m": round(float(hi[2]), 3)}
    tops = [float(_box(p)[1][2]) for p in placements]
    rec["packing_max_height_after_m"] = round(max(tops + [float(hi[2])]), 3)
    neigh, sup, lateral = [], [], {}
    # walls
    for side, gap in (("-x", lo[0]), ("+x", C[0] - hi[0]), ("-y", lo[1]), ("+y", C[1] - hi[1])):
        if gap < WALL_M:
            lateral[side] = {"by": "wall", "gap_m": round(float(gap), 3)}
    for p in placements:
        blo, bhi = _box(p)
        ox = _overlap_len(lo[0], hi[0], blo[0], bhi[0]); oy = _overlap_len(lo[1], hi[1], blo[1], bhi[1])
        oz = _overlap_len(lo[2], hi[2], blo[2], bhi[2])
        # contact relation = scs_all._contact: the boxes overlap in the two other axes and the
        # face distance along the contact axis is |d| < NEIGH_M (overlapping boxes included).
        # v1 skipped neighbours whose boxes overlapped along the contact axis (negative gap).
        rel = None
        if ox > 0 and oy > 0:
            if abs(lo[2] - bhi[2]) < NEIGH_M:
                rel, gap, area = "below", float(lo[2] - bhi[2]), ox * oy
            elif abs(blo[2] - hi[2]) < NEIGH_M:
                rel, gap, area = "above", float(blo[2] - hi[2]), ox * oy
        if rel is None:
            for side, g, a, ok in (("-x", lo[0] - bhi[0], oy * oz, oy > 0 and oz > 0),
                                   ("+x", blo[0] - hi[0], oy * oz, oy > 0 and oz > 0),
                                   ("-y", lo[1] - bhi[1], ox * oz, ox > 0 and oz > 0),
                                   ("+y", blo[1] - hi[1], ox * oz, ox > 0 and oz > 0)):
                if ok and abs(g) < NEIGH_M:
                    rel, gap, area = side, float(g), a
                    break
        if rel is None:
            continue
        n = {"relation": rel, "gap_m": round(gap, 3), "contact_area_cm2": round(area * 1e4, 1),
             **_props(p.item_id, item_properties, tags_of)}
        neigh.append(n)
        if rel in ("-x", "+x", "-y", "+y") and abs(gap) < LATERAL_OBJ_M and rel not in lateral:
            lateral[rel] = {"by": p.item_id, "gap_m": round(gap, 3)}
        if rel == "below" and abs(gap) < SUPPORT_TOL:          # same |gap| < 1 cm as SCS_all and _existing_loads
            sup.append((p, ox * oy, (max(lo[0], blo[0]), max(lo[1], blo[1]), min(hi[0], bhi[0]), min(hi[1], bhi[1]))))
    rec["neighbours"] = neigh
    rec["lateral_supports"] = {"count": len(lateral), "sides": lateral}
    # supports and loads
    foot = float((hi[0] - lo[0]) * (hi[1] - lo[1]))
    m = float(item.mass_kg)
    centre = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
    if lo[2] < 1e-3:
        rec["support"] = {"type": "floor", "supports": [], "support_area_ratio": 1.0,
                          "centre_margin_m": round(float(min(hi[0] - lo[0], hi[1] - lo[1]) / 2), 3)}
    else:
        existing = _existing_loads(placements, masses)
        lst = []
        for p, area, rect in sup:
            pr = _props(p.item_id, item_properties, tags_of)
            ex = existing.get(p.item_id, 0.0)
            add = m / len(sup)
            cap = pr.get("max_load_kg")
            margin = None if (cap is None or ex != ex) else round(cap - ex - add, 3)
            lst.append({"id": p.item_id, "contact_area_cm2": round(area * 1e4, 1),
                        "load_already_kg": None if ex != ex else round(ex, 3), "load_added_kg": round(add, 3),
                        "capacity_kg": cap, "remaining_margin_kg": margin,
                        "fragility": pr.get("fragility"), "fragile": pr.get("fragile"),
                        "sharp": pr.get("sharp"), "material": pr.get("material")})
        ratio = min(1.0, sum(a for _, a, _ in sup) / foot) if foot > 0 else None
        rec["support"] = {"type": "objects" if sup else "none_detected", "supports": lst,
                          "support_area_ratio": None if ratio is None else round(ratio, 2),
                          "centre_margin_m": (None if not sup else
                                              (lambda v: None if v is None else round(v, 3))(
                                                  _polygon_margin(centre, [r for _, _, r in sup])))}
    rec["approximations"] = "box-based contacts; centre of mass = box centre; equal load sharing"
    return rec


def object_record(item, item_props, tags_of):
    t = set(x.lower() for x in item.tags)
    return {"id": item.id, "mass_kg": round(float(item.mass_kg), 3),
            "material": item_props.material,
            "fragility": None if item_props.fragility is None else round(float(item_props.fragility), 2),
            "fragile": None if item_props.fragility is None else bool(item_props.fragility > FRAGILE_GT),
            "sharp": bool(item_props.is_sharp or "sharp" in t), "rollable": bool(item_props.is_rollable or "rollable" in t),
            "load_capacity_kg_estimate": None if item_props.max_load_kg is None else round(float(item_props.max_load_kg), 2),
            "admissible_rotations": len(item.allowed_rot_ids) if item.allowed_rot_ids else None}


# ───────────────────────────── contextual deterministic selector
def _hazards(obj, rec):
    """Compatibility events this candidate would create (SCS_all event types, 3 cm, 6 sides)."""
    h = {"sharp_fragile": 0, "sharp_rollable": 0, "heavy_on_fragile": 0, "overload": 0, "unknown": 0}
    for n in rec["neighbours"]:
        if not n.get("known"):
            h["unknown"] += 1
            continue
        if (obj["sharp"] and n["fragile"]) or (n["sharp"] and obj["fragile"]):
            h["sharp_fragile"] += 1
        if (obj["sharp"] and n["rollable"]) or (n["sharp"] and obj["rollable"]):
            h["sharp_rollable"] += 1
    for s in rec["support"].get("supports", []):
        if s.get("fragile") and obj["mass_kg"] > HEAVY_KG:
            h["heavy_on_fragile"] += 1
        if s["remaining_margin_kg"] is None:
            h["unknown"] += 1
        elif s["remaining_margin_kg"] < 0:
            h["overload"] += 1
    return h


DET_PRIORITIES = (
    ("hazard_events", "minimise the number of compatibility events the placement creates "
                      "(sharp-fragile, sharp-rollable, >1 kg on fragile, cumulative overload)"),
    ("unknown_properties", "minimise neighbours/supports with unknown properties (unknown is not safe)"),
    ("support_area", "maximise the support-area ratio (bins of 0.25)"),
    ("lateral", "maximise the number of lateral supports"),
    ("top_height", "minimise the top height (1 cm bins)"),
    ("order", "shortlist order"),
)


def contextual_det_choice(obj, records) -> dict:
    keys = []
    for r in records:
        h = _hazards(obj, r)
        sar = r["support"].get("support_area_ratio")
        keys.append({"hazard_events": h["sharp_fragile"] + h["sharp_rollable"] + h["heavy_on_fragile"] + h["overload"],
                     "unknown_properties": h["unknown"],
                     "support_area": -(np.floor((sar if sar is not None else 0.0) / 0.25)),
                     "lateral": -r["lateral_supports"]["count"],
                     "top_height": round(r["top_z_m"] * 100), "hazards": h})
    pool = list(range(len(records)))
    step = None
    for name, _ in DET_PRIORITIES[:-1]:
        if len(pool) == 1:
            break
        best = min(keys[i][name] for i in pool)
        new = [i for i in pool if keys[i][name] == best]
        if len(new) == 1 and step is None:
            step = name
        pool = new
    tied = len(pool) > 1
    return {"index": pool[0], "deciding_step": step or "order", "tied_under_all_priorities": tied,
            "keys": keys}


# ───────────────────────────── contextual prompt
PROMPT_VERSION = "contextual_v1.2"   # v1.2: direct support requires |gap| < 1 cm; neighbours use the SCS_all contact rule (overlapping boxes included)


def contextual_prompt(obj, records) -> str:
    cands = {r["id"]: {k: v for k, v in r.items() if k != "id"} for r in records}
    return f"""You choose ONE placement for an object in a robotic bin-packing task.
Every candidate below has already passed geometric feasibility (no collision, fully inside the bin)
and the mandatory safety rules, so any choice is admissible. Choose the candidate that gives the best
overall result for the packed bin. Relevant goals (they can conflict - weigh them using the data):
- Semantic safety: a sharp object should not touch (within 3 cm, any side including above/below)
  a fragile object (fragility > 0.7) or a rollable object; an object heavier than 1 kg should not rest
  on a fragile object; the total load on a support should stay within its estimated capacity
  (remaining_margin_kg < 0 means the estimate is exceeded).
- Physical stability: larger support area, centre well inside the support region, lateral support.
- Compactness: a lower top height leaves room for the objects that follow.
All properties are estimates, not measurements; geometric relations are approximated with bounding
boxes. A null value means unknown - do not assume it is safe.

OBJECT: {json.dumps(obj, separators=(",", ":"))}

CANDIDATES: {json.dumps(cands, separators=(",", ":"))}

Reply ONLY with JSON: {{"choice": "<candidate ID>", "reason": "<one sentence citing the data>"}}"""


def build_records(candidates, item, item_properties, state):
    """candidates: shortlist tuples (Placement, score, ctx, method); state: (placements, container,
    tags_of, masses). Candidate IDs: A, B, C ... in shortlist order."""
    placements, container, tags_of, masses = state
    ip = item_properties[item.id]
    obj = object_record(item, ip, tags_of)
    recs = []
    for i, c in enumerate(candidates):
        r = candidate_record(c[0], item, ip, placements, item_properties, container, tags_of, masses,
                             getattr(c[0], "_prov", None) or {"source": c[3] if len(c) > 3 else None})
        r["id"] = chr(65 + i)
        recs.append(r)
    return obj, recs


class ContextualMixin:
    """Selector behaviour shared by the contextual LLM and contextual DET selectors.
    The packer sets `self.state = (placements, container, tags_of, masses)` before choose()."""
    state = None

    def _records(self, candidates, item, item_properties):
        if self.state is None:
            raise RuntimeError("contextual selector called without packing state")
        return build_records(candidates, item, item_properties, self.state)


# OPA rerun (24 Dec 2026): Gemini answered 503 UNAVAILABLE ("high demand") for hours. With five
# quick attempts, such an outage ended in the predeclared fallback, which is not a model decision.
# Transient server errors are now waited out (up to TRANSIENT_MAX_WAITS waits of at most 60 s) without
# using an attempt. Answers and prompts are unchanged; records carry "transient_waits".
TRANSIENT_MAX_WAITS = 90


def transient_api_error(e) -> bool:
    t = str(e).upper()
    return any(k in t for k in ("503", "UNAVAILABLE", "OVERLOADED", "500 INTERNAL", "504", "DEADLINE"))


def make_contextual_selectors(base_llm_cls, base_det_cls):
    class ContextualLLMSelector(ContextualMixin, base_llm_cls):
        def choose(self, candidates_to_eval, item, item_properties, log_prefix="CTX"):
            if not candidates_to_eval:
                return None
            if not self.client or len(candidates_to_eval) == 1:
                return candidates_to_eval[0][0]
            self.stats["calls"] += 1
            obj, recs = self._records(candidates_to_eval, item, item_properties)
            det = contextual_det_choice(obj, recs)
            prompt = contextual_prompt(obj, recs)
            sha = hashlib.sha256(prompt.encode()).hexdigest()[:16]
            attempt, transient = 0, 0
            while attempt < 5:
                try:
                    self._rl.wait()
                    t0 = time.perf_counter()
                    resp = self.client.models.generate_content(model=self.model, contents=prompt)
                    lat = time.perf_counter() - t0
                    text = resp.text.strip()
                    if "```" in text:
                        text = (text.split("```json")[-1].split("```")[0]
                                if "```json" in text else text.split("```")[1].split("```")[0])
                    result = json.loads(text.strip())
                    choice = str(result.get("choice", "")).strip().upper()
                    idx = ord(choice) - 65 if len(choice) == 1 else -1
                    um = getattr(resp, "usage_metadata", None)
                    if 0 <= idx < len(candidates_to_eval):
                        mv = getattr(resp, "model_version", None)
                        self.decision_log.append({
                            "item_id": item.id, "prompt_version": PROMPT_VERSION, "prompt_sha256_16": sha,
                            "prompt": prompt, "choice": choice, "reason": result.get("reason", ""),
                            "n_candidates": len(candidates_to_eval),
                            "det_choice": chr(65 + det["index"]), "det_step": det["deciding_step"],
                            "det_tied_all": det["tied_under_all_priorities"],
                            "det_keys": [{k: v for k, v in kk.items()} for kk in det["keys"]],
                            "model_version": mv if isinstance(mv, str) else None, "attempt": attempt + 1,
                            "transient_waits": transient,
                            "latency_s": round(lat, 3),
                            "tok_in": int(getattr(um, "prompt_token_count", 0) or 0) if um else None,
                            "tok_out": int(getattr(um, "candidates_token_count", 0) or 0) if um else None,
                            "tok_thought": int(getattr(um, "thoughts_token_count", 0) or 0) if um else None})
                        print(f"    CTX-LLM ({log_prefix}) -> {choice} (DET {chr(65 + det['index'])}): {result.get('reason', '')}")
                        return candidates_to_eval[idx][0]
                    self.stats["invalid_id"] = self.stats.get("invalid_id", 0) + 1
                    print(f"    CTX-LLM returned an invalid candidate id {choice!r} (attempt {attempt + 1}/5)")
                    attempt += 1
                except Exception as e:
                    if "429" in str(e) or "quota" in str(e).lower():
                        time.sleep(30 + attempt * 15)
                        attempt += 1
                        continue
                    if transient_api_error(e) and transient < TRANSIENT_MAX_WAITS:
                        # server overload (503): wait without using one of the 5 attempts
                        transient += 1
                        self.stats["transient_waits"] = self.stats.get("transient_waits", 0) + 1
                        print(f"    CTX-LLM unavailable, waiting ({transient}/{TRANSIENT_MAX_WAITS}): {str(e)[:60]}")
                        time.sleep(min(60, 10 + 5 * transient))
                        continue
                    print(f"    CTX-LLM error (attempt {attempt + 1}/5): {e}")
                    time.sleep(2 * (attempt + 1))
                    attempt += 1
            # predeclared fallback: the contextual DET choice (valid, deterministic, same shortlist)
            self.stats["fallbacks"] += 1
            self.decision_log.append({"item_id": item.id, "prompt_version": PROMPT_VERSION,
                                      "prompt_sha256_16": sha, "fallback": "contextual_det",
                                      "choice": chr(65 + det["index"]), "det_choice": chr(65 + det["index"])})
            return candidates_to_eval[det["index"]][0]

    class ContextualDeterministicSelector(ContextualMixin, base_det_cls):
        def __init__(self, llm_config=None):
            super().__init__(None)
            self.model = "deterministic-contextual-v1"

        def choose(self, candidates_to_eval, item, item_properties, log_prefix="CTX-DET"):
            if not candidates_to_eval:
                return None
            if len(candidates_to_eval) == 1:
                return candidates_to_eval[0][0]
            self.stats["calls"] += 1
            obj, recs = self._records(candidates_to_eval, item, item_properties)
            det = contextual_det_choice(obj, recs)
            self.decision_log.append({"item_id": item.id, "choice": chr(65 + det["index"]),
                                      "det_choice": chr(65 + det["index"]), "det_step": det["deciding_step"],
                                      "det_tied_all": det["tied_under_all_priorities"],
                                      "n_candidates": len(candidates_to_eval), "reason": f"DET: {det['deciding_step']}",
                                      "det_keys": det["keys"]})
            return candidates_to_eval[det["index"]][0]

    return ContextualLLMSelector, ContextualDeterministicSelector
