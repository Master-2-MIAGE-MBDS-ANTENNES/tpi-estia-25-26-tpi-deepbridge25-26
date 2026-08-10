---
name: deepbridge-dicom-ai-pipeline
description: Develop the DeepBridge medical imaging AI pipeline. Use when implementing DICOM preprocessing, dataset manifests, quality checks, MONAI or nnU-Net training, inference integration, segmentation outputs, model versioning, evaluation metrics, or replacing the FastAPI placeholder pipeline.
---

# DeepBridge DICOM AI Pipeline

## Overview

Build the AI pipeline as a reproducible research workflow, separate from service plumbing. Patient data, model weights, and derived masks must stay out of git.

## Pipeline Shape

Use this target flow:

```text
DICOM study -> quality check -> normalized volume -> ROI localization
             -> lumen segmentation -> measurement -> API result
```

Prefer a strong baseline over a clever custom model:

- nnU-Net v2 for the first segmentation baseline.
- MONAI when controlled custom experiments are needed.
- 3D Slicer or another medical tool for manual labels and review.

## Implementation Rules

1. Put reusable research code under `LLM/`; put service API glue under `LLM/services/api/app/`.
2. Keep `LLM/services/api/app/inference/pipeline.py` as the boundary between API and model code.
3. Do not hard-code patient paths. Accept study IDs, series IDs, or explicit local paths through configuration.
4. Record model version, preprocessing version, and dataset split in outputs.
5. Store large artifacts in ignored folders such as `data/`, `datasets/`, `models/`, `artifacts/`, or external storage.
6. For every new preprocessing rule, record what invalid data it rejects and why.

## Quality Checks

Before training or inference, validate at least:

- Slice ordering from DICOM metadata.
- Missing or inconsistent spacing/orientation.
- Duplicate slices.
- Non-CT or non-CTA series when the task expects CTA.
- Extremely short or incomplete series.
- Pixel spacing availability for physical measurements.

## Evaluation

Segmentation metrics alone are not enough. Track:

- Dice or IoU.
- Hausdorff distance where useful.
- Centerline diameter error.
- Minimal lumen diameter error.
- Stenosis percentage error.
- Per-study failure rate.

## API Integration

The API response should stay inspectable:

- `request_id`
- `status`
- `study_id`
- `series_id`
- `model_version`
- left/right stenosis percentage
- confidence or uncertainty when available
- message with non-diagnostic caveats

## Done Criteria

- Code is callable from the API boundary or a documented local command.
- No patient data or model weights are committed.
- A small smoke test or dry-run path exists.
- Limitations are explicit, especially if outputs are placeholders.
