# Rule route roadmap v1

## Direction correction

The current P2-P3 artifacts are a pre-MVP candidate-geometry prototype. They
must not be described as the final MVP because they consume a prepared
candidate curve and do not yet recover a validated carotid tree from the 3D
CTA volume. The target route is defined in
[`target-mvp-v2.md`](target-mvp-v2.md).

## Objective

Build an explainable carotid tree from a reconstructed CTA volume, then promote
it to a formal diameter and stenosis measurement only after anatomy and lumen
boundaries are validated.

## Stages and gates

| Stage | Input | Output | Status | Gate to continue |
| --- | --- | --- | --- | --- |
| P0 Route isolation | Existing local prototypes and team model route | Independent `Ruler/carotid-stenosis/` tree | Done | No rule implementation remains under `LLM/`. |
| P1 Data contract | DICOM directory, `SeriesInstanceUID`, source table | Ordered series manifest with SOP/file binding | In progress | Every row maps to exactly one requested series. |
| P2 Vessel localization | 3D volume, neck ROI, optional seed | Carotid candidate vessel mask | Not achieved | Candidate region excludes bone and unrelated enhanced structures. |
| P3 Lumen mask | Candidate vessel mask | Reviewed carotid lumen mask | Not achieved | Lumen boundary is accepted for the case. |
| P4 Centerline and tree | Reviewed lumen mask | Root, bifurcation, CCA/ICA/ECA graph | Candidate only | Centerline is generated from the 3D lumen mask. |
| P5 Diameter profile | Lumen mask and tree | Per-point orthogonal diameter/area | Candidate only | Physical cross-sections are tied to labeled branches. |
| P6 Formal measurement | Validated profile and reference segment | Formal stenosis percentage | Not achieved | Reference segment and lumen are clinically reviewed. |
| P7 Final evaluation | Held-out cases and expert reference | Reproducible report and accepted result package | Not started | Results pass engineering, scientific, and clinical review. |

## Current checkpoint

The pre-MVP is the P2-P3 review package described in `mvp-v1.md`. The current
work has not reached the target T2-T5 3D vessel-tree MVP. A fixed patient-level
6/3 split has been recorded in
`config/mvp-patient-split-v1.json`; `0350623919` is the selected development
case for the first MVP output. Two cases have review artifacts and orthogonal
profiles. Cross-threshold stability is useful for prioritizing manual review,
but it does not prove that the candidate is a carotid lumen or that a clinical
stenosis is present.

## Required evidence before formal output

- The exact source series and every source SOP UID are preserved.
- The candidate root, bifurcation, and branch identity are confirmed.
- A lumen mask is reviewed or annotated by an expert.
- A reference segment rule is fixed before calculating a stenosis percentage.
- Evaluation uses cases not used to tune thresholds or select candidates.

## Release rule

Until P4-P6 are complete, the route may release only `candidate_review` data:
JSON, CSV, review images, and explicit warnings. It must not release a formal
medical diagnosis or an unqualified stenosis percentage.
