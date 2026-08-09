# 3D automatic localization run: 0350623919

This run is the current automatic-localization implementation for the rule
MVP. It is separate from the manual-seed comparison run.

## Input and execution contract

- Case: `0350623919`
- Series description: `TSA`
- Ordered slices: `1230`
- DICOM files seen: `1267`
- Manual seed: not supplied
- Localization input: complete reconstructed 3D series
- Output directory: `artifacts/target-mvp-v2/0350623919-auto-v3dtrack-bonegate-v2/`

## Automatic localization logic

1. Read the exact `SeriesInstanceUID` and preserve SOP identifiers.
2. Reconstruct the complete ordered volume before localization.
3. Generate compact contrast-enhanced components on sampled axial slices.
4. Score component shape, enhancement, centrality, and local high-density bone
   context.
5. Link candidates with a bounded-motion dynamic program across the ordered
   series.
6. Select the strongest automatic track and use its peak only as an internal
   algorithmic anchor for the candidate mask.
7. Reject high-density bone-context components while extending the mask.
8. Generate candidate centerline and diameter profiles from the 3D mask.

The internal `seed` field in `result.json` is therefore an automatic track
anchor, not a human annotation or an anatomical ground truth label.

## Observed result

- Selected automatic anchor: series index `595`, image coordinate roughly
  `(276.55, 240.68)`, position `-53.25 mm`.
- Image-left candidate track: `124` sampled points.
- Image-right candidate track: `108` sampled points.
- Candidate mask tracking: `172` forward points and `308` backward points.
- Candidate centerline: `136` points.
- Formal stenosis percentage: `null`.

## Acceptance status

| Stage | Status | Meaning |
| --- | --- | --- |
| T0 source binding | PASS | Exact series and SOP traceability are present. |
| T1 3D reconstruction | PASS | All 1230 target slices were read successfully. |
| T2 automatic localization | CANDIDATE_REVIEW_ONLY | A 3D track was found, but anatomy is not proven. |
| T3 lumen validation | NOT_EVALUABLE | No reviewed lumen boundary is available. |
| T4 centerline | CANDIDATE_REVIEW_ONLY | Centerline is derived from the candidate mask. |
| T5 tree topology | NOT_EVALUABLE | CCA, bifurcation, ICA, and ECA remain unverified. |
| T6 diameter profile | CANDIDATE_REVIEW_ONLY | Values are candidate geometry only. |
| T7 formal measurement | NOT_EVALUABLE | `stenosis_percent` remains `null`. |

The output is not a clinical result. If the automatic anatomy and lumen gates
cannot be satisfied, the route must keep returning `NOT_EVALUABLE`; it must not
fall back to a manually specified carotid location.
