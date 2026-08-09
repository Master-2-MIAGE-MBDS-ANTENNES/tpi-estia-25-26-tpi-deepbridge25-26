---
name: deepbridge-stenosis-measurement
description: Design, implement, or review carotid stenosis measurement logic for DeepBridge. Use when converting segmentation masks into lumen areas, diameters, centerlines, left/right stenosis percentages, NASCET-like measurements, confidence scores, or clinically explainable API/viewer outputs.
---

# DeepBridge Stenosis Measurement

## Overview

Treat stenosis measurement as a geometric and clinical measurement problem, not just a segmentation score. Outputs must be explainable and marked as research assistance, not diagnosis.

## Preferred Measurement Flow

The route is three-dimensional first. Do not start from a precomputed 2D
curve as the main input.

1. Bind the complete CTA/TSA `SeriesInstanceUID` and preserve each SOP UID.
2. Reconstruct the ordered 3D volume in patient coordinates.
3. Locate the carotid candidate region automatically in 3D. A manual seed may
   be used only for a diagnostic comparison run, never for MVP acceptance.
4. Build and review a lumen segmentation mask.
5. Extract a 3D centerline from the reviewed mask.
6. Identify root, bifurcation, CCA, ICA, and ECA as explicit tree nodes.
7. Sample cross-sections orthogonal to each confirmed centerline branch.
8. Compute lumen area and equivalent diameter per cross-section.
9. Identify the minimal lumen diameter region.
10. Select a normal reference segment using an explicit rule.
11. Compute a NASCET-like estimate:

```text
stenosis_percent = (1 - minimal_lumen_diameter / reference_diameter) * 100
```

12. Return measurement provenance: series, SOPs, patient coordinates, stage
versions, parameters, and failure warnings.

For the current engineering MVP, use
`rules/carotid-stenosis/measurement/run_target_mvp_v4.py`. It reconstructs the
complete series, searches both sides automatically, preserves source SOP
provenance, extracts a 3D candidate centerline, builds a candidate graph or
candidate forest, and generates orthogonal diameter profiles. The acceptance
invocation has no seed argument and cannot consume the old `curve_csv` route.

The v4 release levels are explicit: L1 is candidate geometry, L1.5 is
candidate-tree review, and L2 is formal measurement. Without automatic carotid
anatomy confirmation, a reviewed lumen boundary, confirmed CCA/ICA/ECA labels,
and a fixed physical reference segment, `stenosis_percent` must remain `null`
and the status must be `NOT_EVALUABLE`.

## MVP v4 contract

The v4 route separates engineering geometry from medical evidence. Its accepted
levels are `L0 source_ready`, `L1 candidate_geometry`, `L1.5
candidate_tree_review`, and `L2 formal_measurement`. A candidate tree may
contain multiple hypotheses and unverified branch labels; geometric continuity
does not confirm CCA, ICA, or ECA anatomy. Candidate minima must be named
`candidate_minimum_diameter_mm` and must never be serialized as a formal
stenosis percentage. The v4 route also forbids manual seeds, manual carotid
coordinates, and legacy `curve_csv` inputs for acceptance runs. If a series is
ambiguous or any formal evidence gate is missing, the route must stop at the
highest supported level and return `stenosis_percent: null` with explicit
reasons.

The v2 and v3 routes remain available only as diagnostic comparison evidence.
Never promote a seed-guided result or a candidate proxy into v4 acceptance.

## Candidate Localization Gate

Before a validated lumen mask is available, a candidate curve may be used only
as a review aid. Candidate curves must enforce a hard adjacent-slice movement
limit; a large jump must break the run instead of connecting two unrelated
structures. Candidate minima at the first or last review points are edge
artifacts until a longer confirmed segment exists.

For an early candidate-localization experiment, run at least three HU/ROI
configurations and report the physical-position spread of the interior minima.
A spread of 5 mm or less is a `CANDIDATE_STABLE` review signal only. It does
not establish carotid anatomy, patient side, a lumen boundary, or a clinical
stenosis location. The output must preserve the source DICOM/SOP identifiers
for manual review.

`ImageOrientationPatient` may be used to map image-left/image-right to the
patient-coordinate lateral direction. This is only a coordinate conversion; it
must not be reported as anatomical carotid-side detection until the vessel is
confirmed.

## First Candidate Geometry Tree

The first end-to-end geometry version is assembled by
`rules/carotid-stenosis/measurement/build_geometry_tree_v1.py` from the v4
candidate centerline.
It must perform these steps in order:

1. Re-bind every centerline point to the explicitly requested
   `SeriesInstanceUID` and retain both `file_name` and `SOPInstanceUID`.
2. Retain patient-space coordinates and image-space coordinates for every
   point.
3. Measure a local axial connected component under at least three HU
   configurations and store the equivalent-area diameter proxy plus its
   threshold spread.
4. Export image-axis candidate branches, a structural root placeholder, and
   an interior candidate minimum. The root, branch anatomy, and patient side
   must remain nullable or explicitly marked `unverified`.
5. Emit a machine-readable evaluation and a Markdown report. Technical
   checks and `NOT_EVALUABLE` clinical checks must be reported separately.

The first version is acceptable only as an engineering review queue when its
technical checks pass. It is not a validated carotid tree: the diameter proxy
is not a centerline-orthogonal lumen diameter, and a candidate minimum is not a
stenosis location. The next gate is an expert-reviewed lumen mask with
carotid root, bifurcation, ICA/ECA landmarks and a reference segment.

## Avoid

- Do not present `area / max_area` alone as clinically final.
- Do not use pixel counts without pixel spacing when physical dimensions matter.
- Do not hide failed side detection behind a numeric zero.
- Do not average all slices without explaining how the reference region was chosen.
- Do not treat continuity, threshold stability, or a source-table comment as proof of an anatomical stenosis location.

## Fallback For Early Prototypes

If centerlines are not implemented yet, a temporary area-based estimate is acceptable only if:

- The API response says it is a prototype estimate.
- The result includes the slice range and area list used.
- The code path is named accordingly, for example `prototype_area_estimate`.
- The roadmap still points to centerline/cross-section measurement.

## API Output Guidelines

Include enough detail for viewer inspection:

- left and right stenosis percentages, nullable on failure
- selected minimal-lumen location
- selected reference location
- confidence or quality flags
- model and measurement versions
- warnings such as incomplete series, poor segmentation, or missing spacing

## Review Checklist

- Are left and right sides handled independently?
- Are units clear: pixels, millimeters, or percent?
- Are invalid masks and missing metadata handled explicitly?
- Is the reference segment selection deterministic and documented?
- Can a viewer highlight the measurement locations?
- Is the wording research/assistive rather than diagnostic?

## Done Criteria

- Measurement code returns nullable or flagged outputs on failure.
- Result structure supports future OHIF overlay/review.
- Limitations are visible in API and documentation.
- Tests cover at least normal, missing-side, empty-mask, and missing-spacing cases.
