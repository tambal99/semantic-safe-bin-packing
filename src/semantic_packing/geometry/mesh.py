"""Lazy mesh access for packed items.

SEMPACK_MESH_FIX=1 (OPA rerun of 24 Dec 2026): the loaded mesh is cleaned before any use by the
planner, the proxies, the exact check and the metrics. Degenerate and duplicate faces are removed and
the winding is made consistent (the same cleaning as audit/phase2/geometry_audit_v2.py). A face
stored twice with opposite orientation cancels in the generalized winding number. In Bleach_18bf5a07,
each face was stored about 61 times, and the quadric decimation then returned a fragment of the object.
Without the variable the loader is unchanged.
"""
import os
from collections import OrderedDict

import numpy as np
import trimesh

from .extractor import GeometryExtractor

MESH_FIX = os.getenv("SEMPACK_MESH_FIX", "") == "1"
_CLEAN_CACHE: "OrderedDict[tuple, tuple]" = OrderedDict()
CLEAN_STATS: dict = {}


def clean_mesh(m: trimesh.Trimesh) -> trimesh.Trimesh:
    """Remove degenerate and duplicate faces and unreferenced vertices; make winding consistent."""
    c = trimesh.Trimesh(np.asarray(m.vertices, float), np.asarray(m.faces), process=True)
    c.update_faces(c.nondegenerate_faces(height=1e-12))
    c.update_faces(c.unique_faces())
    c.remove_unreferenced_vertices()
    trimesh.repair.fix_winding(c)
    trimesh.repair.fix_inversion(c)
    return c


def _load_clean(path: str) -> trimesh.Trimesh:
    st = os.stat(path)
    key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    if key not in _CLEAN_CACHE:
        raw = GeometryExtractor.load_mesh(path, smart_scale=False)
        c = clean_mesh(raw)
        CLEAN_STATS[os.path.basename(path)] = {"faces_in": int(len(raw.faces)), "faces_out": int(len(c.faces))}
        _CLEAN_CACHE[key] = (c.vertices.copy(), c.faces.copy())
        if len(_CLEAN_CACHE) > 96:
            _CLEAN_CACHE.popitem(last=False)
    v, f = _CLEAN_CACHE[key]
    return trimesh.Trimesh(v.copy(), f.copy(), process=False)


class TwoLevelGeometry:
    """Lazily loaded item mesh, translated so that its minimum corner is at the origin."""

    def __init__(self, mesh_path: str):
        self.mesh_path = mesh_path
        self._mesh = None
        self._aabb = None

    @property
    def mesh(self) -> trimesh.Trimesh:
        if self._mesh is None:
            if MESH_FIX:
                self._mesh = _load_clean(self.mesh_path)
            else:
                self._mesh = GeometryExtractor.load_mesh(self.mesh_path, smart_scale=False)
            min_corner = self._mesh.bounds[0]
            self._mesh.apply_translation(-min_corner)
        return self._mesh
