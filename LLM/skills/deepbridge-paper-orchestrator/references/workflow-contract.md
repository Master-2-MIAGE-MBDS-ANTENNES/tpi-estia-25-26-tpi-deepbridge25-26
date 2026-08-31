# Paper Workflow Contract

## Document Role

This contract defines paper orchestration stages, inputs, outputs, routes, and
regression points. It maps semantic work to DAG/Harness but does not define the
canonical registry.

## Use When

Use it for a new paper project, report-goal change, language or format change,
new evidence version, or rerun decision.

## Do Not Use For

- Do not replace the formal `dag-block-workflow` state machine.
- Do not replace experiment scripts, citation databases, or LaTeX templates.
- Do not authorize direct writes to formal assets or private routes.

## Input Contract

The input packet contains packet type, producer/version, input snapshot hash,
topic, reader, language, citation style, page limit, assignment requirements,
workspace-relative evidence paths and hashes, upstream results, experiments,
literature, figure candidates, subject-reference scope, exclusions, expected
outputs, and the human-review boundary. Raw DICOM, weights, secrets, and
unredacted cases are excluded.

## Execution Modes

| Mode | Purpose | Required stages |
| --- | --- | --- |
| `intake` | Inventory requirements, evidence, and boundaries | M00 |
| `bootstrap` | Establish report structure and template adaptation | M00 -> M10 |
| `draft` | Verify sources and compose sections | M00 -> M50 |
| `verify` | Review and regress the package | M50 -> M70 |
| `release` | Release after human approval | M70 -> M90 |
| `replicate` | Generate a report from a subject reference | M00 -> M15 -> M10 -> M90 |

## Stage Contract

| Stage | Input | Output | Stop condition |
| --- | --- | --- | --- |
| M00 | Request, evidence, intent | Input packet and scope decision | Unclear target, source, or permission |
| M10 | Structure, page limit, template | Section contract and budget | No semantic anchor |
| M20 | Skill list and versions | Compatibility result | Missing, unregistered, or drifted dependency |
| M30 | Route and executor | Binding and entry check | Unregistered route, executor, or write root |
| M40 | Evidence, literature, experiments | Draft, figures, citations | Missing key evidence without downgrade |
| M50 | Draft and sources | Claim-Evidence Map | Any material Claim lacks a source |
| M60 | Result package and intent | Checklist and repair record | Any hard intent fails |
| M70 | Verification and PDF | Transition Gate and review package | Privacy, page, or human status failure |
| M80 | Explicit approval | Formal report package | No approval or lifecycle closure |
| M90 | Release package and version change | Maintenance and affected-node record | Stale output or reference |

## Handoff Rules

Each stage retains `run_id`, input/output hashes, intent set, evidence references,
and status. A failure returns to the earliest invalid stage. Computation may be
reused only when an iteration fingerprint proves safety; Checklist, Gate, and
human review always run for the current round.

## Overleaf Boundary

Overleaf is an editing, compilation, and collaboration layer. Facts, metrics,
citations, and figure sources are sealed in the project evidence inventory
before entering `.tex`. Exported files can be controlled inputs but cannot be
the sole fact source.

## AI Quick Summary

Lock scope at M00, gather evidence before drafting, and require current
verification plus human approval before release.
