# Figure Validation and Regression

## Document Role

This document defines route, source, output, visual, and current-run checks for
figure handoffs. Machine QA never substitutes for human approval.

## Gates

### Gate 1: Route and Source

- Exactly one allowed `route_id` is present.
- Delegate and capability are available, or the handoff records the missing
  dependency and remains blocked.
- `qa_run_id` equals the current `run_id`.
- Figure intent, target Claim, and source references are complete.
- Flowcharts do not use source-free screenshots or invent unimplemented stages.

### Gate 2: Output Contract

- `complex-flowchart` has editable HTML and one static image plus layout source,
  explanation Markdown, `AGENTS.md`, and QA.
- Every path is relative, exists, and belongs to the current candidate namespace.

### Gate 3: Visual and Human Review

- HTML and images are rendered in their final state and visually inspected.
- Text is readable; there is no material overlap, clipping, or misalignment.
- Flowcharts pass structure, layout, and delivery checks from
  `flow-block-workflow`.
- The handoff validator checks actual artifact paths, not only the route manifest.
- Human review status is explicit and remains pending until approved.

## Failure Signatures

- `BLOCKED_FIGURE_ROUTE_UNRESOLVED`
- `BLOCKED_FIGURE_SOURCE_MISSING`
- `BLOCKED_FIGURE_PRIMARY_IMAGE_MISSING`
- `BLOCKED_COMPLEX_FLOWCHART_HTML_MISSING`
- `BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_MISSING`
- `BLOCKED_COMPLEX_FLOWCHART_MAINTENANCE_SET_INCOMPLETE`
- `BLOCKED_FIGURE_VISUAL_REVIEW_MISSING`
- `BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING`
- `BLOCKED_FIGURE_DELEGATE_UNAVAILABLE`
- `BLOCKED_FIGURE_ROUTE_DELEGATE_MISMATCH`
- `BLOCKED_FIGURE_ARTIFACT_PATH`
- `BLOCKED_FIGURE_ARTIFACT_COLLISION`
- `BLOCKED_FIGURE_HUMAN_REVIEW_REJECTED`

## Regression Scenarios

1. An unspecified figure type blocks generation until one route is selected.
2. A flowchart without HTML returns `BLOCKED_COMPLEX_FLOWCHART_HTML_MISSING`.
3. A numeric data-figure request has no active route and cannot be silently
   delegated to the paper package.
4. Missing sources return `BLOCKED_FIGURE_SOURCE_MISSING`.
5. A missing artifact or `..` traversal returns `BLOCKED_FIGURE_ARTIFACT_PATH`.
6. A stale `qa_run_id` returns `BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING`.
7. A route/delegate mismatch returns `BLOCKED_FIGURE_ROUTE_DELEGATE_MISMATCH`.
8. A shared or reserved write root returns a scope or collision block.

## Release Conditions

- All three gates pass for the current candidate.
- `qa_run_id == run_id` and the validator passes against the actual root.
- Route, delegate, and capability agree.
- Candidate artifact namespace is unique and isolated.
- Human review is recorded before formal release.

## AI Quick Summary

Check route, source, output closure, visual quality, and current-run evidence in
that order. A machine-passing candidate still waits for human review.
