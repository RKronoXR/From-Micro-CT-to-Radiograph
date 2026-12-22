# Geometry and registration

## Coordinate convention

The detector uses zero-based column and row coordinates `(u, v)` that increase right and down. Integers denote pixel centers. Native NIfTI indices `(i, j, k)` refer to arrays in the order returned by nibabel. Voxel centers are also integer indexed. The saved matrix acts on native indices, so do not reorient or transpose the volume before applying it.

For a centered voxel coordinate `p = [i,j,k] − (shape_xyz−1)/2`, let `[X,Y,Z] = Rz(roll) Rx(pitch) Ry(yaw) p`. The angles are right-handed and stored in degrees. The camera looks along positive Z. With scale `s` in pixels per voxel at the isocenter, fitted projected center `(cx,cy)` and `d = voxel_mm / sod_mm`, the projection is

```text
u = cx + s X / (1 + d Z)
v = cy + s Y / (1 + d Z)
```

For parallel rays, set `d = 0`. Multiply `voxel_to_pixel` by `[i,j,k,1]` and divide the first two components by the third to obtain the same coordinates. The saved six variables describe an effective view with the source on the CT center axis. They cannot establish a unique physical calibration from one image.

The [acquisition study](https://link.springer.com/article/10.1186/s12903-024-05076-x) reports 72 µm isotropic micro-CT voxels, a source-to-object distance of 425 mm and an object-to-sensor distance of 65 mm. Together these imply a 490 mm source-to-detector distance. Some distributed NIfTI headers have unit spacing with unknown units, so physical scale comes from the acquisition settings.

The code estimates an initial scale from the radiographic tooth height divided by the occupied longitudinal extent of the CT in voxels. When the TIFF resolution tag falls within 600 to 1100 dpi, the nominal scale is `voxel_mm * sdd_mm / sod_mm * dpi / 25.4`. In that case the code multiplies the height-based estimate by 1.025 and clips it to 88% to 104% of the nominal scale. Otherwise the height-based estimate itself becomes the nominal scale. Refinement constrains the scale to 78% to 114% of nominal. The source-to-object distance also controls perspective.

## Computation

1. Read the native scan, check isotropy, clip negative values and normalize by its maximum. Keep the original grayscale TIFF depth through preprocessing. Isolate the largest bright component on the dark background and pad its box by 13% of its longest edge. Square-root compression of the normalized radiograph increases the weight of faint root details.
2. Score 432 starting orientations in batches. The search covers a full turn around the longitudinal y axis in 15° steps, three pitches and six roll values spanning both crown directions. Align projected intensity centroids, then keep up to 12 starts separated by 30° in rotation space.
3. Render divergent rays by trilinear sampling in PyTorch. Optimize six pose parameters using batched Adam updates at 64, 120 and 208 pixels on the longest ROI edge. Keep each trajectory's best pose and prune similar orientations between levels. The final candidate gap compares retained poses at least 24° apart. It is a heuristic and can miss alternatives.
4. The default score combines normalized cross-correlation (NCC) with local contrast and signed gradients. The detail weight grows from 20% to 46% during refinement. At the final level, intensity NCC contributes 54%, contrast 18.4% and directional gradient agreement 27.6%. Both reported NCC values use the same final-resolution window and transformed target. Initial NCC uses the highest-ranked coarse seed before gradient refinement.
5. Render the winning pose on the full detector in row tiles, using at most 0.8 voxel between depth samples along camera Z. Line integrals include the oblique path length. The simulator models relative attenuation and omits spectral calibration, detector response and scatter.
6. Apply the same rays to positive annotation voxels only. The CPU computes ray–box intersections in bounded batches to avoid losing tiny lesions to depth sampling. A detector pixel is foreground if its center ray crosses a positive-length portion of any labeled voxel. Adjacent voxel hits merge. Mask projection neither interpolates class values nor contributes to registration.

## Interpretation and experiments

The default review rules flag NCC below 0.94, a score below 0.81, a distinct competitor within 0.02 score units, no distinct competitor, a solution near the search limits or a nonempty label whose projection is empty. These thresholds prioritize inspection and have no validated diagnostic meaning.

For a controlled comparison with the [published ACTA-DIRECT registration study](https://doi.org/10.1093/dmfr/twae058), vary geometry and similarity while keeping this implementation's search fixed. These switches do not reproduce the study's full optimizer.

```sh
acta-drr fit --ids 1-5 --out runs/parallel-ncc --parallel --metric ncc
acta-drr fit --ids 1-5 --out runs/cone-ncc --metric ncc
acta-drr fit --ids 1-5 --out runs/parallel-hybrid --parallel
acta-drr fit --ids 1-5 --out runs/cone-hybrid
```

Use independent landmarks, expert assessment or held-out correspondence measurements to compare localization. Scores from different objectives cannot be ranked directly. In particular, symmetry can produce high similarity despite a clinically important side reversal.
