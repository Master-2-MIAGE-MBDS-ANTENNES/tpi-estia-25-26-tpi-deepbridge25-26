# Carotid Rule Route

This directory is the only formal algorithm entry under `Ruler`. The public name is the MVP solution. Historical versioned filenames are retained only for compatibility and are not the current run or result definition.

## Formal files

```text
config/target-mvp-v4.json                 Input, output, and parameter contract
config/manual_anatomy_review.schema.json  Medical review evidence schema
config/mvp-patient-split-v1.json          Patient-level 6/3 split
measurement/run_target_mvp_v4.py         Only formal execution entry
measurement/                             Rule implementation and tested support modules
Ruler/tools/validate_target_mvp_v4.py    Only formal validator
mvp-plan.md                               Current route and gate definition
```

## Input

Every run requires one complete patient CTA/TSA DICOM scan directory, a case ID, and an output directory. The program resolves and uniquely binds the target `SeriesInstanceUID`; it stops when the series is ambiguous. Formal acceptance does not accept a manual seed, manually supplied carotid coordinates, or a legacy `curve_csv`.

```powershell
python Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py `
  --case-id <case-id> `
  --scan-dir <dicom-scan-directory> `
  --output-dir artifacts/target-mvp-v4/<case-id>

python Ruler/tools/validate_target_mvp_v4.py `
  --result-dir artifacts/target-mvp-v4/<case-id>
```

## Output

Each case produces `00_source` through `06_final`, `result.json`, and `05_review/candidate_3d_viewer_v3.html`. The highest current delivery level is `L1.5_candidate_tree_review`: candidate tracks, a candidate tree, centerlines, diameter proxies, and traceable source SOP information. A candidate minimum diameter must not be rewritten as a formal stenosis percentage.

Formal `L2` also requires confirmed carotid identity, CCA/ICA labels, a validated lumen boundary, and a validated normal reference segment. ECA is optional supporting evidence and no longer blocks the main measurement. If any required gate is missing, `stenosis_percent` must remain `null` and the status must be `NOT_EVALUABLE`.

### Generate a review tree after manual track selection

The HTML action `Export track selection` produces an `html-track-selection-v1` file. Merge it into the template with the safe default that writes a new file rather than overwriting the template:

```text
python Ruler/tools/merge_html_track_selection.py \
  --template <case-result-dir>/05_review/manual_anatomy_review.template.json \
  --selection <downloaded-selection>.json
```

This step fills only `selected_tracks` and records its source. It does not change the review status or any gate field. Manual or expert review is still required; track selection is not medical confirmation.

The manual review file must fill `anatomy_labels` and explicitly select the left and right CCA and ICA track IDs in `selected_tracks`.

Before confirmation, retain `reviewed_asset_hashes` and ensure they match the SHA-256 values for the six MPR images in `05_review/cca_ica_mpr_review_v1/review_manifest.json`. If an image changes, the prior confirmation cannot be reused.

```text
python Ruler/tools/build_reviewed_tree_candidate.py \
  --result-dir <case-result-dir> \
  --review-file <case-result-dir>/05_review/manual_anatomy_review.json
```

The tool checks and generates `03_graph/reviewed_tree_candidate.json`. It does not overwrite `candidate_tree.json` and does not generate a formal medical conclusion. Missing tracks, inconsistent laterality or segment identity, and inconsistent CCA/ICA connection points are blocking errors.

After the review tree is generated, calculate the stenosis result for the reviewed scope:

```text
python Ruler/tools/run_reviewed_stenosis_measurement.py \
  --result-dir <case-result-dir> \
  --review-file <case-result-dir>/05_review/manual_anatomy_review.json
```

Results are written separately for `image_left` and `image_right` to `05_review/reviewed_stenosis_measurement.json`. The status is `PENDING_RELEASE_PROMOTION`; the two sides are not collapsed into one number, and `06_final/final_measurement.json` is not overwritten.

## Maintenance rules

- New implementation belongs to the current MVP solution; do not add another versioned public route.
- Keep a legacy implementation only when a regression test or current code still references it.
- Treat `target-mvp-v4.json` and `mvp-plan.md` as the authority for parameters, commands, and output fields.
