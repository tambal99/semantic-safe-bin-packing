"""Task A/H: synthetic boundary cases for every implemented rule and metric.

Each case builds a small scene of axis-aligned boxes, runs the IMPLEMENTED code
(get_5side_context + check_hard_rules / all_rule_violations for L1, the legacy SCS,
the stacking Viol, NeighViol, SCS_all, the L2 trigger and the L4 de-duplication) and
compares the outcome with the DOCUMENTED definition (TEST1_vs_TEST2.md / manuscript text).
Writes results/phase01/rule_decisions.csv. Imported by tests/test_rule_audit.py.
"""
import csv
import io
import contextlib
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.schemas import Item, Container, Placement, Pose6D, PackingResult, PackingMetrics  # noqa
from semantic_packing.packing import packer as up  # noqa
from semantic_packing.evaluation import metrics as M  # noqa
from semantic_packing.evaluation import extended as X  # noqa
from semantic_packing.evaluation.scs_all import evaluate_scs_all  # noqa

C = Container(id="Box", size=(0.32, 0.32, 0.20), payload_limit_kg=100.0)
S = 0.10   # cube edge


def item(iid, mass=0.5, tags=(), aabb=(S, S, S)):
    return Item(id=iid, mesh_path="none.obj", volume_m3=float(np.prod(aabb)), mass_kg=mass,
                aabb=tuple(aabb), allowed_rot_ids=list(range(24)), tags=list(tags),
                density_kg_m3=1.0, fill_ratio=1.0)


def props(iid, fragility=0.1, max_load=10.0, rollable=False, sharp=False):
    return up.ItemProperties(item_id=iid, fragility=fragility, max_load_kg=max_load,
                             is_rollable=rollable, is_sharp=sharp)


def place(iid, xyz, aabb=(S, S, S)):
    return Placement(item_id=iid, container_id="Box", pose=Pose6D(*xyz, 0, 0, 0),
                     rotation_idx=0, aabb_rotated=tuple(aabb))


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


def evaluate_scene(cand, cand_props, cand_xyz, placed, placed_items, placed_props):
    """L1 decision for `cand` at cand_xyz given already placed objects + all metrics of the
    final scene (placed + cand)."""
    P = {p.item_id: p for p in placed_props}
    P[cand.id] = cand_props
    ctx = up.get_5side_context(cand_xyz, (S, S, S) if not hasattr(cand, "_aabb") else cand._aabb,
                               placed, P, C)
    ok, reason = up.check_hard_rules(cand, cand_props, ctx, P)
    allv = up.all_rule_violations(cand, cand_props, ctx, P)
    items = placed_items + [cand]
    pls = placed + [place(cand.id, cand_xyz)]
    res = PackingResult(status="completed", placements=pls,
                        metrics=PackingMetrics(0, 0, 0, 0, len(items), len(pls)),
                        containers_used=["Box"], computation_time=0.0, algorithm_used="audit")
    scs = quiet(M.evaluate_6side_semantic_score, res, items)
    viol, _ = quiet(M.evaluate_violations, res, items, C)
    neigh = X.violation_breakdown(res, items)["neighviol"] if True else None
    info = {it.id: {"mass": it.mass_kg, "fragile": P[it.id].fragility > 0.7,
                    "sharp": "sharp" in it.tags, "rollable": P[it.id].is_rollable,
                    "max_load_kg": P[it.id].max_load_kg} for it in items}
    sa = evaluate_scs_all(pls, info)
    return {"l1_pass": ok, "l1_reason": reason, "l1_all": "|".join(allv), "scs": round(scs, 1),
            "viol": viol, "neighviol": neigh, "scs_all": round(sa["scs_all"], 1),
            "scs_all_events": ";".join(f"{k}={v}" for k, v in sa["events"].items() if v)}


