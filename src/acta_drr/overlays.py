"""Display copies only. Quantitative DRRs and binary masks are kept separately."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def save_png(path: Path, image: np.ndarray) -> None:
    display = np.rint(np.clip(image, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(display).save(path, compress_level=2)


def _edges(image: np.ndarray) -> np.ndarray:
    gradient = ndimage.gaussian_gradient_magnitude(image, sigma=2)
    return np.clip(gradient / max(1e-6, np.percentile(gradient, 99.7)), 0, 1)


def edge_overlay(xray: np.ndarray, projection: np.ndarray) -> np.ndarray:
    fixed, moving = _edges(xray), _edges(projection)
    overlap = np.minimum(fixed, moving)
    cyan = np.array([0.16, 0.79, 1], np.float32)
    orange = np.array([1, 0.55, 0.12], np.float32)
    return (
        overlap[..., None]
        + (fixed - overlap)[..., None] * cyan
        + (moving - overlap)[..., None] * orange
    )


def lesion_overlay(xray: np.ndarray, mask: np.ndarray) -> np.ndarray:
    border = ndimage.binary_dilation(mask, iterations=2) & ~mask
    alpha = np.where(border, 1, mask.astype(np.float32) * 0.32)[..., None]
    return (1 - alpha) * xray[..., None] + alpha * np.array([1, 0.12, 0.38], np.float32)
