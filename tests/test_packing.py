import copy
import json

from semantic_packing.packing import packer as up
from semantic_packing.llm.replay import ReplayClient, ReplayMismatch
from semantic_packing.evaluation import extended as mx

import pytest


@pytest.fixture(autouse=True)
def _no_property_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(up.LLMSelector, "CACHE_FILE", str(tmp_path / "props.json"))


def _items(make_item):
    return [make_item("glass", (0.10, 0.10, 0.10), mass=0.3, tags=["fragile"]),
            make_item("can", (0.08, 0.08, 0.12), mass=1.5, tags=["metal"]),
            make_item("knife", (0.20, 0.03, 0.02), mass=0.1, tags=["sharp"]),
            make_item("ball", (0.06, 0.06, 0.06), mass=0.1, tags=["spherical"]),
            make_item("huge", (0.40, 0.35, 0.05), mass=0.5)]           # does not fit (Eq. 9)


@pytest.mark.parametrize("method", ["DBLF", "FIRSTFIT", "HM"])
@pytest.mark.parametrize("level", [0, 1])
def test_end_to_end_deterministic(make_item, container, method, level):
    items = _items(make_item)
    res = up.UnifiedPacker(method, level, None).pack_items(copy.deepcopy(items), container)
    ids = [p.item_id for p in res.placements]
    assert "huge" not in ids and len(ids) == 4
    for p in res.placements:
        assert p.pose.x + p.aabb_rotated[0] <= container.size[0] + 1e-9
        assert p.pose.y + p.aabb_rotated[1] <= container.size[1] + 1e-9
        assert p.pose.z + p.aabb_rotated[2] <= container.size[2] + 1e-9
    res2 = up.UnifiedPacker(method, level, None).pack_items(copy.deepcopy(items), container)
    assert [(p.item_id, p.pose.x, p.pose.y, p.pose.z, p.rotation_idx) for p in res.placements] == \
           [(p.item_id, p.pose.x, p.pose.y, p.pose.z, p.rotation_idx) for p in res2.placements]


def test_replay_client_answers_archived_prompt_and_rejects_unknown():
    c = ReplayClient([{"prompt": "P", "choice": "B", "reason": "r"}])
    assert json.loads(c.models.generate_content(model="m", contents="P").text)["choice"] == "B"
    with pytest.raises(ReplayMismatch):
        c.models.generate_content(model="m", contents="P")
    assert c.mismatches == 1


def test_llm_choice_parsing_and_replayed_selection(make_item, container):
    items = _items(make_item)
    # frozen property annotations for all items, so that no enrichment request is made
    json.dump({it.id: {"id": it.id, "fragility": 0.9 if "fragile" in it.tags else 0.1,
                       "max_load_kg": 0.3 if "fragile" in it.tags else 10.0, "material": "plastic"}
               for it in items}, open(up.LLMSelector.CACHE_FILE, "w"))
    # Record the prompts of an L3 run with a client that always answers "B" ...
    class AlwaysB:
        def __init__(self):
            self.prompts = []
            self.models = self

        def generate_content(self, model=None, contents=None):
            self.prompts.append(contents)
            return type("R", (), {"text": '```json\n{"choice": "B", "reason": "test"}\n```', "usage_metadata": None})()
    rec = AlwaysB()
    p1 = up.UnifiedPacker("DBLF", 3, {"client": rec, "model": "m"})
    r1 = p1.pack_items(copy.deepcopy(items), container)
    decisions = p1.get_llm_decisions()
    assert decisions and all(d["choice"] == "B" for d in decisions) and len(decisions) == len(rec.prompts)
    # ... then replay them offline: identical placements, no unused or unknown prompts
    rc = ReplayClient(decisions)
    p2 = up.UnifiedPacker("DBLF", 3, {"client": rc, "model": "m"})
    r2 = p2.pack_items(copy.deepcopy(items), container)
    assert rc.mismatches == 0 and rc.n_unused == 0
    assert [(p.item_id, p.pose.x, p.pose.y, p.pose.z) for p in r1.placements] == \
           [(p.item_id, p.pose.x, p.pose.y, p.pose.z) for p in r2.placements]


def test_stability_smoke(make_item, container):
    items = _items(make_item)[:2]
    res = up.UnifiedPacker("DBLF", 0, None).pack_items(copy.deepcopy(items), container)
    st = mx.evaluate_stability_detailed(res, container, items)
    assert st["n"] == 2 and 0.0 <= st["stab"] <= 100.0
