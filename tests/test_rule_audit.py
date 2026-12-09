"""Phase-0 rule audit (Task A/H) and matched-selector tests (Task C)."""
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "audit"))
import rule_cases as rc  # noqa: E402
from semantic_packing.packing import packer as up  # noqa: E402
from semantic_packing.evaluation.scs_all import evaluate_scs_all  # noqa: E402


@pytest.fixture(scope="module")
def cases():
    return {r["case"]: r for r in rc.cases()}


# ---------------------------------------------------------------- A: implemented boundaries
@pytest.mark.parametrize("m,ok", [(0.19, True), (0.20, True), (0.21, False)])
def test_l1_fragile_support_02kg_strict(cases, m, ok):
    assert cases[f"MASS_ON_FRAGILE_{m}"]["l1_pass"] is ok


@pytest.mark.parametrize("m,unsafe", [(0.99, False), (1.00, False), (1.01, True)])
def test_scs_heavy_on_fragile_1kg_strict(cases, m, unsafe):
    assert (cases[f"MASS_ON_FRAGILE_{m}"]["scs"] < 100) is unsafe


def test_l1_02kg_rule_is_stacking_only(cases):
    # the 0.2 kg rule is NOT applied to lateral proximity
    assert cases["MASS_NEXT_TO_FRAGILE_0.21"]["l1_pass"] is True
    assert cases["MASS_NEXT_TO_FRAGILE_1.01"]["l1_pass"] is True


@pytest.mark.parametrize("fr,ok", [(0.69, True), (0.70, True), (0.71, False)])
def test_l1_fragility_threshold_strict(cases, fr, ok):
    assert cases[f"SUPPORT_FRAGILITY_{fr}"]["l1_pass"] is ok


@pytest.mark.parametrize("m,ok", [(0.39, True), (0.40, True), (0.41, False)])
def test_l1_load_limit_strict(cases, m, ok):
    assert cases[f"LOAD_LIMIT_{m}"]["l1_pass"] is ok


def test_overload_is_invisible_to_legacy_scs(cases):
    r = cases["OVERLOAD_FRAGILE_NO_SCS_EVENT"]
    assert r["l1_pass"] is False and r["scs"] == 100.0 and r["scs_all"] == 0.0


@pytest.mark.parametrize("g,l1_ok,scs_unsafe", [(0.019, False, True), (0.021, True, True),
                                                 (0.025, True, True), (0.029, True, True),
                                                 (0.031, True, False)])
def test_lateral_distance_2cm_vs_3cm(cases, g, l1_ok, scs_unsafe):
    r = cases[f"SHARP_FRAGILE_GAP_{g}"]
    assert r["l1_pass"] is l1_ok and (r["scs"] < 100) is scs_unsafe


def test_vertical_sharp_on_fragile_not_checked_by_l1(cases):
    r = cases["SHARP_ON_FRAGILE_VGAP_0.0"]
    assert r["l1_pass"] is True and r["scs"] < 100


@pytest.mark.parametrize("cid", ["SHARP_PLACED_NEXT_TO_ROLLABLE", "ROLLABLE_PLACED_NEXT_TO_SHARP",
                                 "FRAGILE_PLACED_NEXT_TO_SHARP"])
def test_sharp_pairs_both_orders(cases, cid):
    assert cases[cid]["l1_pass"] is False and cases[cid]["scs"] < 100


def test_one_neighbour_per_side_legacy_and_v21_fix(monkeypatch):
    legacy = {r["case"]: r for r in rc.cases()}
    assert legacy["TWO_NEIGHBOURS_SAME_SIDE_fragile_first"]["l1_pass"] is True   # defect
    assert legacy["TWO_NEIGHBOURS_SAME_SIDE_solid_first"]["l1_pass"] is False
    monkeypatch.setattr(up, "ALL_SIDE_NEIGHBOURS", True)
    fixed = {r["case"]: r for r in rc.cases()}
    assert fixed["TWO_NEIGHBOURS_SAME_SIDE_fragile_first"]["l1_pass"] is False
    assert fixed["TWO_NEIGHBOURS_SAME_SIDE_solid_first"]["l1_pass"] is False


def test_l1_load_is_individual_not_cumulative(cases):
    r = cases["CUMULATIVE_LOAD"]
    assert r["l1_pass"] is True and r["scs_all"] < 100


def test_support_tolerances(cases):
    assert cases["SUPPORT_GAP_0.019"]["l1_pass"] is False      # L1 support within 2 cm
    assert cases["SUPPORT_GAP_0.021"]["l1_pass"] is True
    assert cases["SUPPORT_GAP_0.009"]["viol"] > 0               # Viol support within 1 cm
    assert cases["SUPPORT_GAP_0.011"]["viol"] == 0


def test_check_hard_rules_equals_all_rule_violations(cases):
    for r in cases.values():
        assert r["l1_pass"] == (r["l1_all"] == ""), r["case"]


