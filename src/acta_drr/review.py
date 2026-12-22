"""Generate a portable, offline viewer for a directory of completed registrations."""

import csv
import json
import os
from pathlib import Path
from urllib.parse import quote

_FIELDS = ("case", "score", "ncc", "gap", "flags", "mask_pixels", "elapsed_s")


def _compare(reference: Path, folder: Path, pose: dict) -> dict:
    """Only compare masks in the identical detector frame, from identical source files."""
    import numpy as np
    from PIL import Image

    other = reference / folder.name
    previous = json.loads((other / "pose.json").read_text(encoding="utf-8"))
    if (
        previous["case"] != pose["case"]
        or previous["frame_yx"] != pose["frame_yx"]
        or previous["inputs_sha256"] != pose["inputs_sha256"]
    ):
        raise ValueError(f"Different source images for {folder.name}")
    dice = None
    if pose["mask_pixels"] is not None:
        with Image.open(folder / "mask.png") as first, Image.open(other / "mask.png") as second:
            a, b = np.asarray(first) > 0, np.asarray(second) > 0
        if a.shape != b.shape or list(a.shape) != pose["frame_yx"]:
            raise ValueError(f"Different mask dimensions for {folder.name}")
        total = int(a.sum() + b.sum())
        if total:
            dice = 2 * int((a & b).sum()) / total
    relative = Path(os.path.relpath(other, folder.parent)).as_posix()
    return {"reference": quote(relative), "mask_dice": dice}


