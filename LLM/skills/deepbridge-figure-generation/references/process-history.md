# Figure Generation Skill Process History

## Document Role

This is a historical decision record for the figure-generation adapter. It
explains why the current entry point and route contracts exist; it is not data,
experiment evidence, or medical evidence.

## Use When

Read it when changing the adapter boundary, route consolidation, or regression
policy. Current rules remain authoritative over historical discussion.

## Do Not Use For

- Do not use this history to override `SKILL.md`, style routes, output contract,
  or canonical DAG/Harness rules.
- Do not describe a candidate package as formally registered without current
  registration and release evidence.

## Confirmed Decisions

1. Use one adapter entry point with two explicit routes.
2. Keep numeric figures and complex flow blocks on different output contracts.
3. Keep editable HTML as a core flowchart artifact, not an optional screenshot.
4. Preserve source references, generation sources, QA, and human-review status.
5. Let the paper package own numeric data figures and let the flow package own
   complex flow structures.
6. Keep candidate writes isolated from paper, formal DAG, and report roots.

## Rejected Directions

- Flat, uncoordinated figure Skills with no shared entry point.
- HTML as the default output for every figure type.
- A PNG-only flowchart handoff.
- A screenshot used as a substitute for source-bound data.
- A silent generic Renderer replacing route-specific rules.

## Standing Gates

- A route must be explicit before generation.
- Complex flowcharts require both HTML and a static image.
- Every route needs current source, generation, QA, and handoff evidence.
- Machine QA does not equal human approval.
- Candidate status does not equal formal Skill release.

## Rerun and Isolation Notes

Route, source, or structure changes invalidate the affected downstream stage.
Parallel work uses unique candidate namespaces and never shares an active result
directory or `run_id`.

## Next Iteration

Any new capability must first prove stable input, output, ownership, and QA
contracts. Registration and capability closure are required before formal use.

## AI Quick Summary

The current design converged on one explicit entry point, two non-interchangeable
routes, complete source/QA evidence, and isolated candidate work.
