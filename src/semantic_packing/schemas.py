"""Data structures shared by the packers, dataset loaders and metrics."""
import numpy as np
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional
from scipy.spatial.transform import Rotation as R


@dataclass
class PlacementReasoning:
    """Stores the explanation for why a specific placement was chosen."""
    total_candidates: int = 0
    filtered_by_stability: int = 0
    filtered_by_llm: int = 0
    best_score: float = 0.0
    winning_factors: Dict[str, float] = field(default_factory=dict)

    def __str__(self):
        factors = ", ".join([f"{k}: {v:.2f}" for k, v in self.winning_factors.items()])
        return (f"Candidates: {self.total_candidates} | "
                f"Filtered (stability): {self.filtered_by_stability} | "
                f"Filtered (LLM): {self.filtered_by_llm} | "
                f"Best score: {self.best_score:.2f} ({factors})")


@dataclass
class Pose6D:
    """6DOF pose: position + orientation"""
    x: float
    y: float
    z: float
    yaw: float
    pitch: float
    roll: float

    def to_matrix(self) -> np.ndarray:
        T = np.eye(4)
        T[:3, 3] = [self.x, self.y, self.z]
        r = R.from_euler('zyx', [self.yaw, self.pitch, self.roll])
        T[:3, :3] = r.as_matrix()
        return T

    @classmethod
    def from_matrix(cls, T: np.ndarray) -> 'Pose6D':
        position = T[:3, 3]
        r = R.from_matrix(T[:3, :3])
        angles = r.as_euler('zyx')
        return cls(x=position[0], y=position[1], z=position[2],
                   yaw=angles[0], pitch=angles[1], roll=angles[2])


@dataclass
class OBBInfo:
    """Information about an Oriented Bounding Box (OPTIONAL)"""
    sizes: Tuple[float, float, float]
    R_obj: np.ndarray

    def __post_init__(self):
        if self.R_obj.shape != (3, 3):
            raise ValueError("R_obj must be a 3x3 matrix")
        if any(s <= 0 for s in self.sizes):
            raise ValueError("OBB dimensions must be positive")


@dataclass
class Item:
    """Item to be packed. Units: metres, kilograms."""
    id: str
    mesh_path: str
    volume_m3: float
    mass_kg: float
    aabb: Tuple[float, float, float]
    allowed_rot_ids: List[int]
    tags: List[str]
    density_kg_m3: float
    fill_ratio: float
    obb: Optional[OBBInfo] = None

    def __post_init__(self):
        if self.volume_m3 <= 0:
            raise ValueError(f"Volume of {self.id} must be positive")
        if self.mass_kg <= 0:
            raise ValueError(f"Mass of {self.id} must be positive")
        if not (0.1 <= self.fill_ratio <= 1.0):
            raise ValueError(f"fill_ratio of {self.id} must be in range [0.1, 1.0]")

        expected_mass = self.volume_m3 * self.density_kg_m3
        if abs(expected_mass - self.mass_kg) / self.mass_kg > 0.5:
            print(f"{self.id}: mass and volume inconsistency")


@dataclass
class Container:
    """Container for packing"""
    id: str
    size: Tuple[float, float, float]
    payload_limit_kg: float
    cost_per_use: float = 1.0

    def volume(self) -> float:
        return self.size[0] * self.size[1] * self.size[2]

    def __post_init__(self):
        if any(s <= 0 for s in self.size):
            raise ValueError(f"Container {self.id} dimensions must be positive")
        if self.payload_limit_kg <= 0:
            raise ValueError(f"Payload capacity of {self.id} must be positive")


@dataclass
class ValidationFlags:
    """Placement validation flags"""
    fits_in_container: bool = True
    no_collisions: bool = True
    physics_valid: bool = True
    load_constraints_ok: bool = True
    orientation_allowed: bool = True

    def is_valid(self) -> bool:
        return all([self.fits_in_container, self.no_collisions, self.physics_valid,
                    self.load_constraints_ok, self.orientation_allowed])


@dataclass
class Placement:
    """Placement of an item in a container (minimum-corner position + rotation)."""
    item_id: str
    container_id: str
    pose: Pose6D
    rotation_idx: int
    aabb_rotated: Tuple[float, float, float]
    is_valid: bool = True
    warnings: List[str] = None
    validation_flags: ValidationFlags = None
    reasoning: Optional[PlacementReasoning] = None
    rotation_matrix: Optional[np.ndarray] = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []
        if self.validation_flags is None:
            self.validation_flags = ValidationFlags()


@dataclass
class PackingMetrics:
    """Packing quality metrics"""
    volume_utilization: float
    weight_utilization: float
    stability_score: float
    num_violations: int
    total_items: int
    packed_items: int
    semantic_compat_score: float = 0.0  # SCS: 6-side semantic compatibility [0-100]

    def packing_efficiency(self) -> float:
        if self.total_items == 0:
            return 0.0
        efficiency = (0.4 * self.volume_utilization +
                      0.3 * (self.packed_items / self.total_items) +
                      0.2 * self.stability_score +
                      0.1 * (self.semantic_compat_score / 100.0) -
                      0.1 * (self.num_violations / max(1, self.packed_items)))
        return max(0.0, min(1.0, efficiency))


@dataclass
class PackingResult:
    """Packing result"""
    status: str
    placements: List[Placement]
    metrics: PackingMetrics
    containers_used: List[str]
    computation_time: float
    warnings: List[str] = None
    algorithm_used: str = "Extreme Points + BFD"
    optimization_applied: bool = False
    configuration: Dict = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []
        if self.configuration is None:
            self.configuration = {}

    def success_rate(self) -> float:
        if self.metrics.total_items == 0:
            return 0.0
        return self.metrics.packed_items / self.metrics.total_items
