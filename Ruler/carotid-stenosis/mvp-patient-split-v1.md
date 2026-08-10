# MVP patient split v1

## Why the previous direction was incomplete

The data has three different levels that must not be mixed:

| Level | Current observation | Meaning for the MVP |
| --- | ---: | --- |
| Excel rows | 658 records | Clinical/operative records, not 658 imaging patients. |
| Unique `CODES` | 150 imaging codes | References to scan packages, many of which remain compressed as `.cab`. |
| Expanded `scan/` directories | 9 cases | The currently available imaging cases for this MVP split. |

The split therefore uses the patient/case level. It does not split rows,
slices, or series from the same patient across development and test.

The fixed manifest is
[`config/mvp-patient-split-v1.json`](config/mvp-patient-split-v1.json).

## Fixed split

| Split | Case IDs | Purpose |
| --- | --- | --- |
| Development / production | `1359723314`, `0350623919`, `0351503614`, `1351653614`, `1358743519`, `0352643918` | Select the MVP case, inspect outputs, and freeze rule parameters. |
| Test / independent evaluation | `2352553910`, `1358713614`, `1356653615` | Run only after the rule parameters and output contract are frozen. |

This is a fixed 6/3 split, not a new random split on every run. The manifest
validator checks that patient IDs, case IDs, and scan directories are unique
and disjoint between the two groups.

## MVP case

The MVP case is `0350623919`, which belongs to the development group. Its
target TSA series is explicitly bound to:

```text
SeriesInstanceUID:
2.16.840.1.113669.632.21.1401581570.2685747106.18791947372579301
```

The existing rule output for this case demonstrates the intended engineering
contract: source-bound DICOM/SOP identifiers, candidate centerlines,
orthogonal profiles, JSON/CSV evidence, and review images.

The output is still a `candidate_review` package. It is not a validated
stenosis diagnosis, and its use for the MVP is to prove that one development
case can pass the complete reproducible route.

## Execution protocol

```text
freeze patient split
  -> select 0350623919 from development
  -> bind the exact TSA SeriesInstanceUID
  -> run rules R0-R5
  -> inspect JSON, CSV, and review images
  -> freeze parameters and output contract
  -> verify the nine automatically resolved target series
  -> run the three test cases once
  -> report engineering results separately from medical validity
```

The test cases must not be used to choose HU thresholds, ROI seeds, movement
limits, candidate curves, or the reference segment. If a rule is changed
after seeing test results, the test result is no longer an independent result
and a new frozen test run is required.

## Current limitations

- A full header audit of the 9 expanded scan directories passed: each directory
  contains exactly one non-empty `PatientID`, and the 9 IDs are mutually
  distinct. Sixty metadata files had no `PatientID`; they did not introduce a
  second non-empty patient ID.
- All nine cases now have a unique automatically resolved target
  `SeriesInstanceUID` in the manifest. The status
  `auto_resolved_for_v4_review` means that the input series was selected for
  engineering review; it does not confirm carotid anatomy or formal medical
  validity.
- A stable geometric candidate is evidence for manual review only. It does
  not identify the carotid anatomy or prove stenosis.

## Validation command

From the repository root:

```powershell
python Ruler/tools/validate_mvp_patient_split.py
```

The validator must pass before any test-case result is described as an
independent evaluation.
