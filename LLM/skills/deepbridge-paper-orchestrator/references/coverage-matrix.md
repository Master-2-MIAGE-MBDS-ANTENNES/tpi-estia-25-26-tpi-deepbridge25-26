# Paper Workflow Coverage Matrix

## Document Role

This matrix defines the current paper route, its four public paper capabilities,
and the independent visual handoff. Coverage is a lifecycle coordination
measure; it is not a claim that facts can be generated automatically.

## Coverage Model

| Lifecycle area | Top-level owner | Specialist handoff | Evidence of completion |
| --- | --- | --- | --- |
| Requirements, scope, language, page limit, and atomic intents | `deepbridge-paper-orchestrator` | `dag-block-workflow` and `document-generation-intake` | Input packet, intent table, source binding |
| Detailed report structure, paragraph budget, claim locations, and figure/table decisions | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:academic-paper-structure` | Structure blueprint and paragraph contracts |
| Theory, literature, project evidence, search records, and preliminary draft | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:academic-paper-prewriting` | Source ledger, evidence inventory, screening record, Claim-Evidence Map |
| Visual generation, figure handoff, and flow layout | `deepbridge-paper-orchestrator` | `flow-block-workflow` / `capability:flow_block_workflow` | Editable HTML, static image, source, QA, observation evidence |
| Section and paragraph construction | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:academic-paper-composition` | Section draft, paragraph records, wording changes, and open items |
| Evidence, citation, argument, language, and PDF/layout verification | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:academic-paper-verification` | Verification ledger, debt list, layout report, and human-review request |
| Checklist, Gate, human review, and release | `dag-block-workflow` | `dag-verification-gate`, `dag-asset-mutation-governance` | Current verification and approval record |

## Active sequence

```mermaid
flowchart LR
  I[Scope and intake] --> S[academic-paper-structure]
  S --> P[academic-paper-prewriting]
  P --> C[academic-paper-composition]
  F[flow-block-workflow\nexternal visual handoff] -.-> C
  C --> V[academic-paper-verification]
  F -. provenance and QA .-> V
  V --> G[DAG verification gate]
```

The visual sibling may be invoked when the structure or draft identifies a
figure/table need, but it does not become a child capability of the paper
package. The paper package only consumes the sealed handoff.

## Interpretation

The orchestrator coordinates most of the path from requirements to a report
package: state, ordering, dependencies, evidence classes, capability routing,
regression, and delivery boundaries. It does not create unsupported research
facts. Claim coverage is determined by the evidence map and specialist outputs.

If a specialist capability is unavailable, the workflow may stop at inventory
or a constrained draft, but it cannot claim a completed paper or bypass the
Harness or human review.

## AI Quick Summary

Coverage measures organization and handoff, not automatic fact generation.
