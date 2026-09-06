# Teacher Delivery Package

## Purpose

This project provides a deterministic engineering route for reviewing arterial
geometry from a complete CTA/TSA DICOM series. It produces a source-bound 3D
candidate, independent centerline overlays, measurement candidates, and an
HTML review page.

The package supports structured review. It does not replace medical expertise,
does not confirm vessel identity automatically, and does not issue a clinical
diagnosis.

## Documentation Scope

This delivery pass consolidates existing rule-route documents and previously
generated artifacts. It is a documentation-only release pass: no CT/DICOM
read, TotalSegmentator execution, case validation, or DataFlow-Harness rerun is
performed. Existing artifacts define the evidence boundary for this release
surface; no new computational result is implied.

## Main Outputs

- A label-driven arterial surface candidate linked to the source image grid.
- Independent CCA/ICA centerline candidates for visual comparison.
- Candidate diameter and stenosis measurements with source locations.
- A separate external-geometry caliber-reduction candidate with source data.
- A review-ready HTML viewer and machine-readable JSON records.
- Explicit gate status showing whether a formal measurement is allowed.

## Submission Reading Order

1. [Submission overview](submission-overview.md) explains the rule-based method,
   data boundary, outputs, and review order.
2. [Submission conclusion](submission-conclusion.md) states the delivered
   scope, validation boundary, and correct submission claim.
3. [Route status](route-status.md) gives the compact processing route.
4. [MVP contract](mvp-contract.md) defines the required input, output, and
   formal measurement gates.
5. [Evaluation status](evaluation-status.md) records the current case-level
   evidence and gate state.
6. [External geometry caliber candidate](external-geometry-caliber-candidate.md)
   gives the basic screening values derived from existing cached evidence.
7. [Validation and extension scope](pending-work.md) defines the medical,
   geometry, DAG, and multi-case release conditions.
8. [History and limitations](history-and-limitations.md) records the bounded
   history of discarded approaches and the limits of the current claim.

The paired JSON file is machine-readable evidence for the external-geometry
candidate and is not a separate human-facing conclusion.

## Six-Label Baseline

The baseline model uses six project-local label slots:

1. Aorta
2. Brachiocephalic trunk
3. Image-left common carotid artery (CCA)
4. Image-right common carotid artery (CCA)
5. Image-left internal carotid artery (ICA)
6. Image-right internal carotid artery (ICA)

The label slots describe geometry sources. They are not raw CT intensity values.
External carotid artery (ECA) is not a stable direct label in the current
baseline and must not be claimed as automatically identified.

## Review Workflow

1. Open the generated HTML viewer.
2. Check source alignment, model continuity, centerline agreement, and the
   visible measurement locations.
3. Record manual vessel identity and any rejected candidate.
4. Run the project validator on the exported review JSON.
5. Allow a formal stenosis percentage only when every required anatomy and
   reference-segment gate passes.

## Current Case Boundary

For case `0350623919`, the primary candidate geometry and review artifacts are
available for engineering inspection. The release policy holds the formal
stenosis result at `null` / `NOT_EVALUABLE` until the required identity,
measurement, lumen, and reference-segment evidence is recorded.

## Language Boundary

All files in this delivery directory are written in English. Internal notes,
historical experiments, and raw research material remain outside this teacher
delivery surface.
