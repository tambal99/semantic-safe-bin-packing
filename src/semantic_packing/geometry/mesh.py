"""Lazy mesh access for packed items."""
import trimesh

from .extractor import GeometryExtractor


class TwoLevelGeometry:
    """Lazily loaded item mesh, translated so that its minimum corner is at the origin."""

    def __init__(self, mesh_path: str):
        self.mesh_path = mesh_path
        self._mesh = None
        self._aabb = None

    @property
    def mesh(self) -> trimesh.Trimesh:
        if self._mesh is None:
            self._mesh = GeometryExtractor.load_mesh(self.mesh_path, smart_scale=False)
            min_corner = self._mesh.bounds[0]
            self._mesh.apply_translation(-min_corner)
        return self._mesh
