"""Export the Slicer lumen segmentation as reviewable 3D VTP surfaces."""

import os
from pathlib import Path

import slicer
import vtk


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
out_dir = case_root / "09_lumen_export" / "surface"
out_dir.mkdir(parents=True, exist_ok=True)
hu_path = case_root / "09_lumen_export" / "lumen_candidate_hu.nrrd"
seg_path = case_root / "09_lumen_export" / "lumen_candidate.seg.nrrd"

# Import the HU-derived labelmap into Slicer instead of reusing the old
# TotalSegmentator label segmentation. This keeps the surface tied to the
# contrast-lumen candidate rather than to the original arterial labels.
label_node = slicer.util.loadLabelVolume(str(hu_path))
if label_node is None:
    raise RuntimeError("Could not load HU lumen labelmap")
seg_node = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "CTA lumen candidate")
seg_node.CreateDefaultDisplayNodes()
if not slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(label_node, seg_node):
    raise RuntimeError("Could not import HU lumen labelmap into segmentation")
segment_names = (
    "candidate_aorta",
    "candidate_brachiocephalic_trunk",
    "candidate_common_carotid_artery_left",
    "candidate_common_carotid_artery_right",
    "candidate_internal_carotid_artery_left",
    "candidate_internal_carotid_artery_right",
)
segmentation = seg_node.GetSegmentation()
for index, name in enumerate(segment_names):
    if index < segmentation.GetNumberOfSegments():
        segment_id = segmentation.GetNthSegmentID(index)
        segmentation.GetSegment(segment_id).SetName(name)
if not slicer.util.saveNode(seg_node, str(seg_path)):
    raise RuntimeError("Failed to save corrected lumen segmentation")
slicer.mrmlScene.RemoveNode(label_node)
seg_node.CreateClosedSurfaceRepresentation()
segmentation = seg_node.GetSegmentation()
combined = vtk.vtkAppendPolyData()
segment_count = segmentation.GetNumberOfSegments()
if segment_count == 0:
    raise RuntimeError("Lumen segmentation contains no segments")
for index in range(segment_count):
    segment_id = segmentation.GetNthSegmentID(index)
    poly = vtk.vtkPolyData()
    if not seg_node.GetClosedSurfaceRepresentation(segment_id, poly) or poly.GetNumberOfPoints() == 0:
        raise RuntimeError(f"Empty closed surface for segment {segment_id}")
    name = segmentation.GetSegment(segment_id).GetName().replace(" ", "_")
    model = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode", name)
    model.SetAndObservePolyData(poly)
    if not slicer.util.saveNode(model, str(out_dir / f"{name}.vtp")):
        raise RuntimeError(f"Failed to save {name}.vtp")
    combined.AddInputData(poly)
    slicer.mrmlScene.RemoveNode(model)
combined.Update()
clean = vtk.vtkCleanPolyData()
clean.SetInputConnection(combined.GetOutputPort())
clean.Update()
merged = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode", "Lumen candidate combined surface")
merged.SetAndObservePolyData(clean.GetOutput())
if not slicer.util.saveNode(merged, str(out_dir / "lumen_candidate_combined.vtp")):
    raise RuntimeError("Failed to save combined lumen surface")
print("LUMEN_SURFACE_EXPORT_OK", str(out_dir), "segments", segment_count)
slicer.util.exit()
