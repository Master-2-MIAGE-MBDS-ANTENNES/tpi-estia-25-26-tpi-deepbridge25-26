# Ruler: Numbered Teacher Reading Order

Start with this file when reviewing the `Ruler` project. The numbered groups
are a teacher-facing navigation layer. The existing physical directories keep
their original names because the registered DAG route and scripts reference
those paths directly.

## 01 - Teacher Delivery

Read the English-only delivery surface first:

1. [`delivery/README.md`](../delivery/README.md)
2. [`delivery/submission-overview.md`](../delivery/submission-overview.md)
3. [`delivery/submission-conclusion.md`](../delivery/submission-conclusion.md)
4. [`delivery/pending-work.md`](../delivery/pending-work.md) - validation and
   extension scope

This section states the project purpose, current result, submission claim, and
formal validation conditions.

## 02 - Method And Contract

Read the English-only delivery summaries first. The source implementation
documents are optional technical references and are not part of the teacher
delivery path:

1. [`delivery/submission-overview.md`](../delivery/submission-overview.md)
2. [`delivery/route-status.md`](../delivery/route-status.md)
3. [`delivery/mvp-contract.md`](../delivery/mvp-contract.md)
4. [`delivery/evaluation-status.md`](../delivery/evaluation-status.md)

The implementation references remain under `carotid-stenosis/` and
`docs/route-overview/`; they may contain internal-language material.

## 03 - Evidence And Evaluation

Use this section to inspect the current evidence boundary and candidate
interpretation:

1. [`delivery/evaluation-status.md`](../delivery/evaluation-status.md)
2. [`delivery/external-geometry-caliber-candidate.md`](../delivery/external-geometry-caliber-candidate.md)
3. [`delivery/external-geometry-caliber-candidate-0350623919.json`](../delivery/external-geometry-caliber-candidate-0350623919.json)
4. [`reports/README.md`](../reports/README.md)

The case-level HTML and result packages remain in the configured runtime output
root and are not copied into this source tree.

## 04 - Learning And History

Read this section only when project background or discarded approaches are
needed. It is supporting context, not the primary submission path:

1. [`delivery/history-and-limitations.md`](../delivery/history-and-limitations.md)
2. [`delivery/pending-work.md`](../delivery/pending-work.md) - validation and
   extension scope

Raw learning notes and reference material under `learning/` are internal
working material and are not part of the teacher delivery surface.

This section is supporting context, not the primary submission path.

## 05 - Implementation Reference

Use this section for technical inspection after the delivery and evidence
sections. It is not required for the teacher reading path:

1. [`carotid-stenosis/measurement/`](../carotid-stenosis/measurement/)
2. [`carotid-stenosis/config/`](../carotid-stenosis/config/)
3. [`tools/`](../tools/)
4. [`skills/`](../skills/)

These paths contain implementation assets and are not a replacement for the
teacher-facing conclusions.

## 06 - Tests And Verification

Read this section only to inspect regression coverage and contract checks:

1. [`tests/`](../tests/)
2. [`tools/validate_target_mvp_v4.py`](../tools/validate_target_mvp_v4.py)

Tests and validators describe reproducibility and guard conditions. They do not
replace expert review of vessel identity, lumen boundary, or the reference
segment.

## Current Processing Boundary

The current delivery surface reuses existing artifacts. It does not read new
CT/DICOM data, run TotalSegmentator, validate a case, or rerun the formal
DataFlow-Harness route.
