# Paper Workflow Coverage Matrix

## Document Role

This matrix defines what the paper orchestrator organizes and what specialist
capabilities must perform. Coverage is a lifecycle coordination measure; it is
not a percentage of facts that can be generated automatically.

## Coverage Model

| Lifecycle area | Top-level owner | Specialist handoff | Evidence of completion |
| --- | --- | --- | --- |
| Requirements, scope, and atomic intents | `deepbridge-paper-orchestrator` | `dag-block-workflow` | Input packet, intent table, source binding |
| Report structure and page budget | `deepbridge-paper-orchestrator` | `dag-report-template-bootstrap` | Structure contract and review |
| Evidence inventory and reproducibility | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:research-evidence-audit` | Evidence manifest and audit |
| Literature and citation verification | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:literature-citation-verification` | Verified references and Claim map |
| Visual generation, figure handoff, and flow layout | `deepbridge-paper-orchestrator` | `flow-block-workflow` / `capability:flow_block_workflow` | Editable HTML, static image, source, QA, observation evidence |
| Section drafting and assembly | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:paper-draft-composition` | Section drafts and open items |
| Claim assurance and evidence debt | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:claim-argument-assurance` | Revision list and Claim-Evidence gaps |
| Language and terminology | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:academic-language-polishing` | Constrained edited draft and glossary |
| LaTeX, PDF, and layout | `deepbridge-paper-orchestrator` | `academic-paper-production` / `capability:latex-pdf-layout` | Source, PDF, and layout report |
| Checklist, Gate, human review, and release | `dag-block-workflow` | `dag-verification-gate`, `dag-asset-mutation-governance` | Current verification and approval record |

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
