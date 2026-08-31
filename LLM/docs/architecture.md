# DeepBridge Architecture

## Goal

DeepBridge aims to estimate carotid stenosis from DICOM CT/CTA studies and present the result in an inspectable medical image viewer.

The system is organized around standard medical imaging infrastructure rather than a custom desktop-only viewer.

## Services

```text
DICOM files
   |
   v
Orthanc
   | DICOMweb / REST
   v
OHIF Viewer  <---->  DeepBridge FastAPI
                         |
                         v
                   AI inference pipeline
```

## Components

### Orthanc

Orthanc stores studies, exposes a DICOM endpoint, and serves DICOMweb requests for OHIF.

### OHIF

OHIF gives a browser-based viewer for reviewing DICOM studies. The first milestone is study browsing. Later milestones should add overlays and a DeepBridge results panel.

### FastAPI

FastAPI owns application-specific logic:

- Listing and linking studies.
- Creating stenosis inference requests.
- Returning masks, measurements, and status.
- Persisting model version and audit information.

### AI Pipeline

The AI pipeline should be developed as a separate Python module. A strong research baseline is:

1. DICOM normalization and quality control.
2. ROI localization around the neck/carotids.
3. Lumen segmentation with nnU-Net or MONAI.
4. Centerline extraction.
5. Cross-sectional diameter/area measurement.
6. NASCET-like stenosis estimation.

## First Milestones

1. Bring up Docker Compose and confirm Orthanc, OHIF, and API health.
2. Upload a non-sensitive DICOM study into Orthanc.
3. Confirm the study appears in OHIF.
4. Call `POST /inference/stenosis` with the Orthanc study ID.
5. Replace the placeholder pipeline with preprocessing and model inference.

For repeatable development workflows, use the project skills under `LLM/skills/`:

- `deepbridge-infra-stack`
- `deepbridge-dicom-ai-pipeline`
- `deepbridge-figure-generation`
- `deepbridge-paper-orchestrator`

## Data Policy

Do not commit:

- DICOM files
- Patient exports
- Trained model weights
- Generated masks derived from patient data

Use local ignored folders or external storage for these artifacts.
