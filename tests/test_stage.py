import gzip

import nibabel as nib
import numpy as np
import pytest
from PIL import Image

from acta_drr.cli import main
from acta_drr.dataset import paths
from acta_drr.stage import stage_pair


@pytest.fixture
def view(tmp_path):
    pair = paths(tmp_path / "source", "005")
    for path in (pair.ct, pair.mask, pair.xray):
        path.parent.mkdir(parents=True)
    ct = np.zeros((12, 16, 8), dtype=np.int16)
    ct[3:9, 3:11, 3:6] = 100
    nib.save(nib.Nifti1Image(ct, np.eye(4)), pair.ct)
    nib.save(nib.Nifti1Image((ct > 50).astype(np.uint8), np.eye(4)), pair.mask)
    image = np.zeros((32, 24), dtype=np.uint16)
    image[10:22, 8:16] = 200
    Image.fromarray(image).save(pair.xray)
    return pair


def test_one_view_per_folder(tmp_path, view):
    data = tmp_path / "tooth-0227" / "view-3"
    args = [
        "stage",
        "--ct",
        str(view.ct),
        "--xray",
        str(view.xray),
        "--mask",
        str(view.mask),
        "--data",
        str(data),
    ]
    assert main(args) == 0
    pair = paths(data, "001")
    assert pair.ct.read_bytes() == view.ct.read_bytes()
    assert pair.mask.read_bytes() == view.mask.read_bytes()
    assert pair.xray.read_bytes() == view.xray.read_bytes()
    with pytest.raises(FileExistsError, match="unused"):
        stage_pair(view.ct, view.xray, None, data)


def test_compressed_scan_without_label(tmp_path, view):
    compressed = tmp_path / "volume.nii.gz"
    compressed.write_bytes(gzip.compress(view.ct.read_bytes()))
    pair = stage_pair(compressed, view.xray, None, tmp_path / "out")
    assert pair.ct.read_bytes() == view.ct.read_bytes()
    assert not pair.mask.exists()


def test_reject_invalid_pair_without_leaving_partial_inputs(tmp_path, view):
    data = tmp_path / "out"
    image = nib.load(view.mask)
    affine = image.affine.copy()
    affine[0, 3] += 1
    bad = tmp_path / "misaligned.nii"
    nib.save(nib.Nifti1Image(np.asarray(image.dataobj), affine), bad)
    with pytest.raises(ValueError, match="affine"):
        stage_pair(view.ct, view.xray, bad, data)
    assert not data.exists()
    assert not list(tmp_path.glob(".stage-*"))
    with pytest.raises(ValueError, match="NIfTI"):
        stage_pair(view.xray, view.xray, None, data)
    assert not data.exists()
    stack = tmp_path / "stack.tif"
    frame = Image.new("L", (20, 20))
    frame.save(stack, save_all=True, append_images=[frame])
    with pytest.raises(ValueError, match="single-frame"):
        stage_pair(view.ct, stack, None, data)
    assert not data.exists()
