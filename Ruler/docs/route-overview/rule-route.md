# Rule route

## Purpose

The rule route does not train a model. It uses explicit geometry and stability
rules to produce an inspectable candidate vessel path and diameter profile from
one selected CTA series.

## Flow

```text
Selected SeriesInstanceUID
  -> R0 bind and order DICOM slices
  -> R1 threshold candidate mask inside a seeded ROI
  -> R2 connect components with a bounded movement rule
  -> R3 extract a candidate 3D centerline
  -> R4 sample planes orthogonal to the local tangent
  -> R5 calculate area / equivalent diameter and compare HU configurations
  -> review queue with DICOM file, SOP UID, coordinates, and review images
  -> R6 expert confirmation of vessel anatomy and reference segment
  -> only then: formal lumen diameter and stenosis measurement
```

## Main structure

| Location | Role |
| --- | --- |
| `Ruler/README.md` | Boundary between the model and rule routes. |
| `Ruler/carotid-stenosis/solution-v1.md` | Detailed rule-stage contract and evidence policy. |
| `Ruler/carotid-stenosis/config/prototype-v1.json` | Thresholds, geometry parameters, and artifact locations. |
| `Ruler/carotid-stenosis/run_orthogonal_v5.py` | Rule-route entry point for the current orthogonal-profile stage. |
| `Ruler/carotid-stenosis/measurement/` | Rule implementation: candidate curves, masks, centerlines, geometry tree, and orthogonal profiles. |

## Implemented

- Exact `SeriesInstanceUID` and source DICOM/SOP binding.
- Candidate curve and threshold-mask prototypes.
- Candidate 3D centerline construction with coverage checks.
- Orthogonal cross-section sampling and equivalent-diameter profiles.
- Three HU configurations and physical-position stability comparison.
- JSON, CSV, and review-image outputs for manual inspection.
- Explicit `CANDIDATE_STABLE`, `UNSTABLE`, and `NOT_EVALUABLE` states.

The current v5 run produced a review-ready candidate result for both the
teaching case `0350623919` and the validation case `0350543614`. Stability is a
geometric consistency signal only; it does not prove that the structure is the
carotid lumen or that a clinical stenosis exists.

For the current 9-case MVP cohort, evaluation is fixed at the patient level:
6 development cases and 3 held-out test cases. The manifest and the selected
development MVP case are recorded in
`Ruler/carotid-stenosis/config/mvp-patient-split-v1.json`. Excel rows, slices,
and series are not valid split units.

## Not implemented or not accepted as final

- Expert confirmation that the candidate is the common carotid, ICA, or ECA.
- Confirmed root, bifurcation, and branch landmarks.
- A validated lumen segmentation mask.
- A centerline-orthogonal measurement on a confirmed lumen boundary.
- A deterministic normal reference segment accepted for NASCET-like calculation.
- Clinical stenosis percentage or diagnosis.

The rule route is therefore currently an explainable candidate-localization and
review pipeline. Its next gate is human/expert review and annotation, not a
larger threshold search.

## v4 replan

The next MVP is specified in `Ruler/carotid-stenosis/mvp-v4.md`. It keeps the
3D-first, no-manual-seed requirement but changes the delivery contract: an
automatic result is a candidate graph until anatomy evidence confirms the
carotid branches. The target output is an auditable L1/L1.5 review package;
formal stenosis remains nullable until the L2 evidence gates pass.
