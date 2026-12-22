"""Stage one full radiographic view for a local fit, independent of release filenames."""

from __future__ import annotations

import gzip
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from nibabel.filebasedimages import ImageFileError
from PIL import Image

from .dataset import Pair, paths
from .inputs import load


def _copy_volume(source: Path, destination: Path) -> None:
    if source.name.lower().endswith(".nii.gz"):
        with gzip.open(source, "rb") as src, destination.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    else:
        shutil.copyfile(source, destination)


def stage_pair(ct: Path, xray: Path, mask: Path | None, data: Path) -> Pair:
    """Validate a single local view as case 001, leaving the original files untouched."""
    if data.exists():
        raise FileExistsError(f"Choose an unused data directory for this view: {data}")
    with Image.open(xray) as image:
        if image.format != "TIFF" or image.n_frames != 1:
            raise ValueError(f"{xray} must be a single-frame, full-tooth TIFF")

    for volume in (ct, mask):
        if volume is not None and not volume.name.lower().endswith((".nii", ".nii.gz")):
            raise ValueError(f"{volume} must be a NIfTI volume (.nii or .nii.gz)")
    try:
        # Validate before copying. Open TIFF memory maps can lock files on Windows.
        load(Pair(ct, mask or ct, xray), masks=mask is not None)
    except ImageFileError as exc:
        raise ValueError(f"Unable to read the NIfTI scan or mask: {exc}") from exc

    data.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data.parent, prefix=".stage-") as tmp:
        folder = Path(tmp) / "pair"
        pair = paths(folder, "001")
        pair.ct.parent.mkdir(parents=True)
        pair.xray.parent.mkdir()
        _copy_volume(ct, pair.ct)
        shutil.copyfile(xray, pair.xray)
        if mask is not None:
            pair.mask.parent.mkdir()
            _copy_volume(mask, pair.mask)
        folder.rename(data)
    return paths(data, "001")
