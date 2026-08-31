# Rule-Based Route Submission Overview

## Purpose

The Ruler route is a deterministic engineering pipeline for reviewing arterial
geometry from one complete CTA/TSA DICOM series. It converts source-bound image
data into a reproducible 3D candidate, separate centerline evidence, candidate
diameter observations, and a reviewable HTML page.

The route is an engineering aid. It does not replace a radiologist or vascular
specialist, does not confirm vessel identity automatically, and does not issue
a clinical diagnosis.

## Submission Snapshot

The accompanying documents describe the existing rule-based artifacts. This
documentation pass intentionally performs no CT/DICOM ingestion, no
TotalSegmentator inference, no case validation, and no formal rerun. Existing
results are reused only as previously generated engineering evidence.

## Method

1. Bind the complete case to one unambiguous DICOM series and preserve the
   series, SOP Instance UID, slice order, spacing, orientation, and patient
   coordinates.
2. Read the registered label masks and keep their source paths and coordinate
   grid. The six project-local slots are aorta, brachiocephalic trunk, left CCA,
   right CCA, left ICA, and right ICA.
3. Build the primary 3D arterial candidate from the registered label masks.
   The surface is smoothed and regularized for visualization, while the source
   mask and coordinate provenance remain available for audit.
4. Generate CCA/ICA centerlines as a separate evidence layer. Centerlines are
   not silently converted into the primary solid and do not override the label
   geometry.
5. Sample candidate cross-sections along the source-bound centerlines and keep
   the point coordinates, area, equivalent diameter, and measurement status.
6. Derive a separate external-geometry caliber-reduction candidate from the
   retained source-bound profile. This is a screening proxy and is kept
   separate from the formal stenosis field.
7. Render the HTML viewer and machine-readable evidence package. The teacher
   page consumes pre-generated local assets; it has no CT upload field and does
   not read a new CT series at review time.
8. Apply the medical evidence gates. Vessel identity, bifurcation, lumen
   boundary, measurement location, and a normal reference segment must be
   confirmed before a formal stenosis value is allowed.

## What The Geometry Means

The displayed body is a CT-derived label-surface candidate. It represents the
outer geometry implied by the registered masks and source image grid. It is not
a lumen-wall segmentation, a flow model, a pressure model, or a direct HU
measurement of blood flow.

The centerline layer is independent supporting evidence. Agreement between a
centerline and the surface supports visual review, but it does not prove that a
track is CCA, ICA, or ECA. The current baseline has no stable direct ECA label.

## Required Outputs

- One source-bound 3D arterial candidate in the HTML viewer.
- Independent CCA/ICA centerline overlays.
- Candidate diameter observations with source coordinates.
- External-geometry caliber-reduction candidate with its formula and data
  provenance.
- Machine-readable provenance, gate, and review-status records.
- A bounded conclusion that distinguishes engineering evidence from medical
  confirmation.

## Current Case Status

For case `0350623919`, the complete source sequence is bound and the candidate
geometry, centerlines, measurement observations, HTML viewer, and review
evidence are generated. The case is currently at:

```text
release_level: L1.5_candidate_tree_review
candidate_status: PASS
formal_status: NOT_EVALUABLE
stenosis_percent: null
external_geometry_caliber_candidate: available_candidate_only
manual_identity_review: PENDING
```

This status means that the engineering route produced a reproducible candidate
for human inspection. It does not mean that the case has a confirmed carotid
identity or a formal stenosis result.

## Review Order

Open the case HTML first. Check the source alignment and surface continuity,
then compare the centerlines with the visible geometry and the measurement
locations. Use the associated review evidence to inspect the source images. If
an expert confirms the anatomy, lumen boundary, measurement location, and
normal reference segment, export and validate the structured review record.

Until those gates pass, retain `NOT_EVALUABLE` and `stenosis_percent: null`.

## Submission Boundary

The submission demonstrates a traceable rule-based reconstruction and review
route. It does not claim a clinical accuracy percentage, a confirmed ECA, a
confirmed CCA/ICA identity, or an official stenosis measurement. Those claims
require expert-labelled evidence that is not present in the current case
package.
