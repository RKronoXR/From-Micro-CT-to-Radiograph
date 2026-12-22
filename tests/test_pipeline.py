import json
from dataclasses import replace

import nibabel as nib
import numpy as np
import pytest
import torch
from PIL import Image

from acta_drr.audit import check_case
from acta_drr.cli import main
from acta_drr.dataset import paths
from acta_drr.inputs import load
from acta_drr.masks import project_mask
from acta_drr.phantom import make_demo
from acta_drr.pipeline import Settings, replay, run_case


def test_registration_replay_resume_and_input_identity(tmp_path):
    torch.set_num_threads(min(4, torch.get_num_threads()))
    data, out = tmp_path / "input", tmp_path / "results"
    truth = make_demo(data)
    files = paths(data, "001")
    images = load(files)
    config = Settings()
    result = run_case(data, out, "001", config, "cpu")
    assert result["ncc"] > 0.995
    assert result["ncc"] > result["initial_ncc"]
    for field in ("yaw_deg", "pitch_deg", "roll_deg", "center_x", "center_y"):
        assert abs(result["pose"][field] - getattr(truth, field)) < 1.0
    assert result["pose"]["px_per_voxel"] == pytest.approx(truth.px_per_voxel, rel=0.01)
    folder = out / "001"
    actual = np.asarray(Image.open(folder / "mask.png")) > 0
    expected = project_mask(images.mask, images.xray.shape, truth, config.geometry)
    assert 2 * (actual & expected).sum() / (actual.sum() + expected.sum()) > 0.95
    for name in ("xray", "drr", "mask", "edges", "lesion"):
        with Image.open(folder / (name + ".png")) as png:
            assert png.size == images.xray.shape[::-1]
    drr = np.load(folder / "drr.npy")
    assert drr.dtype == np.float32 and drr.shape == images.xray.shape

    replay(folder / "pose.json", data, files.mask, out / "again.png", "cpu")
    assert np.array_equal(np.asarray(Image.open(out / "again.png")) > 0, actual)
    stored = json.loads((folder / "pose.json").read_text())
    assert run_case(data, out, "001", config, "cpu") == stored
    with pytest.raises(FileExistsError):
        run_case(data, out, "001", replace(config, metric="ncc"), "cpu")
    assert main(["fit", "--ids", "1,2", "--data", str(data), "--out", str(out)]) == 1
    assert (out / "index.html").is_file()
    assert (out / "metrics.csv").is_file()
    assert check_case(data, out, "001") == stored
    Image.fromarray(np.zeros_like(actual, dtype=np.uint8)).save(folder / "mask.png")
    with pytest.raises(ValueError, match="replay mismatch"):
        check_case(data, out, "001")
    files.xray.write_bytes(b"changed input")
    with pytest.raises(ValueError, match="changed"):
        replay(folder / "pose.json", data, files.mask, out / "bad.png", "cpu")
    with pytest.raises(FileExistsError):
        run_case(data, out, "001", config, "cpu")


def test_read_mask_alignment_and_empty_class(tmp_path):
    make_demo(tmp_path)
    pair = paths(tmp_path, "001")
    ct = nib.load(pair.ct)
    values = np.asarray(nib.load(pair.mask).dataobj).astype(np.int16) * 3750
    nib.save(nib.Nifti1Image(values, ct.affine), pair.mask)
    np.testing.assert_array_equal(load(pair).mask, values > 0)
    nib.save(nib.Nifti1Image(values * 0, ct.affine), pair.mask)
    assert not load(pair).mask.any()
    changed = ct.affine.copy()
    changed[0, 3] += 1
    nib.save(nib.Nifti1Image(values, changed), pair.mask)
    with pytest.raises(ValueError, match="affine"):
        load(pair)
    assert load(pair, masks=False).mask is None
