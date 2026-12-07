from semantic_packing.packing import packer as up
from conftest import place


def _props(items):
    props = up.build_all_properties(items)
    for it in items:
        up.sync_tags_from_properties(it, props[it.id])
    return props


def _check(item, xyz, aabb, placements, props, container):
    ctx = up.get_5side_context(xyz, aabb, placements, props, container)
    return up.check_hard_rules(item, props[item.id], ctx, props)


def test_tag_derived_properties(make_item):
    glass = make_item("glass", (0.05, 0.05, 0.1), tags=["glass"])
    ball = make_item("ball", (0.05, 0.05, 0.05), tags=["spherical"])
    p = _props([glass, ball])
    assert p["glass"].fragility == 0.9 and p["glass"].max_load_kg == 0.3
    assert p["ball"].is_rollable and "rollable" in ball.tags
    assert "fragile" in glass.tags


def test_heavy_on_fragile_rejected(make_item, container):
    base = make_item("glass", (0.10, 0.10, 0.10), tags=["fragile"])
    heavy = make_item("can", (0.08, 0.08, 0.08), mass=1.5)
    props = _props([base, heavy])
    placed = [place("glass", (0, 0, 0), (0.10, 0.10, 0.10))]
    ok, reason = _check(heavy, (0, 0, 0.10), (0.08, 0.08, 0.08), placed, props, container)
    assert not ok and reason.startswith("HEAVY")
    ok, _ = _check(heavy, (0.15, 0.15, 0.0), (0.08, 0.08, 0.08), placed, props, container)
    assert ok


def test_sharp_next_to_fragile_rejected_both_directions(make_item, container):
    glass = make_item("glass", (0.10, 0.10, 0.10), tags=["fragile"])
    knife = make_item("knife", (0.05, 0.10, 0.02), mass=0.1, tags=["sharp"])
    props = _props([glass, knife])
    placed = [place("glass", (0, 0, 0), (0.10, 0.10, 0.10))]
    ok, reason = _check(knife, (0.105, 0.0, 0.0), (0.05, 0.10, 0.02), placed, props, container)
    assert not ok and reason.startswith("SHARP_FRAGILE")
    placed = [place("knife", (0.105, 0.0, 0.0), (0.05, 0.10, 0.02))]
    ok, reason = _check(glass, (0.0, 0.0, 0.0), (0.10, 0.10, 0.10), placed, props, container)
    assert not ok and reason.startswith("SHARP_ADJ")


def test_rollable_on_item_needs_lateral_support(make_item, container):
    box = make_item("box", (0.10, 0.10, 0.05), mass=0.3)
    ball = make_item("ball", (0.05, 0.05, 0.05), mass=0.1, tags=["spherical"])
    props = _props([box, ball])
    placed = [place("box", (0.10, 0.10, 0.0), (0.10, 0.10, 0.05))]
    ok, reason = _check(ball, (0.12, 0.12, 0.05), (0.05, 0.05, 0.05), placed, props, container)
    assert not ok and reason.startswith("ROLL")
    ok, _ = _check(ball, (0.0, 0.0, 0.0), (0.05, 0.05, 0.05), placed, props, container)   # floor + walls
    assert ok
