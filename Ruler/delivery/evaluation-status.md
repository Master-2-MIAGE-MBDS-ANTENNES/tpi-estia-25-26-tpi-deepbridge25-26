# Evaluation Status

## Evaluation Dimensions

- Input integrity and source-series traceability.
- Coordinate alignment between DICOM, masks, centerlines, and HTML.
- Label coverage and primary-body continuity.
- Centerline-to-geometry agreement.
- Visual quality and visible gap assessment.
- Vessel identity and bifurcation review.
- Lumen boundary and normal-reference validation.
- Formal stenosis eligibility.

## Current Case: 0350623919

| Dimension | Status |
| --- | --- |
| Source-bound primary geometry | Available for engineering review |
| Six-label baseline | Generated |
| CCA/ICA centerline candidates | Generated |
| HTML review artifact | Existing source-bound artifact retained for review |
| External-geometry caliber candidate | Available from existing cached profile; candidate-only |
| Manual expert identity review | Pending |
| Lumen boundary approval | Pending |
| Normal reference segment approval | Pending |
| Formal stenosis percentage | `null` / `NOT_EVALUABLE` |

The current package demonstrates a reproducible engineering route. It must not
be described as a diagnostic result or as a validated clinical accuracy claim.

## Basic Caliber-Reduction Screening

The delivery package now exposes a separate source-bound candidate layer for
the constructed external arterial body. It reports a candidate caliber
reduction of `37.7382%` on the image-left side and `28.8095%` on the image-right
side. Both minimum points are stored on the ICA candidate near the serialized
carotid bifurcation window. Both values are below the package's 50 percent
candidate-proxy threshold.

These values are not direct smoothed-mesh plane intersections. They reuse the
existing `reconstructed_ct_hu_threshold` profile attached to the constructed
candidate and therefore remain engineering proxies. The formal stenosis field
stays `null` / `NOT_EVALUABLE`.

See [External geometry caliber candidate](external-geometry-caliber-candidate.md)
for the formula, locations, provenance, and limitations.

## Current Documentation Snapshot

This snapshot is a documentation-only consolidation of the existing rule-route
state. No CT/DICOM read, TotalSegmentator inference, case validation, or formal
Harness rerun was performed while preparing these documents. Reusing existing
artifacts does not create new medical evidence and does not change the formal
status of the case.

## Delivery Gate

The source delivery documents are ready in English. The existing case-level
HTML and machine-readable artifacts remain bounded engineering evidence. They
must not be presented as a new computation or as a formal clinical release.
