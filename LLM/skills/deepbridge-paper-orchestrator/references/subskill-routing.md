# Specialist Skill Routing

## Document Role

This contract routes paper work to consolidated external packages and defines
atomic capability inputs, outputs, and ownership.

## Use When

Use it for experiment audit, literature verification, section writing, visual
handoff consumption, language review, or LaTeX/PDF layout.

## Do Not Use For

- A local Skill is not automatically a registered external package.
- Consolidation does not remove atomic validation or handoff fields.
- Do not change the paper contract or create a private DAG route here.

## Routing Table

| Group | Package/capability | Input | Handoff | Forbidden shortcut |
| --- | --- | --- | --- | --- |
| Evidence | `academic-paper-production` / `capability:research-evidence-audit` | Data, code, logs, results | Evidence inventory and experiment status | Use document numbers instead of outputs |
| Literature | `academic-paper-production` / `capability:literature-citation-verification` | Questions, sources, Claims | Verified references and citation map | Invent DOI, author, or conclusion |
| Drafting and assurance | `academic-paper-production` / drafting and Claim capabilities | Blueprint, evidence map, section contract | Draft sections and evidence debt | Write conclusions before evidence |
| Visual generation | `flow-block-workflow` / `capability:flow_block_workflow` | Workflow/visual evidence and stage relations | Editable HTML, static image, layout source, observation evidence | Route image generation through the paper package |
| Language and layout | `academic-paper-production` / language and PDF capabilities | Closed draft, glossary, external visual refs, citations | Edited source, PDF, layout report | Change factual strength during polish |

## Local DeepBridge Routing

- `deepbridge-dicom-ai-pipeline`: DICOM governance and AI pipeline context.
- Candidate geometry and centerline evidence: report inputs only; no local
  measurement Skill is registered in this package.
- `deepbridge-infra-stack`: service architecture and runtime environment.
- `academic-paper-production`: evidence, writing, external-visual consumption,
  and PDF work; it does not generate images.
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
registration.

## AI Quick Summary

Route each atomic capability to its owner, preserve its handoff, and verify
registration and availability before claiming completion.
