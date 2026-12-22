import json

import pytest

from acta_drr.review import build_review


def _case(root, case, score, flags=(), pixels=None):
    pose = {
        "case": case,
        "score": score,
        "ncc": 0.8,
        "gap": None,
        "flags": flags,
        "mask_pixels": pixels,
        "elapsed_s": 1.5,
        "source": "/private/path",
    }
    (root / case).mkdir()
    (root / case / "pose.json").write_text(json.dumps(pose), encoding="utf-8")


def _rows(page):
    data = page.split('id="cases">', 1)[1].split("</script>", 1)[0]
    return json.loads(data)


def test_review_prioritizes_flagged_cases_then_lowest_scores(tmp_path):
    _case(tmp_path, "007", 0.1)
    _case(tmp_path, "005", 0.9, ["ambiguous"], 0)
    _case(tmp_path, "016", 0.4, ["low_score"], 120)
    _case(tmp_path, "draft", 0.0)
    index = build_review(tmp_path)
    assert index == tmp_path / "index.html"
    page = index.read_text(encoding="utf-8")
    rows = _rows(page)
    assert [row["case"] for row in rows] == ["016", "005", "007"]
    assert [row["mask_pixels"] for row in rows] == [120, 0, None]
    assert "/private/path" not in page
    assert "https://" not in page and "http://" not in page


def test_flags_cannot_break_out_of_data_block(tmp_path):
    flag = "</script><script>alert('unsafe')</script>"
    _case(tmp_path, "001", 0.2, [flag])
    page = build_review(tmp_path).read_text(encoding="utf-8")
    assert flag not in page
    assert _rows(page)[0]["flags"] == [flag]


def test_case_id_must_match_image_directory(tmp_path):
    _case(tmp_path, "001", 0.2)
    (tmp_path / "001").rename(tmp_path / "002")
    with pytest.raises(ValueError, match="Case ID"):
        build_review(tmp_path)


def test_empty_review(tmp_path):
    assert _rows(build_review(tmp_path / "results").read_text(encoding="utf-8")) == []


def test_compare_masks_without_changing_primary_report(tmp_path):
    from PIL import Image

    root = tmp_path / "run"
    other = tmp_path / "second run"
    for i, folder in enumerate((root, other)):
        folder.mkdir()
        _case(folder, "001", 0.9, pixels=1)
        path = folder / "001/pose.json"
        row = json.loads(path.read_text())
        row.update(frame_yx=[3, 5], inputs_sha256={"ct": "original"})
        path.write_text(json.dumps(row))
        image = Image.new("L", (5, 3))
        image.putpixel((i, 1), 255)
        image.save(folder / "001/mask.png")
    primary = build_review(root).read_text(encoding="utf-8")
    report = build_review(root, other)
    assert report.name == "comparison.html"
    row = _rows(report.read_text(encoding="utf-8"))[0]
    assert row["mask_dice"] == 0 and row["flags"] == ["mask_shift"]
    assert "mask_shift" in (root / "comparison.csv").read_text(encoding="utf-8")
    assert row["reference"] == "../second%20run/001"
    assert (root / "index.html").read_text(encoding="utf-8") == primary
    path.write_text(path.read_text().replace("original", "changed"))
    with pytest.raises(ValueError, match="Different source"):
        build_review(root, other)
