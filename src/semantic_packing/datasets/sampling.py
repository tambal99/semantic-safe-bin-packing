"""
Stress-test sampling (manuscript Section 5.2): biased sampling that guarantees hazardous
object combinations (fragile, heavy, rollable and sharp objects) in every batch.
"""
import random
from typing import List

from ..schemas import Item


def biased_sample(items_pool: List[Item], num_items: int,
                  n_fragile: int = 4, n_heavy: float = 0.3,
                  n_heavy_count: int = 3, n_rollable: int = 2,
                  n_sharp: int = 2) -> List[Item]:
    """
    Sample items with guaranteed dangerous combinations to stress-test safety.
    Forces at least n_fragile fragile + n_heavy_count heavy + n_rollable rollable
    + n_sharp sharp items.
    """
    fragile  = [it for it in items_pool if any('fragile' in t.lower() for t in it.tags)]
    heavy    = [it for it in items_pool if it.mass_kg >= n_heavy
                and not any('fragile' in t.lower() for t in it.tags)]
    rollable = [it for it in items_pool if any(t.lower() in ('rollable', 'spherical')
                                               for t in it.tags)]
    sharp    = [it for it in items_pool if any('sharp' in t.lower() for t in it.tags)]
    rest     = [it for it in items_pool
                if it not in fragile + heavy + rollable + sharp]

    picked = set()
    batch = []

    def add_from(pool, count):
        shuffled = pool.copy()
        random.shuffle(shuffled)
        added = 0
        for it in shuffled:
            if it.id not in picked and added < count:
                batch.append(it)
                picked.add(it.id)
                added += 1

    add_from(fragile,  min(n_fragile,     len(fragile)))
    add_from(heavy,    min(n_heavy_count, len(heavy)))
    add_from(rollable, min(n_rollable,    len(rollable)))
    add_from(sharp,    min(n_sharp,       len(sharp)))
    add_from(rest + fragile + heavy + rollable + sharp, num_items - len(batch))

    random.shuffle(batch)
    result = batch[:num_items]
    n_frag = sum(1 for it in result if any('fragile' in t.lower() for t in it.tags))
    n_roll = sum(1 for it in result if any(t.lower() in ('rollable', 'spherical') for t in it.tags))
    n_shp  = sum(1 for it in result if any('sharp' in t.lower() for t in it.tags))
    print(f"  [biased_sample] {len(result)} items: {n_frag} fragile, {n_roll} rollable, {n_shp} sharp")
    return result


# Hard stress variant (protocol v2, SEMPACK_STRESS=hard): larger hazard quotas, and "heavy"
# means the heaviest non-fragile objects of the pool (mass > 1 kg, the SCS heavy threshold; if
# the pool has fewer than HARD_MIN_HEAVY such objects, its HARD_MIN_HEAVY heaviest non-fragile
# objects). Quotas are capped by availability.
HARD_QUOTAS = {"fragile": 8, "sharp": 6, "rollable": 4, "heavy": 4}
HARD_MIN_HEAVY = 10


def biased_sample_hard(items_pool: List[Item], num_items: int) -> List[Item]:
    is_frag = lambda it: any('fragile' in t.lower() for t in it.tags)
    fragile = [it for it in items_pool if is_frag(it)]
    nonfrag = sorted([it for it in items_pool if not is_frag(it)], key=lambda it: -it.mass_kg)
    heavy = [it for it in nonfrag if it.mass_kg > 1.0]
    if len(heavy) < HARD_MIN_HEAVY:
        heavy = nonfrag[:HARD_MIN_HEAVY]
    rollable = [it for it in items_pool if any(t.lower() in ('rollable', 'spherical') for t in it.tags)]
    sharp = [it for it in items_pool if any('sharp' in t.lower() for t in it.tags)]
    picked, batch = set(), []

    def add_from(pool, count):
        shuffled = pool.copy()
        random.shuffle(shuffled)
        added = 0
        for it in shuffled:
            if it.id not in picked and added < count:
                batch.append(it)
                picked.add(it.id)
                added += 1

    add_from(sharp, HARD_QUOTAS["sharp"])
    add_from(fragile, HARD_QUOTAS["fragile"])
    add_from(heavy, HARD_QUOTAS["heavy"])
    add_from(rollable, HARD_QUOTAS["rollable"])
    add_from(list(items_pool), num_items - len(batch))
    random.shuffle(batch)
    result = batch[:num_items]
    print(f"  [biased_sample_hard] {len(result)} items: "
          f"{sum(map(is_frag, result))} fragile, "
          f"{sum(1 for it in result if any('sharp' in t.lower() for t in it.tags))} sharp")
    return result
