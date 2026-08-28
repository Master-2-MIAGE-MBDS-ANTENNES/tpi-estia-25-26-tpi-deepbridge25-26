# Figure Skill Non-Conflict Boundary

## Document Role

This document defines ownership and write isolation for candidate figure work.

## Use When

Read it before a candidate figure package is created, modified, moved, or
handed to another workflow.

## Do Not Use For

- Do not modify paper orchestration, canonical DAG/Harness, formal reports, or
  the global Skill registry.
- Do not claim another task's artifact directory or reuse its `run_id`.

## Ownership Matrix

| Owner | Owns | Allowed action here |
| --- | --- | --- |
| `deepbridge-paper-orchestrator` | Report scope, sections, evidence, Overleaf/PDF | Receive the figure handoff |
| `deepbridge-figure-generation` | Figure intent, route, candidate artifact, figure QA handoff | Write only its candidate namespace |
| Specialist route package | Data or flow rendering and route QA | Write only the assigned artifact root |
| DAG/Harness | Intent, executor, Renderer, registry, release gate | Candidate work must not write here |

## Candidate Write Scope

Every handoff declares:

- `scope_owner=deepbridge-figure-generation`;
- a unique `artifact_namespace` for the current run;
- workspace-relative `artifact_root_rel`;
- a root outside all reserved directories.

## Invocation Boundary

The parent DAG workflow owns formal state and release. This adapter may prepare
a candidate handoff and run its static validator, but it cannot promote a
candidate or edit a formal result.

## Conflict Resolution

An ownership, path, namespace, or reserved-root conflict is a hard block. Do
not overwrite, move, delete, or silently merge the conflicting artifact.

## Failure Signatures

- `BLOCKED_FIGURE_SCOPE_CONFLICT`
- `BLOCKED_FIGURE_ARTIFACT_COLLISION`
- `BLOCKED_FIGURE_WRITE_SCOPE_INVALID`

## Minimum Checks

- `scope_owner`, `write_scope`, and `artifact_namespace` are present.
- `artifact_root_rel` is relative, exists, and is outside reserved roots.
- The root contains the current namespace as an independent path segment.
- No paper, formal DAG, registry, or unrelated task file was modified.

## AI Quick Summary

Candidate figures use a unique isolated namespace. Shared workspace access does
not authorize shared writes.
