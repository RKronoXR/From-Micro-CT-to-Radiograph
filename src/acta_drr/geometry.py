"""Native NIfTI indices to detector pixels, with pixel and voxel centers at integers."""

from __future__ import annotations

import math
from dataclasses import dataclass

import torch
from torch import Tensor


@dataclass(frozen=True)
class Geometry:
    voxel_mm: float = 0.072
    sod_mm: float = 425.0
    sdd_mm: float = 490.0
    parallel: bool = False

    def __post_init__(self):
        if not all(math.isfinite(x) and x > 0 for x in (self.voxel_mm, self.sod_mm, self.sdd_mm)):
            raise ValueError("Geometry distances must be finite and positive")
        if self.sdd_mm <= self.sod_mm:
            raise ValueError("Detector must lie beyond the object")

    @property
    def divergence(self) -> float:
        return 0.0 if self.parallel else self.voxel_mm / self.sod_mm


@dataclass(frozen=True)
class Pose:
    """Angles about camera y, x, z in that order. Center and scale are in the full image."""

    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    center_x: float
    center_y: float
    px_per_voxel: float

    def __post_init__(self):
        if not all(map(math.isfinite, self.values())) or self.px_per_voxel <= 0:
            raise ValueError("Invalid pose or nonpositive scale")

    def values(self) -> tuple[float, ...]:
        return (
            self.yaw_deg,
            self.pitch_deg,
            self.roll_deg,
            self.center_x,
            self.center_y,
            self.px_per_voxel,
        )

    def tensor(self, device: str | torch.device = "cpu") -> Tensor:
        return torch.tensor([self.values()], device=device, dtype=torch.float32)


def rotations(poses: Tensor) -> Tensor:
    """Right-handed active Rz(roll) @ Rx(pitch) @ Ry(yaw) from native xyz to camera."""
    angles = poses[:, :3].deg2rad()
    sy, sp, sr = angles.sin().unbind(1)
    cy, cp, cr = angles.cos().unbind(1)
    return torch.stack(
        (
            cr * cy - sr * sp * sy,
            -sr * cp,
            cr * sy + sr * sp * cy,
            sr * cy + cr * sp * sy,
            cr * cp,
            sr * sy - cr * sp * cy,
            -cp * sy,
            sp,
            cp * cy,
        ),
        dim=1,
    ).reshape(-1, 3, 3)


def projection_matrix(shape_xyz: tuple[int, ...], pose: Pose, geometry: Geometry) -> Tensor:
    """3x4 matrix. Divide first two entries by third after multiplying [i, j, k, 1]."""
    r = rotations(pose.tensor().double())[0]
    center = (torch.tensor(shape_xyz, dtype=r.dtype) - 1) / 2
    d = geometry.divergence
    s, u, v = pose.px_per_voxel, pose.center_x, pose.center_y
    k = r.new_tensor([[s, 0, u * d], [0, s, v * d], [0, 0, d]])
    a = k @ r
    return torch.column_stack((a, r.new_tensor([u, v, 1]) - a @ center))
