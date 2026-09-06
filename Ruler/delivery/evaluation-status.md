# Evaluation And Release Status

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
| Manual expert identity review | Required for formal release |
| Lumen boundary approval | Required for formal release |
| Normal reference segment approval | Required for formal release |
| Formal stenosis percentage | Held at `null` / `NOT_EVALUABLE` by policy |

The current package demonstrates a reproducible engineering route. Its defined
scope is engineering review, not diagnosis or validated clinical accuracy.

## Basic Caliber-Reduction Screening

The delivery package now exposes a separate source-bound candidate layer for
the constructed external arterial body. It reports a candidate caliber
reduction of `37.7382%` on the image-left side and `28.8095%` on the image-right
side. Both minimum points are stored on the ICA candidate near the serialized
carotid bifurcation window. Both values are below the package's 50 percent
candidate-proxy threshold.

These values are not direct smoothed-mesh plane intersections. They reuse the
existing `reconstructed_ct_hu_threshold` profile attached to the constructed
candidate and therefore remain engineering proxies. The release policy holds
the formal stenosis field at `null` / `NOT_EVALUABLE`.

See [External geometry caliber candidate](external-geometry-caliber-candidate.md)
for the formula, locations, provenance, and limitations.

## Documentation Scope

This is a documentation-only consolidation of the existing rule-route state.
No CT/DICOM read, TotalSegmentator inference, case validation, or formal
Harness rerun was performed while preparing these documents. Existing artifacts
are reused as engineering evidence and do not create new medical evidence or
change the formal case status.

## Delivery Gate

The source delivery documents are finalized in English for engineering review.
The existing case-level HTML and machine-readable artifacts retain their
bounded engineering meaning. The formal clinical gate is controlled by the
evidence conditions above.
