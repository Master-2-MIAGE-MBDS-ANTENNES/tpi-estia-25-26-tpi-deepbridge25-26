# MVP current-case attempt: 0350623919

## Purpose

This report records the best result currently obtainable from the rule MVP on
one explicitly selected development case. It is an engineering candidate
localization attempt, not a medical diagnosis.

## Source

| Item | Value |
| --- | --- |
| Case / PatientID | `0350623919` |
| Target series | TSA |
| SeriesInstanceUID | `2.16.840.1.113669.632.21.1401581570.2685747106.18791947372579301` |
| DICOM files read | `1267` |
| Candidate curve slices | `146` |

## Candidate result

| Image-axis branch | Stability | Candidate location | Candidate diameter | Reference proxy | Proxy drop |
| --- | --- | --- | ---: | ---: | ---: |
| `image_left` | `CANDIDATE_STABLE` | slice `341`, z `-17.55 mm` | `4.442433 mm` | `8.812923 mm` | `49.5918%` |
| `image_right` | `UNSTABLE` | no stable location | `10.837728 mm` | `11.214485 mm` | `3.3596%` |

The left candidate is supported by three HU configurations whose minimum
positions are `-17.55`, `-18.15`, and `-16.05 mm`; their spread is `2.1 mm`,
below the configured `5 mm` review threshold.

The selected left candidate is traceable to:

- slice index: `341`;
- patient-space coordinate: `(-51.5977, -26.0278, -17.55) mm`;
- DICOM file: `1.2.840.113619.2.55.3.2148147470.648.1353479279.649.715.dcm`;
- SOP Instance UID: `2.16.840.1.113669.632.21.1401581570.2685747106.90838974627791234`.

## Stage assessment

| Stage | Result | Interpretation |
| --- | --- | --- |
| R0 series binding | PASS | The requested TSA series and candidate slices are source-bound. |
| R1 candidate mask | Candidate only | HU components were found, but they are not a validated lumen mask. |
| R2 candidate centerline | Candidate only | A traceable candidate path is available; anatomical identity is not confirmed. |
| R3 orthogonal profile | PASS | Cross-sections and equivalent-diameter profiles were generated. |
| R4 candidate minimum | Candidate only | The left branch has a stable candidate minimum. |
| R5 normal reference segment | NOT_EVALUABLE | The percentile reference is only a proxy, not a clinical reference segment. |
| R6 formal stenosis | NOT_EVALUABLE | No validated anatomy and lumen annotation are available. |

## Final decision

The MVP can currently locate the **best candidate narrowing segment** for the
left image-axis branch and provide its slice, patient coordinate, source file,
diameter proxy, and stability evidence.

It cannot yet produce a valid formal stenosis percentage. The final output
contains `stenosis_percent_by_side`, but both values remain `null`; `49.5918%`
is stored separately as `candidate_proxy_percent`, not as a diagnosis.

The formal value can be filled only after confirming:

1. the candidate is the intended carotid anatomy;
2. the lumen boundary is valid;
3. the normal reference segment is fixed and clinically accepted.

## Output files

The complete current-case package is under:

`artifacts/geometry-prototype/0350623919/rule-v1/`

The core result is
`orthogonal_centerline_candidate_v5_result.json`; it also records the R0-R6
stage statuses and the paths to the centerline, measurement CSV, and review
images.
