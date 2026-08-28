# DeepBridge AI and Model Path

This directory contains the AI, machine-learning, preprocessing, service, and
model documentation for DeepBridge. It is an independent sibling of `Ruler/`.
The two paths share project-level data contracts only; their implementation and
delivery boundaries are separate.

## Delivery status

- The source tree, research documentation, training scripts, and service
  contracts are included.
- The inference API still exposes a deterministic placeholder. It is not a
  trained clinical model.
- No DICOM data, patient export, mask, checkpoint, pretrained weight, or model
  cache is part of this delivery path.
- This audit checks structure, language, references, and static syntax only. It
  does not run CT processing, TotalSegmentator, training, or inference.
- Existing experiment metrics are historical, documented baselines. They are
  not new measurements from this audit and are not medical diagnoses.

## Reading order

1. `docs/architecture.md` - system boundary and component map.
2. `docs/research-plan.md` - data assumptions, labeling gap, and research plan.
3. `reports/stage-report-2026-07-14.md` - dated baseline milestone.
4. `reports/deepbridge-experiment-report.html` - teacher-facing experiment view.
5. `docs/training-baseline-results.md` - detailed historical experiment log.
6. `training/README.md` - reproducible script entry points and limitations.

## Directory map

```text
LLM/
|-- README.md
|-- docs/                 Architecture, environment, plan, and baseline results
|-- annotation/           Review-label preparation and review sheets
|-- preprocessing/        DICOM series screening and weak-label preparation
|-- training/             Training and evaluation scripts
|-- services/             FastAPI, Orthanc, and viewer integration
|-- skills/               Local workflow contracts and validation utilities
`-- reports/              Delivery-facing reports and historical summaries
```

The source tree keeps model logic in `training/` and the service boundary in
`services/api/app/`. Trained weights and future measurement components are not
source deliverables and must remain outside this package.

## Evidence boundary

The available project labels are weak, image-derived, or historical review
labels. They do not replace expert annotations for vessel identity, lumen
boundaries, stenosis location, or NASCET-style stenosis percentage. Any future
clinical claim requires source evidence, expert review, patient-level
validation, and a current verification gate.

## Data and runtime boundary

Local DICOM data, generated artifacts, environments, and model weights are
ignored by Git and must stay outside the submitted source package. Runtime
paths are configured through project-relative arguments or environment
variables; no absolute machine path is a delivery dependency.

## Acceptance checklist

- [x] English-only source and delivery text.
- [x] ASCII-only filenames under `LLM/`.
- [x] No DICOM, patient export, weight, checkpoint, or cache in the source tree.
- [x] Python, JSON, JavaScript, and Markdown references pass static checks.
- [x] API boundary is explicit about placeholder inference.
- [ ] Expert-labeled data and a clinically validated model remain future work.
