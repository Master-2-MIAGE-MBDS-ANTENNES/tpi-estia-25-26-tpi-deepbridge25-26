# Teacher Final Task Contract

## Objective

For one patient CTA/CT DICOM dataset, build a carotid candidate geometry and centerline bound to the case coordinates, then provide a reviewable estimate of stenosis location and percentage.

## Fixed input

- Complete patient CTA/CT DICOM series.
- Case-level `series_uid` and slice SOP UID list.
- TotalSegmentator labels and their spatial information.
- Candidate centerlines bound to the case coordinates.
- Local CT/HU cross-section measurements.

## Required processing

1. Preserve the original case coordinates; no global geometry or annotation offset is allowed.
2. Build a continuous candidate geometry for the aortic arch, brachiocephalic trunk, CCA, and ICA.
3. Distinguish source-label geometry, CT/HU-constrained completion geometry, and centerline candidates. Never disguise completion as source-label geometry.
4. Obtain a local diameter at each centerline position and locate the candidate minimum diameter point.
5. Use an adjacent normal reference segment to calculate a candidate stenosis value and record the measurement position, minimum diameter, and reference diameter.
6. Retain provenance, coordinates, parameters, and manual-review status for every candidate result.

## Required output

- One rotatable 3D HTML viewer.
- Standardized result JSON containing stenosis status, candidate percentage, laterality, vessel segment, minimum diameter, reference diameter, and location.
- Geometry-quality audit covering coordinate alignment, connectivity, centerline coverage, surface distance, and source-label overlap.
- Manual-review status and any failed gates.

## Acceptance gates

Engineering requires the geometry to pass spatial overlap, surface distance, centerline coverage, and key-connection gates together. An overall source-data consistency target of about `90%` is an internal engineering threshold only; it cannot replace medical confirmation.

Before manual review, per-side automatic engineering validation may serve as an intermediate gate. It checks label support, endpoint distance, CTA/HU support, and the CCA-to-ICA candidate join. This gate outputs an engineering support level only. `ENGINEERING_SUPPORT` and `PARTIAL_SUPPORT` must not be rewritten as medical CCA/ICA confirmation.

Formal stenosis is publishable only after anatomy identity, CCA/ICA assignment, the lumen boundary, and the normal reference segment have all been reviewed by a human or expert. Otherwise the value must be marked candidate or estimated and must not be described as a medical diagnosis.

## Current boundary

ECA is not yet a stable label in formal geometry or a stenosis gate. CCA/ICA remain candidate identities. No automatic continuity or bifurcation relationship alone completes medical confirmation.

## Definition of completion

The teacher task is complete only when all conditions hold:

1. The 3D model matches case coordinates; the main aortic-arch-to-CCA/ICA structure is continuous, and key connections contain no conversion-induced break or abrupt size change.
2. Centerlines agree with the 3D body at key segments and locate CCA/ICA and the suspected stenosis segment. A centerline cannot replace the body or disguise a completion segment as source-label geometry.
3. Stenosis uses a clearly assigned vessel, a reviewed lumen boundary, and a reviewed normal reference segment. The HTML marks the minimum point, reference point, location, and value provenance.
4. HTML, standardized JSON, and geometry audit trace to one another, with manual or expert review complete.

Until these conditions are met, the project remains `L1.5_candidate_tree_review`. Stenosis can only be a candidate or estimate; `NOT_EVALUABLE` means that required human confirmation is missing, not that the software has failed.
