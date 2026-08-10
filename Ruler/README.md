# DeepBridge routes

This directory contains the deterministic rule-based route. It is kept
separate from the existing `LLM/` route so that model experiments and geometry
rules can be evaluated independently.

## Route boundaries

| Route | Location | Ownership | Rule |
| --- | --- | --- | --- |
| Model / AI | `LLM/` | Existing team solution | Preserve the current training and inference plan. Do not rewrite it from the rule route. |
| Deterministic rules | `Ruler/` | Rule-based carotid geometry work | Build an explainable candidate tree from DICOM metadata, threshold masks, centerlines, and orthogonal measurements. |

The two routes may use the same source DICOM series, but they must not share
the same result directory or claim the same type of evidence. Model scores are
model evidence; rule outputs are geometric candidates until expert validation.

## Current rule solution

See [`carotid-stenosis/solution-v1.md`](carotid-stenosis/solution-v1.md) for
the stage-by-stage plan and [`carotid-stenosis/config/prototype-v1.json`](carotid-stenosis/config/prototype-v1.json)
for the path and parameter registry.

The rule prototypes now live under `carotid-stenosis/measurement/`. They are
not part of the model route. New rule implementation work should stay under
`Ruler/carotid-stenosis/` and only be promoted after the corresponding stage
has an evaluation record.
