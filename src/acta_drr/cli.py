"""Commands for acquiring, fitting, reviewing and reusing a registration."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from . import __version__
from .dataset import download, parse_ids
from .review import build_review

_LOG = logging.getLogger(__name__)


def parser() -> argparse.ArgumentParser:
    app = argparse.ArgumentParser(prog="acta-drr", description=__doc__)
    app.add_argument("--version", action="version", version=__version__)
    commands = app.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="Download original ACTA-DIRECT files from VU")
    fetch.add_argument("--workers", type=int, default=3)
    stage = commands.add_parser("stage", help="Prepare one local view as case 001")
    stage.add_argument("--ct", type=Path, required=True, help="Isotropic NIfTI (.nii or .nii.gz)")
    stage.add_argument("--xray", type=Path, required=True, help="Full grayscale single-tooth TIFF")
    stage.add_argument("--mask", type=Path, help="Caries NIfTI on the CT grid")
    stage.add_argument("--data", type=Path, required=True, help="New directory for this view")
    fit = commands.add_parser("fit", help="Fit a pose and project each requested case")
    fit.add_argument("--metric", choices=["hybrid", "ncc"], default="hybrid")
    fit.add_argument("--parallel", action="store_true", help="Use parallel rays")
    search = fit.add_mutually_exclusive_group()
    search.add_argument("--fast", action="store_true", help="Reduced search for previews")
    search.add_argument(
        "--compact",
        action="store_true",
        help="Original 144 orientations at full refinement resolution",
    )
    fit.add_argument("--voxel-mm", type=float, default=0.072)
    fit.add_argument("--sod-mm", type=float, default=425.0)
    fit.add_argument("--sdd-mm", type=float, default=490.0)
    review = commands.add_parser("review", help="Rebuild the offline viewer from completed cases")
    review.add_argument(
        "--compare", type=Path, help="Second run on identical inputs for mask stability review"
    )
    audit = commands.add_parser("audit", help="Verify inputs, output files and exact mask replay")
    audit.add_argument("--ids", required=True, type=parse_ids, help="e.g. 1,3-8 or all")
    project = commands.add_parser("project", help="Reuse a pose to project a binary mask")
    project.add_argument("--pose", type=Path, required=True)
    project.add_argument("--mask", type=Path, required=True)
    project.add_argument("--alternative", action="store_true")
    project.add_argument("--out", type=Path, required=True, help="New .png path")
    demo = commands.add_parser("demo", help="Fit a synthetic case without downloading data")
    demo.add_argument("--out", type=Path, default=Path("runs/demo"))
    for cmd in (fit, review, audit):
        cmd.add_argument("--out", type=Path, default=Path("runs/default"))
    for cmd in (fetch, fit, project, audit):
        cmd.add_argument("--data", type=Path, default=Path("data"))
    for cmd in (fetch, fit):
        cmd.add_argument("--ids", required=True, type=parse_ids, help="e.g. 1,3-8 or all")
        cmd.add_argument("--no-mask", action="store_true")
    for cmd in (fit, project, demo):
        cmd.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    return app


def _device(name: str) -> str:
    import torch

    if name == "auto":
        name = "cuda" if torch.cuda.is_available() else "cpu"
    if name == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable. Check the PyTorch build or select --device cpu.")
    torch.set_num_threads(min(4, torch.get_num_threads()))
    return name


def execute(args: argparse.Namespace) -> int:
    if args.command == "fetch":
        download(args.data, args.ids, masks=not args.no_mask, workers=args.workers)
        return 0
    if args.command == "stage":
        from .stage import stage_pair

        stage_pair(args.ct, args.xray, args.mask, args.data)
        extra = " --no-mask" if args.mask is None else ""
        print(f'Staged local case 001. Fit with --ids 1 --data "{args.data}"{extra}')
        return 0
    if args.command == "review":
        print(build_review(args.out, args.compare).resolve())
        return 0
    if args.command == "audit":
        from .audit import audit

        audit(args.data, args.out, args.ids)
        return 0

    from .geometry import Geometry
    from .pipeline import Settings, replay, run_case

    device = _device(args.device)
    if args.command == "project":
        replay(args.pose, args.data, args.mask, args.out, device, alternative=args.alternative)
        print(args.out.resolve())
        return 0
    if args.command == "demo":
        from .phantom import make_demo

        args.data = args.out / "synthetic"
        args.ids = ["001"]
        truth = make_demo(args.data)
        print(f"Synthetic ground truth   {truth}")
        settings = Settings()
    else:
        geometry = Geometry(args.voxel_mm, args.sod_mm, args.sdd_mm, args.parallel)
        settings = Settings(geometry, args.metric, args.fast, not args.no_mask, args.compact)
    failures = []
    for case in args.ids:
        try:
            row = run_case(args.data, args.out, case, settings, device)
            _LOG.info(
                "%s  score %.4f  NCC %.4f  %.2fs  %s",
                case,
                row["score"],
                row["ncc"],
                row["elapsed_s"],
                ", ".join(row["flags"]),
            )
        except Exception:  # noqa: BLE001 - isolate independent cases and log full traceback
            _LOG.exception("Case %s failed", case)
            failures.append(case)
    if len(failures) < len(args.ids):
        print(build_review(args.out).resolve())
    if failures:
        _LOG.error("Failed cases  %s", ",".join(failures))
    return int(bool(failures))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    app = parser()
    args = app.parse_args(argv)
    try:
        return execute(args)
    except (OSError, ValueError, RuntimeError) as exc:
        app.error(str(exc))
