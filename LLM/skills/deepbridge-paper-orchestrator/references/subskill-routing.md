# Specialist Skill Routing

## Document Role

This contract routes paper work to the four public capabilities and the
independent visual sibling. It preserves atomic inputs, outputs, ownership,
registration checks, and current-run handoffs.

## Use When

Use it for structure planning, prewriting evidence collection, section writing,
visual handoff consumption, and final verification.

## Do Not Use For

- A local Skill is not automatically a registered external package.
- Consolidation does not remove atomic validation or handoff fields.
- Do not change the paper contract or create a private DAG route here.
- Do not use an old six-capability ID in a current handoff.

## Routing Table

| Group | Package/capability | Input | Handoff | Forbidden shortcut |
| --- | --- | --- | --- | --- |
| Structure | `academic-paper-production` / `capability:academic-paper-structure` | Project brief, report/page constraints, venue constraints | Structure blueprint, section contracts, paragraph budget, figure/table decisions | Start prose or evidence search before the structure contract is closed |
| Prewriting | `academic-paper-production` / `capability:academic-paper-prewriting` | Structure blueprint, research question, project context, source inventory | Preliminary draft, theory/source ledger, evidence inventory, Claim-Evidence Map | Treat a search hit or user statement as verified support |
| Composition | `academic-paper-production` / `capability:academic-paper-composition` | Closed blueprint, prewriting packet, evidence map, style constraints | Sections, paragraphs, wording/change record, unresolved debt | Write conclusions before evidence or silently change claim strength |
| Verification | `academic-paper-production` / `capability:academic-paper-verification` | Draft, blueprint, prewriting packet, Claim-Evidence Map, citation bundle, visual handoff, layout report | Verification ledger, debt list, machine disposition, human-review request | Inherit a previous gate, invent support, or treat machine pass as human approval |
| Visual generation and handoff | `flow-block-workflow` / `capability:flow_block_workflow` | Visual intent, source evidence, stage relations, figure contract | Editable source, static asset, provenance, layout, observation, and QA evidence | Route image or chart generation through the paper package |

## Local DeepBridge Routing

- `deepbridge-dicom-ai-pipeline`: DICOM governance and AI pipeline context.
- Candidate geometry and centerline evidence: report inputs only; no local
  measurement Skill is registered in this package.
- `deepbridge-infra-stack`: service architecture and runtime environment.
- `academic-paper-production`: evidence, writing, external-visual consumption,
  and verification; it does not generate images.
- `flow-block-workflow`: visual generation, complex flow structure, layout,
  HTML, static image, and observation handoff.
- `deepbridge-figure-generation`: migration adapter only; it is not a separate
  figure route.

The report route may describe candidate geometry and reviewable output, but it
must not output formal stenosis when anatomy, lumen boundaries, or reference
segments are unconfirmed.

## Availability and Failure

Before routing, record `available`, `missing_dependency`, `unregistered`,
`incompatible`, or `not_applicable`. An unavailable capability blocks a success
handoff or enters an explicit constrained-draft mode; a prompt cannot impersonate
registration. Visual requests remain blocked until the flow package returns a
sealed handoff.

## AI Quick Summary

Route each atomic capability to its owner, preserve its handoff, and verify
registration and availability before claiming completion.
