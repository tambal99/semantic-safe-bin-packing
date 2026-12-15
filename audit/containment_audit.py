"""Containment and interpenetration audit of archived (or new) placements on the
full transformed meshes.

Reference convention (verified per placement): the archived pose stores the rotation matrix R
and the minimum corner xyz of the rotated mesh (packer: mesh rotated, translated so that its
bounds' minimum is the origin, then placed at xyz; IR-BPP adapter: final simulated rotation
R_total applied to the same object mesh, xyz = minimum of the simulated mesh bounds).
Every vertex v of the object mesh is transformed as  v' = R v - min(R v) + xyz  and checked
against 0 <= x <= W, 0 <= y <= D, 0 <= z <= H with tolerance TOL (1 mm diagnostic).

Interpenetration: FCL triangle-mesh collision (python-fcl via trimesh.CollisionManager) on the
transformed meshes; for every colliding pair the penetration is estimated as the largest
distance to the other mesh's surface of the vertices of one mesh that lie inside the other
(ray-parity containment; only evaluated when the containing mesh is watertight, otherwise the
pair is reported as 'surface intersection, depth not estimated'). Boundary contact (depth below
TOL) is permitted.

Stage: L0-L4 placements are PLANNED placements; REF5* placements are the poses of the objects
at the END of IR-BPP's in-loop simulation (post-dynamics, after all later objects were added).

Usage: containment_audit.py <records.jsonl> <mesh_map.json> <out_prefix> [n_workers]
Writes <out_prefix>.csv (one row per violation) and <out_prefix>_summary.json.
"""
import csv
import os
import json
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import trimesh

W, D, H = 0.32, 0.32, 0.20
TOL = 1e-3
MESH_MAP = {}
_CACHE = {}


def mesh_of(key):
    if key not in _CACHE:
        m = trimesh.load(MESH_MAP[key], force="mesh", process=False)
        m.apply_translation(-m.bounds[0])
        _CACHE[key] = m
        if len(_CACHE) > 400:
            _CACHE.pop(next(iter(_CACHE)))
    return _CACHE[key]


def transformed(key, R, xyz):
    m = mesh_of(key)
    v = m.vertices @ np.asarray(R).T
    v = v - v.min(0) + np.asarray(xyz)
    return trimesh.Trimesh(v, m.faces, process=False), m.is_watertight


def audit_record(line):
    r = json.loads(line)
    ds, cfg = r["dataset"], r["config"]
    stage = "settled_end_of_episode(IR-BPP sim)" if cfg.startswith("REF5") else "planned"
    rows, meshes = [], {}
    conv_err = 0.0
    for p in r["placements"]:
        key = f"{ds}|{p['id']}"
        if key not in MESH_MAP or p.get("R") is None:
            rows.append({"kind": "missing_mesh_or_R", "item": p["id"]})
            continue
        tm, wt = transformed(key, p["R"], p["xyz"])
        meshes[p["id"]] = (tm, wt)
        lo, hi = tm.bounds
        conv_err = max(conv_err, float(np.abs((hi - lo) - np.asarray(p["aabb"])).max()))
        for ax, (a, b, lim) in enumerate(zip(lo, hi, (W, D, H))):
            name = "xyz"[ax]
            if a < -TOL:
                rows.append({"kind": "out_of_bounds", "item": p["id"], "axis": f"{name}<0",
                             "magnitude_m": round(float(-a), 5)})
            if b > lim + TOL:
                rows.append({"kind": "out_of_bounds", "item": p["id"], "axis": f"{name}>{lim}",
                             "magnitude_m": round(float(b - lim), 5)})
    # interpenetration
    cm = trimesh.collision.CollisionManager()
    for iid, (tm, _) in meshes.items():
        cm.add_object(iid, tm)
    hit, names = cm.in_collision_internal(return_names=True)
    n_pairs = 0
    for a, b in (names if hit else []):
        ta, wa = meshes[a]
        tb, wb = meshes[b]
        depth = None
        for (src, dst, wdst) in ((ta, tb, wb), (tb, ta, wa)):
            if not wdst:
                continue
            v = src.vertices
            if len(v) > 600:
                v = v[np.random.default_rng(0).choice(len(v), 600, replace=False)]
            inside = dst.contains(v)
            if inside.any():
                _, dist, _ = trimesh.proximity.closest_point(dst, v[inside])
                d = float(dist.max())
                depth = d if depth is None else max(depth, d)
            elif depth is None:
                depth = 0.0
        if depth is not None and depth <= TOL:
            continue                   # boundary contact / no vertex inside
        n_pairs += 1
        rows.append({"kind": "interpenetration", "item": f"{a}|{b}", "axis": "",
                     "magnitude_m": (round(depth, 5) if depth is not None else "")})
    for x in rows:
        x.update({"dataset": ds, "test": r.get("test", ""), "seed": r["seed"], "config": cfg, "stage": stage})
    return {"rows": rows, "key": (r.get("test", ""), ds, cfg), "n_placed": len(r["placements"]),
            "conv_err": conv_err}


def init(mesh_map_path):
    global MESH_MAP
    MESH_MAP = {k: os.path.expandvars(v) for k, v in json.loads(Path(mesh_map_path).read_text()).items()}


def main():
    rec_path, mm_path, out_prefix = sys.argv[1:4]
    nw = int(sys.argv[4]) if len(sys.argv) > 4 else 8
    lines = Path(rec_path).read_text().splitlines()
    with Pool(nw, initializer=init, initargs=(mm_path,)) as pool:
        results = pool.map(audit_record, lines, chunksize=4)
    rows = [x for res in results for x in res["rows"]]
    cols = ["test", "dataset", "seed", "config", "stage", "kind", "item", "axis", "magnitude_m"]
    with open(f"{out_prefix}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    summ = defaultdict(lambda: defaultdict(float))
    for res in results:
        s = summ["|".join(res["key"])]
        s["episodes"] += 1; s["placed_objects"] += res["n_placed"]
        s["max_convention_error_m"] = max(s["max_convention_error_m"], res["conv_err"])
        oob_items = {(x["item"]) for x in res["rows"] if x["kind"] == "out_of_bounds"}
        s["objects_out_of_bounds"] += len(oob_items)
        s["episodes_with_out_of_bounds"] += bool(oob_items)
        pen = [x for x in res["rows"] if x["kind"] == "interpenetration"]
        s["interpenetrating_pairs"] += len(pen)
        s["pairs_depth_gt_5mm"] += sum(1 for x in pen if x["magnitude_m"] != "" and x["magnitude_m"] > 0.005)
        s["pairs_depth_gt_10mm"] += sum(1 for x in pen if x["magnitude_m"] != "" and x["magnitude_m"] > 0.010)
        s["pairs_depth_not_estimated"] += sum(1 for x in pen if x["magnitude_m"] == "")
        oob = [x["magnitude_m"] for x in res["rows"] if x["kind"] == "out_of_bounds"]
        s["max_out_of_bounds_m"] = max([s["max_out_of_bounds_m"]] + oob)
    Path(f"{out_prefix}_summary.json").write_text(json.dumps({k: dict(v) for k, v in sorted(summ.items())}, indent=1))
    print(json.dumps({k: dict(v) for k, v in sorted(summ.items())}, indent=1))


if __name__ == "__main__":
    main()
