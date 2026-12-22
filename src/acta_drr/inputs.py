"""Read the actual v1 files without reorienting voxel axes or quantizing the TIFF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image
from scipy import ndimage

from .dataset import Pair


@dataclass(frozen=True)
class Inputs:
    ct: np.ndarray  # xyz, relative density
    xray: np.ndarray  # yx, original detector grid, normalized for display
    target: np.ndarray  # yx, only the tooth, used to fit the pose
    mask: np.ndarray | None
    box: tuple[int, int, int, int]  # x, y, width, height of the tooth
    dpi: float | None


def read_nifti(path: Path) -> nib.Nifti1Image:
    image = nib.load(path)
    if len(image.shape) != 3 or min(image.shape) < 2:
        raise ValueError(f"{path} must contain a 3D image")
    spacing = image.header.get_zooms()
    if not np.allclose(spacing, spacing[0]) or not np.isfinite(spacing[0]) or spacing[0] <= 0:
        raise ValueError(f"Expected isotropic spacing for ACTA-DIRECT in {path}")
    return image


def read_mask(path: Path, ct: nib.Nifti1Image) -> np.ndarray:
    image = read_nifti(path)
    if image.shape != ct.shape or not np.allclose(image.affine, ct.affine, atol=1e-5):
        raise ValueError(f"{path} must share the scan's native grid and affine")
    values = np.asarray(image.dataobj)
    if not np.isfinite(values).all() or values.min() < 0:
        raise ValueError(f"Invalid mask values in {path}")
    # Original caries files can encode the positive class as 3750. Empty masks are valid.
    return values > 0


def isolate_tooth(xray: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Suppress isolated detector markings without changing the saved detector frame."""
    smooth = ndimage.gaussian_filter(xray, 1.3)
    components, n = ndimage.label(smooth > 0.012)
    if n == 0:
        raise ValueError("No radiopaque foreground")
    largest = int(np.bincount(components.ravel())[1:].argmax()) + 1
    y, x = np.where(components == largest)
    if x.size < xray.size * 0.005 or x.size > xray.size * 0.95:
        raise ValueError("Unable to isolate a single tooth on dark background")
    box = (int(x.min()), int(y.min()), int(np.ptp(x)) + 1, int(np.ptp(y)) + 1)
    # The acquired images compress low path lengths near the root tips.
    target = np.where(components == largest, np.sqrt(xray), 0.0)
    return target, box


def load(pair: Pair, *, masks: bool = True) -> Inputs:
    scan = read_nifti(pair.ct)
    ct = scan.get_fdata(dtype=np.float32, caching="unchanged")
    if not np.isfinite(ct).all() or ct.max() <= 0 or np.ptp(ct) == 0:
        raise ValueError(f"Empty or invalid scan in {pair.ct}")
    ct = np.maximum(ct, 0) / ct.max()
    with Image.open(pair.xray) as im:
        dpi = float(im.info["dpi"][0]) if im.info.get("dpi") else None
        xray = np.asarray(im, dtype=np.float32)
    if xray.ndim != 2 or not np.isfinite(xray).all() or np.ptp(xray) == 0:
        raise ValueError(f"Expected a nonconstant grayscale image in {pair.xray}")
    xray = (xray - xray.min()) / np.ptp(xray)
    target, box = isolate_tooth(xray)
    return Inputs(ct, xray, target, read_mask(pair.mask, scan) if masks else None, box, dpi)