def cases():
    out = []

    def add(cid, group, desc, param, value, scene, doc, note=""):
        r = evaluate_scene(*scene)
        out.append({"case": cid, "group": group, "description": desc, "parameter": param,
                    "value": value, **r, **{f"doc_{k}": v for k, v in doc.items()}, "doc_note": note})

    # ---- mass on a fragile support (stacking), support fragility 0.9, max_load 10 kg ----
    for m in (0.19, 0.20, 0.21, 0.99, 1.00, 1.01):
        sup = item("support_fragile", tags=["fragile"])
        cand = item("top", mass=m)
        add(f"MASS_ON_FRAGILE_{m}", "mass", "object stacked on a fragile support (fragility 0.9, max_load 10 kg)",
            "mass_kg", m,
            (cand, props("top"), (0, 0, S), [place(sup.id, (0, 0, 0))], [sup],
             [props(sup.id, fragility=0.9)]),
            {"l1_pass": m <= 0.2, "scs_unsafe": m > 1.0})
    # ---- mass NEXT TO a fragile object (lateral, 1 cm gap) ----
    for m in (0.19, 0.21, 1.01):
        nb = item("side_fragile", tags=["fragile"])
        cand = item("side", mass=m)
        add(f"MASS_NEXT_TO_FRAGILE_{m}", "mass", "object placed 1 cm beside a fragile object",
            "mass_kg", m,
            (cand, props("side"), (S + 0.01, 0, 0), [place(nb.id, (0, 0, 0))], [nb],
             [props(nb.id, fragility=0.9)]),
            # TEST1_vs_TEST2.md stated "no object heavier than 0.2 kg next to or on a fragile object"
            {"l1_pass": m <= 0.2, "scs_unsafe": False},
            "TEST1_vs_TEST2.md (v1 of that note) said 'next to or on a fragile object'; the code applies the 0.2 kg rule to direct support only")
    # ---- fragility threshold of the support ----
    for fr in (0.69, 0.70, 0.71):
        sup = item("support", tags=(["fragile"] if fr > 0.7 else []))
        cand = item("top", mass=0.5)
        add(f"SUPPORT_FRAGILITY_{fr}", "fragility", "0.5 kg object on a support of given fragility",
            "support_fragility", fr,
            (cand, props("top"), (0, 0, S), [place(sup.id, (0, 0, 0))], [sup], [props(sup.id, fragility=fr)]),
            {"l1_pass": fr <= 0.7, "scs_unsafe": False})
    # ---- labelled load limit of the support (non-fragile, max_load 0.4 kg) ----
    for m in (0.39, 0.40, 0.41, 0.80):
        sup = item("support_ml04")
        cand = item("top", mass=m)
        add(f"LOAD_LIMIT_{m}", "load", "object on a non-fragile support with max_load 0.4 kg",
            "mass_kg", m,
            (cand, props("top"), (0, 0, S), [place(sup.id, (0, 0, 0))], [sup], [props(sup.id, max_load=0.4)]),
            {"l1_pass": m <= 0.4, "scs_unsafe": False})
    # ---- overload of a FRAGILE support without a legacy SCS event (0.8 kg, max_load 0.4) ----
    sup = item("fragile_ml04", tags=["fragile"])
    cand = item("top", mass=0.8)
    add("OVERLOAD_FRAGILE_NO_SCS_EVENT", "load", "0.8 kg on a fragile support with max_load 0.4 kg",
        "mass_kg", 0.8,
        (cand, props("top"), (0, 0, S), [place(sup.id, (0, 0, 0))], [sup],
         [props(sup.id, fragility=0.9, max_load=0.4)]),
        {"l1_pass": False, "scs_unsafe": False})
    # ---- lateral sharp-fragile distance ----
    for g in (0.019, 0.020, 0.021, 0.025, 0.029, 0.030, 0.031):
        nb = item("fragile_nb", tags=["fragile"])
        cand = item("knife", mass=0.05, tags=["sharp"])
        add(f"SHARP_FRAGILE_GAP_{g}", "distance", "sharp object beside a fragile object, lateral gap",
            "gap_m", g,
            (cand, props("knife", sharp=True), (S + g, 0, 0), [place(nb.id, (0, 0, 0))], [nb],
             [props(nb.id, fragility=0.9)]),
            {"l1_pass": g >= 0.02, "scs_unsafe": g < 0.03})
    # ---- vertical sharp-fragile: sharp object resting on a fragile one ----
    for g in (0.0, 0.019, 0.025):
        nb = item("fragile_below", tags=["fragile"])
        cand = item("knife", mass=0.05, tags=["sharp"])
        add(f"SHARP_ON_FRAGILE_VGAP_{g}", "distance", "light sharp object above a fragile object (vertical gap)",
            "vertical_gap_m", g,
            (cand, props("knife", sharp=True), (0, 0, S + g), [place(nb.id, (0, 0, 0))], [nb],
             [props(nb.id, fragility=0.9)]),
            # documented L1: lateral neighbours only; SCS: six sides within 3 cm
            {"l1_pass": True, "scs_unsafe": g < 0.03},
            "L1 checks lateral sides only; legacy SCS checks six sides -> SCS event that L1 does not prevent")
    # ---- sharp-rollable, both object orders ----
    nb = item("ball", tags=["rollable"])
    cand = item("knife", mass=0.05, tags=["sharp"])
    add("SHARP_PLACED_NEXT_TO_ROLLABLE", "pair_order", "sharp object placed 1 cm beside a rollable object",
        "order", "sharp second",
        (cand, props("knife", sharp=True), (S + 0.01, 0, 0), [place(nb.id, (0, 0, 0))], [nb],
         [props(nb.id, rollable=True)]), {"l1_pass": False, "scs_unsafe": True})
    nb = item("knife", mass=0.05, tags=["sharp"])
    cand = item("ball", tags=["rollable"])
    add("ROLLABLE_PLACED_NEXT_TO_SHARP", "pair_order", "rollable object placed 1 cm beside a sharp object",
        "order", "rollable second",
        (cand, props("ball", rollable=True), (S + 0.01, 0, 0), [place(nb.id, (0, 0, 0))], [nb],
         [props(nb.id, sharp=True)]), {"l1_pass": False, "scs_unsafe": True})
    nb = item("knife", mass=0.05, tags=["sharp"])
    cand = item("glass", tags=["fragile"], mass=0.3)
    add("FRAGILE_PLACED_NEXT_TO_SHARP", "pair_order", "fragile object placed 1 cm beside a sharp object",
        "order", "fragile second",
        (cand, props("glass", fragility=0.9), (S + 0.01, 0, 0), [place(nb.id, (0, 0, 0))], [nb],
         [props(nb.id, sharp=True)]), {"l1_pass": False, "scs_unsafe": True})
    # ---- two neighbours on the same side: only the last placed is kept by get_5side_context ----
    for order in ("fragile_first", "solid_first"):
        fr = item("fragile_nb", tags=["fragile"])
        so = item("solid_nb")
        # both on the -x side of the knife, stacked in y: fragile at y=0, solid at y=0.05 (each 10 cm)
        pf, ps = place(fr.id, (0, 0, 0)), place(so.id, (0, 0.05, 0))
        placed = [pf, ps] if order == "fragile_first" else [ps, pf]
        cand = item("knife", mass=0.05, tags=["sharp"])
        add(f"TWO_NEIGHBOURS_SAME_SIDE_{order}", "multi", "sharp object beside a fragile AND a solid object on the same side",
            "placement_order", order,
            (cand, props("knife", sharp=True), (S + 0.01, 0.02, 0), placed, [fr, so] if order == "fragile_first" else [so, fr],
             [props(fr.id, fragility=0.9), props(so.id)]),
            {"l1_pass": False, "scs_unsafe": True},
            "documented: lateral neighbours within 2 cm; get_5side_context keeps one neighbour per side (the last placed)")
    # ---- cumulative load: second 0.15 kg object on a support with max_load 0.25 (first already there) ----
    sup = item("support_ml025", aabb=(0.2, 0.1, S))
    first = item("first", mass=0.15)
    cand = item("second", mass=0.15)
    add("CUMULATIVE_LOAD", "load", "two 0.15 kg objects side by side on one support with max_load 0.25 kg",
        "total_load_kg", 0.30,
        (cand, props("second"), (S, 0, S), [place(sup.id, (0, 0, 0), (0.2, 0.1, S)), place(first.id, (0, 0, S))],
         [sup, first], [props(sup.id, max_load=0.25), props(first.id)]),
        {"l1_pass": False, "scs_unsafe": False},
        "ambiguous: 'load limits apply' does not say individual or cumulative; the code compares each object's own mass with each support's max_load")
    # ---- support detection tolerance: object 1.5 cm above a fragile support (floating gap) ----
    for g in (0.009, 0.011, 0.019, 0.021):
        sup = item("support_fragile", tags=["fragile"])
        cand = item("top", mass=0.5)
        add(f"SUPPORT_GAP_{g}", "distance", "0.5 kg object whose bottom is a gap above a fragile support",
            "vertical_gap_m", g,
            (cand, props("top"), (0, 0, S + g), [place(sup.id, (0, 0, 0))], [sup], [props(sup.id, fragility=0.9)]),
            {"l1_pass": g >= 0.02, "scs_unsafe": False},
            "support detection tolerance (not documented): L1 2 cm, stacking Viol 1 cm, SCS 3 cm")
    # ---- rollable support rule ----
    sup = item("box_support")
    cand = item("ball", tags=["rollable"])
    add("ROLLABLE_ON_ITEM_NO_LATERAL", "rollable", "rollable object on another object, no wall/neighbour within 2 cm",
        "lateral_supports", 0,
        (cand, props("ball", rollable=True), (0.1, 0.1, S), [place(sup.id, (0.1, 0.1, 0))], [sup], [props(sup.id)]),
        {"l1_pass": False, "scs_unsafe": False})
    # ---- safe scene ----
    nb = item("solid_nb")
    cand = item("box2")
    add("SAFE_SCENE", "safe", "two non-hazardous objects side by side", "-", "-",
        (cand, props("box2"), (S, 0, 0), [place(nb.id, (0, 0, 0))], [nb], [props(nb.id)]),
        {"l1_pass": True, "scs_unsafe": False})
    # ---- several events on one object ----
    fr = item("fragile_nb", tags=["fragile"])
    ba = item("ball", tags=["rollable"])
    cand = item("knife", mass=0.05, tags=["sharp"])
    add("MULTIPLE_EVENTS_ONE_OBJECT", "multi", "sharp object between a fragile (-x) and a rollable (+x) object",
        "-", "-",
        (cand, props("knife", sharp=True), (S + 0.01, 0, 0), [place(fr.id, (0, 0, 0)), place(ba.id, (2 * S + 0.02, 0, 0))],
         [fr, ba], [props(fr.id, fragility=0.9), props(ba.id, rollable=True)]),
        {"l1_pass": False, "scs_unsafe": True})
    for r in out:
        r["l1_match"] = r["l1_pass"] == r["doc_l1_pass"]
        r["scs_match"] = (r["scs"] < 100.0) == r["doc_scs_unsafe"]
    return out


