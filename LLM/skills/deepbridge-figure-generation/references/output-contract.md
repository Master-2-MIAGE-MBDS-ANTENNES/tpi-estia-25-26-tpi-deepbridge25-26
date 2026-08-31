# Figure Output Contract

## Document Role

This contract defines visible and reproducibility artifacts for the active
flow-block route. It does not validate data truth, statistical correctness, or
medical meaning.

## Use When

Use it when assembling a route handoff, report figure inventory, or candidate
release package.

## Do Not Use For

- Do not use it to decide whether data or a medical result is valid.
- Do not replace specialist generation rules.
- Do not promote a candidate directly to a formal report release.

## Shared Handoff Schema

The handoff must include `scope_owner`, `write_scope`, `artifact_namespace`,
`run_id`, `qa_run_id`, `route_id`, `figure_intent`, `source_refs`, `claim_refs`,
`visible_artifacts`, `reproducibility_artifacts`, `qa_report`, and
`human_review_status`.

## Route-Specific Primary Outputs

| route_id | Primary visible output | Required reproducibility set |
| --- | --- | --- |
| `complex-flowchart` | Editable HTML and one static image rendered from it | Layout JS, explanation Markdown, `AGENTS.md`, structure/layout QA, render metadata |

The flowchart route must not be reduced to a static image. Numeric data-figure
generation is not an active output of this adapter or of the paper package.

## Artifact Path Closure

`artifact_root_rel` and every artifact path must be relative to the declared
workspace, must exist in the current candidate root, and must not contain an
absolute drive path or `..` traversal. Validate with:

```text
scripts/validate_figure_handoff.py --handoff <handoff.json> --artifact-root <root>
```

## Non-Conflicting Write Scope

The candidate must use `scope_owner=deepbridge-figure-generation`,
`write_scope=candidate_local`, and a unique namespace. It must not write into
the paper orchestrator, a formal DAG block, the Skill itself, or a reserved
report root.

## Report Boundary

The paper orchestrator may consume a closed figure handoff. It must not be
used as a substitute for current source, QA, or human-review evidence.

## Failure Signatures

- `BLOCKED_FIGURE_OUTPUT_CONTRACT`
- `BLOCKED_FIGURE_ROUTE_DELEGATE_MISMATCH`
- `BLOCKED_FIGURE_PRIMARY_IMAGE_MISSING`
- `BLOCKED_COMPLEX_FLOWCHART_HTML_MISSING`
- `BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_MISSING`
- `BLOCKED_FIGURE_REPRODUCIBILITY_BUNDLE_MISSING`
- `BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING`
- `BLOCKED_FIGURE_ARTIFACT_ROOT_PATH`
- `BLOCKED_FIGURE_HUMAN_REVIEW_REJECTED`
- `BLOCKED_FIGURE_SCOPE_CONFLICT`

## Minimum Checks

- Route and primary output agree.
- Delegate is available and `qa_run_id == run_id`.
- All paths are relative, exist, and remain inside the current namespace.
- Every flow image maps to a source, layout source, and current render evidence.
- HTML and static image come from the same flowchart render round.
- Human review remains pending until explicitly approved.

## AI Quick Summary

The active route fixes the visible artifact set: HTML plus static image for
flowcharts. Sources, QA, and current-run evidence are always part of the handoff.
