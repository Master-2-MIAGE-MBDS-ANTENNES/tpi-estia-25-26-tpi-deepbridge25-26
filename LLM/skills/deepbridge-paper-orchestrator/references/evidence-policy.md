# Evidence and Claim Policy

## Document Role

This policy prevents historical records, candidate results, and user statements
from being presented as current formal evidence or medical conclusions.

## Use When

Use it when auditing project material, building a Claim-Evidence Map, writing
Results or Discussion, or reviewing a release conclusion.

## Do Not Use For

- It does not replace expert anatomy or clinical review.
- It does not replace raw data, training logs, code versions, or metric scripts.
- Wording cannot hide missing evidence.

## Evidence Classes

| Class | Meaning | Permitted wording |
| --- | --- | --- |
| `newly_run` | Current run saved logs, configuration, and output | "The current run shows" |
| `preexisting_documented` | Traceable earlier record, not the current run | "Earlier documented results show" |
| `user_claim` | User-provided statement not independently checked | "Project material states" or pending |
| `pending` | Needs data, expert review, or reproduction | Limitation, plan, or gap only |
| `not_evaluable` | Formal gate is missing, so the target conclusion cannot be made | Explicitly not evaluable |

## Claim Record

Every material Claim records `claim_id`, `text`, `section`, `evidence_refs`,
`evidence_class`, `scope`, `permitted_wording`, `status`, and `reviewer`.
Without evidence references, a material Claim is `pending`. A related source
cannot be stretched beyond what it actually supports.

## DeepBridge Rules

- `candidate_minimum_diameter_mm` is candidate geometric evidence, not a formal
  diameter.
- `stenosis_percent` remains `null` until anatomy, lumen boundary, CCA/ICA/ECA
  identity, and reference segment are confirmed.
- A passing automatic candidate tree does not confirm anatomy.
- `READY_FOR_REVIEW` means a package is available for review. It is not formal
  evaluation when `formal_status=NOT_EVALUABLE`.
- Training metrics without current outputs, checkpoints, metric CSV, or a
  recomputable script remain `preexisting_documented` or `pending`.

## Minimum Audit

1. Sample material Claims from every section.
2. Apply extra checks to regression, superiority, clinical value, and diagnostic
   claims.
3. Trace every figure number to its source and calculation scope.
4. Verify that each citation supports the actual Claim.

## Failure Signatures

- An old metric is written as a new experiment.
- A candidate result is written as a formal medical conclusion.
- Discussion adds causality without evidence.
- Results do not distinguish verified, documented, and pending evidence.

## AI Quick Summary

Every material Claim needs a source, an evidence class, and permitted wording.
Numbers are not automatically current experiments.
