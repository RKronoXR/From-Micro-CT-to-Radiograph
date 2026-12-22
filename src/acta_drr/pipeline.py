"""Register a pair, save a complete case atomically, and replay the fitted geometry."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch

from . import __version__
from .dataset import Pair, paths
from .geometry import Geometry, Pose, projection_matrix
from .inputs import load, read_mask, read_nifti
from .overlays import edge_overlay, lesion_overlay, save_png
from .projector import project_native
from .registration import Fit, fit


@dataclass(frozen=True)
class Settings:
    geometry: Geometry = field(default_factory=Geometry)
    metric: str = "hybrid"
    fast: bool = False
    masks: bool = True
    compact: bool = False


def fingerprint(pair: Pair, masks: bool) -> dict[str, str]:
    files = [pair.ct, pair.xray] + ([pair.mask] if masks else [])
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def flags_for(fitted: Fit, mask_pixels: int | None, has_lesion: bool) -> list[str]:
    """Heuristics for ranking manual review, never a correctness decision."""
    flags = []
    if fitted.ncc < 0.94 or fitted.score < 0.81:
        flags.append("low_similarity")
    if fitted.gap is not None and fitted.gap < 0.02:
        flags.append("close_alternative")
    if fitted.gap is None:
        flags.append("no_distinct_alternative")
    scale = fitted.pose.px_per_voxel / fitted.nominal_scale
    if scale < 0.785 or scale > 1.135 or abs(fitted.pose.pitch_deg) > 49.5:
        flags.append("search_limit")
    if has_lesion and mask_pixels == 0:
        flags.append("empty_projection")
    return flags


def _render(stage, data, pose, geometry, device):
    frame = data.xray.shape
    drr = project_native(data.ct, frame, pose, geometry, device)
    if not np.isfinite(drr).all() or drr.max() <= 0:
        raise ValueError("No projected tooth in the detector frame")
    np.save(stage / "drr.npy", drr)
    save_png(stage / "drr.png", drr / drr.max())
    save_png(stage / "xray.png", data.xray)
    save_png(stage / "edges.png", edge_overlay(data.target, drr))
    if data.mask is None:
        return None
    mask = project_native(data.mask, frame, pose, geometry, device, mask=True)
    save_png(stage / "mask.png", mask)
    save_png(stage / "lesion.png", lesion_overlay(data.xray, mask))
    return int(mask.sum())


def run_case(root: Path, output: Path, case: str, config: Settings, device: str) -> dict:
    """Resume only identical complete results. New runs belong in distinct directories."""
    start = time.perf_counter()
    pair = paths(root, case)
    case = pair.xray.stem
    dest = output / case
    source = fingerprint(pair, config.masks)
    identity = {
        "case": case,
        "version": __version__,
        "inputs_sha256": source,
        "settings": asdict(config),
    }
    if dest.exists():
        required = ["drr.npy", "drr.png", "xray.png", "edges.png", "pose.json"]
        if config.masks:
            required += ["mask.png", "lesion.png"]
        if all((dest / f).is_file() and (dest / f).stat().st_size for f in required):
            previous = json.loads((dest / "pose.json").read_text(encoding="utf-8"))
            # The first expanded-search run predates the optional compact switch.
            previous["settings"].setdefault("compact", False)
            if all(previous.get(k) == v for k, v in identity.items()):
                return previous
        raise FileExistsError(
            f"Incomplete or different result at {dest}. Use a new --out directory."
        )

    data = load(pair, masks=config.masks)
    fitted = fit(
        data,
        config.geometry,
        device=device,
        metric=config.metric,
        fast=config.fast,
        compact=config.compact,
    )
    matrix = projection_matrix(data.ct.shape, fitted.pose, config.geometry)
    output.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output, prefix=".staging-") as tmp:
        stage = Path(tmp) / case
        stage.mkdir()
        count = _render(stage, data, fitted.pose, config.geometry, device)
        has_lesion = data.mask is not None and bool(data.mask.any())
        record = {
            **identity,
            **asdict(fitted),
            "device": device,
            "torch": str(torch.__version__),
            "dpi": data.dpi,
            "shape_xyz": list(data.ct.shape),
            "frame_yx": list(data.xray.shape),
            "voxel_to_pixel": matrix.tolist(),
            "mask_pixels": count,
            "mask_voxels": int(data.mask.sum()) if data.mask is not None else None,
            "flags": flags_for(fitted, count, has_lesion),
            "elapsed_s": round(time.perf_counter() - start, 3),
        }
        text = json.dumps(record, indent=2, allow_nan=False)
        (stage / "pose.json").write_text(text + "\n", encoding="utf-8")
        stage.rename(dest)
    return record


def replay(
    record_path: Path,
    data_root: Path,
    mask_path: Path,
    output: Path,
    device: str,
    *,
    alternative: bool = False,
) -> None:
    """Project a new binary label registered to the original CT without fitting again."""
    record = json.loads(record_path.read_text(encoding="utf-8"))
    pair = paths(data_root, record["case"])
    if fingerprint(pair, False) != {
        k: record["inputs_sha256"][k] for k in (pair.ct.name, pair.xray.name)
    }:
        raise ValueError("CT or radiograph changed since fitting")
    params = record["alternative" if alternative else "pose"]
    if params is None:
        raise ValueError("No distinct alternative recorded")
    mask = read_mask(mask_path, read_nifti(pair.ct))
    image = project_native(
        mask,
        tuple(record["frame_yx"]),
        Pose(**params),
        Geometry(**record["settings"]["geometry"]),
        device,
        mask=True,
    )
    if output.suffix.lower() != ".png" or output.exists():
        raise ValueError("Choose a new PNG output path")
    output.parent.mkdir(exist_ok=True, parents=True)
    save_png(output, image)
