# Carotid MVP Solution

## Positioning

The MVP generates a traceable 3D vascular candidate, centerline, and diameter proxy from a complete CTA/TSA series. It does not force a stenosis percentage when the required medical evidence is missing.

Formal acceptance does not accept a manual seed, manually supplied carotid coordinates, or a legacy `curve_csv` as input.

## Main route

```text
scan directory
  -> automatic series binding and ambiguity blocking
  -> complete 3D reconstruction in patient coordinates
  -> bilateral candidate tracks, candidate masks, and alternative hypotheses
  -> candidate graph/tree without forced ICA/ECA naming
  -> centerline and orthogonal diameter curves
  -> 3D HTML, review images, and SOP traceability
  -> formal medical evidence gates
  -> stenosis_percent only with complete evidence; otherwise null/NOT_EVALUABLE
```

## Result levels

| Level | Meaning | Permitted output |
| --- | --- | --- |
| `L0` | Source and volume preparation complete | Series manifest and 3D reconstruction summary |
| `L1` | Geometry candidate is reviewable | Candidate mask, centerline, diameter curve, source SOP |
| `L1.5` | Candidate graph is reviewable | Root, bifurcation, endpoint, alternative-track, and review evidence |
| `L2` | Formal measurement evidence is complete | Formal reference diameter, minimum lumen diameter, and stenosis percentage |

At `L1` or `L1.5`, the minimum diameter must be named `candidate_minimum_diameter_mm`. It is not a lesion diameter and not a formal stenosis percentage.

## Two independent gate classes

### Engineering gates

- `SeriesInstanceUID` is unique and complete.
- All target slices are readable, ordered, and continuous.
- Patient coordinates and SOP provenance are traceable.
- Candidate tracks have physical span, continuity, and a plausible bilateral relationship.
- Units for centerlines and orthogonal sampling are explicit.

### Medical gates

- Automatic or external evidence confirms that the candidate is a carotid artery.
- CCA, ICA, ECA, and bifurcation positions have reliable labels.
- The mask is a validated lumen boundary rather than a HU-threshold candidate.
- The normal reference segment has an explicit, validated selection rule.

Passing engineering gates does not replace medical gates. When medical gates fail, `stenosis_percent` must remain `null`.

## Acceptance and stopping

Each case must retain complete provenance, candidate results, review evidence, and medical gate status. A single overall `PASS` must not conceal a failed formal medical gate.

Validated case `0350623919` reaches `L1.5_candidate_tree_review`; formal `stenosis_percent` is `null`. The current MVP boundary is therefore candidate localization and measurement preparation, not a formal stenosis result.

The next required input is medical annotation, a validated segmentation model, or a reliable anatomical reference. Further adjustment of a percentage formula is not a substitute.

## Execution entry

The current execution entry is `Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py`. Each case output contains `00_source` through `06_final` and `result.json`; `Ruler/tools/validate_target_mvp_v4.py` can validate it independently. The `v4` implementation filename is a compatibility name and does not represent several parallel MVP versions.
