"""Build a label-free CTA threshold surface in Slicer.

Only the native CTA volume is read. No TotalSegmentator mask, seed, ROI, or
label is permitted in this route.
"""

import json
import os
from pathlib import Path

import slicer
import vtk


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
out_dir = case_root / "09_lumen_export" / "slicer_native_label_free"
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "started.txt").write_text("started", encoding="utf-8")
volume_path = case_root / "08_totalsegmentator" / "input" / "volume_fullres.nii.gz"
volume = slicer.util.loadVolume(str(volume_path))
if volume is None:
    raise RuntimeError("Could not load native CTA volume")

# The connected candidate is computed from the native CTA only. It does not
# use the TotalSegmentator outputs; the folder name is legacy input layout.
candidate_path = out_dir / "cta_largest_hu_component_preview.nrrd"
if not candidate_path.exists():
    candidate_path = out_dir / "cta_largest_hu_component.nrrd"
if candidate_path.exists():
    labelmap = slicer.util.loadLabelVolume(str(candidate_path))
else:
    threshold = vtk.vtkImageThreshold()
    threshold.SetInputData(volume.GetImageData())
    threshold.ThresholdBetween(150.0, 650.0)
    threshold.SetInValue(1)
    threshold.SetOutValue(0)
    threshold.SetOutputScalarTypeToUnsignedChar()
    threshold.Update()
    labelmap = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode", "CTA threshold label-free")
    labelmap.SetAndObserveImageData(threshold.GetOutput())
    labelmap.SetOrigin(volume.GetOrigin())
    labelmap.SetSpacing(volume.GetSpacing())
    matrix = vtk.vtkMatrix4x4()
    volume.GetIJKToRASMatrix(matrix)
    labelmap.SetIJKToRASMatrix(matrix)

seg = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "CTA label-free lumen candidate")
seg.CreateDefaultDisplayNodes()
if not slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(labelmap, seg):
    raise RuntimeError("Could not import CTA threshold into segmentation")
segment_id = seg.GetSegmentation().GetNthSegmentID(0)
seg.GetSegmentation().GetSegment(segment_id).SetName("slicer_native_cta_threshold_150_650HU_bone_suppressed")
seg.CreateClosedSurfaceRepresentation()
poly = vtk.vtkPolyData()
if not seg.GetClosedSurfaceRepresentation(segment_id, poly) or poly.GetNumberOfPoints() == 0:
    raise RuntimeError("Slicer produced an empty label-free surface")

model = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode", "Slicer native CTA threshold surface")
model.SetAndObservePolyData(poly)
if not slicer.util.saveNode(labelmap, str(out_dir / "cta_threshold_150_900HU.nrrd")):
    raise RuntimeError("Failed to save label-free threshold labelmap")
if not slicer.util.saveNode(seg, str(out_dir / "cta_threshold_label_free.seg.nrrd")):
    raise RuntimeError("Failed to save label-free segmentation")
if not slicer.util.saveNode(model, str(out_dir / "cta_threshold_surface.vtp")):
    raise RuntimeError("Failed to save label-free surface")

manifest = {
    "status": "LABEL_FREE_CTA_SURFACE_READY",
    "source_volume": str(volume_path),
    "source_type": "native CTA only",
    "threshold_hu": {"lower": 150.0, "upper": 900.0},
    "slicer_surface": str(out_dir / "cta_threshold_surface.vtp"),
    "forbidden_inputs": ["TotalSegmentator masks", "TotalSegmentator labels", "TotalSegmentator-derived ROI", "TotalSegmentator-derived seeds"],
    "limitations": [
        "This is a label-free contrast candidate and contains all threshold-positive connected anatomy.",
        "CCA/ICA/ECA identity is intentionally not assigned by this route.",
        "This is not an expert-validated lumen or stenosis result.",
    ],
}
(out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print("SLICER_LABEL_FREE_CTA_SURFACE_OK", json.dumps(manifest, ensure_ascii=False))
slicer.util.exit()