def test_safe_and_multi_event_scenes(cases):
    assert cases["SAFE_SCENE"]["l1_pass"] and cases["SAFE_SCENE"]["scs_all"] == 100.0
    m = cases["MULTIPLE_EVENTS_ONE_OBJECT"]
    assert set(m["l1_all"].split("|")) == {"SHARP_FRAGILE", "SHARP_ROLL"}
    assert m["scs_all"] == 0.0 and m["neighviol"] == 2


# ---------------------------------------------------------------- SCS_all
def _p(i, xyz, aabb=(0.1, 0.1, 0.1)):
    return {"id": i, "xyz": list(xyz), "aabb": list(aabb)}


def _i(mass=0.5, fragile=False, sharp=False, rollable=False, ml=10.0):
    return {"mass": mass, "fragile": fragile, "sharp": sharp, "rollable": rollable, "max_load_kg": ml}


def test_scs_all_empty_is_na():
    r = evaluate_scs_all([], {})
    assert r["scs_all"] is None


def test_scs_all_cumulative_overload_and_union():
    pl = [_p("s", (0, 0, 0), (0.2, 0.1, 0.1)), _p("a", (0, 0, 0.1)), _p("b", (0.1, 0, 0.1))]
    info = {"s": _i(ml=0.25), "a": _i(mass=0.15), "b": _i(mass=0.15)}
    r = evaluate_scs_all(pl, info)
    assert r["events"]["overload"] == 1 and r["scs_all"] == 0.0


def test_scs_all_split_load_over_two_supports():
    # 0.4 kg object on two supports (0.2 kg each) with max_load 0.25 -> no overload
    pl = [_p("s1", (0, 0, 0)), _p("s2", (0.1, 0, 0)), _p("a", (0.05, 0, 0.1))]
    info = {"s1": _i(ml=0.25), "s2": _i(ml=0.25), "a": _i(mass=0.4)}
    assert evaluate_scs_all(pl, info)["events"]["overload"] == 0


def test_scs_all_unknown_load_not_assumed_safe():
    pl = [_p("s", (0, 0, 0)), _p("a", (0, 0, 0.1))]
    r = evaluate_scs_all(pl, {"s": _i(ml=None), "a": _i(mass=5)})
    assert r["unknown_load_supports"] == 1


# ---------------------------------------------------------------- H: L2 trigger
def test_l2_trigger_mirror_matches_code():
    src = Path(up.__file__).read_text()
    assert "if score_diff <= 0.05 and dist >= 0.05:" in src
    assert rc.l2_trigger(1.0, 1.04, (0, 0, 0), (0.05, 0, 0)) is True       # distance inclusive
    # score threshold "inclusive" only up to floating-point error: 1.05 - 1.0 > 0.05 in binary
    assert rc.l2_trigger(1.0, 1.05, (0, 0, 0), (0.05, 0, 0)) is False
    assert rc.l2_trigger(0.0, 0.05, (0, 0, 0), (0.05, 0, 0)) is True
    assert rc.l2_trigger(1.0, 1.0, (0, 0, 0), (0.0499, 0, 0)) is False


def test_firstfit_l2_only_on_exact_ties():
    assert rc.score("FIRSTFIT", 0, 3, 0) == rc.score("FIRSTFIT", 3, 0, 0)
    assert abs(rc.score("FIRSTFIT", 0, 3, 0) - rc.score("FIRSTFIT", 0, 4, 0)) == 1.0


# ---------------------------------------------------------------- C: deterministic selector
def _cand(i, z, lateral_walls, base=None):
    ctx = {"bottom": {"type": "floor"} if base is None else {"type": "item", "item_id": base},
           "neg_x": {"type": "wall" if lateral_walls > 0 else "empty", "distance": 0},
           "pos_x": {"type": "wall" if lateral_walls > 1 else "empty", "distance": 0},
           "neg_y": {"type": "wall" if lateral_walls > 2 else "empty", "distance": 0},
           "pos_y": {"type": "wall" if lateral_walls > 3 else "empty", "distance": 0}}
    pl = rc.place(f"c{i}", (0.02 * i, 0, z))
    return (pl, 0.0, ctx, "DBLF")


def test_det_priorities():
    it = rc.item("obj", mass=1.5)
    P = {"frag": rc.props("frag", fragility=0.6, max_load=5), "weak": rc.props("weak", max_load=1.0),
         "obj": rc.props("obj")}
    # lateral wins over height
    d = up.deterministic_choice([_cand(0, 0.0, 1), _cand(1, 0.05, 2)], it, P)
    assert d["index"] == 1 and d["deciding_step"] == "lateral"
    # heavy (>1 kg) on a base with fragility > 0.5 excluded
    d = up.deterministic_choice([_cand(0, 0.1, 4, base="frag"), _cand(1, 0.0, 0)], it, P)
    assert d["index"] == 1 and d["deciding_step"] == "exclusion"
    # base check before height
    d = up.deterministic_choice([_cand(0, 0.0, 2, base="weak"), _cand(1, 0.05, 2)], it, P)
    assert d["index"] == 1 and d["deciding_step"] == "base_ok"
    # height
    d = up.deterministic_choice([_cand(0, 0.05, 2), _cand(1, 0.0, 2)], it, P)
    assert d["index"] == 1 and d["deciding_step"] == "height"
    # complete tie -> candidate A
    d = up.deterministic_choice([_cand(0, 0.0, 2), _cand(1, 0.0, 2)], it, P)
    assert d["index"] == 0 and d["tied_under_all_priorities"]
    # all excluded -> common fallback A
    d = up.deterministic_choice([_cand(0, 0.1, 4, base="frag"), _cand(1, 0.0, 4, base="frag")], it, P)
    assert d["index"] == 0 and d["deciding_step"] == "fallback_all_excluded"


