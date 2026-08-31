# Mature Vessel Reconstruction v1

## Selected open-source stack

- `3D Slicer` / `ITK`: CT/DICOM import, interactive segmentation, seeds, and expert review.
- `VMTK 1.5.0`: Frangi vesselness, vessel-surface reconstruction, and centerline extraction based on maximum-inscribed-sphere radii.
- `VTK 9.6.2`: VTI/VTP exchange, Marching/Flying Edges, surface smoothing, and decimation.
- `Three.js`: A single HTML review surface for mature geometry and the existing candidate network.

Reference entries:

- https://github.com/vmtk/vmtk
- https://www.slicer.org/
- https://vtk.org/
- https://threejs.org/

## Current pipeline

```text
volume.npz + volume_index.json
  -> 3D Slicer/ITK or an existing candidate mask as input evidence
  -> VMTK Frangi vesselness
  -> HU range and evidence-corridor constraints
  -> VTK FlyingEdges3D triangular mesh
  -> WindowedSinc surface smoothing
  -> decimated copy for centerline calculation only
  -> VMTK centerlines
  -> mature_model.json (primary geometry)
  -> Three.js HTML (primary surface + optional CT context + candidate tracks)
```

Execution entry: `Ruler/tools/build_vmtk_mature_candidate_model.py`.

The default HTML model uses `07_mature_model/vmtk_target`. Candidate networks and CCA/ICA/ECA tracks are input evidence and review overlays for VMTK, not the primary 3D geometry. The full-network model is under `07_mature_model/vmtk` for candidate-scope auditing.

### Display responsibilities

- VMTK full triangular surface: primary model for tubular morphology, continuity, and spatial course; the decimated copy is used only to stabilize centerline extraction.
- VMTK centerlines: course and branch overlays for the primary model.
- Bone and full-scan structures: light spatial context; removal is not required at the current stage.
- HU point clouds and candidate nodes: hidden or reduced by default, shown only when tracing input evidence.
- CCA/ICA/ECA and other arterial candidates: overlays only; they do not constitute medical identity confirmation.

## Current boundary

- `VMTK_CENTERLINES_BUILT` means that geometric centerlines were extracted; it does not confirm CCA, ICA, or ECA identity.
- Vesselness and HU remain sensitive to CTA contrast, slice thickness, noise, and manual seeds. Without seeds, the correct target artery is not guaranteed.
- The VMTK surface in the HTML is a mature geometry candidate layer; the original gray candidate network still requires manual or expert review.
- Stenosis and diameter can enter a standardized medical estimate only after vessel identity, segmentation boundary, and reference segment have been confirmed.

## Multi-view evidence review

`Ruler/tools/render_vmtk_multiview_evidence.py` produces seven fixed views: front, back, left, right, top, bottom, and oblique. It also produces `contact_sheet.png` and `multiview_manifest.json`. The HTML review page provides the same view menu and PNG export for comparing continuity, branch relationships, and spatial position.

The views are complementary views of one geometry, not seven independent recognitions. They cannot upgrade a candidate to medical confirmation of CCA, ICA, or ECA. Identity still requires the original CT slices and a manual or expert review record.

## Native review UI

`Ruler/tools/vmtk_native_qt_viewer.py` is an independent PySide6 + VTK desktop reviewer and does not depend on HTML or Three.js. It loads the full candidate surface and centerlines from `07_mature_model/vmtk` and supports a CTA `.vti` context layer, fixed views, layer switches, and PNG export.

Qt dependencies are installed in `.venv-vmtk`: `PySide6-Essentials 6.11.1`.

Start command:

```powershell
.venv-vmtk\Scripts\python.exe Ruler/tools/vmtk_native_qt_viewer.py
```

The alternative launcher is `Ruler/tools/start_vmtk_native_qt_viewer.cmd`.
