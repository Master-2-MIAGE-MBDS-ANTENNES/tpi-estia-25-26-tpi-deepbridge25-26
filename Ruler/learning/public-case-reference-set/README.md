# Public Case Reference Set

## Purpose

This directory supports visual study of carotid CTA appearances, including stenosis, near occlusion, non-significant plaque, and other vascular findings. These images are not DeepBridge source data and cannot be used directly as DeepBridge training truth.

## Current samples

| ID | Image | Study category | What it supports | What it cannot establish |
| --- | --- | --- | --- | --- |
| REF-001 | `reference_01_cta_nonsignificant_calcific_plaque.jpg` | Non-significant calcified plaque | CTA 2D/3D reconstruction, lumen, and measurement markers | Do not treat every calcification as severe stenosis |
| REF-002 | `reference_02_cta_carotid_web.jpg` | Borderline lesion: carotid web | Appearance of an intraluminal abnormal structure on axial and sagittal views | A carotid web is not the same as this project's atherosclerotic stenosis |
| REF-003 | `reference_03_cta_2d_3d_reference.jpg` | CTA structural reference | Correspondence between 2D slices and 3D vessel reconstruction | The image has no explicit lesion ground truth |
| REF-004 | `reference_04_cta_near_occlusion_original.jpg` | Original near-occlusion case | CTA 3D appearance and vessel course in a near-occlusion case | A 3D appearance alone cannot calculate stenosis |
| REF-005 | `reference_05_ct_coronal_sagittal_stenosis_original.jpg` | Original CTA stenosis case | The stenotic segment indicated by the source arrows on coronal and sagittal views | Source-case labels cannot be transferred to a DeepBridge case |
| REF-006 | `reference_06_cta_70_percent_stenosis_original.jpg` | Approximate 70% stenosis case | Severity reported with CTA, angiography, and IVUS comparison | The public 70% value cannot be assigned to a DeepBridge case |

## Image-reading rules

Carotid stenosis is not simply the brightest location. Inspect whether the contrast-filled lumen becomes locally narrow, whether the change persists across adjacent slices, whether the lesion segment is smaller than a normal reference segment of the same vessel, whether there is continuous non-opacification or a thread-like residual lumen, and whether the finding corresponds across axial, coronal, sagittal, or MIP views.

Formal grading usually follows a method such as NASCET and requires review by an imaging professional. Public images teach what to inspect; they do not replace expert confirmation.

## Relationship to DeepBridge data

The current DeepBridge `0350623919` TSA series contains 1,230 slices, but no physician lesion box, mask, laterality grade, or stenosis percentage was found. Therefore:

- Public references establish visual vocabulary and review wording.
- DeepBridge images require independent candidate-slice selection.
- A candidate slice cannot automatically become a formal positive sample.
- Without expert confirmation, labels must remain `suspected` or `needs_expert_review`.

## License and source

Images were downloaded from open-access article image URLs in PubMed Central. PMCID, figure number, license, and original URL are retained in `reference_manifest.csv`.

- REF-001: PMC11352936, CC BY; the caption describes a non-significant calcified plaque on CTA.
- REF-002: PMC7789621, CC BY; the caption describes axial and sagittal CTA findings of a carotid web.
- REF-003: PMC6537161, CC BY; the caption describes 3D reconstruction and 2D slices of carotid CTA.
- REF-004 and REF-005: PMC10731602, CC BY-NC-ND; original CT/CTA images of carotid stenosis and near occlusion are retained without modification.
- REF-006: PMC10631408, CC BY-NC; case 1 reports approximately 70% right ICA origin stenosis with CTA, angiography, and IVUS comparison.

These images are for local learning and project discussion. Re-publication or commercial training use requires an independent license check.
