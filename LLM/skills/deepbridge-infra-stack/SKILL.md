---
name: deepbridge-infra-stack
description: Operate, modify, and validate the DeepBridge infrastructure stack. Use when working on docker-compose.yml, Orthanc, OHIF Viewer, FastAPI service wiring, ports, environment variables, service health, DICOMweb connectivity, or local end-to-end stack verification.
---

# DeepBridge Infra Stack

## Overview

Keep the local service stack runnable and observable. Prefer small infrastructure changes followed by concrete checks against running services.

## Stack Contract

- Orthanc stores DICOM studies and exposes REST, DICOM, and DICOMweb.
- OHIF reads studies through Orthanc DICOMweb.
- FastAPI owns DeepBridge-specific API routes and can call Orthanc REST.
- Postgres stores service metadata; do not store patient artifacts in git.

## Workflow

1. Inspect `docker-compose.yml`, `.env.example`, and touched service files before editing.
2. Keep service names stable: `postgres`, `orthanc`, `api`, `viewer`.
3. Keep host ports stable unless the user asks otherwise: API `8000`, Orthanc HTTP `8042`, Orthanc DICOM `4242`, OHIF `3000`, Postgres `5432`.
4. Avoid container healthchecks that depend on tools missing from upstream images. Validate real connectivity through API endpoints instead.
5. After infrastructure edits, run:

```powershell
docker compose config
docker compose up -d
```

6. Verify:

```powershell
Invoke-RestMethod -Uri http://localhost:8000/health
Invoke-RestMethod -Uri http://localhost:8000/studies
(Invoke-WebRequest -Uri http://localhost:3000 -UseBasicParsing).StatusCode
```

7. For Orthanc direct checks on older PowerShell, use a manual Basic Auth header:

```powershell
$pair='orthanc:orthanc'
$token=[Convert]::ToBase64String([System.Text.Encoding]::ASCII.GetBytes($pair))
Invoke-RestMethod -Uri http://localhost:8042/system -Headers @{Authorization="Basic $token"}
```

## Failure Handling

- If `docker compose up -d` fails after partial creation, inspect with `docker compose ps -a` and `docker compose logs --tail 120 <service>`.
- If Orthanc starts but the API health says unavailable, check Orthanc credentials and `ORTHANC_URL`.
- If OHIF loads but studies are empty, first confirm Orthanc has studies, then check `LLM/services/viewer/app-config.js` DICOMweb roots.
- Do not delete Docker volumes unless the user explicitly agrees; volumes may contain local DICOM/database state.

## Done Criteria

- Compose config parses.
- FastAPI imports or container starts.
- `/health` reports `orthanc_available: true`.
- OHIF returns HTTP 200.
- Any remaining limitation is stated clearly.
