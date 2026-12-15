"""Precomputes the cached V-HACD decompositions used by the common final evaluation (vhacd mode)."""
import json, sys, time
from multiprocessing import Pool
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

def one(path):
    import pybullet as p
    from semantic_packing.evaluation.extended import _vhacd_parts
    from semantic_packing.geometry.mesh import TwoLevelGeometry
    cid = p.connect(p.DIRECT)
    t = time.time()
    m = TwoLevelGeometry(path).mesh.copy(); m.apply_translation(-(m.bounds[0] + m.bounds[1]) / 2)
    _, parts = _vhacd_parts(path, m)
    p.disconnect(cid)
    return path, len(parts), round(time.time() - t, 1)

if __name__ == "__main__":
    MM = {k: __import__("os").path.expandvars(v) for k, v in json.load(open(REPO / "results/phase01/mesh_map.json")).items()}  # paths use $SEMPACK_DATA / $SEMPACK_CACHE
    paths = sorted(set(MM.values()), key=lambda q: Path(q).stat().st_size)
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool:
        for i, (pth, n, t) in enumerate(pool.imap_unordered(one, paths)):
            print(i + 1, len(paths), Path(pth).name, n, t, flush=True)
    print("done")
