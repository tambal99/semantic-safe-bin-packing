"""Solid-geometry proxies and inside tests for collision validation (protocol v2.2, Phase 2).

Why not ray parity: `trimesh.Trimesh.contains` counts ray crossings. Many dataset meshes consist
of several overlapping closed bodies (e.g. Kitchen cup_0018: 26 bodies) or are open
(YCB 95/98, OPA 328/342 meshes are not watertight). Ray parity then labels points inside a
cup's empty cavity as "inside the cup" (phase-1 audit: a 2.8 cm "penetration" that is in fact a
mushroom lying in the cavity, 0.57 mm contact with the cup floor).

Inside test used here: the generalized winding number (GWN, Jacobson et al., SIGGRAPH 2013),
w(p) = sum over triangles of the signed solid angle / 4 pi. For a closed, consistently oriented
surface w = 1 inside and 0 outside; overlapping bodies give w >= 1 (still "inside"); small holes
change w only near the hole. A point is solid if w > 0.5.

SolidProxy: occupancy grid of an object in its own frame (minimum corner at the origin), voxel
pitch PITCH, voxel centres symmetric about the box centre (so 90-degree rotations map centres
onto centres exactly). occupied = shell (voxels containing surface samples) OR interior, where the
interior is the set of voxels enclosed by the shell when the shell is closed at voxel resolution
(flood fill; equivalent to GWN > 0.5 for a closed surface), and GWN at the voxel centre > 0.5 when
the shell leaks (open meshes / holes larger than one voxel). The surface shell guarantees that thin parts (knife blades, < 1 voxel thick) are not
lost; it inflates the solid by at most one voxel, which the depth estimate removes (below).
depth_vox: Euclidean distance transform inside the occupied set (1 = boundary voxel).

Penetration-depth estimate of a pair: (max over voxels occupied by both of max(depth_A, depth_B) - 1)
* PITCH, i.e. how deep material of one object lies inside the other. Two touching surfaces give 0. The estimate is validated against the exact sample-based GWN depth
(audit/phase2/validate_proxy.py) before the planning tolerance is fixed.
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage

PITCH = 0.002                    # 2 mm voxels
GWN_MAX_FACES = 200_000          # meshes above this are decimated for the GWN field only
MESH_FIX = os.getenv("SEMPACK_MESH_FIX", "") == "1"
PROXY_VERSION = "solid_v2_meshfix" if MESH_FIX else "solid_v2"
CP_CHUNK = 128           # points per closest_point call: trimesh allocates ~3 MB per point on 160k-face meshes


# ─────────────────────────── generalized winding number
def _gwn_numpy(tri: np.ndarray, pts: np.ndarray, chunk: int = 2048) -> np.ndarray:
    out = np.zeros(len(pts))
    for s in range(0, len(pts), chunk):
        p = pts[s:s + chunk]
        a = tri[None, :, 0] - p[:, None]; b = tri[None, :, 1] - p[:, None]; c = tri[None, :, 2] - p[:, None]
        la, lb, lc = (np.linalg.norm(x, axis=2) for x in (a, b, c))
        det = np.einsum("ijk,ijk->ij", a, np.cross(b, c))
        den = (la * lb * lc + np.einsum("ijk,ijk->ij", a, b) * lc + np.einsum("ijk,ijk->ij", b, c) * la
               + np.einsum("ijk,ijk->ij", c, a) * lb)
        out[s:s + chunk] = (2 * np.arctan2(det, den)).sum(1) / (4 * np.pi)
    return out


def gwn(mesh: trimesh.Trimesh, pts: np.ndarray, device: str | None = None) -> np.ndarray:
    """Generalized winding number of `pts` (N,3) w.r.t. the triangle soup of `mesh`."""
    pts = np.asarray(pts, dtype=np.float64)
    if len(pts) == 0:
        return np.zeros(0)
    tri = np.asarray(mesh.triangles, dtype=np.float64)
    try:
        import torch
        dev = device or ("cuda" if torch.cuda.is_available() else None)
    except ImportError:
        dev = None
    if dev is None:
        return _gwn_numpy(tri, pts)
    import torch
    try:
        return _gwn_torch(tri, pts, dev)
    except torch.OutOfMemoryError:            # shared GPU: release the cache, fall back to CPU
        torch.cuda.empty_cache()
        return _gwn_numpy(tri, pts)
    finally:
        if dev == "cuda":
            torch.cuda.empty_cache()


def _gwn_torch(tri, pts, dev):
    import torch
    T = torch.as_tensor(tri, device=dev, dtype=torch.float64)
    P = torch.as_tensor(pts, device=dev, dtype=torch.float64)
    out = torch.zeros(len(P), device=dev, dtype=torch.float64)
    fchunk = 65536
    pchunk = max(1, int(2e7 // min(len(T), fchunk)))
    for fs in range(0, len(T), fchunk):
        Tf = T[fs:fs + fchunk]
        for ps in range(0, len(P), pchunk):
            p = P[ps:ps + pchunk, None, :]
            a, b, c = Tf[None, :, 0] - p, Tf[None, :, 1] - p, Tf[None, :, 2] - p
            la, lb, lc = a.norm(dim=2), b.norm(dim=2), c.norm(dim=2)
            det = (a * torch.cross(b, c, dim=2)).sum(2)
            den = la * lb * lc + (a * b).sum(2) * lc + (b * c).sum(2) * la + (c * a).sum(2) * lb
            out[ps:ps + pchunk] += (2 * torch.atan2(det, den)).sum(1)
    return (out / (4 * np.pi)).cpu().numpy()


# ─────────────────────────── proxy
class SolidProxy:
    def __init__(self, occ: np.ndarray, extent: np.ndarray, pitch: float = PITCH, meta: dict | None = None):
        self.occ = occ.astype(bool)
        self.extent = np.asarray(extent, dtype=float)
        self.pitch = pitch
        self.shape = np.array(self.occ.shape)
        # voxel centres: -offset + (i + 0.5) * pitch, symmetric about extent / 2
        self.offset = (self.shape * pitch - self.extent) / 2.0
        self.depth = ndimage.distance_transform_edt(np.pad(self.occ, 1))[1:-1, 1:-1, 1:-1].astype(np.float32)
        self.meta = meta or {}

    # 90-degree rotation (Rotations24 matrix with entries in {-1, 0, 1})
    def rotated(self, R) -> "SolidProxy":
        R = np.rint(np.asarray(R)).astype(int)
        perm = [int(np.nonzero(R[k])[0][0]) for k in range(3)]
        occ = np.transpose(self.occ, perm)
        for k in range(3):
            if R[k, perm[k]] < 0:
                occ = np.flip(occ, axis=k)
        return SolidProxy(np.ascontiguousarray(occ), self.extent[perm], self.pitch, self.meta)

    def centres_world(self, xyz, mask=None):
        idx = np.argwhere(self.occ if mask is None else (self.occ & mask))
        return idx, np.asarray(xyz) - self.offset + (idx + 0.5) * self.pitch


def build_proxy(mesh: trimesh.Trimesh, pitch: float = PITCH) -> SolidProxy:
    m = mesh.copy()
    m.apply_translation(-m.bounds[0])
    ext = m.extents.astype(float)
    shape = np.maximum(1, np.ceil(ext / pitch - 1e-9).astype(int))
    offset = (shape * pitch - ext) / 2.0
    ii = np.stack(np.meshgrid(*[np.arange(n) for n in shape], indexing="ij"), -1).reshape(-1, 3)
    centres = -offset + (ii + 0.5) * pitch
    # surface shell
    n = int(min(5_000_000, max(20_000, m.area / (pitch / 3) ** 2)))
    pts = np.vstack([m.vertices, trimesh.sample.sample_surface(m, n, seed=0)[0]])
    vi = np.clip(np.floor((pts + offset) / pitch).astype(int), 0, shape - 1)
    shell = np.zeros(shape, bool); shell[tuple(vi.T)] = True
    # interior: (1) the shell is closed at voxel resolution -> enclosed voxels (flood fill from the
    # outside); identical to GWN > 0.5 for closed surfaces and much faster. (2) otherwise the shell
    # leaks (open mesh, holes > 1 voxel) -> GWN at the voxel centres decides.
    filled = ndimage.binary_fill_holes(shell)
    interior_fill = int(filled.sum() - shell.sum())
    decimated, ambiguous = False, None
    if interior_fill > 0.05 * shell.sum() or min(shape) <= 2:
        occ, method = filled, "fill_closed_shell"
    else:
        gm = m
        if len(m.faces) > GWN_MAX_FACES:
            gm, decimated = _decimate(m, GWN_MAX_FACES), True
        w = gwn(gm, centres)
        ambiguous = float(np.mean((w > 0.2) & (w < 0.8)))
        occ, method = (w > 0.5).reshape(shape) | shell, "gwn"
    gwn_solid = int(occ.sum() - shell.sum()) if method == "gwn" else interior_fill
    meta = {"faces": int(len(m.faces)), "watertight": bool(m.is_watertight), "bodies": None,
            "interior_method": method, "gwn_decimated": decimated,
            "gwn_ambiguous_frac": None if ambiguous is None else round(ambiguous, 5),
            "gwn_solid_voxels": gwn_solid, "shell_voxels": int(shell.sum()), "occupied_voxels": int(occ.sum()),
            "proxy_volume_m3": float(occ.sum() * pitch ** 3),
            "mesh_volume_m3": float(abs(m.volume)) if m.is_watertight else None,
            # an open mesh whose GWN field encloses (almost) nothing is represented by its shell only
            "shell_only": bool(gwn_solid < 0.05 * shell.sum() and min(shape) > 2)}
    return SolidProxy(occ, ext, pitch, meta)


def reliable_solid(meta: dict) -> bool:
    """The solid interior is well defined: closed shell at voxel resolution, or an unambiguous GWN
    field (<= 1 % of voxel centres with 0.2 < w < 0.8) that encloses more than a shell."""
    if meta.get("interior_method") == "fill_closed_shell":
        return True
    return not meta["shell_only"] and (meta.get("gwn_ambiguous_frac") or 0) <= 0.01


DECIMATION_LOG: list = []
DECIM_TOL_M = 0.001              # SEMPACK_MESH_FIX: a decimation must keep the box within 1 mm


def _decimate(m: trimesh.Trimesh, target: int) -> trimesh.Trimesh:
    import open3d as o3d
    om = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(m.vertices), o3d.utility.Vector3iVector(m.faces))
    om = om.simplify_quadric_decimation(target)
    d = trimesh.Trimesh(np.asarray(om.vertices), np.asarray(om.triangles), process=False)
    if MESH_FIX:
        # reject a decimation that does not keep the object's box (Bleach_18bf5a07: a 57 x 18 x 22 mm
        # fragment of a 270 x 200 x 122 mm object); the full cleaned mesh is used instead
        dev = float(np.abs(d.bounds - m.bounds).max())
        ok = dev <= DECIM_TOL_M
        DECIMATION_LOG.append({"faces_in": int(len(m.faces)), "faces_out": int(len(d.faces)),
                               "bounds_dev_mm": round(dev * 1000, 3), "accepted": bool(ok)})
        if not ok:
            return m
    return d


def _cache_dir() -> Path:
    d = Path(os.getenv("SEMPACK_CACHE", "cache")) / PROXY_VERSION
    d.mkdir(parents=True, exist_ok=True)
    return d


def file_key(path: str) -> str:
    h = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
    return f"{h}_p{int(round(PITCH * 1e4))}"


_MEM: dict = {}


def proxy_for(mesh_path: str, mesh: trimesh.Trimesh | None = None) -> SolidProxy:
    """Cached proxy of the mesh file (built from the same loader the planner uses)."""
    if mesh_path in _MEM:
        return _MEM[mesh_path]
    f = _cache_dir() / (file_key(mesh_path) + ".npz")
    if f.exists():
        z = np.load(f, allow_pickle=True)
        p = SolidProxy(z["occ"], z["extent"], float(z["pitch"]), z["meta"].item())
    else:
        if mesh is None:
            from .mesh import TwoLevelGeometry
            mesh = TwoLevelGeometry(mesh_path).mesh
        p = build_proxy(mesh)
        np.savez_compressed(f, occ=p.occ, extent=p.extent, pitch=p.pitch, meta=np.array(p.meta, dtype=object))
    if len(_MEM) > 64:
        _MEM.pop(next(iter(_MEM)))
    _MEM[mesh_path] = p
    return p


# ─────────────────────────── pair test
def pair_depth(A: SolidProxy, xa, B: SolidProxy, xb) -> float:
    """Estimated penetration depth (m) of two placed (already rotated) proxies; 0 if they only
    touch or are disjoint. xa, xb: minimum corners of the objects' boxes in the world."""
    xa, xb = np.asarray(xa, float), np.asarray(xb, float)
    lo = np.maximum(xa, xb); hi = np.minimum(xa + A.extent, xb + B.extent)
    if np.any(hi <= lo):
        return 0.0
    p = A.pitch
    # voxels of A whose centre lies in the overlap box (padded by one voxel)
    a_lo = np.clip(np.floor((lo - p - xa + A.offset) / p).astype(int), 0, A.shape)
    a_hi = np.clip(np.ceil((hi + p - xa + A.offset) / p).astype(int), 0, A.shape)
    sub = A.occ[a_lo[0]:a_hi[0], a_lo[1]:a_hi[1], a_lo[2]:a_hi[2]]
    if not sub.any():
        return 0.0
    idx = np.argwhere(sub) + a_lo
    c = xa - A.offset + (idx + 0.5) * p
    j = np.floor((c - xb + B.offset) / p).astype(int)
    ok = np.all((j >= 0) & (j < B.shape), axis=1)
    if not ok.any():
        return 0.0
    idx, j = idx[ok], j[ok]
    hit = B.occ[j[:, 0], j[:, 1], j[:, 2]]
    if not hit.any():
        return 0.0
    # how deep material of one object lies inside the other (as the exact check measures it);
    # min(depth_A, depth_B) would vanish for thin parts (a knife blade buried in a board)
    da = A.depth[idx[hit, 0], idx[hit, 1], idx[hit, 2]]
    db = B.depth[j[hit, 0], j[hit, 1], j[hit, 2]]
    return float(max(0.0, (max(da.max(), db.max()) - 1.0) * p))


