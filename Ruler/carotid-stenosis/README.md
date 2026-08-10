# Carotid rule route

This is the entry point for the deterministic carotid geometry route. It is
independent from `LLM/training/` and produces review candidates rather than
model predictions or medical diagnoses.

## Files

```text
carotid-stenosis/
├─ config/prototype-v1.json       parameters and artifact locations
├─ measurement/                   rule implementation stages
├─ run_orthogonal_v5.py           current executable entry point
├─ mvp-v1.md                      minimal deliverable and acceptance checklist
├─ solution-v1.md                 input/output contract and evidence policy
└─ roadmap-v1.md                  implementation plan and acceptance gates
```

## Current entry point

The v5 entry point reads one explicit `SeriesInstanceUID`, an ordered
candidate curve, and the corresponding DICOM directory. It writes the output
directory from the route config; callers do not choose an arbitrary result
location.

Example shape of a run:

```powershell
python Ruler/carotid-stenosis/run_orthogonal_v5.py `
  --case-id <case-id> `
  --cab-dir <dicom-series-directory> `
  --series-uid <series-instance-uid> `
  --curve-csv <candidate-curve.csv>
```

The output is review-ready only when source binding, coordinate mapping, and
profile generation checks pass. `CANDIDATE_STABLE` never means confirmed
stenosis.

## 3D-first target MVP entry point

The corrected route is `measurement/run_target_mvp_v2.py`. It reads the
complete target series, reconstructs a 3D volume, automatically locates
candidate tubular structures across slices, extracts a candidate-mask-derived
centerline, writes an explicit tree scaffold, and produces orthogonal
candidate profiles. It does not consume a precomputed `curve_csv` or a manual
seed in the acceptance route.

The tree labels and formal percentage remain `NOT_EVALUABLE` until the lumen
mask, carotid anatomy, and normal reference segment are reviewed. The output
directory is staged as `00_source` through `07_final` so each transition can
be inspected independently.

## 3D-first target MVP v3

The preferred acceptance route is now `measurement/run_target_mvp_v3.py`.
It reconstructs the exact requested series before automatic bilateral search,
preserves SOP provenance through the centerline and profile, and writes a
stage-by-stage audit package. It does not accept a seed argument.

```powershell
python Ruler/carotid-stenosis/measurement/run_target_mvp_v3.py `
  --case-id <case-id> `
  --cab-dir <dicom-series-directory> `
  --series-uid <series-instance-uid> `
  --output-dir artifacts/target-mvp-v3/<case-id>

python Ruler/tools/validate_target_mvp_v3.py `
  --result-dir artifacts/target-mvp-v3/<case-id>
```

The v3 route reports L1 candidate geometry separately from L2 formal
measurement. `stenosis_percent` is nullable and must stay null when automatic
carotid identity, validated lumen boundary, branch labels, or a fixed physical
reference segment is missing. The v2 artifacts remain available for diagnostic
comparison and are not an input to v3.

## 3D-first target MVP v4

The v4 replan is documented in [`mvp-v4.md`](mvp-v4.md),
[`Ruler/docs/mvp-v4-replanning.md`](../docs/mvp-v4-replanning.md), and the
[`nine-case evaluation`](../../docs/mvp-v4-final-evaluation.md). It separates
source-ready, candidate geometry, candidate-tree review, and formal measurement.
The acceptance route does not accept manual seeds, manual carotid coordinates,
or legacy curves.

The executable v4 entry point is
`measurement/run_target_mvp_v4.py`. It writes `00_source` through `06_final`
and `result.json`; validate each package with `Ruler/tools/validate_target_mvp_v4.py`.
All nine current cases reach `L1.5_candidate_tree_review` and produce a
`candidate_forest`. `CCA`, `ICA`, and `ECA` labels stay `UNVERIFIED` until an
explicit anatomy gate passes. Candidate minimum diameter is review evidence
only; `stenosis_percent` remains nullable.

## MVP evaluation boundary

The current MVP uses a fixed patient-level 6/3 split. `0350623919` is the
development MVP case; the three test cases remain reserved for an independent
run after parameters are frozen. Validate the split before running or reporting
test results:

```powershell
python Ruler/tools/validate_mvp_patient_split.py
```

The target series is now automatically resolved with a unique `PASS` for all
nine cases and recorded in the patient split manifest as
`auto_resolved_for_v4_review`. This status means the input series was selected;
it does not confirm carotid anatomy or make a formal medical conclusion.
