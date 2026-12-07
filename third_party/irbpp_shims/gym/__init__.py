"""Minimal gym stub so IR-BPP's tools.py imports under Python 3.11 / numpy 2.
Only gym.envs.registration.register is touched by tools.py at import time;
the revision adapter never instantiates IR-BPP's gym environment."""
class Env:  # placeholder base
    pass
def make(*a, **k):
    raise RuntimeError("gym stub: environments are not available in the revision adapter")
from . import envs  # noqa
