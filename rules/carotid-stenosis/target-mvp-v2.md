# Target carotid 3D-tree MVP v2

## Direction correction

The existing v1 result is a candidate-geometry experiment. It starts from an
already prepared `curve_csv`, applies local HU thresholds, and measures a
candidate profile. It does not discover the carotid artery from the 3D CTA
volume. It must therefore not be treated as the final MVP.

The target MVP starts from one complete CTA/TSA series and produces an
inspectable 3D carotid tree, a diameter profile, and a formal stenosis result
when the required anatomy and lumen evidence are available.

## Target logic

```text
complete CTA/TSA DICOM series
  -> reconstruct an ordered 3D volume in patient coordinates
  -> locate the enhanced carotid vascular region in 3D
  -> build a lumen mask and review its anatomy
  -> extract 3D centerlines from the lumen mask
  -> identify root, bifurcation, CCA, ICA, and ECA branches
  -> sample a physical cross-section at every centerline point
  -> calculate diameter/area curves and a normal reference segment
  -> calculate formal stenosis percentage
  -> export tree, measurements, overlays, and provenance
```

The acceptance route must locate the vessel automatically from the
reconstructed 3D volume. A documented seed may exist only as a comparison
diagnostic; it cannot be supplied to the acceptance run. The route must not
use a precomputed full centerline as its main input. The centerline and tree
must be generated from the reconstructed 3D lumen candidate.

## Stages and required outputs

| Stage | Input | Required operation | Required output |
| --- | --- | --- | --- |
| T0 Source binding | DICOM directory and exact `SeriesInstanceUID` | Read all slices, preserve SOP IDs, order by patient-space position. | `series_manifest.json` |
| T1 3D reconstruction | Ordered slices and DICOM geometry | Build a physical volume with spacing, orientation, and coordinate transform. | `volume_index.json`, 3D preview |
| T2 Vessel localization | 3D volume and optional seed/endpoint | Restrict the search to the neck/carotid region and connect contrast-enhanced vascular voxels. | `vessel_candidate_mask.npz`, localization overlay |
| T3 Lumen validation | Candidate vessel mask | Remove bone/soft tissue/other vessels and record manual or expert review. | `lumen_mask.npz`, review status |
| T4 Centerline extraction | Validated or reviewed lumen mask | Extract a continuous 3D centerline with physical coordinates. | `centerline_points.csv`, centerline overlay |
| T5 Tree topology | Centerline graph and landmarks | Identify root, bifurcation, CCA, ICA, and ECA; label every branch. | `carotid_tree.json`, `tree_nodes.csv`, `tree_edges.csv` |
| T6 Diameter profile | Lumen mask and centerline | Sample planes orthogonal to the local tangent and measure lumen area/diameter at every point. | `diameter_profile.csv`, diameter overlay |
| T7 Formal measurement | Validated anatomy and profile | Select the fixed normal reference segment and calculate the formal percentage. | `final_measurement.json` |
| T8 Audit package | All stage outputs | Bind every result to case, series, SOP, coordinates, parameters, and warnings. | `result.json`, report, review images |

## Formal measurement contract

For each confirmed branch, the final result must contain:

```text
minimum_lumen_diameter_mm
reference_diameter_mm
minimum_location_mm
reference_segment_start_mm
reference_segment_end_mm
stenosis_percent
```

The percentage is calculated only after the reference segment has been fixed:

```text
stenosis_percent =
  (1 - minimum_lumen_diameter_mm / reference_diameter_mm) * 100
```

The current v1 percentile-based reference is only a proxy and cannot be used
for this field. If any required evidence is missing, `stenosis_percent` must be
`null` and the result status must be `NOT_EVALUABLE`.

## Target final package

```text
target-mvp-v2/<case_id>/
├── 00_source/series_manifest.json
├── 01_volume/volume_index.json
├── 02_vessel_localization/vessel_candidate_mask.npz
├── 02_vessel_localization/localization_overlay.png
├── 03_lumen/lumen_mask.npz
├── 03_lumen/lumen_review.png
├── 04_centerline/centerline_points.csv
├── 04_centerline/centerline_overlay.png
├── 05_tree/carotid_tree.json
├── 05_tree/tree_nodes.csv
├── 05_tree/tree_edges.csv
├── 06_measurement/diameter_profile.csv
├── 06_measurement/diameter_overlay.png
├── 07_final/final_measurement.json
└── result.json
```

## Acceptance criteria for the one-case MVP

The one-case MVP is accepted only if:

1. The 3D volume is reconstructed from the complete target series, not from a
   selected 2D slice subset.
2. The candidate vessel mask and lumen review show why the region belongs to
   the carotid anatomy.
3. The centerline is generated from the 3D lumen mask and retains patient-space
   coordinates.
4. The tree has explicit root, bifurcation, CCA, ICA, and ECA labels, or marks
   each missing label as `NOT_EVALUABLE`.
5. Every branch point has a physical diameter/area value or a recorded failure.
6. The final percentage uses a validated normal reference segment; otherwise
   it remains `null` rather than using a proxy.
7. All intermediate files and source SOP identifiers are available for review.

## Current status against this target

| Target capability | Current v1 status |
| --- | --- |
| Full 3D volume and source coordinates | Engineering prototype available |
| Automatic carotid localization | Not achieved; generic HU mask is mixed |
| Validated lumen mask | Not achieved |
| 3D anatomical centerline | Candidate only and seeded by an existing curve |
| Carotid tree with anatomical labels | Not achieved |
| Per-point physical diameter | Candidate equivalent-area/orthogonal proxy |
| Formal stenosis percentage | Not evaluable |

The next implementation task is therefore T2-T5 on `0350623919`: create and
review a carotid lumen mask, then regenerate the centerline and tree from that
mask. Continuing to tune the current `curve_csv` thresholds will not satisfy
the target MVP.

## Implemented 3D-first runner

The first 3D-first engineering implementation is
`measurement/run_target_mvp_v2.py`. It has a different input contract from
the old v1 route:

```text
complete TSA SeriesInstanceUID
  -> full ordered 3D volume
  -> traceable review seed
  -> seed-guided 3D candidate mask
  -> skeleton-derived candidate centerline
  -> orthogonal candidate diameter profile
  -> explicit carotid-tree review scaffold
```

The acceptance runner reconstructs the full 3D volume first, then performs an
automatic bounded-motion track search using component shape, contrast, local
bone-context penalty, spatial side priors, and cross-slice continuity. The file
`config/mvp-seed-0350623919.json` is retained only for comparison diagnostics;
it is not part of the acceptance route and is not an anatomical ground-truth
label. The runner therefore writes the tree labels and formal stenosis
percentage as `NOT_EVALUABLE` until the automatic candidate passes lumen and
anatomy gates.

Example execution:

```powershell
python rules/carotid-stenosis/measurement/run_target_mvp_v2.py `
  --case-id 0350623919 `
  --cab-dir <expanded-scan-directory> `
  --series-uid 2.16.840.1.113669.632.21.1401581570.2685747106.18791947372579301 `
  --output-dir artifacts/target-mvp-v2/0350623919
```

This deliberately makes the current boundary visible: the automatic route
generates a 3D candidate tree and candidate diameter curve from the volume,
but they are not yet a validated carotid tree or a medical measurement.
