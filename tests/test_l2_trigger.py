"""Contextual L2 trigger boundary (Eqs. 19-21): gap <= 0.05 AND distance >= 0.05 m."""
from semantic_packing.packing.packer import l2_trigger


def test_boundary_triggers():
    assert l2_trigger(0.05, 0.05)
    assert l2_trigger(abs(0.15 - 0.10), 0.05)       # floating-point 0.05
    assert l2_trigger(0.0, 0.30)


def test_no_trigger():
    assert not l2_trigger(0.06, 0.05)
    assert not l2_trigger(0.05, 0.04)
    assert not l2_trigger(0.06, 0.04)
