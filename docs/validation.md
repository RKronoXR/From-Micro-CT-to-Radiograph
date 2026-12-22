# ACTA-DIRECT v1 run report

**179 of 179 radiographs registered on the DGX Spark.** Both searches produced 179 complete sets of outputs. Each run passed the source-hash, matrix, frame, image integrity and exact binary-mask replay checks. There were 98 nonempty masks and 81 genuinely empty source annotations. All outputs have 868 columns and 1196 rows.

These results come from two ACTA-DRR 0.2.0 runs on the same input pairs. The compact and expanded configurations use the same registration code. This comparison measures sensitivity to search settings. A timing comparison against the implementation from the [original study](https://doi.org/10.1093/dmfr/twae058) would require a separate benchmark.

## Reproduce the comparison

From the [installed package](../README.md), fetch the v1 data once and run each search in its own output directory. For a smaller trial, replace every `--ids all` with `--ids 1,108,148` and use separate output directories for the trial. Replace `--device cuda` with `--device cpu` on a machine without a CUDA-enabled PyTorch build.

```sh
acta-drr fetch --ids all --data data
acta-drr fit --ids all --data data --out runs/expanded --device cuda
acta-drr fit --ids all --data data --out runs/compact --compact --device cuda
acta-drr audit --ids all --data data --out runs/expanded
acta-drr audit --ids all --data data --out runs/compact
acta-drr review --out runs/expanded --compare runs/compact
```

Open `runs/expanded/comparison.html` and keep both output directories together. The viewer reads the second run through relative paths. `runs/expanded/comparison.csv` contains the primary metrics, review flags and paired mask Dice. Small numerical differences across devices or software versions can change the winning pose when candidates score similarly.

## Review queue

The comparison viewer and `comparison.csv` prioritize 18 cases. The primary run alone flagged 10. Comparison against a second search identified 8 more.

| Reason | Cases | What to check |
|---|---|---|
| Mask Dice below 0.80 across runs | 001, 038, 055, 064, 103, 108, 123, 148 | Toggle **Other run** in the lesion view. Check proximal side and location relative to enamel. |
| Low image similarity | 120, 159, 168 | Inspect crown outline, root tips and internal boundaries. Case 168 had a 1 dpi tag and used height-based initialization. |
| Close competing orientation | 022, 023, 044, 110, 126, 127, 165 | Inspect the pose gap and use `project --alternative` to test the runner-up. |

Cases **148 and 001** had the smallest cross-run Dice, about 0.059 and 0.060. Case **108** had Dice 0.364 even though both poses had intensity NCC near 0.967. Treat these projections as unresolved until anatomically reviewed. The median cross-run Dice across the 98 nonempty masks was 0.994. The comparison leaves Dice undefined when both masks are empty.

## Measurements

| Measurement | Compact search | Expanded search |
|---|---:|---:|
| Initial orientations | 144 | 432 |
| Median initial NCC | 0.94058 | 0.94614 |
| Median fitted NCC | 0.97832 | 0.97831 |
| Median hybrid score | 0.90649 | 0.90733 |
| Median seconds per case | 1.191 | 1.275 |

The expanded search is the default. It tests ±16° in-plane tilt around both crown directions before pruning. Relative to the compact run, 10 cases improved by more than 0.005 in hybrid score. Cases 108 and 146 declined by more than 0.005. For comparability, all primary results use the same search settings. Repeating the compact preset on 001, 108 and 148 reproduced the original fit scores and mask pixel counts.

Within the expanded run, refinement improved NCC in 177 cases. Cases 125 and 167 declined slightly in NCC during optimization of the combined objective. The sum of recorded per-case times was 225.1 seconds, excluding download, process startup, final report generation and audit. Performance depends on GPU load, software versions and storage.

These measurements describe an engineering check on the same collection used for tuning. The image similarity is evaluated on the processed registration window. Replaying a mask verifies implementation consistency. Agreement between runs measures sensitivity to initialization. None of these measurements establishes lesion localization error against independent ground truth. The real projections have not undergone expert visual validation.

## Environment and checks

The Spark used an NVIDIA GB10 with PyTorch 2.14.0+cu130, NumPy 2.5.3, SciPy 1.18.1, nibabel 5.4.2 and Pillow 10.2.0. The Windows CPU check used Python 3.12 and PyTorch 2.16.0+cpu.

On the synthetic example, the expanded CPU fit recovered yaw 24.74°, pitch 8.27° and roll 175.00° against 25°, 8° and 175°. The center was within 0.23 pixels of truth and the fitted scale was 2.703 pixels per voxel against 2.700. Synthetic data use the same forward model, so this is a controlled regression test. Separate tests check analytic point projections and the silhouette of a single oblique voxel, including all 14 intersecting pixel centers.

### Single-case CPU checks

These are separate checks on local files using Python 3.12.14, PyTorch 2.16.0+cpu, NumPy 2.5.5, SciPy 1.18.1, nibabel 5.5.0 and Pillow 13.0.0. Both fits used the expanded search and passed `acta-drr audit`.

| Input | Initial NCC | Fitted NCC | Positive voxels | Projected pixels |
|---|---:|---:|---:|---:|
| v1, tooth 131 | 0.96189 | 0.97974 | 40,594 | 29,882 |
| v2, tooth 0180, view 3 | 0.95581 | 0.97524 | 717 | 891 |

For v1, all three input hashes matched the archived GPU run. That run projected 29,884 pixels. The two-pixel difference illustrates why an exact replay of a saved pose and a fresh optimization on another device are separate checks.

For v2, the local scan was exported to NIfTI on the annotation grid and paired with its full single-tooth TIFF. This check covers one local view. The v1 summary above excludes v2 entirely.

Run the offline test suite with `python -m pytest -q`. See the [README](../README.md) for a single-case example.
