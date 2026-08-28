# Capability Consolidation Decision

## Decision

The project will use three external packages after conversion:

1. `document-generation-intake` remains the pre-DAG template and structure package.
2. `academic-paper-production` consolidates evidence auditing, literature verification, paper drafting, argument assurance, language polishing, LaTeX/PDF layout, and venue constraints. It does not generate images.
3. `flow-block-workflow` owns governed visual generation, complex flow-block design, HTML/static rendering, layout maintenance, observation, and human-review evidence.

The project top-level orchestrator remains the semantic owner. The packages are
parent-bound capability providers, not private DAG nodes or private routes.

## Absorption Map

| Previous capability source | Consolidated capability | External package | Boundary |
| --- | --- | --- | --- |
| experiment evidence audit | `capability:research-evidence-audit` | `academic-paper-production` | evidence inventory and reproducibility status |
| citation search and verification | `capability:literature-citation-verification` | `academic-paper-production` | verified references and claim mapping |
| paper drafting | `capability:paper-draft-composition` | `academic-paper-production` | section drafts and unresolved evidence |
| argument review | `capability:claim-argument-assurance` | `academic-paper-production` | claim closure and evidence debt |
| language polishing | `capability:academic-language-polishing` | `academic-paper-production` | constrained prose changes |
| LaTeX/PDF layout | `capability:latex-pdf-layout` | `academic-paper-production` | `.tex`, `.bib`, PDF and layout evidence |
| visual and complex flow outputs | `capability:flow_block_workflow` | `flow-block-workflow` | editable HTML, static image, layout and review evidence |

## Boundary Rules

- Grouping is by shared evidence lineage and output lifecycle, not by the number of old Skill directories.
- Images and flow blocks remain outside the paper package because generation, HTML/layout, observation, and review are governed by the flow workflow output contract.
- The paper package consumes only external visual references; it may place them into LaTeX but cannot regenerate them.
- The retired figure route has no active dependency. Historical candidate evidence is retained only as historical evidence and cannot satisfy a current run.
- `Overleaf` remains a compilation and observation layer; it is not a package fact source.

## Conversion Status

The two new package directories are candidate packages until static validation,
capability closure, compatibility sync, parent mount, current-run execution,
verification, and human review have all passed.
