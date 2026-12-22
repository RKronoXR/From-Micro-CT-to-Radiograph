"""Reproducible, synthetic single-tooth inputs for an offline registration check."""

from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from .dataset import paths
from .geometry import Geometry, Pose
from .projector import project_native


def _tooth() -> tuple[np.ndarray, np.ndarray]:
    x, y, z = np.ogrid[-40:41, -65:66, -37:38]
    # Four uneven cusps above a rounded, slightly twisted crown.
    height = 50.0
    for cx, cz, rise in ((-16, 12, 12), (14, 11, 8), (-13, -12, 7), (15, -14, 10)):
        height += rise * np.exp(-((x - cx) ** 2 + (z - cz) ** 2) / 160)
    radial = abs((x + 0.14 * z) / 34) ** 2.6 + abs(z / 29) ** 2.6
    surface = radial + np.where(y < 35, ((35 - y) / 31) ** 2, ((y - 35) / (height - 35)) ** 3)
    dentin = surface < 1
    enamel = dentin & (surface > 0.54) & (y > 22 + 0.13 * x)
    pulp = (x / 15) ** 2 + ((y - 26) / 11) ** 2 + (z / 9) ** 2 < 1

    # Taper the roots and their canals together along two different curved axes.
    for side, length, drift in ((-1, 84, 8), (1, 76, -13)):
        t = np.clip((22 - y) / length, 0, 1)
        dx = x - side * (11 + 16 * t - 8 * t**4)
        dz = z - drift * t**2 - side * 3
        radius = (dx / 15) ** 2 + (dz / 20) ** 2
        dentin |= (y <= 22) & (radius < (1 - t) ** 1.4)
        pulp |= (y <= 27) & (radius < 0.055 * (1 - t))

    lesion = dentin & (((x + 31) / 6) ** 2 + ((y - 34) / 5) ** 2 + ((z + 7) / 8) ** 2 < 1)
    density = np.select([lesion, pulp, enamel, dentin], [1200, 300, 3800, 2350], default=0)
    scan = gaussian_filter(density.astype(np.float32), 0.65)
    return scan.round().astype(np.int16), lesion.astype(np.uint8)


def make_demo(root: Path) -> Pose:
    """Write a synthetic ACTA-format case to unused paths and return its true pose."""
    pair = paths(root, "001")
    for path in (pair.ct, pair.mask, pair.xray):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}")
        path.parent.mkdir(parents=True, exist_ok=True)

    scan, lesion = _tooth()
    geometry = Geometry()
    pose = Pose(25, 8, 175, 149, 187, 2.7)
    drr = project_native(scan, (380, 290), pose, geometry)
    noise = np.random.default_rng(42).normal(0, 0.003, drr.shape)
    signal = np.clip((drr / drr.max()) ** 1.8 + noise, 0, 1)
    dpi = 25.4 * pose.px_per_voxel * geometry.sod_mm / (geometry.voxel_mm * geometry.sdd_mm)

    affine = np.diag([geometry.voxel_mm] * 3 + [1])
    for path, data in ((pair.ct, scan), (pair.mask, lesion)):
        image = nib.Nifti1Image(data, affine)
        image.header.set_xyzt_units("mm")
        with path.open("xb") as stream:
            stream.write(image.to_bytes())
    with pair.xray.open("xb") as stream:
        Image.fromarray((signal * 65535).astype(np.uint16)).save(stream, "TIFF", dpi=(dpi, dpi))
    return pose
