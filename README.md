# DeepBridge 2025-2026

Modern research scaffold for carotid stenosis analysis from DICOM studies.

The project follows a service-oriented architecture:

- Orthanc for DICOM storage and DICOMweb access.
- OHIF Viewer for browser-based medical image review.
- FastAPI for AI inference, measurements, and result management.
- MONAI / nnU-Net-ready folders for model training and evaluation.
- PostgreSQL for persistent metadata, measurements, and audit records.

This first version is intentionally a framework: it runs without a trained model and exposes stable API contracts so the AI pipeline can be developed independently.

## Quick Start

```powershell
docker compose up --build
```

Services:

- API: http://localhost:8000/docs
- Orthanc: http://localhost:8042
- OHIF Viewer: http://localhost:3000
- Postgres: localhost:5432

Default local credentials are development-only and live in `.env.example`.

## Repository Layout

```text
.
├── LLM/                  # teammate-owned AI, services, training, and AI documents
├── Ruler/               # rule route, measurements, tests, reports, and rule skills
├── docker-compose.yml
└── .env.example
```

## Current API Surface

- `GET /health` checks API health and dependency configuration.
- `GET /studies` lists studies known by Orthanc.
- `POST /inference/stenosis` creates a stenosis analysis request.
- `GET /inference/{request_id}` retrieves a request status/result.

The inference implementation is currently a deterministic placeholder. Replace `LLM/services/api/app/inference/pipeline.py` with the trained model pipeline when ready.

## Project Skills

Use these skills as the working rules for future development:

- `LLM/skills/deepbridge-infra-stack`: Docker, Orthanc, OHIF, FastAPI, and local stack verification.
- `LLM/skills/deepbridge-dicom-ai-pipeline`: DICOM quality checks, preprocessing, segmentation, training, inference, and evaluation.
- `LLM/skills/deepbridge-figure-generation`: unified figure entry with academic-default, Nature-style, and complex-flowchart routes.
- `LLM/skills/deepbridge-paper-orchestrator`: DAG/Harness-governed report production, specialist academic Skill routing, evidence mapping, and Overleaf packaging.
- `Ruler/skills/deepbridge-stenosis-measurement`: converting carotid masks into explainable stenosis measurements.

## Research Direction

The intended research path is:

1. Normalize and quality-check DICOM CT/CTA studies.
2. Localize carotid regions of interest.
3. Segment carotid lumen with MONAI / nnU-Net.
4. Extract centerlines and cross-sectional diameters.
5. Estimate stenosis with a NASCET-like measurement strategy.
6. Display masks, measurements, confidence, and audit traces in the viewer.

## Baseline Policy

The current three-slice DICOM classifier is not a formal research baseline. It
is only a pipeline smoke test and a negative control: it proves that DICOM
loading, HU conversion, GPU training, checkpointing, and monitoring work, but it
also shows that heuristic slice selection overfits quickly and is not a
credible scan-level carotid stenosis method.

Future baselines should use a prior-art-aligned approach on this dataset. The
preferred directions are:

1. a volume-level model that consumes an ordered CT/CTA stack or uniformly
   sampled 3D volume;
2. a multi-instance learning or attention model that aggregates evidence across
   many slices without preselecting three slices by hand-built heuristics;
3. a segmentation-first pipeline using MONAI, nnU-Net, or a comparable vessel /
   carotid segmentation method, followed by centerline and NASCET-like
   measurement.

In reports, the three-slice classifier should be described as a weak heuristic
experiment, not as the project baseline. A valid baseline must reduce slice
selection bias and be comparable to previous carotid / CTA vessel analysis work.

See [LLM/docs/architecture.md](LLM/docs/architecture.md) for the full system view.

See [LLM/docs/research-plan.md](LLM/docs/research-plan.md) for the current research plan, dataset audit, and labeling strategy.
