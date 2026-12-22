"""Pair and fetch the original 179-tooth ACTA-DIRECT release from VU Yoda."""

from __future__ import annotations

import logging
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import urlopen

BASE_URL = (
    "https://data.yoda.vu.nl:9443/vault-acta-ozi-2023/RICARDO_Dataset%5B1727095741%5D/original/"
)
_LAST_ID = 179
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pair:
    ct: Path
    mask: Path
    xray: Path


def parse_ids(spec: str) -> list[str]:
    """Expand 'all' or inclusive ranges like '3,1-2,001' in first-seen order."""
    numbers: list[int] = []
    if spec.strip().lower() == "all":
        spec = f"1-{_LAST_ID}"
    for token in spec.split(","):
        match = re.fullmatch(r"([0-9]{1,3})(?:-([0-9]{1,3}))?", token.strip())
        if not match:
            raise ValueError(f"Invalid case selection {token!r}. Use e.g. '1,3-5' or 'all'.")
        start, stop = int(match[1]), int(match[2] or match[1])
        if not 1 <= start <= stop <= _LAST_ID:
            raise ValueError(f"Expected ascending case IDs in 1..{_LAST_ID}, got {token!r}")
        numbers.extend(range(start, stop + 1))
    return [f"{number:03d}" for number in dict.fromkeys(numbers)]


def paths(root: Path, case: str) -> Pair:
    """Resolve one tooth by ID, independent of directory listing order."""
    if not re.fullmatch(r"[0-9]{1,3}", case) or not 1 <= int(case) <= _LAST_ID:
        raise ValueError(f"Invalid ACTA-DIRECT case ID {case!r}")
    case = case.zfill(3)
    return Pair(
        root / "1_Micro-CT_scans" / f"{case}_tooth.nii",
        root / "2_Micro-CT_Annotations" / f"{case}_caries.nii",
        root / "3_Radiographs" / f"{case}.tif",
    )


def _check_header(path: Path, suffix: str) -> None:
    """Reject empty transfers and HTML error pages returned with HTTP 200."""
    with path.open("rb") as stream:
        header = stream.read(352)
    if suffix == ".nii":
        valid = len(header) == 352 and (header[344:348] == b"n+1\0" or header[4:8] == b"n+2\0")
    else:
        valid = len(header) >= 8 and header[:4] in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+")
    if not valid:
        raise OSError(f"Invalid {suffix} header")


def _transfer(url: str, dest: Path) -> None:
    with NamedTemporaryFile(dir=dest.parent, suffix=".part", delete=False) as stream:
        temp = Path(stream.name)
    try:
        with temp.open("wb") as stream, urlopen(url, timeout=90) as response:
            shutil.copyfileobj(response, stream, length=1024 * 1024)
            expected = response.headers.get("Content-Length")
            if expected is not None and stream.tell() != int(expected):
                raise OSError(f"Expected {expected} bytes, received {stream.tell()}")
        _check_header(temp, dest.suffix)
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)


def _fetch(root: Path, dest: Path) -> None:
    if dest.exists():
        _check_header(dest, dest.suffix)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = BASE_URL + dest.relative_to(root).as_posix()
    for attempt in range(3):
        try:
            _transfer(url, dest)
            _LOG.info("Fetched %s", dest)
            return
        except (OSError, HTTPException) as exc:
            if isinstance(exc, HTTPError) and exc.code < 500 and exc.code not in (408, 429):
                raise
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def download(root: Path, ids: list[str], *, masks: bool = True, workers: int = 3) -> None:
    """Fetch missing inputs. Preserve successful files for a later retry on partial failure."""
    if not 1 <= workers <= 8:
        raise ValueError("Choose between 1 and 8 download workers")
    targets = []
    for case in ids:
        pair = paths(root, case)
        targets.extend((pair.ct, pair.xray))
        if masks:
            targets.append(pair.mask)
    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(_fetch, root, path): path for path in dict.fromkeys(targets)}
        for job in as_completed(jobs):
            try:
                job.result()
            except (OSError, HTTPException, ValueError) as exc:
                errors.append(f"{jobs[job]}: {exc}")
    if errors:
        raise RuntimeError("Incomplete ACTA-DIRECT inputs:\n" + "\n".join(sorted(errors)))
