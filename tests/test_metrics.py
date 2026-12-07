from types import SimpleNamespace

import pytest

from semantic_packing.evaluation import metrics as pm
from semantic_packing.evaluation import extended as mx
from conftest import place


def _res(placements):
    return SimpleNamespace(placements=placements)


def test_violations_load_and_fragile_support(make_item):
    glass = make_item("glass", (0.10, 0.10, 0.10), tags=["fragile"])
    can = make_item("can", (0.08, 0.08, 0.08), mass=1.5)
    res = _res([place("glass", (0, 0, 0), (0.10, 0.10, 0.10)), place("can", (0, 0, 0.10), (0.08, 0.08, 0.08))])
    n, msgs = pm.evaluate_violations(res, [glass, can], None)
    # 1.5 kg > 0.3 kg capacity (overload) and > 0.2 kg on a fragile support: two events
    assert n == 2
    vb = mx.violation_breakdown(res, [glass, can])
    assert vb["viol_overload"] == 1 and vb["viol_fragile_support"] == 1


def test_no_violation_when_separated(make_item):
    glass = make_item("glass", (0.10, 0.10, 0.10), tags=["fragile"])
    can = make_item("can", (0.08, 0.08, 0.08), mass=1.5)
    res = _res([place("glass", (0, 0, 0), (0.10, 0.10, 0.10)), place("can", (0.2, 0.2, 0), (0.08, 0.08, 0.08))])
    assert pm.evaluate_violations(res, [glass, can], None)[0] == 0
    assert pm.evaluate_6side_semantic_score(res, [glass, can]) == 100.0


def test_scs_and_neighbor_pairs(make_item):
    glass = make_item("glass", (0.10, 0.10, 0.10), tags=["fragile"])
    knife = make_item("knife", (0.05, 0.10, 0.02), mass=0.1, tags=["sharp"])
    box = make_item("box", (0.05, 0.05, 0.05), mass=0.2)
    res = _res([place("glass", (0, 0, 0), (0.10, 0.10, 0.10)),
                place("knife", (0.12, 0, 0), (0.05, 0.10, 0.02)),       # 2 cm gap < 3 cm
                place("box", (0.25, 0.25, 0), (0.05, 0.05, 0.05))])
    assert pm.evaluate_neighbor_violations(res, [glass, knife, box]) == 1
    assert pm.evaluate_6side_semantic_score(res, [glass, knife, box]) == pytest.approx(100.0 / 3)


def test_utilization(make_item, container):
    a = make_item("a", (0.16, 0.16, 0.10))
    res = _res([place("a", (0, 0, 0), (0.16, 0.16, 0.10))])
    assert mx.utilization(res, [a], container) == pytest.approx(0.125)
    assert mx.utilization_mesh(res, [a], container) == pytest.approx(0.125)
