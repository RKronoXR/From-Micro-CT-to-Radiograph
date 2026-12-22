from io import BytesIO
from urllib.error import HTTPError

import pytest

from acta_drr import dataset

NIFTI = bytes(344) + b"n+1\0" + bytes(8)
TIFF = b"II*\0" + bytes(8)


class Response(BytesIO):
    def __init__(self, body, size=None):
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body) if size is None else size)}


def test_case_selection_and_pairing(tmp_path):
    assert dataset.parse_ids("all") == [f"{i:03d}" for i in range(1, 180)]
    assert dataset.parse_ids("005, 1,3-5") == ["005", "001", "003", "004"]
    pair = dataset.paths(tmp_path, "5")
    assert pair.ct == tmp_path / "1_Micro-CT_scans/005_tooth.nii"
    assert pair.mask == tmp_path / "2_Micro-CT_Annotations/005_caries.nii"
    assert pair.xray == tmp_path / "3_Radiographs/005.tif"


@pytest.mark.parametrize("spec", ["", "3,0", "180", "4-3", "7-", "../001", "1,", "all,1"])
def test_bad_ids(spec):
    with pytest.raises(ValueError):
        dataset.parse_ids(spec)


def test_reuse_files_and_retry_interrupted_transfer(tmp_path, monkeypatch):
    calls = []

    def get(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            return Response(NIFTI, size=8192)
        return Response(TIFF if url.endswith(".tif") else NIFTI)

    monkeypatch.setattr(dataset, "urlopen", get)
    monkeypatch.setattr(dataset.time, "sleep", lambda _: None)
    dataset.download(tmp_path, ["1", "001"], masks=False, workers=1)
    pair = dataset.paths(tmp_path, "001")
    assert pair.ct.read_bytes() == NIFTI
    assert pair.xray.read_bytes() == TIFF
    assert not pair.mask.exists()
    dataset.download(tmp_path, ["001"])
    assert pair.mask.read_bytes() == NIFTI
    assert calls == [
        dataset.BASE_URL + "1_Micro-CT_scans/001_tooth.nii",
        dataset.BASE_URL + "1_Micro-CT_scans/001_tooth.nii",
        dataset.BASE_URL + "3_Radiographs/001.tif",
        dataset.BASE_URL + "2_Micro-CT_Annotations/001_caries.nii",
    ]
    assert not list(tmp_path.rglob("*.part"))


def test_failed_downloads_leave_no_partial_files(tmp_path, monkeypatch):
    def get(url, timeout):
        if url.endswith(".tif"):
            raise HTTPError(url, 404, "Missing", {}, None)
        if url.endswith("_caries.nii"):
            return Response(b"<html>Error</html>")
        return Response(NIFTI)

    monkeypatch.setattr(dataset, "urlopen", get)
    monkeypatch.setattr(dataset.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError) as error:
        dataset.download(tmp_path, ["002"])
    pair = dataset.paths(tmp_path, "002")
    assert pair.mask.name in str(error.value)
    assert pair.xray.name in str(error.value)
    assert pair.ct.exists() and not pair.mask.exists() and not pair.xray.exists()
    assert not list(tmp_path.rglob("*.part"))


def test_keep_corrupt_existing_file_and_report_path(tmp_path, monkeypatch):
    pair = dataset.paths(tmp_path, "003")
    for path in (pair.ct, pair.mask, pair.xray):
        path.parent.mkdir()
        path.write_bytes(b"invalid")
    monkeypatch.setattr(dataset, "urlopen", lambda *a, **k: pytest.fail("overwriting inputs"))
    with pytest.raises(RuntimeError, match="003_tooth.nii"):
        dataset.download(tmp_path, ["003"])
    assert pair.ct.read_bytes() == b"invalid"
