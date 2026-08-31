# Paper Orchestrator Build Process

## Document Role

This record explains the decisions that converged specialist Skills into one
top-level orchestrator with four public capability contracts and DAG/Harness
governance. It is historical context, not current experiment evidence.

## Use When

Read it when changing the report-block boundary, adding a capability, or
modifying intent closure.

## Do Not Use For

- Do not use the process record as current fact evidence.
- Do not replace the subject reference, active intent table, or canonical
  Harness with this record.

## Confirmed Decisions

1. The research report is limited to 20 pages and covers topic, organization,
   State of the Art, research process, and implementation results.
2. The top-level orchestrator delegates to the ordered capabilities
   `academic-paper-structure`, `academic-paper-prewriting`,
   `academic-paper-composition`, and `academic-paper-verification`; image
   generation is excluded from the paper package.
3. Visual and complex flow outputs are delegated to the registered
   `flow-block-workflow` package, then passed to paper composition or
   verification as external references.
4. DAG governs boundaries, dependencies, versions, verification gates, and
   release; the Harness performs formal execution.
5. Overleaf is an editing, compilation, and collaboration layer, not a fact
   source.
6. DeepBridge is the subject reference only for evidence organization; sensitive
   data, absolute paths, temporary patches, and unverified medical claims are
   not inherited.
7. Paper production remains independent from the case-evaluation block and does
   not change its fixed input/output contract.

## Rejected Directions

- Exposing the six former fine-grained capabilities as six public routes.
- Using `academic-paper-writer` as the sole data-to-release orchestrator.
- Installing an unreviewed public Skill collection.
- Adding an unregistered `paper` route.
- Keeping numeric-figure generation inside the paper package.
- Presenting historical metrics as a new experiment.
- Presenting candidate stenosis as a formal clinical result.

## Standing Gates

- Every material Claim has an evidence reference and permitted wording.
- Experimental results carry an evidence class.
- Citations, external visual provenance, PDF limits, and sensitive data are
  checked independently.
- Machine verification still leaves human review pending.
- Intent changes update the complete execution chain and rerun from the earliest
  invalid stage.

## Consolidation Decision

Image generation and complex flow blocks belong to `flow-block-workflow`.
`academic-paper-production` only consumes those external references during
layout. Both packages remain subject to parent DAG/Harness registration,
compatibility, and current-run verification.

## Next Iteration

Promote a new capability to an independent Skill only after stable inputs,
outputs, ownership, and gates are demonstrated. The current four capabilities
must first pass capability closure, compatibility synchronization, canonical
mounting, current-run Harness execution, and the parent verification gate.

## AI Quick Summary

The design uses one evidence-first orchestrator, two specialist output
packages, strict boundaries, and current-run verification.
