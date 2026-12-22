import numpy as np
import pytest
from PIL import Image

from acta_drr.dataset import paths
from acta_drr.geometry import Geometry
from acta_drr.inputs import load
from acta_drr.phantom import make_demo
from acta_drr.projector import project_native


def test_demo_known_projection(tmp_path):
    pose = make_demo(tmp_path)
    pair = paths(tmp_path, "001")
    data = load(pair)
    assert data.xray.shape == (380, 290)
    with Image.open(pair.xray) as image:
        assert np.asarray(image).dtype == np.uint16
    assert data.mask.any() and np.all(data.ct[data.mask] > 0)
    drr = project_native(data.ct, data.xray.shape, pose, Geometry())
    expected = (drr / drr.max()) ** 1.8
    assert 0 < np.mean((expected - data.xray) ** 2) < 0.00002
    lesion = project_native(data.mask, data.xray.shape, pose, Geometry(), mask=True)
    assert lesion.any() and np.all(drr[lesion] > 0)


def test_demo_protects_existing_inputs(tmp_path):
    pair = paths(tmp_path, "001")
    pair.xray.parent.mkdir()
    pair.xray.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        make_demo(tmp_path)
    assert pair.xray.read_bytes() == b"existing"
    assert not pair.ct.exists() and not pair.mask.exists()
