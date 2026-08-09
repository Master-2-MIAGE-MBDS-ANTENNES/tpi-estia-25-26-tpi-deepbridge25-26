# Rule-based carotid geometry solution v1

## 1. Purpose

This route does not train a neural network. It uses explicit, inspectable
rules to turn one selected CTA series into a candidate vessel path and a
candidate diameter profile. The first deliverable is an explainable review
queue, not a medical diagnosis.

## 2. Inputs and outputs

### Inputs

1. One explicitly selected `SeriesInstanceUID`.
2. The DICOM files belonging to that series.
3. An ordered candidate curve with one row per source slice.
4. DICOM geometry: pixel spacing, orientation, position, and SOP Instance UID.

### Outputs

1. A source-bound candidate centerline with patient-space coordinates.
2. A per-point orthogonal area and equivalent-diameter profile.
3. A threshold-consistency result for the candidate minimum.
4. Review images and machine-readable JSON/CSV evidence for each intermediate stage.
5. A final `stenosis_percent` field using the NASCET-like formula.
6. Explicit `NOT_EVALUABLE` status and missing-evidence fields when vessel
   identity, lumen boundary, or reference segment is unavailable.

## 3. Stages

| Stage | Rule operation | Main output | Current status |
| --- | --- | --- | --- |
| R0 | Bind the requested series and order slices by physical position. | Series manifest and source-bound rows. | Available in existing geometry prototype. |
| R1 | Keep only candidate structures inside the seeded left/right ROI and HU range. | Threshold candidate masks. | Available as v3 prototype. |
| R2 | Connect adjacent candidate components with a bounded movement rule. | Candidate 3D centerline. | v4 works on the validation case; teaching case remains incomplete. |
| R3 | Build a plane orthogonal to the local centerline tangent for each point. | Cross-section samples. | v5 generated on both cases. |
| R4 | Convert cross-section area to equivalent diameter and find an interior minimum. | Diameter profile and candidate minimum. | Candidate only; not formal stenosis. |
| R5 | Repeat R1-R4 over three HU configurations and compare physical positions. | Stable or unstable candidate status. | `CANDIDATE_STABLE` is a review signal, not clinical confirmation. |
| R6 | Human/expert review confirms vessel identity, bifurcation, lumen boundary, and reference segment. | Validated carotid tree and NASCET-like measurement. | Not completed. |

The route therefore has a hard boundary: R0-R5 can produce a reproducible
geometric candidate, but only R6 can make the result eligible for a formal
stenosis measurement.

## 4. Current implementation map

The local prototype files now live inside the rule route and remain separate
from the model work:

| Rule stage | Existing prototype |
| --- | --- |
| Candidate curve and source binding | `rules/carotid-stenosis/measurement/carotid_pair_curve_v2.py` |
| Threshold candidate localization | `rules/carotid-stenosis/measurement/seeded_lumen_candidate_v3.py` |
| Candidate 3D centerline | `rules/carotid-stenosis/measurement/build_seeded_centerline_v4.py` |
| Orthogonal profile | `rules/carotid-stenosis/measurement/measure_orthogonal_candidate_v5.py` |
| Geometry-tree export | `rules/carotid-stenosis/measurement/build_geometry_tree_v1.py` |

These files are evidence for the current prototype, not a claim that the
model route is complete. New rule-specific code should be added below this
directory after the input/output contract is stable.

## 5. Evidence policy

- Every point keeps `file_name`, `SOPInstanceUID`, slice index, and patient
  coordinates.
- A minimum at the edge of a curve is rejected as an edge artifact.
- A position spread of at most 5 mm across the three HU configurations is
  recorded as `CANDIDATE_STABLE`, never as a diagnosis.
- A threshold-derived component is not automatically the carotid lumen.
- `final_measurement.stenosis_percent_by_side` is always present in the result
  contract. It remains `null` until a validated lumen mask and reference
  segment are available; `relative_drop_proxy_percent` is never substituted
  into that final field.

## 6. Completion criteria for v1

The rule route v1 is complete only when both the engineering and medical
boundaries are reported separately:

1. Engineering checks pass for source binding, ordering, coordinate mapping,
   centerline continuity, and orthogonal sampling.
2. Review artifacts allow a human to inspect the candidate location.
3. Anatomy checks remain explicit until expert landmarks are available.
4. The final report states whether the result is a candidate, validated
   measurement, or unavailable.
