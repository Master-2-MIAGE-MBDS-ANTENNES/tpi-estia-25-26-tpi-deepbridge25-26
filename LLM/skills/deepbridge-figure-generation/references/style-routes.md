# Figure Style Routes

## Document Role

This document constrains style references for the active flow-block route. Style does
not change the source, facts, or output contract.

## Use When

Read it after `route_id` is selected and before a style profile is recorded.

## Do Not Use For

- Do not replace specialist data-figure, Nature-layout, or flow-structure rules.
- Do not move visual semantics from one route to another.
- Do not treat example facts, numbers, or case content as new evidence.

## Standard References

| Route | Primary reference | May reuse | Must not reuse |
| --- | --- | --- | --- |
| `complex-flowchart` | `flow-block-workflow` | Workflow structure, maintenance set, structure/layout/delivery QA | Statistical color semantics or unimplemented future steps |

## Route Boundaries

### `complex-flowchart`

The primary user artifacts are editable HTML and a static image from the same
render. Layout and observation evidence are mandatory.

## Route Lock Rule

After route selection, a style change may alter layout or export but cannot
silently change route, source, or factual content.

## Failure Signatures

- `BLOCKED_FIGURE_ROUTE_DRIFT`
- `BLOCKED_FIGURE_REFERENCE_MISUSE`
- `BLOCKED_FIGURE_DELEGATE_UNAVAILABLE`
- `BLOCKED_COMPLEX_FLOWCHART_MAINTENANCE_SET_INCOMPLETE`

## Minimum Checks

- Primary reference and reuse boundary are traceable.
- Route purpose matches input type.
- Output form matches `route_id`.
- A flowchart does not describe an unimplemented stage as complete.

## AI Quick Summary

Complex workflow figures use the `flow-block-workflow` contract. Once locked,
route changes require a new handoff. Numeric-figure style profiles are no
longer part of this adapter.
