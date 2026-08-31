---
name: deepbridge-paper-orchestrator
description: Use when a DeepBridge research paper or report must be assembled from existing data, experiments, literature, figures, and LaTeX/Overleaf assets under DAG/Harness governance.
---

# DeepBridge Paper Orchestrator

## Document Role

This Skill organizes requirements, evidence, and specialist capabilities into a
traceable report-production chain. The parent DAG Skill and canonical
DataFlow-Harness remain responsible for formal governance and execution.

## Use When

Use it when existing DeepBridge material must become a research report, paper,
State of the Art section, verified experiment summary, figure set, or Overleaf
package.

## Do Not Use For

- Do not perform medical diagnosis, vessel anatomy confirmation, or training
  algorithm implementation here.
- Do not promote candidate geometry to a formal stenosis percentage.
- Do not execute unregistered scripts, edit a canonical registry directly, or
  treat Overleaf as the source of facts.

## Relationships

- Upstream: controlled project evidence, upstream case-evaluation outputs,
  assignment requirements, and literature sources.
- Downstream: LaTeX/PDF, citation library, figures, evidence map, verification
  package, and human-review package.
- Priority: DAG/Harness and the report-block contract override this Skill;
  references and temporary wording cannot override either.

## Quick Start

1. Read `references/workflow-contract.md` and lock scope, language, and page
   limit in an input packet.
2. Read `references/intent-contract.md` and bind atomic intents to sources.
3. Route specialist work through `references/subskill-routing.md`.
4. Classify every fact and conclusion with `references/evidence-policy.md`.
5. Use `references/replication-contract.md` when DeepBridge is a subject
   reference.
6. Check lifecycle coverage with `references/coverage-matrix.md`.
7. Apply `references/verification-checklist.md` before any release claim.

## Core Rules

- Evidence comes before prose. Missing evidence becomes a limitation or a
  pending item; it is never invented.
- Do not mix `newly_run`, `preexisting_documented`, `user_claim`, `pending`, and
  `not_evaluable`.
- Keep paper-production capabilities atomic inside their consolidated package;
  the orchestrator routes them but does not replace them or generate images.
- The current public capability sequence is
  `academic-paper-structure → academic-paper-prewriting →
  academic-paper-composition → academic-paper-verification`. Local academic
  Skills are implementation references behind these four boundaries, not extra
  external routes.
- Image generation and complex flow blocks use the registered
  `flow-block-workflow` external Skill. The paper package consumes only sealed
  external image references during layout.
- The paper block is independent of `deepbridge-carotid-case-evaluation` and
  consumes only sealed evidence references.
- Formal routes use the canonical Harness. Direct scripts are diagnostic only
  and cannot create released assets.
- Any intent, source, Skill, contract, or evidence change invalidates downstream
  evidence and reruns from the earliest affected stage.

## Failure Signatures

- `BLOCKED_REPORT_EVIDENCE_MISSING`
- `BLOCKED_REPORT_CLAIM_UNSUPPORTED`
- `BLOCKED_REPORT_ROUTE_UNREGISTERED`
- `BLOCKED_REPORT_HUMAN_REVIEW_MISSING`
- `BLOCKED_REPORT_CLINICAL_CLAIM_UNSUPPORTED`

## Minimum Checks

- Input packet, intent table, evidence inventory, and report structure are
  locatable.
- Every material Claim has evidence and permitted wording.
- PDF compilation and page-limit checks pass when PDF is in scope.
- The package excludes DICOM, patient exports, model weights, and unredacted
  case data.
- Machine verification leaves the status at `pending_human_review` until an
  explicit human approval is recorded.

## AI Quick Summary

Orchestrate evidence, specialist routing, and release checks; never fill an
evidence gap with prose or convert a candidate result into a medical claim.
