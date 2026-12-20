"""Phase 2: shortlist policy v2 and information-matched contextual selectors."""
import json
import types

import numpy as np
import pytest

from semantic_packing.packing import packer as up
from semantic_packing.packing import context as cx
from semantic_packing.geometry import solid
from conftest import place


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("SEMPACK_CACHE", str(tmp_path / "cache"))
    solid._MEM.clear(); solid._CM.clear()
    monkeypatch.setattr(up, "SHORTLIST_V2", True)
    monkeypatch.setattr(up, "COLLISION_CHECK", True)
    monkeypatch.setattr(up, "FLOOR_CLAMP", True)
    monkeypatch.setattr(up, "ALL_SIDE_NEIGHBOURS", True)


def _items(make_item):
    specs = [("a", (0.30, 0.15, 0.06)), ("b", (0.10, 0.12, 0.05)), ("c", (0.08, 0.08, 0.08)),
             ("d", (0.12, 0.06, 0.05)), ("e", (0.07, 0.09, 0.04)), ("f", (0.06, 0.06, 0.06))]
    return [make_item(n, e, mass=0.3, rot_ids=[0, 1, 2, 3]) for n, e in specs]


def _cache(tmp_path, monkeypatch, items):
    cache = {it.id: {"fragility": 0.1, "max_load_kg": 10.0, "material": "plastic"} for it in items}
    cpath = tmp_path / "props.json"; cpath.write_text(json.dumps(cache))
    monkeypatch.setattr(up.LLMSelector, "CACHE_FILE", str(cpath))


def _stub_client(answer):
    def gen(**k):
        return types.SimpleNamespace(text=json.dumps({"choice": answer, "reason": "stub"}),
                                     usage_metadata=None, model_version="stub")
    return types.SimpleNamespace(models=types.SimpleNamespace(generate_content=gen))


@pytest.mark.parametrize("level", [3, 4])
def test_ctx_llm_and_ctx_det_get_identical_ordered_shortlists_and_records(make_item, container, tmp_path,
                                                                          monkeypatch, level):
    _cache(tmp_path, monkeypatch, _items(make_item))
    CL, CD = cx.make_contextual_selectors(up.LLMSelector, up.DeterministicSelector)
    seen = {}

    def recorder(tag, cls):
        orig = cls.choose

        def choose(self, cands, item, props, log_prefix=""):
            obj, recs = self._records(cands, item, props)
            seen.setdefault(tag, (
                [(round(c[0].pose.x, 4), round(c[0].pose.y, 4), round(c[0].pose.z, 4), c[0].rotation_idx) for c in cands],
                json.dumps(recs, sort_keys=True)))
            return cands[0][0]
        return choose

    monkeypatch.setattr(up, "LLMSelector", up.LLMSelector)
    import semantic_packing.packing.context as ctxmod
    real = ctxmod.make_contextual_selectors

    def patched(a, b):
        L, D = real(a, b)
        L.choose = recorder("llm", L); D.choose = recorder("det", D)
        return L, D
    monkeypatch.setattr(ctxmod, "make_contextual_selectors", patched)
    up.UnifiedPacker("DBLF", level, llm_config={"client": _stub_client("A"), "model": "stub"},
                     selector="ctx_llm").pack_items(_items(make_item), container)
    up.UnifiedPacker("DBLF", level, selector="ctx_det").pack_items(_items(make_item), container)
    assert "llm" in seen and seen["llm"] == seen["det"]


def test_invalid_llm_id_falls_back_to_contextual_det(make_item, container, tmp_path, monkeypatch):
    _cache(tmp_path, monkeypatch, _items(make_item))
    p = up.UnifiedPacker("DBLF", 3, llm_config={"client": _stub_client("Z"), "model": "stub"}, selector="ctx_llm")
    monkeypatch.setattr(cx.time, "sleep", lambda s: None)
    p.pack_items(_items(make_item), container)
    log = p.get_llm_decisions()
    assert log and all(d.get("fallback") == "contextual_det" for d in log)
    assert all(d["choice"] == d["det_choice"] for d in log)
    assert p.llm.stats.get("invalid_id", 0) >= 5


