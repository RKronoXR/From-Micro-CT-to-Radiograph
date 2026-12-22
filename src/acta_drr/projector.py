"""Batched differentiable ray integration with a bounded-memory native renderer."""

from __future__ import annotations

import math
from itertools import product

import numpy as np
import torch
import torch.nn.functional as F
from torch import Tensor

from .geometry import Geometry, Pose, projection_matrix, rotations
from .masks import project_mask


def volume_tensor(xyz: np.ndarray, device: str | torch.device) -> Tensor:
    # grid_sample stores zyx but its grid coordinates follow xyz.
    return torch.as_tensor(np.ascontiguousarray(xyz.T), device=device, dtype=torch.float32)[
        None, None
    ]


def pixels(box: tuple[int, int, int, int], shape: tuple[int, int], device) -> Tensor:
    """Detector pixel centers in a resampled rectangular window, as H x W x 2."""
    x, y, w, h = box
    rows, cols = shape
    u = (torch.arange(cols, device=device) + 0.5) * (w / cols) + (x - 0.5)
    v = (torch.arange(rows, device=device) + 0.5) * (h / rows) + (y - 0.5)
    return torch.stack(torch.meshgrid(u, v, indexing="xy"), -1)


class Projector:
    """Use one volume for many poses. All geometry remains in native voxel units."""

    def __init__(self, volume: Tensor, geometry: Geometry, *, resolution: int | None = None):
        shape = volume.shape[-3:]
        self.extent = volume.new_tensor(shape[::-1])
        self.geometry = geometry
        if geometry.divergence * (math.dist(shape, (0, 0, 0)) / 2 + 1) >= 1:
            raise ValueError("Source must lie outside the scan")
        if resolution is not None and resolution < max(shape):
            size = tuple(max(2, round(s * resolution / max(shape))) for s in shape)
            volume = F.interpolate(volume, size=size, mode="area")
        self.volume = volume
        self.support = self.extent + self.extent / volume.new_tensor(volume.shape[-3:][::-1])

    def render(self, poses: Tensor, uv: Tensor, samples: int) -> Tensor:
        """Return B x H x W line integrals."""
        r = rotations(poses)
        b = len(poses)
        d = self.geometry.divergence
        # XY at the isocenter plane. At camera z, the ray passes through XY*(1+d*z).
        xy = (uv.reshape(1, -1, 2) - poses[:, None, 3:5]) / poses[:, None, 5:6]
        origin = (xy @ r[:, :2]) * (2 / self.extent)
        direction = r[:, None, 2] * (2 / self.extent) + d * origin
        # Enclose the rotated box and the half-voxel trilinear support. Detach the
        # integration limits to avoid spurious motion of sampling planes during fitting.
        span = r[:, 2].detach().abs() @ self.support
        dz = span / samples
        offsets = torch.arange(samples, device=poses.device) - (samples - 1) / 2
        z = dz[:, None, None, None] * offsets[None, :, None, None]
        grid = torch.addcmul(origin[:, None], direction[:, None], z)
        values = F.grid_sample(
            self.volume.expand(b, -1, -1, -1, -1),
            grid.view(b, samples, *uv.shape[:2], 3),
            mode="bilinear",
            padding_mode="zeros",
            align_corners=False,
        )[:, 0]
        path = dz[:, None, None] * self.geometry.voxel_mm
        if d:
            length = torch.sqrt(1 + d * d * xy.square().sum(-1))
            path = path * length.view(b, *uv.shape[:2])
        return values.sum(dim=1) * path


def detector_box(shape_xyz, frame, pose, geometry):
    """Project the 8 corners to cull detector rows and columns that cannot intersect."""
    corners = list(product(*[(-1, n) for n in shape_xyz]))
    m = projection_matrix(shape_xyz, pose, geometry).numpy()
    p = np.asarray(corners) @ m[:, :3].T + m[:, 3]
    xy = p[:, :2] / p[:, 2:]
    lo = np.maximum(0, np.floor(xy.min(0)).astype(int))
    hi = np.minimum(frame[::-1], np.ceil(xy.max(0)).astype(int) + 1)
    return (*map(int, lo), *map(int, hi))


@torch.inference_mode()
def project_native(
    xyz: np.ndarray,
    frame: tuple[int, int],
    pose: Pose,
    geometry: Geometry,
    device: str = "cpu",
    *,
    mask: bool = False,
) -> np.ndarray:
    """Render at original detector resolution, culling empty space and tiling the rays."""
    if mask:
        return project_mask(xyz, frame, pose, geometry)
    result = np.zeros(frame, dtype=np.float32)
    left, top, right, bottom = detector_box(xyz.shape, frame, pose, geometry)
    if left >= right or top >= bottom:
        return result
    model = Projector(volume_tensor(xyz, device), geometry)
    params = pose.tensor(device)
    span = np.abs(rotations(pose.tensor())[0, 2].numpy()) @ (np.array(xyz.shape) + 1)
    samples = math.ceil(span / 0.8)
    # Bound transient grid storage to about 48 MiB regardless of image height.
    width = right - left
    rows = max(1, 4_000_000 // (samples * width))
    image = torch.empty((bottom - top, width), device=device, dtype=torch.float32)
    for y in range(top, bottom, rows):
        h = min(rows, bottom - y)
        uv = pixels((left, y, width, h), (h, width), device)
        image[y - top : y - top + h] = model.render(params, uv, samples)[0]
    result[top:bottom, left:right] = image.cpu().numpy()
    return result
