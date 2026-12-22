"""Coarse orientation search followed by batched coarse-to-fine pose refinement."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import product

import numpy as np
import torch
import torch.nn.functional as F
from torch import Tensor

from .geometry import Geometry, Pose, rotations
from .inputs import Inputs
from .projector import Projector, pixels, volume_tensor
from .similarity import Similarity


@dataclass(frozen=True)
class Fit:
    pose: Pose
    score: float
    ncc: float
    alternative: Pose | None
    gap: float | None
    initial_ncc: float
    roi: tuple[int, int, int, int]
    nominal_scale: float


def _window(data: Inputs) -> tuple[int, int, int, int]:
    x, y, w, h = data.box
    pad = round(0.13 * max(w, h))
    left, top = max(x - pad, 0), max(y - pad, 0)
    return (
        left,
        top,
        min(x + w + pad, data.xray.shape[1]) - left,
        min(y + h + pad, data.xray.shape[0]) - top,
    )


def _distinct(params: Tensor, scores: Tensor, count: int, angle: float) -> Tensor:
    """Greedily retain high scoring starts that are separated in SO(3)."""
    r = rotations(params).flatten(1)
    # tr(A B.T) = 1 + 2 cos(theta). Only one small host transfer per pyramid level.
    similar = (r @ r.T > 1 + 2 * math.cos(math.radians(angle))).cpu().numpy()
    keep = []
    for i in scores.argsort(descending=True).tolist():
        if not any(similar[i, j] for j in keep):
            keep.append(i)
        if len(keep) == count:
            break
    return torch.tensor(keep, device=params.device)


class Level:
    def __init__(self, volume, target, roi, geometry, metric, size, samples, detail):
        x, y, w, h = roi
        shape = (max(12, round(h * size / max(h, w))), max(12, round(w * size / max(h, w))))
        self.uv = pixels(roi, shape, volume.device)
        self.model = Projector(volume, geometry, resolution=size)
        self.samples = samples
        patch = target[y : y + h, x : x + w]
        self.fixed = F.interpolate(patch[None, None], size=shape, mode="area")[0]
        self.score = Similarity(self.fixed, metric, detail)

    def evaluate(self, params: Tensor):
        return self.score(self.model.render(params, self.uv, self.samples))

    @torch.no_grad()
    def coarse(self, data: Inputs, scale: float, fast: bool, compact: bool) -> Tensor:
        x, y, w, h = data.box
        center = (x + (w - 1) / 2, y + (h - 1) / 2)
        # A tilted long axis can make a mirrored solution look better than the
        # true azimuth. Search in-plane tilt before discarding orientations.
        rolls = (0, 180) if fast or compact else (-16, 0, 16, 164, 180, 196)
        pitches = (-14, 0, 14) if fast or compact else (-22, 0, 22)
        candidates = self.uv.new_tensor(
            [
                (yaw, pitch, roll, *center, scale)
                for yaw, pitch, roll in product(range(-180, 180, 15), pitches, rolls)
            ]
        )

        def centroid(images):
            mass = images.sum((1, 2))[:, None].clamp_min(1e-6)
            return (images.flatten(1) @ self.uv.view(-1, 2)) / mass

        scores = []
        fixed_center = centroid(self.fixed)
        for batch in candidates.split(24 if compact else 48):
            drr = self.model.render(batch, self.uv, self.samples)
            shift = fixed_center - centroid(drr)
            batch[:, 3:5] += shift.clamp(-h * 0.15, h * 0.15)
            scores.append(self.evaluate(batch)[0])
        count = 8 if compact else (4 if fast else 12)
        return candidates[_distinct(candidates, torch.cat(scores), count, 35 if compact else 30)]

    def refine(self, start: Tensor, steps: int, rates: list[float], nominal: float):
        """Independent Adam updates for each pose, retaining the best visited point."""
        params = start.clone()
        rates = start.new_tensor(rates)
        best = start.clone()
        best_score = start.new_full((len(start),), -torch.inf)
        m = torch.zeros_like(start)
        v = torch.zeros_like(start)
        for t in range(1, steps + 1):
            params.requires_grad_(True)
            scores, _ = self.evaluate(params)
            (grad,) = torch.autograd.grad(scores.sum(), params)
            with torch.no_grad():
                best = torch.where((scores > best_score)[:, None], params, best)
                best_score = torch.maximum(best_score, scores)
                m.lerp_(grad, 0.15)
                v.lerp_(grad.square(), 0.05)
                decay = 0.08 + 0.92 * (0.5 + 0.5 * math.cos(math.pi * t / steps))
                factor = decay * math.sqrt(1 - 0.95**t) / (1 - 0.85**t)
                params = params + rates * factor * m / (v.sqrt() + 1e-9)
                params[:, 5].clamp_(nominal * 0.78, nominal * 1.14)
                params[:, 1].clamp_(-50, 50)
        return best, best_score


def fit(
    data: Inputs,
    geometry: Geometry,
    *,
    device: str = "cpu",
    metric: str = "hybrid",
    fast: bool = False,
    compact: bool = False,
) -> Fit:
    """Fit the scan alone. Neither caries volume nor human annotations enter the score."""
    volume = volume_tensor(data.ct, device)
    target = torch.as_tensor(data.target, device=device, dtype=torch.float32)
    roi = _window(data)
    h = data.box[3]
    occupied_y = np.flatnonzero(data.ct.max(axis=(0, 2)) > data.ct.max() * 0.1)
    if len(occupied_y) < 2:
        raise ValueError("Insufficient occupied CT slices")
    scale = h / (int(np.ptp(occupied_y)) + 1)
    if data.dpi and 600 <= data.dpi <= 1100:
        nominal = geometry.voxel_mm * geometry.sdd_mm / geometry.sod_mm * data.dpi / 25.4
        scale = max(nominal * 0.88, min(scale * 1.025, nominal * 1.04))
    else:
        nominal = scale
    coarse = Level(volume, target, roi, geometry, metric, 44, 32, 0.12)
    if compact and fast:
        raise ValueError("Select one search preset")
    start = coarse.coarse(data, scale, fast, compact)
    # Size, samples per ray, iterations, finalists, detail weight, step multiplier.
    stages = (
        [(56, 44, 22, 3, 0.22, 1.0), (100, 72, 20, 2, 0.40, 0.4)]
        if fast
        else [
            (64, 52, 34, 4 if compact else 6, 0.20, 1.0),
            (120, 88, 30, 3, 0.36, 0.45),
            (208, 152, 24, 2, 0.46, 0.17),
        ]
    )
    params = start
    for size, samples, steps, keep, detail, step in stages:
        level = Level(volume, target, roi, geometry, metric, size, samples, detail)
        rates = [step * r for r in (2.4, 1.7, 1.45, h * 0.014, h * 0.014, nominal * 0.018)]
        params, scores = level.refine(params, steps, rates, nominal)
        params = params[_distinct(params, scores, keep, 24)]
    with torch.no_grad():
        scores, ncc = level.evaluate(params)
        _, initial = level.evaluate(start[:1])
    if not torch.isfinite(scores).all():
        raise ValueError("Nonfinite registration score")
    poses = [Pose(*p) for p in params.tolist()]
    gap = float(scores[0] - scores[1]) if len(poses) > 1 else None
    return Fit(
        poses[0],
        float(scores[0]),
        float(ncc[0]),
        poses[1] if gap is not None else None,
        gap,
        float(initial[0]),
        roi,
        nominal,
    )
