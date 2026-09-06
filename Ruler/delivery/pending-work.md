# Validation And Extension Scope

## Scope

This page defines the evidence and engineering conditions for formal stenosis
release. It complements the rule-based capabilities already delivered and
separates release gates from optional extensions.

## Formal Validation Boundary

Formal stenosis release requires case-bound evidence for all of the following:

- side and identity of the CCA and ICA candidates against the source images;
- carotid bifurcation and exact measurement location;
- validated lumen boundary rather than the current outer or solid candidate
  surface;
- approved normal distal ICA reference segment;
- expert or manual review evidence bound to the same case and result.

The release policy holds `stenosis_percent` at `null` and the case status at
`NOT_EVALUABLE` until these evidence conditions are recorded.

## External-Geometry Measurement Scope

- Replace the linked HU cross-section proxy with a direct plane-by-plane
  caliber profile of the constructed external surface, if an external-geometry
  measurement is required as a separate engineering output.
- Preserve the minimum point, reference point, side, branch, source location,
  coordinate system, and calculation formula in machine-readable form.
- Keep the external-geometry candidate separate from the formal lumen-based
  stenosis result.

The current case already contains a non-formal proxy: `37.7382%` on the
image-left side and `28.8095%` on the image-right side. These values are not a
direct surface-mesh intersection and are not formal medical measurements.

## Geometry Continuity Scope

- Review the recorded label-interface gaps and confirm that any continuity
  repair follows source-derived geometry and does not create an unsupported
  vessel segment.
- Reassess the recorded long left CCA-to-ICA gap of `23.727 mm` using a
  source-bound local method before treating the repaired geometry as complete.
- Compare the repaired and unrepaired surfaces at every interface, including
  position, radius transition, continuity, and visual plausibility.

## DAG And HTML Change Control

- Decide whether the external-geometry candidate is only a delivery supplement
  or a formal output of the registered DAG block.
- If it becomes formal, update the atomic intent, executor, Renderer,
  checker, validator, contract, snapshot, registration, and affected input and
  output bindings together.
- Regenerate the HTML only through the governed route after the DAG change is
  closed. Do not patch a formal HTML result with unrerun data.

## Multi-Case Evaluation Scope

- Apply the closed rule route to the planned case set rather than relying on a
  single cached case.
- Compare candidate geometry, location, caliber profile, continuity, and gate
  status across cases.
- Keep failure and evidence-coverage records separate from successful
  engineering outputs.

This scope is outside the documentation-only release pass. CT/DICOM processing
and TotalSegmentator execution are disabled for this pass; existing artifacts
may be reused where they are already available.

## Formal Release Criteria

Formal measurement release requires the required medical evidence to be
recorded, direct measurement semantics to be explicit, all affected DAG
components to be synchronized, current HTML and machine-readable outputs to be
regenerated through the governed route, and the verification gate to pass.
