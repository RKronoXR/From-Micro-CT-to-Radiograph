"""Check saved files against source hashes, geometry and binary annotation replay."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from .dataset import paths
from .geometry import Geometry, Pose, projection_matrix
from .inputs import read_mask, read_nifti
from .masks import project_mask
from .pipeline import fingerprint


def check_case(data: Path, output: Path, case: str) -> dict:
    folder = output / case
    record = json.loads((folder / "pose.json").read_text(encoding="utf-8"))
    pair = paths(data, case)
    masks = record["settings"]["masks"]
    if case != record["case"] or record["inputs_sha256"] != fingerprint(pair, masks):
        raise ValueError(f"{case} source identity mismatch")
    ct = read_nifti(pair.ct)
    with Image.open(pair.xray) as im:
        frame = im.size[::-1]
    if list(frame) != record["frame_yx"] or list(ct.shape) != record["shape_xyz"]:
        raise ValueError(f"{case} shape mismatch")

    geometry = Geometry(**record["settings"]["geometry"])
    pose = Pose(**record["pose"])
    matrix = projection_matrix(ct.shape, pose, geometry).numpy()
    if not np.allclose(matrix, record["voxel_to_pixel"], atol=1e-6):
        raise ValueError(f"{case} inconsistent projection matrix")
    drr = np.load(folder / "drr.npy", allow_pickle=False)
    if (
        drr.shape != frame
        or drr.dtype != np.float32
        or not np.isfinite(drr).all()
        or drr.max() <= 0
    ):
        raise ValueError(f"{case} invalid DRR")
    names = ["drr", "xray", "edges"] + (["lesion", "mask"] if masks else [])
    for name in names:
        with Image.open(folder / (name + ".png")) as im:
            im.load()
            if im.size[::-1] != frame:
                raise ValueError(f"{case} wrong {name} frame")
            if name == "mask":
                label = read_mask(pair.mask, ct)
                replay = project_mask(label, frame, pose, geometry)
                if (
                    int(replay.sum()) != record["mask_pixels"]
                    or int(label.sum()) != record["mask_voxels"]
                    or not np.array_equal(np.asarray(im), replay.astype(np.uint8) * 255)
                ):
                    raise ValueError(f"{case} annotation replay mismatch")
    return record


def audit(data: Path, output: Path, cases: list[str]) -> None:
    records = [check_case(data, output, case) for case in cases]
    flagged = [r["case"] for r in records if r["flags"]]
    annotated = [r["mask_pixels"] for r in records if r["mask_pixels"] is not None]
    print(f"Verified {len(records)} registrations and {len(annotated)} binary masks")
    print(f"Nonempty masks  {sum(n > 0 for n in annotated)}")
    for field in ("initial_ncc", "ncc", "score", "elapsed_s"):
        values = [r[field] for r in records]
        print(f"Median {field}  {np.median(values):.5f}")
    print(f"Flagged for review ({len(flagged)})  {', '.join(flagged)}")
