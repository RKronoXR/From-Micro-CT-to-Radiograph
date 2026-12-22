# Interactive image explorer

Open [index.html](index.html) **from the extracted project folder** with its scripts, style sheet and media still alongside it. GitHub displays the HTML source when you browse the file on the repository website. The viewer runs locally without a network connection. Only external links require internet access.

## Controls

- Drag the 3D surface or focus it and press the arrow keys to rotate tooth 015. **Align to X-ray** returns the model to the fitted orientation. The source and rays are schematic. Rotation affects only the surface display. The detector image and computed projection stay fixed.
- Select a tooth. Drag the divider to compare the acquired image on the left with its digitally reconstructed radiograph on the right. Focus the divider and press **Home** for the full projection or **End** for the full radiograph.
- Turn **Show lesion masks** off to inspect anatomy. The small inset shows one axial slice. The detector mask projects the entire 3D annotation. Case 047 has no positive labels.
- Switch between EN and NL at any point. Automatic rotation starts paused when the browser requests reduced motion.

## Build a portable copy

With Node.js 18 or later, from the repository root run

```sh
node docs/build.mjs
```

Open `From-Micro-CT-to-Radiograph.html`. This single file embeds the styles, scripts, surface and images. No package installation is required to build it. To change the output location, pass a filename as the last argument.

## Where the images come from

The ten pairs below are from [ACTA-DIRECT v1](https://doi.org/10.48338/VU01-WK8SQN), Ricardo Eugenio Gonzalez Valenzuela, Vrije Universiteit Amsterdam (2024). The images, mesh and figure are adaptations under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The MIT licence covers software. The ACTA AI-Lab marks identify the project and are separate from the software licence.

The 2D results use the [expanded search](validation.md). NCC is the normalised cross-correlation measured on the registration window. Positive pixels are counted in the binary mask before adding a visible contour. The displayed copies are for inspection. Use the lossless masks and numeric outputs of the registration for analysis.

| Tooth | Axial slice (1-based) | Crop (left, top, right, bottom) | NCC | Positive pixels |
|---|---:|---|---:|---:|
| 015 | 238 / 300 | 78, 178, 564, 1070 | 0.98295 | 6,218 |
| 019 | 193 / 256 | 167, 170, 608, 925 | 0.96019 | 19,416 |
| 032 | 220 / 287 | 164, 274, 583, 1104 | 0.96817 | 16,589 |
| 047 | 180 / 236 | 191, 302, 716, 1044 | 0.96798 | 0 |
| 060 | 201 / 269 | 320, 221, 714, 1024 | 0.98140 | 9,205 |
| 086 | 182 / 239 | 214, 324, 516, 1033 | 0.98687 | 6,547 |
| 108 | 241 / 300 | 249, 238, 560, 1133 | 0.96673 | 1,048 |
| 131 | 193 / 260 | 260, 276, 676, 1068 | 0.97974 | 29,884 |
| 162 | 160 / 209 | 267, 214, 721, 975 | 0.95537 | 8,666 |
| 179 | 229 / 315 | 306, 130, 800, 1053 | 0.97321 | 6,976 |

The original TIFF, DRR and projected mask use the same zero-based crop, excluding the right and bottom bounds. Display copies use separate contrast windows, with the 99.9th percentile of positive values as the white point. DRRs use a display exponent of 0.88. Each section is the transpose of the native array at the selected second-axis index. For teeth 131 and 162, the section and annotation are rotated together by 180 degrees. Images are encoded as WebP and overlays as PNG. The viewer blends each greyscale preview with a navy background in CSS. The stored images and numerical results are unchanged.

The 3D model illustrates a smoothed isosurface. Pink surface highlights indicate vertices within 2.7 voxels of an annotated voxel. The projection uses the original volumetric annotation, independently of this display surface. To regenerate the mesh from the two original NIfTI files of case 015, install the package using the [quick start](../README.md#quick-start) and run

```sh
acta-drr fetch --ids 15 --data data/v1
python docs/surface.py data/v1
```

The script verifies the two input hashes before writing `docs/mesh.js`. Rebuild the portable page after regenerating the mesh.
