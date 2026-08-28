---
name: deepbridge-figure-generation
description: Migration adapter for DeepBridge visual requests. It forwards governed flow-block visual requests to the canonical flow-block-workflow external Skill; paper production does not generate images.
---

# DeepBridge Figure Generation

## Document Role

This migration adapter identifies visual intent, locks the flow-block output
contract, and forwards the request to the canonical `flow-block-workflow`
external package. It does not replace data analysis, medical judgment, or
formal DAG/Harness execution.

## Use When

Use it for a complex workflow or structure figure. If the visual request is
not an explicit flow-block request, keep it blocked until the request can be
represented by the `flow-block-workflow` contract.

## Do Not Use For

- Do not invent data, experiment results, or medical conclusions.
- Do not route numeric data-figure generation to `academic-paper-production`.
- Do not treat a flowchart as a substitute for an unsupported numeric figure.
- Do not describe a local candidate as a released Skill or report.
- Formal DAG execution must return to `dag-block-workflow` and the canonical
  DataFlow-Harness.
- Do not modify parallel paper orchestration, formal DAG blocks, global Skill
  registries, or unrelated uncommitted work.

## Relationships

- Upstream: verified data or structural evidence, figure intent,
  Claim-Evidence Map, and report scope.
- Downstream: route-specific artifacts, source manifest, QA result, and the
  paper-orchestrator handoff.
- Conflict priority: DAG/Harness and report contracts, then this output
  contract, then route-specific rules, then temporary discussion.

## Route Selection

If the user has not chosen a flow-block route, ask:

> Choose the governed flow-block output: editable HTML plus a static image.

Exactly one `route_id` is written to the handoff. The adapter does not silently
mix routes, revive the retired numeric-data route, or call a retired standalone
figure Skill.

| route_id | Purpose | Delegate | Primary visible output |
| --- | --- | --- | --- |
| `complex-flowchart` | Complex workflows, stages, and structural diagrams | `flow-block-workflow` / `capability:flow_block_workflow` | Editable HTML plus static image |

## Shared Workflow

1. Lock visual intent, target Claim, sources, language, dimensions, and use.
2. Lock the `complex-flowchart` route and read [style-routes.md](references/style-routes.md).
3. Delegate through [generation-routing.md](references/generation-routing.md).
4. Assemble visible and reproducibility artifacts using
   [output-contract.md](references/output-contract.md).
5. Run [validation-and-regression.md](references/validation-and-regression.md)
   and `scripts/validate_figure_handoff.py` against the actual artifact root.

## Non-Conflict Boundary

Candidate output is written only inside a unique `candidate_local` namespace.
The handoff must declare `scope_owner`, `write_scope`, and
`artifact_namespace`. The paper orchestrator receives a handoff but is not
written by this adapter. A directory collision or ownership conflict blocks the
operation; it never triggers an overwrite or a shared `run_id`.

## Output Boundary

`complex-flowchart` delivers both editable HTML and a static image rendered from
that HTML. The image is generated and governed by `flow-block-workflow`; this
adapter retains only the route handoff, source references, contract, and QA
evidence. Numeric data-figure generation has no active route here.

## Failure Signatures

- `BLOCKED_FIGURE_ROUTE_UNRESOLVED`
- `BLOCKED_FIGURE_SOURCE_MISSING`
- `BLOCKED_FIGURE_OUTPUT_CONTRACT`
- `BLOCKED_COMPLEX_FLOWCHART_HTML_MISSING`
- `BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_MISSING`
- `BLOCKED_FIGURE_PROVENANCE_MISSING`
- `BLOCKED_FIGURE_VISUAL_REVIEW_MISSING`
- `BLOCKED_FIGURE_DELEGATE_UNAVAILABLE`
- `BLOCKED_FIGURE_ROUTE_DELEGATE_MISMATCH`
- `BLOCKED_FIGURE_ARTIFACT_PATH`
- `BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING`
- `BLOCKED_FIGURE_PRIMARY_IMAGE_EXTENSION`
- `BLOCKED_FIGURE_HUMAN_REVIEW_REJECTED`
- `BLOCKED_FIGURE_SCOPE_CONFLICT`
- `BLOCKED_FIGURE_ARTIFACT_COLLISION`
- `BLOCKED_FIGURE_WRITE_SCOPE_INVALID`

## Minimum Checks

- One valid route is selected and its delegate is available or explicitly
  blocked.
- Figure intent, sources, and Claims are traceable.
- The handoff uses the current `run_id` and has `qa_run_id == run_id`.
- Artifact paths are relative, exist, and stay inside the candidate root.
- The complex-flowchart maintenance set contains HTML, layout JS, Markdown,
  and `AGENTS.md` from the same round.
- Machine QA is not human approval. Visual artifacts remain available for human
  review before release.

## AI Quick Summary

- Purpose: one governed entry point for flow-block visual handoffs.
- Main rules: lock the flow route first, preserve sources and QA, and keep
  flowchart HTML and static image together.
- Common mistake: treating a visible image as permission to discard source and
  QA artifacts.
- Recheck: `references/output-contract.md`, route-specific rules, and
  DAG/Harness status.
