"""
Offline replay of archived LLM responses.

Every archived run record (results/benchmark/*.jsonl) stores, for each LLM candidate-selection
call, the exact prompt and the model's choice. ``ReplayClient`` mimics the subset of the
``google.genai`` client used by ``LLMSelector`` (``client.models.generate_content``) and answers
each prompt with the archived choice. A prompt that is not in the archive raises
``ReplayMismatch``. ``LLMSelector.choose`` treats any client exception as a failed call and
finally falls back to candidate A, so every mismatch is also counted in ``mismatches``; the
experiment runner marks such a run INVALID instead of silently continuing.

Property enrichment is not replayed through this client: the frozen property annotations
(data/annotations/llm_properties_cache.json) cover every object, so no enrichment call is made.
"""
import json
from collections import defaultdict, deque


class ReplayMismatch(RuntimeError):
    pass


class _Response:
    def __init__(self, text):
        self.text = text
        self.usage_metadata = None


class _Models:
    def __init__(self, owner):
        self._owner = owner

    def generate_content(self, model=None, contents=None, **_):
        return self._owner._answer(contents)


class ReplayClient:
    """Answers candidate-selection prompts from a list of archived decisions."""

    def __init__(self, decisions=None):
        self._by_prompt = defaultdict(deque)
        for d in decisions or []:
            self._by_prompt[d["prompt"]].append(d)
        self.n_archived = sum(len(v) for v in self._by_prompt.values())
        self.n_answered = 0
        self.mismatches = 0
        self.models = _Models(self)

    def _answer(self, prompt):
        queue = self._by_prompt.get(prompt)
        if not queue:
            self.mismatches += 1
            raise ReplayMismatch("prompt not found in the archived decisions "
                                 f"(answered {self.n_answered}/{self.n_archived}): {str(prompt)[:200]!r}")
        d = queue.popleft()
        self.n_answered += 1
        return _Response(json.dumps({"choice": d["choice"], "reason": d.get("reason", "")}))

    @property
    def n_unused(self):
        return sum(len(v) for v in self._by_prompt.values())


def load_archived_records(paths):
    """{(dataset, seed, config): record} from archived JSONL files (INVALID records skipped)."""
    out = {}
    for p in paths:
        with open(p) as f:
            for line in f:
                r = json.loads(line)
                if r.get("INVALID"):
                    continue
                out[(r["dataset"], r["seed"], r["config"])] = r
    return out