_CM: dict = {}


def collision_mesh_for(mesh_path: str, mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Object-frame mesh used by the exact check (decimated once if above GWN_MAX_FACES)."""
    if mesh_path not in _CM:
        if len(_CM) > 64:
            _CM.pop(next(iter(_CM)))
        _CM[mesh_path] = mesh if len(mesh.faces) <= GWN_MAX_FACES else _decimate(mesh, GWN_MAX_FACES)
    return _CM[mesh_path]


def placed_mesh(obj_mesh: trimesh.Trimesh, R, xyz) -> trimesh.Trimesh:
    """World mesh: v' = R v - min(R v) + xyz (planner convention)."""
    v = obj_mesh.vertices @ np.asarray(R, float).T
    v = v - v.min(0) + np.asarray(xyz, float)
    return trimesh.Trimesh(v, obj_mesh.faces, process=False)


# ─────────────────────────── exact sample-based depth (audit / validation)
def exact_pair_depth(MA: trimesh.Trimesh, MB: trimesh.Trimesh, n_samples: int = 20000) -> dict:
    """Independent check on the transformed meshes: points of each surface (vertices + area
    samples) that lie inside the other solid (GWN > 0.5); depth = distance to the other surface."""
    res = {"depth": 0.0, "n_inside": 0}
    lo = np.maximum(MA.bounds[0], MB.bounds[0]); hi = np.minimum(MA.bounds[1], MB.bounds[1])
    if np.any(hi <= lo):
        return res
    for M1, M2 in ((MA, MB), (MB, MA)):
        pts = np.vstack([M1.vertices, trimesh.sample.sample_surface(M1, n_samples, seed=1)[0]])
        pts = pts[np.all((pts >= lo - 1e-9) & (pts <= hi + 1e-9), axis=1)]
        if not len(pts):
            continue
        g2 = M2 if len(M2.faces) <= GWN_MAX_FACES else _decimate(M2, GWN_MAX_FACES)
        ins = gwn(g2, pts) > 0.5
        if ins.any():
            if os.getenv("SEMPACK_MEMDEBUG"):
                _r = lambda: int(open(f"/proc/{os.getpid()}/statm").read().split()[1]) * 4096 / 2**30
                print(f"[exact] faces={len(g2.faces)} pts={len(pts)} inside={int(ins.sum())} rss={_r():.2f}",
                      file=sys.stderr, flush=True)
            q = pts[ins]
            # chunked: trimesh.closest_point allocates (points x candidate triangles); identical
            # result, bounded memory
            d = np.concatenate([trimesh.proximity.closest_point(g2, q[i:i + CP_CHUNK])[1]
                                for i in range(0, len(q), CP_CHUNK)])
            if os.getenv("SEMPACK_MEMDEBUG"):
                print(f"[exact] done rss={_r():.2f}", file=sys.stderr, flush=True)
            res["n_inside"] += int(ins.sum())
            res["depth"] = max(res["depth"], float(d.max()))
    return res
