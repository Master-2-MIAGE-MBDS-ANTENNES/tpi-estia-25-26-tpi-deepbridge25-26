# External Geometry Caliber Candidate

## Purpose

This document adds a basic caliber-reduction screening layer based on the
constructed external arterial candidate for case `0350623919`. It is an
engineering observation for review, not a clinical diagnosis.

## Candidate Data

| Side | Minimum candidate diameter | Reference proxy diameter | Candidate caliber reduction | Minimum location | Basic screen |
| --- | ---: | ---: | ---: | --- | --- |
| Image left | 4.6865 mm | 7.5271 mm | 37.7382% | ICA, near the serialized bifurcation | Below the 50% candidate-proxy threshold |
| Image right | 4.8860 mm | 6.8633 mm | 28.8095% | ICA, near the serialized bifurcation | Below the 50% candidate-proxy threshold |

Both sides show a numeric reduction relative to the stored reference proxy.
Neither side has a high-confidence medical stenosis judgement in the current
package. The formal result remains `NOT_EVALUABLE` with
`stenosis_percent: null`.

## Calculation

```text
candidate_caliber_reduction_percent =
    (1 - minimum_candidate_diameter_mm / reference_candidate_diameter_mm) * 100
```

The minimum is selected from the stored branch-bound review window near the
carotid bifurcation or proximal ICA. The reference is the median of the stored
terminal ICA profile segment. The reference segment has not been validated as a
normal clinical segment.

## Data Meaning

The displayed 3D body is a source-bound outer or solid arterial candidate built
from the registered six-label geometry and bounded continuity repair. The
retained numerical profile comes from the existing source-bound
`reconstructed_ct_hu_threshold` cross-sections. The cache does not contain a
direct plane-by-plane intersection of the smoothed surface mesh, so these values
must be called constructed-vessel caliber proxies rather than direct outer-wall
diameters.

## Formal Boundary

This supplement does not change the formal result. Formal stenosis requires
confirmed vessel identity, a validated lumen boundary, a validated normal
reference segment, a confirmed measurement site, and expert or manual review.
No new CT/DICOM read, TotalSegmentator inference, case validation, or formal
Harness rerun was performed for this supplement.

## Evidence

- [Machine-readable candidate data](external-geometry-caliber-candidate-0350623919.json)
- `artifacts/target-mvp-v4/0350623919/05_review/candidate_stenosis_measurement.json`
- `artifacts/target-mvp-v4/0350623919/05_review/three_route_comparison_manifest.json`
- `artifacts/target-mvp-v4/0350623919/04_measurement/branch_labeled_diameter_profile.csv`
