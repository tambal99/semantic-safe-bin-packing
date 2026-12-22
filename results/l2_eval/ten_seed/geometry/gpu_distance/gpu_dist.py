"""Exact unsigned distance from points to a triangle soup, brute force on the GPU (float64).

For each point the distance to a triangle is |plane distance| when the projection falls inside the
triangle, otherwise the minimum over its three edge segments. The minimum over all triangles is the
same quantity as trimesh.proximity.closest_point(mesh, pts)[1]."""
import numpy as np, torch

def _seg(P, A, B):                      # P (n,1,3), A,B (1,m,3) -> (n,m) distance to segment AB
    AB = B - A; AP = P - A
    t = ((AP * AB).sum(-1) / (AB * AB).sum(-1).clamp_min(1e-300)).clamp(0, 1)
    return (AP - t[..., None] * AB).norm(dim=-1)

def point_mesh_distance(tri, pts, dev="cuda", pchunk=256, tchunk=65536):
    T = torch.as_tensor(np.asarray(tri, dtype=np.float64), device=dev)
    Q = torch.as_tensor(np.asarray(pts, dtype=np.float64), device=dev)
    A0, B0, C0 = T[:, 0], T[:, 1], T[:, 2]
    N0 = torch.cross(B0 - A0, C0 - A0, dim=1)
    out = torch.full((len(Q),), float("inf"), dtype=torch.float64, device=dev)
    for j in range(0, len(T), tchunk):
        A, B, C, N = (x[j:j + tchunk][None] for x in (A0, B0, C0, N0))
        nn = (N * N).sum(-1)                                   # (1,m)
        ok = nn > 0                                            # degenerate triangles: edges only
        for i in range(0, len(Q), pchunk):
            P = Q[i:i + pchunk][:, None]                       # (n,1,3)
            d = torch.minimum(torch.minimum(_seg(P, A, B), _seg(P, B, C)), _seg(P, C, A))
            AP = P - A
            s = (AP * N).sum(-1)                               # signed plane distance * |N|
            X = P - (s / nn.clamp_min(1e-300))[..., None] * N  # projection onto the plane
            # inside test via signs of the three sub-triangle normals along N
            c1 = (torch.cross(B - A, X - A, dim=-1) * N).sum(-1)
            c2 = (torch.cross(C - B, X - B, dim=-1) * N).sum(-1)
            c3 = (torch.cross(A - C, X - C, dim=-1) * N).sum(-1)
            inside = ok & (c1 >= 0) & (c2 >= 0) & (c3 >= 0)
            dp = s.abs() / nn.clamp_min(1e-300).sqrt()
            d = torch.where(inside, torch.minimum(d, dp), d)
            out[i:i + pchunk] = torch.minimum(out[i:i + pchunk], d.min(1).values)
    return out.cpu().numpy()


def point_mesh_distance_pruned(tri, pts, dev="cuda", pchunk=512, tchunk=65536):
    """Same result as point_mesh_distance. Points are processed in spatially sorted chunks; for a
    chunk, the distance to the nearest mesh vertex is an upper bound u of every point's distance, so
    triangles whose bounding box is farther than max(u) from the chunk's bounding box cannot hold the
    minimum and are skipped (exact pruning)."""
    from scipy.spatial import cKDTree
    tri = np.asarray(tri, dtype=np.float64); pts = np.asarray(pts, dtype=np.float64)
    if len(pts) == 0: return np.zeros(0)
    ub = cKDTree(tri.reshape(-1, 3)).query(pts)[0]
    cell = np.floor((pts - pts.min(0)) / max(np.ptp(pts, 0).max() / 32, 1e-9)).astype(np.int64)
    order = np.lexsort((cell[:, 2], cell[:, 1], cell[:, 0]))
    T = torch.as_tensor(tri, device=dev); lo_t = T.min(1).values; hi_t = T.max(1).values
    out = np.empty(len(pts))
    for i in range(0, len(pts), pchunk):
        idx = order[i:i + pchunk]; P = pts[idx]
        lo = torch.as_tensor(P.min(0), device=dev); hi = torch.as_tensor(P.max(0), device=dev)
        gap = (torch.clamp(lo_t - hi, min=0) + torch.clamp(lo - hi_t, min=0))   # per-axis box gap
        keep = (gap.norm(dim=1) <= float(ub[idx].max()) + 1e-12).nonzero().squeeze(1)
        out[idx] = point_mesh_distance(T[keep].cpu().numpy(), P, dev, pchunk=pchunk, tchunk=tchunk)
    return out
