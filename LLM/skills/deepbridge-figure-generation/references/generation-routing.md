# Figure Generation Routing

## Document Role

This contract maps a locked flow-block route to its delegate, output set, and
rerun point. It does not generate data or decide medical meaning.

## Use When

Read it after figure intent and source references are available and before a
route-specific handoff is assembled.

## Do Not Use For

- It does not replace a specialist Skill.
- It cannot bypass source verification, figure QA, or human review.
- It cannot change canonical DAG/Harness routes, nodes, or state.

## Relationships

- Upstream: figure intent, source references, Claim-Evidence Map, and one locked
  `route_id`.
- Downstream: specialist handoff, output contract, and report figure inventory.
- Priority: DAG/Harness, then `output-contract.md`, then this routing contract,
  then optional style preferences.

## Stable Variables

| Variable | Meaning | Change effect |
| --- | --- | --- |
| `route_id` | The allowed `complex-flowchart` route | New handoff and route-stage rerun |
| `figure_intent` | Question answered by the figure | Re-evaluate Claims and rerun from intent |
| `source_refs` | Data or structural sources | Invalidate the old evidence and QA |
| `language` | Figure text language | Recheck labels and human review |
| `target_width` | Target layout width | Rerun layout/export only |
| `visible_output_policy` | Direct image or HTML plus image | Fixed by route contract |
| `qa_profile` | Route-specific QA set | May add checks, never remove minimums |

## Execution Route

### Shared intake

Lock the intent, Claim, sources, language, dimensions, audience, route, run
identity, and candidate artifact namespace.

### `complex-flowchart`

Delegate to `flow-block-workflow` and require editable HTML, a static image,
layout source, explanation Markdown, `AGENTS.md`, QA, and render metadata.

Numeric data-figure generation is retired from the project adapter and from
`academic-paper-production`. It must not be silently remapped to this flow
contract unless the request has first been converted into a valid governed flow
input packet.

## Rerun Rule

- Source, intent, or route change: rerun from intake and route selection.
- Plot code or style backend change: rerun from the affected Renderer.
- Flow structure change: rerun from state extraction/layout and render both
  HTML and static image again.
- QA-only wording change: computation may be reused, but current QA and human
  review must run again.

## Failure Signatures

- `BLOCKED_FIGURE_INPUT_INCOMPLETE`
- `BLOCKED_FIGURE_ROUTE_DRIFT`
- `BLOCKED_FIGURE_STAGE_RERUN_UNDECLARED`
- `BLOCKED_FIGURE_HANDOFF_INCOMPLETE`

## Minimum Checks

- Every stable variable has a traceable value.
- Delegate and output contract agree.
- Complex-flowchart HTML and static image come from one round.
- Old-round QA is never inherited as current-round QA.

## AI Quick Summary

Lock route and sources before delegation. Route, source, and structure changes
invalidate the affected downstream evidence.
