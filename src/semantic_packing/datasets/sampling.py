"""
Stress-test sampling (manuscript Section 5.1): biased sampling that guarantees hazardous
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
