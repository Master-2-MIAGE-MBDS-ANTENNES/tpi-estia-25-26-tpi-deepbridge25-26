# Pending Work

## Scope

This list records the work that remains before the rule-based route can claim a
formal stenosis result. It is separate from the engineering capabilities that
are already available in the delivery package.

## Priority 0: Submission Checklist

- [ ] Accept the GitHub Classroom assignment and confirm that the project
  repository has been created.
- [ ] Check the group slot for Monday, 7 September 2026, and notify the
  instructor if the group composition or project topic has changed.
- [ ] Keep the final project code and documentation in the associated
  repository, with the `Ruler` and `LLM` routes kept separate.
- [ ] Produce a structured report of no more than 20 pages covering the topic,
  organisation, state of the art, research results, and project achievements.
- [ ] Add the presentation support to the same repository.
- [ ] Rehearse the 20-minute presentation and the 20-minute question period.
- [ ] Confirm that every group member participates in the presentation.

The defence slot is 45 minutes in total: 20 minutes for the presentation,
20 minutes for questions and answers, and 5 minutes for jury deliberation.

## Priority 1: Medical Evidence

- Confirm the side and identity of the CCA and ICA candidates against the
  source images.
- Confirm the carotid bifurcation and the exact measurement location.
- Validate a lumen boundary rather than relying on the current outer or solid
  candidate surface.
- Select and approve a normal distal ICA reference segment.
- Record expert or manual review evidence bound to the same case and result.

Until these items are complete, formal `stenosis_percent` must remain `null`
and the case status must remain `NOT_EVALUABLE`.

## Priority 2: External-Geometry Measurement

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

## Priority 3: Geometry Continuity

- Review the remaining label-interface gaps and confirm that any continuity
  repair follows source-derived geometry and does not create an unsupported
  vessel segment.
- Reassess the recorded long left CCA-to-ICA gap of `23.727 mm` using a
  source-bound local method before treating the repaired geometry as complete.
- Compare the repaired and unrepaired surfaces at every interface, including
  position, radius transition, continuity, and visual plausibility.

## Priority 4: DAG and HTML Closure

- Decide whether the external-geometry candidate is only a delivery supplement
  or a formal output of the registered DAG block.
- If it becomes formal, update the atomic intent, executor, Renderer,
  checker, validator, contract, snapshot, registration, and affected input and
  output bindings together.
- Regenerate the HTML only through the governed route after the DAG change is
  closed. Do not patch a formal HTML result with unrerun data.

## Priority 5: Multi-Case Evaluation

- Apply the closed rule route to the planned case set rather than relying on a
  single cached case.
- Compare candidate geometry, location, caliber profile, continuity, and gate
  status across cases.
- Report failures and missing evidence separately from successful engineering
  outputs.

This priority is intentionally deferred while CT/DICOM processing and
TotalSegmentator execution are paused.

## Completion Criteria

The pending list is complete only when the required medical evidence is
recorded, the direct measurement semantics are explicit, all affected DAG
components are synchronized, the current HTML and machine-readable outputs
are regenerated through the governed route, and the verification gate passes.
