# From Micro-CT to Radiograph

**Where does a lesion marked in a 3D scan fall on a 2D dental radiograph?** ACTA-DRR estimates the viewing geometry of an extracted tooth, then projects its micro-CT annotation onto the original radiograph's pixel grid.

![Tooth 015. Left, a micro-CT surface reconstruction and axial slice 238. Centre, the 2D radiograph projected from the scan. Right, the actual radiograph of the same tooth.](docs/media/tooth-015.png)

**One tooth, three views.** The first panel shows a surface reconstructed from the micro-CT volume and one of its 300 axial slices. The middle panel is a digitally reconstructed radiograph (DRR) computed from the full volume at the fitted angle. The right panel shows the real radiograph used for alignment. Both 2D images share the same crop and scale. The lesion overlays are off so you can compare the crown, pulp chamber and roots.

*Source: [ACTA-DIRECT v1](https://doi.org/10.48338/VU01-WK8SQN), tooth 015, Ricardo Eugenio Gonzalez Valenzuela, Vrije Universiteit Amsterdam (2024), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Surface rendering, projection, cropping and contrast adjustment for display.*

**Explore the images offline.** [Download the project ZIP](https://github.com/RKronoXR/From-Micro-CT-to-Radiograph/archive/refs/heads/main.zip), extract it and open `docs/index.html` in a browser. Rotate tooth 015, return to its fitted angle, then choose from ten real image pairs and drag the divider to compare them. Switch the lesion masks on and off to see the underlying anatomy. The English and Dutch viewer runs without Python or a server. [Viewer files and build instructions](docs/viewer.md).

The radiograph stays fixed. The software simulates X-ray views of the scan, measures how well each view matches the radiograph and refines the best candidates. It uses the lesion mask only after registration. No training data, model weights, landmarks or manual radiograph labels are required.

[Quick start](#quick-start) · [ACTA-DIRECT v1 and v2](#acta-direct-datasets) · [Review a result](#review-a-result) · [Geometry](docs/method.md) · [Validation](docs/validation.md)

> **Research use.** A nearly symmetric tooth can look well aligned even when a lesion projects onto the wrong side. Check the anatomy and validate lesion locations independently before using the projected masks as reference labels.

## Quick start

Use Python 3.10 or later. The CPU examples were checked with Python 3.12. The synthetic example runs offline after installation.

**Linux or macOS**

```sh
git clone https://github.com/RKronoXR/From-Micro-CT-to-Radiograph.git
cd From-Micro-CT-to-Radiograph
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

**Windows PowerShell**

```powershell
git clone https://github.com/RKronoXR/From-Micro-CT-to-Radiograph.git
cd From-Micro-CT-to-Radiograph
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the following commands from the repository root with the environment active. You can substitute `python -m acta_drr` for `acta-drr` throughout.

```sh
acta-drr demo --device cpu --out runs/demo
acta-drr audit --ids 1 --data runs/demo/synthetic --out runs/demo
```

Open **`runs/demo/index.html`** in a browser and select **Lesion overlay**. The pink contour shows where the simulated lesion projects. The audit should verify one registration and one nonempty binary mask. Use a fresh output directory to repeat the demo.

The simulated tooth has a known orientation of 25° yaw, 8° pitch and 175° roll. The CPU example recovered 24.74°, 8.27° and 175.00°. The simulator and registration share a forward model, so this example checks the implementation under controlled conditions.

## ACTA-DIRECT datasets

Both releases are available from Vrije Universiteit Amsterdam through VU Yoda. Choose the **3D micro-CT annotation** and the **full-tooth radiograph** that correspond to the same scan.

| Release and download | Coverage | Input route | Associated study |
|---|---|---|---|
| [ACTA-DIRECT v1 (2024)](https://doi.org/10.48338/VU01-WK8SQN) | 179 teeth, one view each | `fetch` by tooth ID | [BMC Oral Health](https://doi.org/10.1186/s12903-024-05076-x) |
| [ACTA-DIRECT v2 (2025)](https://doi.org/10.48338/VU01-H5ALYJ) | 227 teeth, five views each, 1,135 full radiographs | Download selected files, then use `stage` for each view | [Clinical Oral Investigations](https://doi.org/10.1007/s00784-025-06672-z) |

### Run v1 tooth 131

```sh
acta-drr fetch --ids 131 --data data/v1
acta-drr fit --ids 131 --data data/v1 --out runs/v1 --device cpu
acta-drr audit --ids 131 --data data/v1 --out runs/v1
```

Open `runs/v1/index.html`. If your network blocks the Yoda download endpoint, use the [v1 record](https://doi.org/10.48338/VU01-WK8SQN) to download the files manually. Put them at the paths below and run the `fit` and `audit` commands.

| Local file | Role |
|---|---|
| `data/v1/1_Micro-CT_scans/131_tooth.nii` | 3D density volume |
| `data/v1/2_Micro-CT_Annotations/131_caries.nii` | 3D annotation on the scan grid |
| `data/v1/3_Radiographs/131.tif` | Fixed grayscale radiograph |

For a subset, use the same selection in all three commands, for example `--ids 1,3-5`. For all 179 cases use `--ids all`. Allow about 4.2 GiB for these v1 inputs and another 1 GiB per run. See [the full comparison protocol](docs/validation.md#reproduce-the-comparison) to reproduce both search configurations.

### Reproduce the projection in the figure

```sh
acta-drr fetch --ids 15 --data data/v1
acta-drr fit --ids 15 --data data/v1 --out runs/figure
acta-drr audit --ids 15 --data data/v1 --out runs/figure
```

Compare `runs/figure/015/drr.png` with `runs/figure/015/xray.png`. Both files retain the full detector frame. The figure above shows a closer crop from the expanded GPU run. The left panel is a surface rendering for visualisation. The DRR uses the underlying voxel densities.

### Run v2 tooth 0180, view 3

1. Open the [v2 record](https://doi.org/10.48338/VU01-H5ALYJ). Select tooth 0180's micro-CT scan, its 3D caries annotation and the third full-tooth TIFF. Exclude the proximal crops.
2. Save copies as `data/raw/0180_tooth.nii`, `data/raw/0180_caries.nii` and `data/raw/0180.3.tif`, or substitute your own paths below. The local filenames are examples. Compressed `.nii.gz` files also work with their original extension.
3. Stage one view in a new directory, fit it and verify the result.

```sh
acta-drr stage --ct data/raw/0180_tooth.nii --xray data/raw/0180.3.tif --mask data/raw/0180_caries.nii --data data/v2/0180-view3
acta-drr fit --ids 1 --data data/v2/0180-view3 --out runs/v2/0180-view3 --device cpu
acta-drr audit --ids 1 --data data/v2/0180-view3 --out runs/v2/0180-view3
```

**Why `--ids 1` for tooth 0180?** The `stage` command checks the input files and copies a single view into a new directory as local case `001`. The directory name preserves the original tooth and view. Keep the same scan and annotation for another angle, change the TIFF and choose new data and output directories. Each view is fitted independently.

For a fit without a lesion annotation, omit `--mask` from `stage` and add `--no-mask` to `fit`. For v1, add `--no-mask` to both `fetch` and `fit`.

## Review a result

Open the run's `index.html` beside its numbered case folders. Use the left and right arrow keys to move through cases. Flagged cases appear first.

| Key | View | What to inspect |
|---|---|---|
| 1 | Projection | Move the opacity slider to compare the digitally reconstructed radiograph (DRR) with the acquired image. |
| 2 | Edges | Look at the crown, root tips and internal boundaries. Cyan marks radiograph edges, orange marks projected edges and white marks overlap. |
| 3 | Lesion overlay | Check that the pink region falls on the intended proximal side. |
| 4 | Mask | Inspect the binary lesion footprint in the full detector frame. |

### Files to reuse

| File | Contents |
|---|---|
| `metrics.csv` | One row per case with scores, pose parameters, review flags, counts and elapsed time |
| `131/pose.json` | Angles, center, scale, 3 × 4 projection matrix, input hashes, settings and a competing pose when available |
| `131/drr.npy` | Float32 line integrals of relative CT density in the original detector frame |
| `131/xray.png`, `131/drr.png`, `131/edges.png` | Display images for alignment review |
| `131/mask.png`, `131/lesion.png` | Binary mask (0 or 255) and overlay when a 3D annotation was supplied |

To replay the v1 projection, choose an unused PNG destination. You can substitute a new 3D annotation with the same shape and affine as the original scan. Add `--alternative` to investigate a competing pose if one was saved.

```sh
acta-drr project --pose runs/v1/131/pose.json --data data/v1 --mask data/v1/2_Micro-CT_Annotations/131_caries.nii --out runs/v1/replay-131.png
```

A positive voxel denotes a lesion, including labels encoded as 3750. A pixel belongs to the projected mask when its center ray crosses a positive-length segment of a labeled voxel. An empty 3D annotation yields an empty mask.

## How to interpret the results

The default search evaluates 432 initial orientations and refines candidates at three resolutions. The objective combines normalized cross-correlation (NCC), local contrast and edge direction. See [geometry and registration](docs/method.md) for the coordinate convention, acquisition assumptions and scoring weights.

| CPU check | Initial NCC | Fitted NCC | Projected lesion pixels |
|---|---:|---:|---:|
| Synthetic demo | 0.96139 | 0.99888 | 587 |
| v1 tooth 131 | 0.96189 | 0.97974 | 29,882 |
| v2 tooth 0180, view 3 | 0.95581 | 0.97524 | 891 |

The v1 input files matched the archived run's hashes. The v2 check used a local NIfTI export and one paired view. Hardware and library versions can change the fitted pose slightly. The [run report](docs/validation.md) lists the tested versions and review criteria.

In a separate run on an NVIDIA DGX Spark (GB10), the expanded search completed 179 v1 cases with a median of **1.275 seconds per case**. Timing excludes download, process startup, final report generation and audit. No matched runtime benchmark against the original implementation is available.

**A high NCC can hide a misplaced lesion.** In v1 case 108, two searches each reached an NCC near 0.967, yet their projected masks had a Dice overlap of just 0.364. NCC measures image similarity. Cross-run Dice measures stability between fits. An audit checks file integrity and reproduces the saved mask. Establishing localization accuracy requires independent anatomical assessment.

## Reproducibility and troubleshooting

- **Hardware.** CPU fitting works without a GPU. For CUDA, install a compatible [PyTorch build](https://pytorch.org/get-started/locally/) in your environment. Check with `python -c "import torch; print(torch.cuda.is_available())"` and select `--device cuda`. Omitting `--device` enables automatic selection.
- **Input geometry.** Use an isotropic 3D NIfTI volume, a single grayscale tooth on a dark background and a mask on the same voxel grid. Keep the native axis order. The defaults assume 0.072 mm voxels, a 425 mm source-to-object distance and a 490 mm source-to-detector distance.
- **Interrupted run.** Repeat the same `fit` command. The program checks completed cases against the inputs, settings and version. Use a new `--out` for a different configuration. Rebuild the viewer with `acta-drr review --out runs/v1`.
- **Search options.** Use `--fast` for previews or `--compact` for the 144-orientation comparison. Keep each run in a separate directory.

Run the offline tests and code checks from the repository root.

```sh
python -m pytest -q
ruff check src tests
ruff format --check src tests
```

## Citation, authorship and license

For the original projection method, cite Gonzalez-Valenzuela RE, Vu QTD, Mettes P, Loos BG, Marquering H and Berkhout E. [Microtomography to traditional dental radiograph: projecting 3-dimensional initial proximal caries lesion annotations for enhanced radiographic delineation](https://doi.org/10.1093/dmfr/twae058). *Dentomaxillofacial Radiology*. 2025, 54(4), 320–328. This repository implements a new registration search. To describe a reproducible experiment, record the Git commit, dataset DOI, case IDs, views, flags and software versions.

Ricardo Gonzalez Valenzuela wrote the original code in its entirety. The new implementation was written with Codex under the supervision of [RKronoXR](https://github.com/RKronoXR).

The [MIT license](LICENSE) applies to the code only. ACTA-DIRECT [v1](https://doi.org/10.48338/VU01-WK8SQN) and [v2](https://doi.org/10.48338/VU01-H5ALYJ) are separate datasets by Ricardo Eugenio Gonzalez Valenzuela, published by Vrije Universiteit Amsterdam under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Cite the release you use, credit its creator, link the license and indicate any changes when sharing derived images.
