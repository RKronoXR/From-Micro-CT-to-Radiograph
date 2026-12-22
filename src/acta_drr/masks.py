"""Sparse binary annotation projection using exact ray–voxel box intersections."""

from __future__ import annotations

import math

import numpy as np

from .geometry import Geometry, Pose, rotations


def project_mask(
    xyz: np.ndarray, frame: tuple[int, int], pose: Pose, geometry: Geometry
) -> np.ndarray:
    """Mark a pixel if its center ray crosses a positive-length segment of a lesion.

    Work on the sparse set of annotated voxels on CPU. Slab intersection avoids
    skipping thin structures or clipping small corners between ray samples.
    """
    result = np.zeros(frame, dtype=bool)
    occupied = np.argwhere(xyz)
    if not occupied.size:
        return result
    r = rotations(pose.tensor().double())[0].numpy()
    center = (np.array(xyz.shape) - 1) / 2
    uv0 = np.array([pose.center_x, pose.center_y])
    d = geometry.divergence
    s = pose.px_per_voxel

    # A cube fits a sphere of radius sqrt(3)/2. Bound its projected radius
    # including depth changes, using the least possible denominator in the scan.
    minimum = 1 - d * np.linalg.norm(xyz.shape) / 2
    if minimum <= 0:
        raise ValueError("Source must lie outside the scan")
    radius = math.ceil(math.sqrt(3) / 2 * s / minimum**2)
    a = np.arange(-radius, radius + 1)
    offsets = np.stack(np.meshgrid(a, a), -1).reshape(-1, 2)
    batch = max(1, 100_000 // len(offsets))
    for start in range(0, len(occupied), batch):
        voxels = occupied[start : start + batch] - center
        camera = voxels @ r.T
        uv = uv0 + camera[:, :2] * s / (1 + d * camera[:, 2:])
        pixels = np.rint(uv).astype(np.int64)[:, None, :] + offsets
        u, v = pixels.transpose(2, 0, 1)
        inside = (u >= 0) & (v >= 0) & (u < frame[1]) & (v < frame[0])
        origin = ((pixels - uv0) / s) @ r[:2]
        direction = r[2] + d * origin
        delta = voxels[:, None, :] - origin
        parallel = np.abs(direction) < 1e-12
        safe = np.where(parallel, 1, direction)
        t0, t1 = (delta - 0.5) / safe, (delta + 0.5) / safe
        near = np.where(parallel, -np.inf, np.minimum(t0, t1)).max(-1)
        far = np.where(parallel, np.inf, np.maximum(t0, t1)).min(-1)
        hit = inside & (near < far) & ~np.any(parallel & (np.abs(delta) > 0.5), axis=-1)
        result[v[hit], u[hit]] = True
    return result
