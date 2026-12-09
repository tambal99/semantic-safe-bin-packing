"""Phase 2 metric tests: SCS_all support modes, safe yield, retained objects, fragile denominators."""
import pytest

from semantic_packing.evaluation.scs_all import evaluate_scs_all
from semantic_packing.evaluation.phase2_metrics import evaluate_phase2


def P(i, xyz, aabb):
    return {"id": i, "xyz": list(xyz), "aabb": list(aabb)}


def I(mass=0.1, fragile=False, sharp=False, rollable=False, max_load=10.0):
    return {"mass": mass, "fragile": fragile, "sharp": sharp, "rollable": rollable, "max_load_kg": max_load}


def settled(pl, fell=False):
    lo = pl["xyz"]; hi = [a + b for a, b in zip(pl["xyz"], pl["aabb"])]
    return {"item_id": pl["id"], "settled_lo": lo, "settled_hi": hi, "fell": fell, "fragile": False}


def test_heavy_threshold_equality():
    base = P("f", (0, 0, 0), (.1, .1, .05))
    for m, unsafe in ((1.0, False), (1.0001, True)):
        r = evaluate_scs_all([base, P("h", (0, 0, .05), (.1, .1, .05))],
                             {"f": I(fragile=True, max_load=99), "h": I(mass=m)})
        assert (r["events"]["heavy_on_fragile"] == 1) == unsafe


def test_overload_equality_allowed_and_cumulative():
    sup = P("s", (0, 0, 0), (.2, .1, .05))
    a, b = P("a", (0, 0, .05), (.1, .1, .05)), P("b", (.1, 0, .05), (.1, .1, .05))
    info = {"s": I(max_load=0.4), "a": I(mass=0.2), "b": I(mass=0.2)}
    assert evaluate_scs_all([sup, a, b], info)["events"]["overload"] == 0      # 0.4 == limit
    info["b"] = I(mass=0.21)
    r = evaluate_scs_all([sup, a, b], info)
    assert r["events"]["overload"] == 1 and set(r["unsafe_ids"]) == {"s", "a", "b"}


def test_load_split_over_two_supports():
    s1, s2 = P("s1", (0, 0, 0), (.1, .1, .05)), P("s2", (.1, 0, 0), (.1, .1, .05))
    top = P("t", (.05, 0, .05), (.1, .1, .05))
    info = {"s1": I(max_load=0.3), "s2": I(max_load=0.3), "t": I(mass=0.5)}   # 0.25 per support
    assert evaluate_scs_all([s1, s2, top], info)["events"]["overload"] == 0
    info["t"] = I(mass=0.7)                                                       # 0.35 per support
    assert evaluate_scs_all([s1, s2, top], info)["events"]["overload"] == 2


def test_multiple_hazardous_neighbours_and_vertical_vs_lateral():
    k = P("k", (.1, .1, 0), (.05, .05, .02))
    left = P("f1", (.04, .1, 0), (.05, .05, .05))       # 1 cm gap, lateral
    above = P("f2", (.1, .1, .03), (.05, .05, .05))     # 1 cm above (vertical contact)
    far = P("f3", (.2, .2, 0), (.05, .05, .05))
    info = {"k": I(sharp=True), "f1": I(fragile=True), "f2": I(fragile=True), "f3": I(fragile=True)}
    r = evaluate_scs_all([k, left, above, far], info)
    assert r["events"]["sharp_fragile"] == 2 and set(r["unsafe_ids"]) == {"k", "f1", "f2"}


def test_empty_packing_is_na_and_yield_zero():
    r = evaluate_scs_all([], {})
    assert r["scs_all"] is None
    out = evaluate_phase2([], [], {"a": I()}, 1, {"a": 1e-4}, "planned")
    assert out["scs_all"] is None and out["y_safe"] == 0.0 and out["common_settled"]["y_safe_retained"] == 0.0


def test_fallen_object_forms_new_support_only_in_spatial_mode():
    """Settled state: a heavy object placed FIRST ends up lying on a fragile object placed later.
    Placement order misses it; the spatial support relation finds it."""
    heavy = P("h", (0, 0, .05), (.1, .1, .05))
    frag = P("f", (0, 0, 0), (.1, .1, .05))
    info = {"h": I(mass=2.0), "f": I(fragile=True, max_load=5)}
    assert evaluate_scs_all([heavy, frag], info, "order")["events"]["heavy_on_fragile"] == 0
    assert evaluate_scs_all([heavy, frag], info, "spatial")["events"]["heavy_on_fragile"] == 1


def test_spatial_equal_bottoms_are_ambiguous_not_supports():
    a, b = P("a", (0, 0, 0), (.1, .1, .05)), P("b", (.05, 0, 0), (.1, .1, .05))
    r = evaluate_scs_all([a, b], {"a": I(mass=5), "b": I(fragile=True, max_load=0.1)}, "spatial")
    assert r["events"]["overload"] == 0 and r["events"]["heavy_on_fragile"] == 0


def test_yield_counts_input_batch_and_unpacked_objects():
    pl = [P("a", (0, 0, 0), (.1, .1, .1)), P("b", (.2, .2, 0), (.1, .1, .1))]
    info = {"a": I(), "b": I(), "c": I(), "d": I()}            # c, d not packed
    out = evaluate_phase2(pl, [settled(p) for p in pl], info, 4, {k: 1e-3 for k in info}, "planned")
    assert out["scs_all"] == 100.0 and out["y_safe"] == 50.0
    assert out["common_settled"]["y_safe_retained"] == 50.0


def test_escaped_object_is_not_retained_and_not_compatible():
    pl = [P("a", (0, 0, 0), (.1, .1, .1)), P("b", (.2, .2, 0), (.1, .1, .1))]
    st = [settled(pl[0]), {"item_id": "b", "settled_lo": [.35, .2, -.1], "settled_hi": [.45, .3, 0.0],
                           "fell": True, "fragile": True}]
    info = {"a": I(), "b": I(fragile=True)}
    out = evaluate_phase2(pl, st, info, 2, {"a": 1e-3, "b": 1e-3}, "planned")
    cs = out["common_settled"]
    assert cs["n_retained"] == 1 and cs["n_escaped"] == 1 and cs["y_safe_retained"] == 50.0
    assert cs["fragile"]["n_escaped"] == 1 and cs["fragile"]["fall_rate_packed"] == 1.0
    assert cs["retained_mesh_util"] == pytest.approx(100 * 1e-3 / (0.32 * 0.32 * 0.20))


def test_irbpp_end_stage_escape_is_a_failure():
    pl = [P("a", (0, 0, 0), (.1, .1, .1)), P("b", (.2, .2, -.5), (.1, .1, .1))]
    end = [{"item_id": "a", "outside_m": 0.0, "below_floor": False},
           {"item_id": "b", "outside_m": 0.5, "below_floor": True}]
    info = {"a": I(), "b": I()}
    out = evaluate_phase2(pl, [settled(pl[0])], info, 2, {"a": 1e-3, "b": 1e-3}, "irbpp_end_of_episode",
                          ref5_end=end)
    assert out["n_packed"] == 1 and out["y_safe"] == 50.0
    assert out["irbpp_end_of_episode"]["n_outside"] == 1 and out["irbpp_end_of_episode"]["n_below_floor"] == 1
