# Next Stage: 3D Geometry Optimization Plan

## Stage objective

Without changing the current label sources, patient coordinates, candidate identity state, or rollback baseline, reduce voxel-block artifacts and improve visual continuity at gaps while retaining traceable records for every completion region.

## Immutable baseline constraints

- The stable version must remain independently openable and reviewable.
- The primary body remains generated from case labels and boundary-constrained completion voxels; it must not become a freehand vessel.
- CCA/ICA remain candidates; a smoother surface cannot upgrade them to medical confirmation.
- An ECA gap cannot be disguised as solved by smoothing or interpolation.
- Every experiment enters an independent directory and cannot overwrite `candidate_3d_viewer_v3.html`.

## Optimization routes

### Iteration 1: surface-generation parameter comparison

Adjust only distance-field smoothing, WindowedSinc, and decimation parameters. Compare:

- Surface point and triangle counts.
- Continuity gate status.
- Repair-voxel ratio against the `5.86%` baseline.
- Label and repair volume changes.
- Whether one unified full-segment surface-generation logic remains in use.

### Iteration 2: gap-confidence layers

Classify gaps as label-connected, short-distance HU-constrained completion, centerline-guided completion, or long uncertain gap. Show their review states separately instead of hiding differences behind one continuity score.

### Iteration 3: ECA and bifurcation support

Find reviewable ECA or bifurcation segmentation evidence. Without reliable evidence, keep ECA outside the body and do not use a geometric prior as a label.

## Promotion conditions

An experiment may replace the current HTML only when all conditions hold:

1. All regression tests pass.
2. The five label connection relationships are no worse than baseline.
3. Centerline coverage does not decrease.
4. Repair ratio does not exceed baseline, or any increase has an explicit audit reason.
5. Surface size is controlled and visual inspection actually shows less blockiness.
6. The comparison list identifies source-label geometry, completion regions, and the unresolved ECA gap.

Otherwise retain the baseline and treat the experiment as a future input.

## Iteration 1 result

`iter_01_surface_smoothing` was completed in an independent directory with Gaussian `0.55 mm`, `36` WindowedSinc iterations, passband `0.015`, and `1%` decimation.

- Continuity gate: `5/5`, passed.
- Centerline coverage: `4/4`, passed.
- Repair ratio: `5.8637%`, unchanged from baseline.
- Surface points: `364455 -> 368632`.
- Triangles: `728170 -> 736524`.
- Promotion: do not replace the main HTML until visual comparison is reviewed.

The experiment HTML and metric comparison are under the case artifact directory at `05_review/optimization_experiments/iter_01_surface_smoothing/`.

## Iteration 2 result

`iter_02_shape_preserving` used Gaussian `0.45 mm`, `44` WindowedSinc iterations, passband `0.010`, and `0.5%` decimation. Labels and completion data remain unchanged; the surface retains more detail.

- Continuity gate: `5/5`, passed.
- Centerline coverage: `4/4`, passed.
- Repair ratio: `5.8637%`, unchanged.
- Surface points: `371311`.
- Triangles: `741882`.
- Promotion: replaced the current main HTML.
- Rollback location: `05_review/baseline_l1_5_candidate_20260815/`.

If manual inspection finds local blockiness or misleading gaps, use iteration 2 as the new baseline. Do not return to an unreviewed earlier experiment.
