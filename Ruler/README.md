# Ruler: Deterministic Carotid Review Route

`Ruler/` is the rule-based and geometry-focused route of DeepBridge. It
consumes a controlled CTA/TSA DICOM series and produces traceable arterial
candidates for review. A candidate is not a diagnosis and is not a formal
stenosis percentage.

## Main demonstration

The case package below is the primary visual entry for the rule route:

[Open the interactive 3D HTML viewer](demo/case-0350623919/viewer/candidate_3d_viewer_v3.html)

The viewer presents candidate arterial geometry, CCA/ICA tracks, continuity
and breakpoint-repair evidence, and complete CT/HU observation layers. It is a
review surface for engineering evidence; it does not independently perform
TotalSegmentator inference in the browser.

To view it locally:

```powershell
cd Ruler/demo/case-0350623919/viewer
python -m http.server 8080
```

The repository contains the derived viewer package, manifest and documentation.
The original DICOM case remains local and is intentionally excluded from the
remote repository for data and privacy reasons.

## Role in the DeepBridge workflow

Ruler and the sibling `LLM/` route start from the same controlled data
governance. Ruler produces spatial and geometric evidence; LLM produces
experimental and statistical evidence. The routes may help identify input
anomalies for one another, but neither route confirms vessel identity or
replaces expert review. They meet only at the shared evidence and reporting
boundary.

## Current route output

- source-bound candidate arterial geometry;
- independent CCA/ICA centerline candidates;
- continuity and breakpoint-repair candidates;
- diameter and other geometric proxies;
- HTML, JSON and CSV review evidence.

The current route level is `L1.5_candidate_tree_review`. Formal
`stenosis_percent` remains `null` or `NOT_EVALUABLE` until vessel identity,
lumen boundaries, measurement position and the normal reference segment are
reviewed and approved by an expert.

## Teacher reading path

1. [Open the 3D viewer](demo/case-0350623919/viewer/candidate_3d_viewer_v3.html)
2. [Read the delivery overview](delivery/README.md)
3. [Read the submission overview](delivery/submission-overview.md)
4. [Read the evaluation status](delivery/evaluation-status.md)
5. [Follow the numbered reading order](00_READ_FIRST/README.md)

## Runtime entry

```text
Ruler/carotid-stenosis/measurement/run_target_mvp_v4.py
Ruler/tools/validate_target_mvp_v4.py
```

Formal execution uses the registered DataFlow-Harness route. Direct script
execution is reserved for local diagnostics and is outside the release path.

## Directory boundaries

| Directory | Responsibility |
| --- | --- |
| `carotid-stenosis/` | MVP rule code, configuration and I/O contracts |
| `delivery/` | teacher-facing delivery documents |
| `docs/` | route status, evidence and design records |
| `demo/` | non-formal derived HTML demonstration package |
| `learning/` | learning notes and reference material |
| `reports/` | report boundary and delivery guidance |
| `skills/` | optional agent rule assets |
| `tests/` | regression and contract tests |
| `tools/` | execution, rendering, validation and preparation tools |

## Release boundary

Historical experiments and visual candidates remain research evidence. They are
not formal entry points and cannot be promoted to a clinical conclusion without
the required data, expert review and reproducibility evidence.
