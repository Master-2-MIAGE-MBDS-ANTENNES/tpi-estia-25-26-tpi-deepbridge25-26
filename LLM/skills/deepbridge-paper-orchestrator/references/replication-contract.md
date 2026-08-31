# DeepBridge Subject Replication Contract

## Document Role

This contract defines how DeepBridge can serve as a subject reference while
separating reusable workflow structure from project-specific facts.

## Use When

Use it when creating a report block, replicating a similar study report, or
selecting a primary reference.

## Do Not Use For

- Do not copy the case-evaluation block into a report block.
- Do not turn one-time files, absolute paths, or temporary images into generic
  Skill rules.
- Do not rewrite candidate output as a clinical diagnosis.

## Primary Reference

The active DeepBridge project and its case-evaluation carrier are the sole
subject reference. Record version, source snapshot, and adopted scope before
use. Archive directories explain history only and are not active inputs.

## Auxiliary References

Academic writing, citation, experiment, figure, and LaTeX Skills may provide
local methods for organization, source verification, reproducibility,
figure QA, or PDF layout. They cannot override DeepBridge medical boundaries or
DAG/Harness rules.

## Allowed Replication

- Traceability among data governance, code, results, and human review.
- Stage structure from DICOM/CTA material to candidate identification and
  reviewable output.
- Separation of candidate, formal, and `NOT_EVALUABLE` states.
- Expression of limitations, evidence gaps, and future work.
- Organization of HTML, JSON, tables, figures, and review evidence.

## Prohibited Inheritance

- DICOM, personal identifiers, weights, secrets, absolute paths, ports, and
  temporary output.
- A threshold or patch that only works for one case.
- Unconfirmed CCA/ICA/ECA identity or a formal stenosis percentage without the
  required medical gates.
- Historical metrics without a traceable output source.

## Replication Ledger

Record `source_ref`, `source_version`, `adopted_layer`, `excluded_content`,
`target_difference`, `evidence_ref`, and `review_status` for every replication.

## Minimum Checks

- The active subject reference is unique and not archived.
- Each replicated item states its borrowed layer and excluded content.
- The new report contract is not replaced by the case contract.
- Candidate and formal status boundaries remain visible.

## AI Quick Summary

Reuse the evidence workflow, not sensitive assets or unverified clinical claims.