def build_review(root: Path, compare: Path | None = None) -> Path:
    """Write a review queue. Keep images on disk and load only the active pair."""
    rows = []
    metrics = []
    for path in root.glob("[0-9][0-9][0-9]/pose.json"):
        pose = json.loads(path.read_text(encoding="utf-8"))
        if pose["case"] != path.parent.name:
            raise ValueError(f"Case ID does not match directory in {path}")
        row = {key: pose[key] for key in _FIELDS}
        if compare:
            row.update(_compare(compare, path.parent, pose))
            if row["mask_dice"] is not None and row["mask_dice"] < 0.8:
                row["flags"] = [*row["flags"], "mask_shift"]
        rows.append(row)
        metrics.append(
            {
                **row,
                "flags": " | ".join(row["flags"]),
                "initial_ncc": pose.get("initial_ncc"),
                "mask_voxels": pose.get("mask_voxels"),
                **pose.get("pose", {}),
            }
        )

    rows.sort(key=lambda row: (not row["flags"], row["score"], row["case"]))
    # Even inside a JSON data block, the HTML parser recognizes a closing script tag.
    data = json.dumps(rows, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    root.mkdir(exist_ok=True, parents=True)
    csv_name = "comparison.csv" if compare else "metrics.csv"
    if metrics:
        with (root / csv_name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(metrics[0]))
            writer.writeheader()
            writer.writerows(sorted(metrics, key=lambda row: row["case"]))
    index = root / ("comparison.html" if compare else "index.html")
    index.write_text(
        _PAGE.replace("metrics.csv", csv_name).replace("__CASES__", data), encoding="utf-8"
    )
    return index


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ACTA-DIRECT · Registration review</title>
<style>
:root { color-scheme:dark; --muted:#a3b8c5; --line:#2a414e; --accent:#74e0cb }
* { box-sizing:border-box }
body { margin:auto; padding:16px clamp(12px,3vw,48px); max-width:1440px; background:#0b141c;
  color:#edf7fb; font:15px/1.45 system-ui,sans-serif; font-variant-numeric:tabular-nums }
[hidden] { display:none !important }
header,nav,section,footer,.row { display:flex; align-items:center; flex-wrap:wrap; gap:10px }
header,footer,.row { justify-content:space-between }
header { border-bottom:1px solid var(--line); padding-bottom:12px }
h1 { margin:0; font-size:clamp(16px,2vw,21px); font-weight:550; letter-spacing:-.02em }
h1 span { color:var(--accent); padding-right:.6em; font-weight:750 }
a { color:var(--accent); text-underline-offset:3px }
small,footer,section,figcaption { font-size:13px; color:var(--muted) }
nav { padding:14px 0 }
button,select { color:inherit; font:inherit; border:1px solid #405462; border-radius:6px;
  background:#142733; cursor:pointer; padding:6px 11px; min-height:36px }
button:enabled:hover,select:hover { border-color:var(--accent) }
button:disabled { opacity:.4; cursor:default }
button[aria-pressed=true] { border-color:var(--accent); color:#09171e;
  background:var(--accent); font-weight:600 }
:focus-visible { outline:2px solid #fff; outline-offset:3px }
input { accent-color:var(--accent); vertical-align:middle }
section { gap:8px 20px; margin-bottom:12px }
strong { color:#fff; font-weight:600; padding-left:3px }
#flags { color:#ffbb74; overflow-wrap:anywhere }
article { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px }
figure { margin:0; background:#111f2a; border:1px solid var(--line);
  border-radius:9px; overflow:hidden }
figcaption { padding:8px 12px }
.frame { display:grid; height:clamp(240px,calc(100dvh - 315px),820px); background:#000 }
img { grid-area:1/1; width:100%; height:100%; min-height:0; object-fit:contain }
article[data-loading] img { visibility:hidden }
footer { margin-top:12px; gap:4px 20px }
footer p { margin:0; max-width:90ch }
details { margin-top:12px; color:var(--muted); font-size:13px }
summary { cursor:pointer }
.cyan { color:#60d7ff } .orange { color:#ffb36b } .white { color:white }
@media (max-width:720px) {
  article { grid-template-columns:1fr } .frame { height:54dvh }
  nav { gap:6px } button,select { padding:5px 8px; font-size:14px }
}
</style>
</head>
<body>
<header>
  <h1><span>ACTA-DIRECT</span> Registration review</h1>
  <small id="count"></small>
</header>
<noscript>Enable JavaScript locally to compare the exported images.</noscript>
<main hidden>
  <div class="row">
    <nav aria-label="Cases">
      <button id="prev" aria-label="Previous case">←</button>
      <select id="queue" aria-label="Select case"></select>
      <button id="next" aria-label="Next case">→</button>
      <label><input id="filter" type="checkbox"> Flagged only</label>
    </nav>
    <nav aria-label="Comparison image">
      <button data-image="drr">Projection</button>
      <button data-image="edges">Edges</button>
      <button data-image="lesion">Lesion overlay</button>
      <button data-image="mask">Mask</button>
      <label id="switcher" hidden><input type="checkbox" id="other"> Other run</label>
    </nav>
  </div>
  <section aria-label="Registration metrics" aria-live="polite">
    <span>Fit score <strong id="score"></strong></span>
    <span>NCC <strong id="ncc"></strong></span>
    <span>Score gap <strong id="gap"></strong></span>
    <span>Mask pixels <strong id="pixels"></strong></span>
    <span id="stability" hidden>Mask Dice <strong id="dice"></strong></span>
    <span id="flags"></span>
    <a target="_blank" rel="noopener" id="pose">Pose JSON ↗</a>
    <a href="metrics.csv" download>All metrics ↓</a>
  </section>
  <p role="alert" id="error" hidden>Image unavailable. Check this case’s exported PNG files.</p>
  <article>
    <figure>
      <figcaption class="row"><strong id="title"></strong>
        <a id="original" target="_blank" rel="noopener">Open radiograph ↗</a>
      </figcaption>
      <div class="frame"><img id="fixed" alt="Acquired radiograph"></div>
    </figure>
    <figure>
      <figcaption class="row"><strong id="label"></strong>
        <a id="export" target="_blank" rel="noopener">Open image ↗</a>
      </figcaption>
      <div class="frame">
        <img id="underlay" alt="">
        <img id="moving" alt="Comparison">
      </div>
    </figure>
  </article>
  <footer>
    <p id="legend" hidden>Edges · <span class="cyan">Radiograph</span> /
      <span class="orange">Projection</span> / <span class="white">Overlap</span></p>
    <p id="contour" hidden>Pink marks the projected 3D lesion annotation.</p>
    <label>Projection opacity <input id="blend" type="range" min="0" max="100" value="100">
      <output for="blend" id="opacity">100%</output></label>
    <p>← → Change case · 1–4 Switch image</p>
  </footer>
  <details>
    <summary>Reading the results</summary>
    <p>Flagged cases appear first, then unflagged cases. Each group starts with the lowest
    fit score. NCC measures normalized cross-correlation. A small score gap means competing
    poses fit similarly. N/A means the measurement is unavailable.</p>
    <p>Check crown, root and internal boundaries. Symmetry can hide an incorrect orientation
    even with a high score. These scores cannot establish lesion localization accuracy.</p>
    <p id="compareHelp" hidden>Other run switches the right image only. Fit metrics and pose
    describe the main run. Mask Dice measures agreement between runs, with 1 for identical
    nonempty masks. A value below 0.80 triggers manual review.</p>
  </details>
</main>
<script type="application/json" id="cases">__CASES__</script>
<script>
const byId = id => document.getElementById(id);
const cases = JSON.parse(byId('cases').textContent);
const buttons = [...document.querySelectorAll('[data-image]')];
const queue = byId('queue'), filter = byId('filter'), blend = byId('blend');
const panel = document.querySelector('article');
const flagged = cases.filter(row => row.flags.length);
let rows, mode = buttons[0], generation = 0;

function render() {
  const row = rows[queue.selectedIndex];
  const id = row.case;
  const comparing = Boolean(row.reference);
  for (const key of ['switcher', 'stability', 'compareHelp']) byId(key).hidden = !comparing;
  const other = comparing && byId('other').checked;
  byId('dice').textContent = row.mask_dice?.toFixed(3) ?? 'N/A';
  byId('prev').disabled = queue.selectedIndex === 0;
  byId('next').disabled = queue.selectedIndex === rows.length - 1;
  for (const key of ['score', 'ncc', 'gap']) {
    byId(key).textContent = row[key]?.toFixed(4) ?? 'N/A';
  }
  byId('pixels').textContent = row.mask_pixels?.toLocaleString() ?? 'N/A';
  byId('flags').textContent = row.flags.join(' · ').replaceAll('_', ' ');
  byId('pose').href = id + '/pose.json';
  byId('title').textContent = 'Case ' + id + ' · Radiograph';
  buttons[2].disabled = buttons[3].disabled = row.mask_pixels === null;
  if (mode.disabled) mode = buttons[0];
  buttons.forEach(b => b.setAttribute('aria-pressed', b === mode));
  const view = mode.dataset.image;
  byId('label').textContent = mode.textContent + (other ? ' · Other run' : '');
  byId('legend').hidden = view !== 'edges';
  byId('contour').hidden = view !== 'lesion';
  blend.parentElement.hidden = view !== 'drr';
  byId('moving').style.opacity = view === 'drr' ? blend.value / 100 : 1;
  byId('moving').alt = mode.textContent;

  // Never show a new case with a previous image while switching quickly.
  const token = ++generation;
  panel.dataset.loading = '';
  byId('error').hidden = true;
  byId('original').href = byId('fixed').src = byId('underlay').src = id + '/xray.png';
  byId('export').href = byId('moving').src = (other ? row.reference : id) + '/' + view + '.png';
  Promise.all([...panel.querySelectorAll('img')].map(img => img.decode())).then(() => {
    if (token === generation) delete panel.dataset.loading;
  }).catch(() => {
    if (token === generation) byId('error').hidden = false;
  });
}

function populate() {
  const current = queue.value;
  rows = filter.checked ? flagged : cases;
  queue.replaceChildren(...rows.map(row =>
    new Option('Case ' + row.case + (row.flags.length ? ' •' : ''), row.case)));
  if (rows.some(row => row.case === current)) queue.value = current;
  render();
}

blend.oninput = () => {
  byId('moving').style.opacity = blend.value / 100;
  byId('opacity').textContent = blend.value + '%';
};
filter.onchange = populate;
byId('other').onchange = render;
queue.onchange = render;
byId('prev').onclick = () => { queue.selectedIndex--; render(); };
byId('next').onclick = () => { queue.selectedIndex++; render(); };
buttons.forEach(b => b.onclick = () => { mode = b; render(); });
byId('count').textContent = cases.length + ' cases · ' + flagged.length + ' flagged';
if (cases.length) {
  document.querySelector('main').hidden = false;
  filter.disabled = !flagged.length;
  filter.checked = false;
  blend.value = 100;
  populate();
  document.addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.target.matches('input,select')) return;
    if (e.key === 'ArrowLeft') byId('prev').click();
    if (e.key === 'ArrowRight') byId('next').click();
    if (/^[1-4]$/.test(e.key)) buttons[Number(e.key) - 1].click();
  });
} else {
  byId('count').textContent = 'No completed registrations';
}
</script>
</body>
</html>
"""
