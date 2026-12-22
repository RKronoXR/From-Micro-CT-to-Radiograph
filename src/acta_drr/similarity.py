"""Intensity and signed edge agreement on a fixed detector window."""

from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import Tensor


def normalized(values: Tensor) -> Tensor:
    flat = values.flatten(1)
    return F.normalize(flat - flat.mean(1, keepdim=True), dim=1, eps=1e-7)


def features(image: Tensor, metric: str) -> tuple[Tensor, ...]:
    raw = normalized(image)
    if metric == "ncc":
        return (raw,)
    # Use smooth derivatives at a common detector scale, preserving edge polarity.
    blur = F.avg_pool2d(image[:, None], 3, 1, 1)[:, 0]
    local = blur - F.avg_pool2d(blur[:, None], 9, 1, 4)[:, 0]
    dx = blur[:, 1:-1, 2:] - blur[:, 1:-1, :-2]
    dy = blur[:, 2:, 1:-1] - blur[:, :-2, 1:-1]
    return raw, normalized(local), normalized(torch.stack((dx, dy), 1))


class Similarity:
    def __init__(self, target: Tensor, metric: str, detail: float):
        if metric not in ("hybrid", "ncc"):
            raise ValueError(f"Unknown metric {metric}")
        self.metric = metric
        self.fixed = features(target, metric)
        self.detail = detail

    def __call__(self, image: Tensor) -> tuple[Tensor, Tensor]:
        moving = features(image, self.metric)
        ncc = (self.fixed[0] * moving[0]).sum(1)
        if self.metric == "ncc":
            return ncc, ncc
        contrast = (self.fixed[1] * moving[1]).sum(1)
        direction = (self.fixed[2] * moving[2]).sum(1)
        return (1 - self.detail) * ncc + self.detail * (0.4 * contrast + 0.6 * direction), ncc
