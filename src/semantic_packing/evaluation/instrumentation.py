"""
Runtime instrumentation (per-object timing, LLM calls, tokens) used for the runtime analysis
of the revised manuscript.

The packer is not modified. Instead, selected functions/methods of
``semantic_packing.packing.packer`` are wrapped by ``install()``:

  geometry : HeightmapSpace.get_valid_positions, HeightmapSpace.score_all
  rules    : get_5side_context, check_hard_rules (module-level, looked up at call time)
  llm      : LLMSelector.choose (total incl. retries/sleeps), and the raw
             client.models.generate_content call (API latency + usage_metadata)
  wait     : _RateLimiter.wait (client-side rate limiting)
  object   : UnifiedPacker._pack_single (wall time of one placement decision)

Everything is accumulated into a per-object record; calls made outside a
placement (the per-instance property-enrichment call) go to the instance bucket.
"""
import time
from contextlib import contextmanager

from ..packing import packer as up


class Recorder:
    def __init__(self):
        self.reset_instance()

    def reset_instance(self):
        self.objects = []          # list of per-object dicts
        self.instance = self._bucket()
        self.cur = None

    @staticmethod
    def _bucket():
        return dict(geo_s=0.0, rules_s=0.0, llm_total_s=0.0, llm_api_s=0.0,
                    llm_wait_s=0.0, physics_s=0.0, net_s=0.0, sem_s=0.0, llm_calls=0,
                    tok_in=0, tok_out=0, tok_thought=0, tok_total=0)

    def bucket(self):
        return self.cur if self.cur is not None else self.instance

    @contextmanager
    def obj(self, item_id):
        self.cur = self._bucket()
        self.cur["item_id"] = item_id
        t0 = time.perf_counter()
        try:
            yield self.cur
        finally:
            self.cur["total_s"] = time.perf_counter() - t0
            self.objects.append(self.cur)
            self.cur = None

    def add(self, key, dt):
        self.bucket()[key] += dt

    def summary(self):
        return {"objects": self.objects, "instance": self.instance}


REC = Recorder()
ERRORS = []   # first raw API error messages (for quota diagnosis)


def _timed(key, fn):
    def wrapper(*a, **k):
        t0 = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            REC.add(key, time.perf_counter() - t0)
    wrapper.__wrapped__ = fn
    return wrapper


_installed = False


def install():
    """Install wrappers (idempotent)."""
    global _installed
    if _installed:
        return
    _installed = True

    HS = up.HeightmapSpace
    HS.get_valid_positions = _timed("geo_s", HS.get_valid_positions)
    HS.score_all = _timed("geo_s", HS.score_all)

    up.get_5side_context = _timed("rules_s", up.get_5side_context)
    up.check_hard_rules = _timed("rules_s", up.check_hard_rules)

    up._RateLimiter.wait = _timed("llm_wait_s", up._RateLimiter.wait)

    orig_choose = up.LLMSelector.choose
    up.LLMSelector.choose = _timed("llm_total_s", orig_choose)

    orig_enrich = up.LLMSelector.enrich_properties
    up.LLMSelector.enrich_properties = _timed("llm_total_s", orig_enrich)

    orig_init = up.LLMSelector.__init__

    def init_wrapper(self, *a, **k):
        orig_init(self, *a, **k)
        if self.client is not None:
            models = self.client.models
            raw = models.generate_content

            def gen(*ga, **gk):
                t0 = time.perf_counter()
                try:
                    resp = raw(*ga, **gk)
                except Exception as e:
                    b = REC.bucket()
                    b["llm_errors"] = b.get("llm_errors", 0) + 1
                    b["llm_api_s"] += time.perf_counter() - t0
                    msg = str(e)
                    if len(ERRORS) < 50:
                        ERRORS.append(msg[:1500])
                    print(f"    [instrument] LLM error: {msg[:300]}", flush=True)
                    raise
                b = REC.bucket()
                b["llm_api_s"] += time.perf_counter() - t0
                b["llm_calls"] += 1
                um = getattr(resp, "usage_metadata", None)
                if um is not None:
                    b["tok_in"] += int(getattr(um, "prompt_token_count", 0) or 0)
                    b["tok_out"] += int(getattr(um, "candidates_token_count", 0) or 0)
                    b["tok_thought"] += int(getattr(um, "thoughts_token_count", 0) or 0)
                    b["tok_total"] += int(getattr(um, "total_token_count", 0) or 0)
                return resp
            try:
                models.generate_content = gen
            except Exception:
                pass
    up.LLMSelector.__init__ = init_wrapper

    orig_single = up.UnifiedPacker._pack_single

    def single_wrapper(self, item, *a, **k):
        with REC.obj(item.id):
            return orig_single(self, item, *a, **k)
    up.UnifiedPacker._pack_single = single_wrapper
