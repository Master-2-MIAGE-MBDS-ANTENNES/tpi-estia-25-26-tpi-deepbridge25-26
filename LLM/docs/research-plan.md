# DeepBridge Research Plan

## Scope

The long-term objective is to process DICOM/CTA studies and support three
medical questions: whether carotid stenosis is present, how severe it may be,
and what management category should be considered. The current deliverable is
more limited: establish a reproducible, auditable machine-learning baseline
and close the gap between raw imaging and expert-reviewed labels.

The imaging/viewer path and the AI path remain separate. The AI path covers
data governance, preprocessing, weak-label preparation, model experiments, and
service integration. It must not claim a complete stenosis diagnostic system
until expert labels and independent validation exist.

## Data audit record

The historical audit used project-local data paths that are intentionally not
included in this source delivery:

```text
dataset/dataset_chu_nice_2020_2021
artifacts/dataset-governance/db_audit_dcm
```

Audit code:

```text
LLM/dataset_governance_audit.py
```

The documented audit counts are:

| Item | Count |
| --- | ---: |
| CAB archives | 150 |
| Raw DICOM entries | 138,008 |
| Readable DICOM files | 138,008 |
| CT DICOM files | 138,007 |
| Non-CT DICOM files | 1 |
| Unique CT patients | 148 |
| CT series/scans | 192 |
| Duplicate SOPInstanceUID files | 2,435 |
| Estimated unique CT DICOM files after cleaning | 135,572 |
| Series without SliceLocation | 30 |
| Single-file series | 26 |

The most frequent candidate CTA descriptions were `TSA`, `TSAO`, `ANGIO TSA`,
`Carotides`, `Angio Carotides`, and `TSA CD`. Dose reports, screen saves,
atlas matching, reformatted series, and other non-volume series should be
excluded with an explicit reason.

The historical clinical workbook contained 651 rows and 24 columns, with 150
non-empty scan codes. One scan code did not match the archive index exactly.
The workbook is a registry/outcome source, not an image-level segmentation
ground truth source.

## Label limitation

No verified image-level ground truth was available for carotid masks, stenosis
centers, lesion side, lumen diameter, NASCET percentage, or segmentation
ground truth. Existing outcome fields may support exploratory analyses but do
not directly supervise a stenosis detector.

The cohort is documented as largely diseased and surgically treated. It is
therefore not suitable for a healthy-versus-diseased classifier or a surgery
recommendation model without an appropriate control cohort. Current weak labels
are for representation-learning experiments only.

## Target pipeline

```text
CTA series screening
    -> focused preview generation
    -> expert annotation workflow
    -> patient-level supervised baseline
    -> segmentation and measurement research
```

### Phase 1: CTA series screening

Input: a metadata manifest containing `SeriesDescription`, spatial ordering,
spacing, thickness, and slice count. Output:
`artifacts/dataset-governance/cta_series_candidates.csv`.

Each row should contain `patient_id`, `series_uid`, `series_description`,
`dicom_count`, spacing fields, `candidate_status`, and `exclusion_reason`.

### Phase 2: Focused previews

For selected series, create a small review package containing representative
axial slices, coronal/sagittal MIP views, a neck-focused view, optional
left/right crops, and a metadata summary. Do not use a full-volume render as
the only review surface.

### Phase 3: Expert annotation

The annotation template should contain:

```text
patient_id
series_uid
preview_path
left_stenosis_grade
right_stenosis_grade
lesion_side
usable_for_training
reviewer
comment
```

Suggested grade values are `none`, `mild`, `moderate`, `severe`, `occlusion`,
and `unknown`. If an expert provides a percentage, add side-specific percent,
`measurement_method`, and provenance fields. A template becomes training data
only after expert review.

### Phase 4: Supervised baseline

Start with an interpretable, auditable baseline using preview images, selected
slices, MIP images, or geometry/radiomics features. Report per-side accuracy,
balanced accuracy, severe-stenosis sensitivity, confusion matrices, and the
patient-level split policy. Avoid a large 3D segmentation model before labels
are stable.

### Phase 5: Segmentation and measurement

After the review process is stable, investigate:

```text
ROI localization
    -> carotid lumen segmentation
    -> centerline extraction
    -> diameter/area profile
    -> NASCET-like candidate score
    -> viewer overlay and report
```

MONAI, nnU-Net, licensed pretrained vessel models, and classical vesselness or
thresholding methods are possible research tools. Tool choice does not remove
the need for expert labels and validation.

## Non-goals and safety boundaries

- Do not call weak labels medical truth.
- Do not train healthy-versus-diseased on a cohort without healthy controls.
- Do not submit DICOM, patient exports, masks, or model weights.
- Do not report a formal stenosis percentage without confirmed anatomy,
  lumen boundaries, reference segment, and current evidence.
- Do not run CT processing or model training as part of this documentation
  delivery audit.

## Current milestone

The useful milestone is a reproducible supervised-learning preparation path:
each scan is linked to an eligible CTA series or an exclusion reason, each
eligible series has a focused review package, reviewed labels are separated from
metadata, and the first baseline can be rerun when expert labels are available.
