# MVP Contract

## Required Input

- One complete patient CTA/TSA DICOM series.
- Consistent image orientation, spacing, and slice metadata.
- A valid case identifier and source-series reference.

## Required Output

- A source-bound 3D arterial candidate.
- The six-label geometry catalog and its source paths.
- Independent CCA/ICA centerline candidates.
- Candidate diameter measurements with point coordinates.
- A separate external-geometry caliber-reduction candidate with source data.
- An HTML review page.
- JSON records containing provenance, gate status, and review status.

## Geometry Semantics

The displayed primary body is a CT-derived label-surface candidate. It is not a
segmented lumen wall and it does not represent flow, pressure, or tissue
composition. Centerlines are a separate algorithmic layer and are not converted
back into primary geometry.

## Formal Measurement Rule

Candidate stenosis values are engineering observations only. The formal value is
allowed only after all of the following are confirmed:

- vessel identity and side;
- CCA-to-ICA continuity and the measurement location;
- lumen boundary quality;
- minimum-diameter point;
- normal reference segment from the same confirmed vessel;
- expert review of the source images and rendered overlays.

If a required gate is missing, the formal result is `null` or
`NOT_EVALUABLE`, never a guessed percentage.

## External-Geometry Candidate Rule

The constructed external arterial body may expose a basic caliber-reduction
candidate for engineering screening. The candidate must remain separate from
the formal stenosis field, carry its source profile and location, and state
whether its value is a direct surface measurement or a linked proxy. In the
absence of validated lumen and reference evidence, the formal stenosis value
remains `null` / `NOT_EVALUABLE`.