def test_det_unknown_support_raises():
    it = rc.item("obj", mass=0.5)
    with pytest.raises(KeyError):
        up.deterministic_choice([_cand(0, 0.1, 1, base="ghost"), _cand(1, 0, 1)], it, {"obj": rc.props("obj")})


def _scene_items(make_item):
    specs = [("a", (0.30, 0.15, 0.06)), ("b", (0.10, 0.12, 0.05)), ("c", (0.08, 0.08, 0.08)),
             ("d", (0.12, 0.06, 0.05)), ("e", (0.07, 0.09, 0.04))]
    return [make_item(n, e, mass=0.3, rot_ids=[0, 1, 2, 3]) for n, e in specs]


@pytest.mark.parametrize("level", [3, 4])
def test_matched_shortlists_identical_on_identical_state(make_item, container, tmp_path, monkeypatch, level):
    """At the first selector call (identical packing state) the LLM-path and the
    deterministic-path packers hand the selector exactly the same shortlist."""
    items = _scene_items(make_item)
    cache = {it.id: {"fragility": 0.1, "max_load_kg": 10.0, "material": "plastic"} for it in items}
    cpath = tmp_path / "props.json"; cpath.write_text(json.dumps(cache))
    monkeypatch.setattr(up.LLMSelector, "CACHE_FILE", str(cpath))
    seen = {}

    def recorder(tag):
        def choose(self, cands, item, props, log_prefix=""):
            seen.setdefault(tag, [[(round(c[0].pose.x, 4), round(c[0].pose.y, 4), round(c[0].pose.z, 4),
                                    c[0].rotation_idx) for c in cands]])
            return cands[0][0]
        return choose

    monkeypatch.setattr(up.LLMSelector, "choose", recorder("llm"))
    stub = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=lambda **k: None))
    p1 = up.UnifiedPacker("DBLF", level, llm_config={"client": stub, "model": "stub"})
    p1.pack_items([it for it in _scene_items(make_item)], container)
    monkeypatch.setattr(up.DeterministicSelector, "choose", recorder("det"))
    p2 = up.UnifiedPacker("DBLF", level, selector="det")
    p2.pack_items([it for it in _scene_items(make_item)], container)
    assert "llm" in seen and seen["llm"] == seen["det"]


def test_orient_only_uses_admissible_rotations(make_item, container):
    it = make_item("flat", (0.2, 0.1, 0.03), rot_ids=[0])
    p = up.UnifiedPacker("DBLF", 0, orient_only=True)
    res = p.pack_items([it], container)
    assert res.placements and res.placements[0].rotation_idx == 0


def test_floor_clamp(monkeypatch, container, tmp_path):
    """A slab whose lowest point is a 2 mm spike lying between the 1 cm bottom rays: every ray
    hits the slab underside 5 mm above the lowest point, so posZ = -5 mm without the v2.1 floor
    clamp; with the clamp the placement starts on the floor."""
    import trimesh
    from semantic_packing.schemas import Item
    slab = trimesh.creation.box(extents=(0.05, 0.05, 0.01)); slab.apply_translation((0.025, 0.025, 0.010))
    spike = trimesh.creation.cone(radius=0.001, height=0.005)
    spike.apply_transform(trimesh.transformations.rotation_matrix(np.pi, (1, 0, 0)))
    spike.apply_translation((0.006, 0.006, 0.005))
    m = trimesh.util.concatenate([slab, spike]); m.apply_translation(-m.bounds[0])
    path = tmp_path / "spiky.obj"; m.export(str(path))
    mk = lambda: Item(id="spiky", mesh_path=str(path), volume_m3=2.5e-5, mass_kg=0.1,
                      aabb=tuple(m.extents), allowed_rot_ids=[0], tags=[], density_kg_m3=1.0, fill_ratio=0.5)
    monkeypatch.setattr(up, "FLOOR_CLAMP", False)
    z_raw = up.UnifiedPacker("DBLF", 0).pack_items([mk()], container).placements[0].pose.z
    monkeypatch.setattr(up, "FLOOR_CLAMP", True)
    z_fix = up.UnifiedPacker("DBLF", 0).pack_items([mk()], container).placements[0].pose.z
    assert z_raw < -0.004 and z_fix == 0.0