class _P:
    def __init__(self, fragility=0.1, max_load_kg=10.0, material="plastic", sharp=False, rollable=False):
        self.fragility, self.max_load_kg, self.material = fragility, max_load_kg, material
        self.is_sharp, self.is_rollable = sharp, rollable


def _rec(item, cand, placed, props, container, masses):
    return cx.candidate_record(cand, item, props[item.id], placed, props, container,
                               {k: set() for k in props}, masses)


def test_record_lists_all_neighbours_on_one_side(make_item, container):
    it = make_item("k", (0.05, 0.05, 0.05), mass=0.2)
    placed = [place("solid", (0.11, 0.0, 0.0), (0.05, 0.05, 0.05)),       # +x, 1 cm
              place("glass", (0.11, 0.05, 0.0), (0.05, 0.05, 0.05))]      # +x, 1 cm, overlapping in y
    cand = place("k", (0.05, 0.02, 0.0), (0.05, 0.05, 0.05))
    props = {"k": _P(sharp=True), "solid": _P(), "glass": _P(fragility=0.9, max_load_kg=0.3)}
    r = _rec(it, cand, placed, props, container, {"k": 0.2, "solid": 1, "glass": 0.3})
    ids = {n["id"] for n in r["neighbours"] if n["relation"] == "+x"}
    assert ids == {"solid", "glass"}
    obj = cx.object_record(it, props["k"], {"k": set()})
    assert cx._hazards(obj, r)["sharp_fragile"] == 1


def test_support_loads_and_unknown_capacity(make_item, container):
    it = make_item("top", (0.1, 0.1, 0.05), mass=0.4)
    base = place("base", (0.0, 0.0, 0.0), (0.1, 0.1, 0.05))
    other = place("o", (0.0, 0.0, 0.05), (0.05, 0.1, 0.05))               # already on base: 0.3 kg
    cand = place("top", (0.05, 0.0, 0.05), (0.1, 0.1, 0.05))
    props = {"top": _P(), "base": _P(max_load_kg=0.6), "o": _P()}
    masses = {"top": 0.4, "base": 1.0, "o": 0.3}
    r = _rec(it, cand, [base, other], props, container, masses)
    s = next(x for x in r["support"]["supports"] if x["id"] == "base")
    assert s["load_already_kg"] == pytest.approx(0.3) and s["remaining_margin_kg"] == pytest.approx(-0.1)
    props["base"] = _P(max_load_kg=None)
    r = _rec(it, cand, [base, other], props, container, masses)
    s = next(x for x in r["support"]["supports"] if x["id"] == "base")
    assert s["remaining_margin_kg"] is None
    obj = cx.object_record(it, props["top"], {"top": set()})
    assert cx._hazards(obj, r)["unknown"] >= 1                        # unknown is not treated as safe


def test_support_requires_abs_gap_below_tolerance(make_item, container):
    # a box overlapping the candidate by 2 cm in z is a neighbour "below" but not a direct support
    it = make_item("top", (0.1, 0.1, 0.05), mass=0.4)
    cand = place("top", (0.0, 0.0, 0.05), (0.1, 0.1, 0.05))
    props = {"top": _P(), "deep": _P(), "touch": _P()}
    masses = {"top": 0.4, "deep": 1.0, "touch": 1.0}
    deep = place("deep", (0.0, 0.0, 0.0), (0.1, 0.1, 0.07))               # top at 0.07: 20 mm overlap
    r = _rec(it, cand, [deep], props, container, masses)
    assert any(n["id"] == "deep" and n["relation"] == "below" for n in r["neighbours"])
    assert r["support"]["supports"] == [] and r["support"]["type"] == "none_detected"
    touch = place("touch", (0.0, 0.0, 0.0), (0.1, 0.1, 0.055))           # top at 0.055: 5 mm overlap
    r = _rec(it, cand, [touch], props, container, masses)
    assert [s["id"] for s in r["support"]["supports"]] == ["touch"]


