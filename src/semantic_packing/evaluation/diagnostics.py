"""
Per-object candidate diagnostics (Task B), enabled with SEMPACK_DIAG=1.

One record per processed object: admissible orientations and empty-container fit, geometric
candidates, hard-rule rejections (every triggered rule, overlaps allowed), shortlist before /
after de-duplication with the features shown to the selector, the trigger decision, the
selected candidate, the shadow deterministic choice on the same shortlist and the outcome.
Rejected candidate identities are summarised by rule and rule combination (the full list is
thousands of candidates per object); shortlisted candidates are stored individually.
Diagnostics never influence a decision.
"""
import os
from collections import Counter

ENABLED = os.getenv("SEMPACK_DIAG", "0") == "1"


class Diagnostics:
    def __init__(self):
        self.steps = []
        self.cur = None

    def reset(self):
        self.steps, self.cur = [], None

    def begin(self, **kw):
        if not ENABLED:
            return
        self.cur = dict(kw)
        self.steps.append(self.cur)

    def set(self, **kw):
        if ENABLED and self.cur is not None:
            self.cur.update(kw)


DIAG = Diagnostics()


def summarise_rule_scan(results):
    """results: list of (candidate_key, [rule codes]) for every geometric candidate."""
    by_rule, by_combo = Counter(), Counter()
    n_safe = 0
    for _, rules in results:
        if not rules:
            n_safe += 1
            continue
        by_combo["+".join(rules)] += 1
        for r in rules:
            by_rule[r] += 1
    return {"n_geom": len(results), "n_safe": n_safe, "n_rejected": len(results) - n_safe,
            "rejected_by_rule": dict(by_rule), "rejected_by_combination": dict(by_combo)}
