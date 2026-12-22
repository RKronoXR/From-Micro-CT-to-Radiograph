"""Derive the illustrative surface mesh for the interactive viewer from v1 case 015.

From the repository root, run python docs/surface.py data. This only uses the two
NIfTI volumes downloaded by acta-drr fetch --ids 15 --data data. The mesh is
display geometry. Registration and mask projection use the original volumes.
"""

import base64
import hashlib
import itertools
import sys
from pathlib import Path

import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).parent
FILES = [
    (
        "1_Micro-CT_scans/015_tooth.nii",
        "2525e5b6354159cf72dc9eeae58f23d101606cc1172f3bd280d68eb17c461fe3",
    ),
    (
        "2_Micro-CT_Annotations/015_caries.nii",
        "9cf01b99a98c9bb4eaae2e4a0fd97208a62e4ea271542f5921666444e461a788",
    ),
]


def load(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"{path} differs from ACTA-DIRECT v1 case 015")
    return nib.load(path).get_fdata(dtype=np.float32)


def surface(scan, mask):
    # A vertex for each cell straddling the isosurface. Each crossing edge
    # connects its four adjacent cells into a quad, encoded as two triangles.
    material = ndi.binary_fill_holes(scan > 870)
    labels, _ = ndi.label(material)
    material = labels == (1 + np.argmax(np.bincount(labels.ravel())[1:]))
    f = ndi.gaussian_filter(np.pad(material.astype("f"), 6), 1.65)[::2, ::2, ::2] - 0.5
    near = ndi.maximum_filter(f, 2, origin=-1) >= 0
    outside = ndi.minimum_filter(f, 2, origin=-1) < 0
    cells = np.argwhere(near & outside)
    lookup = np.full(f.shape, -1, np.int32)
    lookup[tuple(cells.T)] = np.arange(len(cells))
    points = np.zeros_like(cells, np.float32)
    weights = np.zeros(len(cells))
    faces = []
    for i, j, k in [(0, 1, 2), (1, 2, 0), (2, 0, 1)]:
        a, b, c = np.eye(3, dtype=int)[[i, j, k]]
        for x, y in itertools.product(range(2), repeat=2):
            left = cells + x * b + y * c
            lo, hi = f[tuple(left.T)], f[tuple((left + a).T)]
            ok = (lo >= 0) != (hi >= 0)
            t = lo[ok] / (lo[ok] - hi[ok])
            points[ok] += left[ok] + t[:, None] * a
            weights[ok] += 1
            if x == y == 0:
                quad = np.stack([lookup[tuple((left[ok] - p).T)] for p in (0, b, b + c, c)], axis=1)
                faces.extend([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]])
    points /= weights[:, None]
    faces = np.vstack(faces)
    assert 0 <= faces.min() and faces.max() < 65535
    gradient = np.stack(np.gradient(ndi.gaussian_filter(f, 0.95)))
    normal = -np.stack([ndi.map_coordinates(g, points.T, order=1) for g in gradient], axis=1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True).clip(min=1e-8)
    native = points * 2 - 6
    distance = ndi.distance_transform_edt(mask <= 0)
    lesion = ndi.map_coordinates(distance, native.T, order=1, mode="nearest") < 2.7
    assert native[lesion, 1].min() > 225
    occlusion = ndi.map_coordinates(ndi.gaussian_filter(f, 4), points.T, order=1)
    ambient = np.clip(185 - 415 * occlusion, 42, 255)
    ambient[lesion] = 0
    pos = np.rint((native - (np.array(scan.shape) - 1) / 2) * 128).astype("<i2")
    normals = np.rint(normal * 127).astype("i1")
    print(f"{len(points)} vertices, {len(faces)} triangles, {lesion.sum()} marked vertices")
    return [pos, normals, ambient.astype("u1"), faces.astype("<u2")]


def export(arrays):
    encoded = [base64.b64encode(a.tobytes()).decode("ascii") for a in arrays]
    (ROOT / "mesh.js").write_text("const toothMesh = " + repr(encoded) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    export(surface(*(load(Path(sys.argv[1]) / name, sha) for name, sha in FILES)))