def test_neighbours_match_scs_all_contact(make_item, container):
    # every pair that SCS_all evaluates as in contact must be reported to the selectors, and only those
    from semantic_packing.evaluation.scs_all import _contact, _box as sbox
    rng = np.random.default_rng(0)
    it = make_item("c", (0.06, 0.06, 0.06), mass=0.2)
    cand = place("c", (0.12, 0.12, 0.06), (0.06, 0.06, 0.06))
    props = {"c": _P(), "o": _P()}
    n_contact = 0
    for _ in range(3000):
        d = rng.uniform(0.02, 0.10, 3)
        xyz = rng.uniform(0.0, 0.22, 3) - np.array([0.0, 0.0, 0.1])
        xyz[2] = max(0.0, xyz[2])
        o = place("o", tuple(xyz), tuple(d))
        r = _rec(it, cand, [o], props, container, {"c": 0.2, "o": 0.3})
        want = _contact(sbox(cand)[1], sbox(o)[1])
        n_contact += want
        assert (len(r["neighbours"]) == 1) == want
    assert n_contact > 100


def test_knife_next_to_overlapping_cup_is_reported(make_item, container):
    # boxes overlapping by 5 mm along x (irregular meshes): v1 reported no neighbour
    it = make_item("knife", (0.05, 0.05, 0.05), mass=0.1)
    cand = place("knife", (0.0, 0.0, 0.0), (0.05, 0.05, 0.05))
    cup = place("cup", (0.045, 0.0, 0.0), (0.05, 0.05, 0.05))
    props = {"knife": _P(sharp=True), "cup": _P(fragility=0.9)}
    r = _rec(it, cand, [cup], props, container, {"knife": 0.1, "cup": 0.3})
    assert [(n["id"], n["relation"]) for n in r["neighbours"]] == [("cup", "+x")]
    obj = cx.object_record(it, props["knife"], {"knife": set()})
    assert cx._hazards(obj, r)["sharp_fragile"] == 1


def test_contextual_det_priorities():
    obj = {"mass_kg": 0.3, "sharp": True, "fragile": False, "rollable": False}
    def R(hz_frag, sar, lat, top):
        n = [{"known": True, "sharp": False, "fragile": hz_frag, "rollable": False, "relation": "+x"}]
        return {"neighbours": n, "support": {"supports": [], "support_area_ratio": sar},
                "lateral_supports": {"count": lat}, "top_z_m": top}
    recs = [R(True, 1.0, 4, 0.05), R(False, 0.3, 4, 0.05), R(False, 1.0, 1, 0.10), R(False, 1.0, 1, 0.08)]
    d = cx.contextual_det_choice(obj, recs)
    assert d["index"] == 3 and d["deciding_step"] == "top_height"      # hazard -> support area -> lateral -> height


@pytest.mark.parametrize("v2,fragility,expect_label", [(False, 0.6, True), (True, 0.6, False), (True, 0.75, True)])
def test_prompt_fragile_label_threshold(monkeypatch, v2, fragility, expect_label):
    monkeypatch.setattr(up, "PROMPT_LABELS_V2", v2)
    monkeypatch.setattr(up, "FRAGILE_LABEL_GT", 0.7 if v2 else 0.5)
    ctx = {k: {"type": "floor" if k == "bottom" else "wall"} for k in ("bottom", "neg_x", "pos_x", "neg_y", "pos_y")}
    ctx["pos_x"] = {"type": "item", "item_id": "g", "distance": 0.0}
    props = {"g": up.ItemProperties("g", fragility=fragility, max_load_kg=1.0)}
    txt = up.context_to_text(ctx, props)
    assert ("FRAGILE" in txt) == expect_label
    assert (f"fragility: {fragility:.2f}" in txt) == v2
