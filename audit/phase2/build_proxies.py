"""Builds (and caches) the solid proxy of every final mesh in mesh_map.json; writes
results/phase2/solid_proxies.csv (one row per object: proxy statistics and build time)."""
import csv, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing.geometry import solid
from semantic_packing.geometry.mesh import TwoLevelGeometry
MM = {k: __import__("os").path.expandvars(v) for k, v in json.load(open(REPO / "results/phase01/mesh_map.json")).items()}  # paths use $SEMPACK_DATA / $SEMPACK_CACHE
out = REPO / "results/phase2/solid_proxies.csv"; out.parent.mkdir(parents=True, exist_ok=True)
rows = []
for k in sorted(MM, key=lambda k: Path(MM[k]).stat().st_size):
    t = time.time()
    m = TwoLevelGeometry(MM[k]).mesh
    p = solid.proxy_for(MM[k], m)
    rows.append({"key": k, "build_or_load_s": round(time.time() - t, 2), "shape": "x".join(map(str, p.shape)),
                 "extent_cm": " x ".join(f"{e*100:.1f}" for e in p.extent), "bodies": len(m.split(only_watertight=False)),
                 **{x: v for x, v in p.meta.items() if x != "bodies"}})
    print(len(rows), k, rows[-1]["build_or_load_s"], p.meta["shell_only"], flush=True)
    solid._MEM.clear()
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("done", len(rows))
