# Capability Consolidation Decision

## Decision

The report route uses one consolidated paper-production package with four public
capabilities and one independent visual sibling:

1. `document-generation-intake` remains the pre-DAG intake and template
   preparation layer.
2. `academic-paper-production` provides the ordered paper capabilities:
   `academic-paper-structure → academic-paper-prewriting →
   academic-paper-composition → academic-paper-verification`.
3. `flow-block-workflow` owns governed visual generation, complex flow-block
   design, HTML/static rendering, layout maintenance, observation, and visual
   human-review evidence.

The project top-level orchestrator remains the semantic owner. The packages are
parent-bound capability providers, not private DAG nodes or private routes.

## Absorption Map

| Previous capability cluster | Consolidated capability | External package | Boundary |
| --- | --- | --- | --- |
| report structure, venue constraints, section and paragraph planning | `capability:academic-paper-structure` | `academic-paper-production` | structure blueprint, paragraph contracts, page budget, claim locations, and figure/table decisions |
| experiment evidence audit, source inventory, theory and literature preparation | `capability:academic-paper-prewriting` | `academic-paper-production` | preliminary draft, search/screening ledger, evidence inventory, and Claim-Evidence Map |
| paper drafting, language polishing, paragraph responsibility | `capability:academic-paper-composition` | `academic-paper-production` | section prose and constrained wording from a closed plan and evidence packet |
| argument review, citation checks, experiment checks, LaTeX/PDF observation | `capability:academic-paper-verification` | `academic-paper-production` | verification ledger, evidence debt, external visual provenance, layout observations, and human-review request |
| visual and complex flow outputs | `capability:flow_block_workflow` | `flow-block-workflow` | editable HTML, static image, layout and review evidence |

The previous six capability IDs are historical mapping labels only. They must
not appear in an active route or current handoff.

## Boundary Rules

- Grouping is by shared evidence lineage and output lifecycle, not by the number of old Skill directories.
- Images and flow blocks remain outside the paper package because generation, HTML/layout, observation, and review are governed by the flow workflow output contract.
- The paper package consumes only external visual references; it may place them into LaTeX but cannot regenerate them.
- `academic-paper-delivery` is not a public capability. LaTeX/PDF is a
  verification-stage observation and evidence surface.
- Local Skills such as citation, experiments, polishing, revision, and layout
  remain internal implementation references behind the four public boundaries.
- The retired figure route has no active dependency. Historical candidate evidence is retained only as historical evidence and cannot satisfy a current run.
- `Overleaf` remains a compilation and observation layer; it is not a package fact source.

## Conversion Status

The paper package remains a candidate until static validation, capability
closure, compatibility sync, parent mount, current-run execution, verification,
and human review have all passed. Updating this routing document does not by
itself create a canonical registry entry.
