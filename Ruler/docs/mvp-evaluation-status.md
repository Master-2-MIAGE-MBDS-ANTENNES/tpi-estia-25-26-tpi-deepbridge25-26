# MVP Evaluation Status

## Scope

This page records the current reviewable MVP run. Candidate vessels are not described as confirmed CCA, ICA, or ECA, and diameter proxies are not described as formal stenosis percentages.

## Validated case

| Case | Automatic series parsing | Current delivery level | Formal stenosis percentage | Conclusion |
| --- | --- | --- | --- | --- |
| `0350623919` | `PASS`, 1,230 TSA slices | `L1.5_candidate_tree_review` | `null` | 3D candidate and review evidence are available; formal medical measurement is not evaluable |

The case-level 3D review artifacts are managed by the case output root. The source-directory boundary is described in [`reports/README.md`](../reports/README.md); the formal output is under `artifacts/target-mvp-v4/0350623919/`.

## Currently deliverable

- Provenance for the target series, DICOM/SOP data, and patient-space coordinates.
- 3D candidate tracks, candidate network, centerlines, and diameter proxies.
- A rotatable HTML viewer, candidate geometry image, and axial coverage image.
- Explicit medical gate status.

## CCA/ICA automatic engineering validation

Case `0350623919` includes the per-side `cca_ica_engineering_candidate_validation_v1` rule layer. It jointly checks spatial mapping, CCA/ICA label-track support, label endpoint distance, CTA/HU support, and the CCA-to-ICA candidate join distance. It determines whether a candidate is compatible with the current case data; it does not output a medical probability or replace expert confirmation.

The current result remains `PARTIAL_SUPPORT`, with the causes separated. In unified RAS space, the candidate CCA start is `0.2514 mm` from the native left CCA label and `3.9042 mm` from the native right CCA label; both pass the `5 mm` anchor gate. Both ICA label support and CTA/HU support are `1.0`, and both CCA-to-ICA candidate join distances are `0 mm`. The remaining limitation is insufficient native CCA-label coverage of the candidate upper segment. Coverage must not be interpreted as identity confirmation. CCA/ICA identity therefore remains unconfirmed, and formal stenosis remains `null`.

The `cca_ica_review_matrix_v1.json` matrix additionally checks whether three MPR evidence classes exist for each side: origin, bifurcation, and upstream coverage. Both sides have `PASS` assets, but this only proves that the review packet is complete. The matrix remains `BLOCKED` while manual MPR status is `PENDING`.

For practical review, the case directory provides `cca_ica_mpr_review_v1/identity_review.html`, which presents six MPR images and exports the per-side manual review JSON. Its default state is `INCOMPLETE`; the exported file must still pass the project validator.

The main 3D HTML manual-review form and this independent page share the `manual_anatomy_review_v1` contract. Each confirmation file carries `reviewed_at`, image UIDs, and SHA-256 hashes for the six MPR images. A review from another case or another image set cannot be reused.

The per-side hard gate remains `PARTIAL_SUPPORT`. The tightened rule checks both the first and last candidate endpoints instead of only the nearest endpoint: the maximum CCA endpoint distance is `41.230833 mm` on the left and `74.285126 mm` on the right, both above the `5 mm` limit. The candidate CCA upper segments therefore disagree materially with the native CCA labels and cannot be treated as engineering-passing support.

The automatic result is frozen separately in `cca_ica_automatic_validation_decision_v1.json` as `BLOCKED`. Start-point anchoring and CTA/HU support remain present, but full CCA endpoint matching failed and label coverage plus independent component auditing are incomplete. `identity_decision` remains `NOT_CONFIRMED`.

The automatic matrix and the medical identity gate are separate. Engineering support cannot be converted into a medical probability.

`cca_ica_label_anchor_validation_v1.json` separates validation into native CCA/ICA label slice bounds, candidate CCA extension beyond the label end, and enhanced support on the original CTA/HU grid. Both CCA candidates have CTA/HU support of `1.0`, but extend beyond the native CCA label ends by `122` and `197` slices. Native CCA-to-ICA label gaps are `13` and `78` slices. The label end therefore cannot be treated as the true bifurcation, and no straight line or interpolation may be used to force a bridge. The automatic state remains `BLOCKED` and final identity returns to side-specific CTA MPR review.

Origin validation first converts case reconstruction-index LPS coordinates into the RAS space of the TotalSegmentator NIfTI. Omitting this conversion creates false offsets of tens of millimeters. The conversion is fixed in `label_origin_chain_evidence_v1.json` and covered by regression tests.

## Formal measurement blockers

`stenosis_percent` must remain `null` until all of the following are available:

1. Confirmed carotid identity.
2. Confirmed CCA, ICA, ECA, and bifurcation labels.
3. A validated lumen boundary.
4. A reviewed normal reference segment.

## Use rule

After a new case run, append only case-level conclusions that can be reviewed. Do not replace a current rerun with an unrerun historical summary.
