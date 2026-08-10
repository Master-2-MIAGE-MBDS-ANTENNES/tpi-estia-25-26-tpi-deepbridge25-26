# Candidate geometry pre-MVP v1

## MVP objective

Prove that one explicitly selected CTA series can produce a traceable candidate
geometry package. This is a pre-MVP engineering stage, not the final 3D
carotid-tree MVP. The target route is documented in
[`target-mvp-v2.md`](target-mvp-v2.md).

It is not a diagnostic system and it does not claim to identify a carotid
stenosis automatically.

## Patient-level evaluation boundary

The MVP uses the fixed patient-level split in
[`mvp-patient-split-v1.md`](mvp-patient-split-v1.md). Excel rows and individual
slices are not split units. The development group is used to select and freeze
the route; the test group remains untouched until the route and output
contract are frozen.

The first pre-MVP case is `0350623919`, a development case with an explicitly
confirmed TSA `SeriesInstanceUID`. Its result is an engineering candidate
review package, not a clinical validation result.

The current-case attempt is recorded in
[`Ruler/docs/mvp-case-attempt-0350623919.md`](../docs/mvp-case-attempt-0350623919.md).

## Minimal input

The MVP intentionally requires four explicit inputs:

1. `case_id`: the local case identifier.
2. `cab_dir`: the directory containing the DICOM files.
3. `series_uid`: the exact `SeriesInstanceUID` to analyze.
4. `curve_csv`: an ordered candidate curve with one row per source slice.

Requiring the series UID is deliberate: the MVP must not silently mix scans
from the same patient or guess which series is the target.

## End-to-end processing and outputs

```text
explicit series UID
  -> bind and order source slices
  -> build three HU candidate masks
  -> follow the seeded left/right candidate centerlines
  -> sample planes orthogonal to the local tangent
  -> compute candidate area and equivalent diameter
  -> compare the three minimum positions
  -> select and validate a normal reference segment
  -> calculate the formal stenosis percentage
  -> write all intermediate evidence and the final result contract
```

The formal percentage follows the NASCET-like contract:

```text
stenosis_percent =
  (1 - minimum_lumen_diameter_mm / reference_diameter_mm) * 100
```

The field must always exist. It is numeric only after anatomy, lumen boundary,
and reference segment validation. Before that point it is `null` with status
`NOT_EVALUABLE`; the threshold-derived value is named
`candidate_proxy_percent` and must never be presented as the final percentage.

## Final output package

For each case, the route writes under the configured artifact directory:

```text
centerline_points.csv
centerline_overlay.png
orthogonal_centerline_candidate_v5_result.json
orthogonal_centerline_measurements_v5.csv
image_left_orthogonal_candidate_review_v5.png
image_right_orthogonal_candidate_review_v5.png
```

The JSON must additionally include:

- `pipeline_stages`: R0-R6 status and stage outputs;
- `final_measurement.stenosis_percent_by_side`: the formal final field;
- `final_measurement.candidate_proxy_percent_by_side`: clearly non-final proxy;
- `final_measurement.by_side`: location, diameter fields, formula, and missing evidence;
- `final_measurement_status`: `NOT_EVALUABLE` until formal evidence exists.

The centerline point CSV and centerline overlay are intermediate outputs that
must be included in the assembled MVP package, even if the current v5 runner
still reads the candidate curve from an earlier stage.

## Acceptance checklist

- [x] Every candidate slice is bound to the requested `SeriesInstanceUID`.
- [x] Patient-space coordinates and SOP Instance UIDs are preserved.
- [x] Three HU configurations are evaluated.
- [x] Orthogonal profiles and review images are generated.
- [x] Stable and unstable candidates are represented explicitly.
- [x] The formal stenosis percentage field and its unavailable status are explicit.
- [ ] Validated anatomy, lumen boundary, and reference segment produce a numeric formal percentage.

## Run command

Run from the repository root with the project Python environment:

```powershell
python Ruler/carotid-stenosis/run_orthogonal_v5.py `
  --case-id <case-id> `
  --cab-dir <dicom-series-directory> `
  --series-uid <series-instance-uid> `
  --curve-csv <candidate-curve.csv>
```

The output location and thresholds are read from
`config/prototype-v1.json`.

## Explicit non-goals

The MVP does not include:

- automatic discovery of the correct CTA series;
- expert-level carotid root, bifurcation, ICA, or ECA identification;
- validated lumen segmentation;
- A numeric NASCET/ECST percentage before the validation gate is complete;
- a trained model or model-score fusion;
- clinical diagnosis or treatment recommendation.

Those items belong to P4-P6 in `roadmap-v1.md` and must not be silently added
to the MVP result contract.