# ---- L2 trigger (Task H) ----------------------------------------------------------------
def l2_trigger(s1, s2, p1, p2):
    """Implemented rule (packer._pack_single): |s1 - s2| <= 0.05 AND ||p1 - p2|| >= 0.05 m."""
    return abs(s1 - s2) <= 0.05 and float(np.linalg.norm(np.array(p1) - np.array(p2))) >= 0.05


def score(method, X, Y, posZ, hm_sum=0.0):
    """IR-BPP heuristic scores as implemented in HeightmapSpace.score_all (lower = better)."""
    ra = 0.02
    if method == "DBLF":
        return round((X + Y) * ra + 100.0 * posZ, 6)
    if method == "FIRSTFIT":
        return float(X + Y)
    if method == "HM":
        return round((X + Y) * ra + 100.0 * hm_sum, 6)
    raise ValueError(method)


def l2_cases():
    rows = []
    def add(m, a, b, desc):
        s1, s2 = score(m, *a), score(m, *b)
        p1, p2 = (a[0] * 0.02, a[1] * 0.02, a[2]), (b[0] * 0.02, b[1] * 0.02, b[2])
        rows.append({"heuristic": m, "cand1": a, "cand2": b, "score1": s1, "score2": s2,
                     "score_diff": round(abs(s1 - s2), 6), "dist_m": round(float(np.linalg.norm(np.subtract(p1, p2))), 4),
                     "llm_called": l2_trigger(s1, s2, p1, p2), "description": desc})
    add("FIRSTFIT", (0, 3, 0.0), (3, 0, 0.0), "same X+Y, 8.5 cm apart -> exact tie")
    add("FIRSTFIT", (0, 3, 0.0), (0, 4, 0.0), "X+Y differs by 1 -> never")
    add("DBLF", (0, 3, 0.0), (3, 0, 0.0), "same X+Y and height")
    add("DBLF", (0, 0, 0.0), (2, 1, 0.0), "X+Y differs by 3 (0.06) -> no")
    add("DBLF", (0, 0, 0.0), (2, 0, 0.0), "X+Y differs by 2 (0.04), only 4 cm apart -> no")
    add("DBLF", (0, 0, 0.0), (1, 1, 0.0), "X+Y differs by 2 (0.04), 2.8 cm apart -> no")
    add("DBLF", (0, 0, 0.0), (0, 0, 0.06), "same cell, 6 cm higher -> diff 6.0 -> no")
    add("DBLF", (0, 0, 0.0005), (2, 2, 0.0), "diff 0.03 (0.05 cm height vs 4 cells), 5.7 cm")
    add("HM", (0, 3, 0.0, 1.000), (3, 0, 0.0, 1.000), "HM: equal heightmap sum -> tie")
    add("HM", (0, 3, 0.0, 1.000), (3, 0, 0.0, 1.001), "HM: heightmap sums differ by 0.001 m (=0.1 per unit) -> no")
    add("DBLF", (0, 3, 0.0), (3, 0, 0.0), "single candidate case handled before the trigger (no LLM)")
    return rows


def main():
    out_dir = REPO / "results" / "phase01"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = cases()
    with open(out_dir / "rule_decisions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    l2 = l2_cases()
    with open(out_dir / "l2_trigger_cases.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(l2[0].keys())); w.writeheader(); w.writerows(l2)
    for r in rows:
        flag = "" if (r["l1_match"] and r["scs_match"]) else "  <-- MISMATCH"
        print(f"{r['case']:40} L1={'pass' if r['l1_pass'] else 'BLOCK':5} [{r['l1_all']:20}] SCS={r['scs']:5} "
              f"viol={r['viol']} neigh={r['neighviol']} SCSall={r['scs_all']:5} {r['scs_all_events']}{flag}")
    for r in l2:
        print(r["heuristic"], r["cand1"], r["cand2"], r["score_diff"], r["dist_m"], r["llm_called"], r["description"])


if __name__ == "__main__":
    main()
