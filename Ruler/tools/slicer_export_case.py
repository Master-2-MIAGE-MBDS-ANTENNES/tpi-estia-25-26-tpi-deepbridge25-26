"""Run inside 3D Slicer to export TotalSegmentator labels as .seg.nrrd."""

import os
import traceback
from pathlib import Path

import slicer


def find_label(root, filename):
    for subdir in ("full_total", "headneck_bones_vessels"):
        path = root / subdir / filename
        if path.exists():
            return path
    raise FileNotFoundError(filename)


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
out_dir = Path(os.environ["DEEPBRIDGE_EXPORT_DIR"])
error_path = out_dir / "export_error.log"
label_root = case_root / "08_totalsegmentator" / "output"
labels = (
    ("aorta", "aorta.nii.gz"),
    ("brachiocephalic_trunk", "brachiocephalic_trunk.nii.gz"),
    ("common_carotid_artery_left", "common_carotid_artery_left.nii.gz"),
    ("common_carotid_artery_right", "common_carotid_artery_right.nii.gz"),
    ("internal_carotid_artery_left", "internal_carotid_artery_left.nii.gz"),
    ("internal_carotid_artery_right", "internal_carotid_artery_right.nii.gz"),
)

arterial = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "Arterial labels (candidate)")
candidate = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "Lumen candidate (unvalidated)")
first_label_node = None
try:
    for name, filename in labels:
        path = find_label(label_root, filename)
        loaded = slicer.util.loadLabelVolume(str(path), properties={}, returnNode=True)
        label_node = loaded[1] if isinstance(loaded, tuple) else loaded
        if label_node is None:
            raise RuntimeError(f"Could not load {path}")
        label_node.SetName(f"label_{name}")
        if first_label_node is None:
            first_label_node = label_node
            arterial.SetReferenceImageGeometryParameterFromVolumeNode(label_node)
            candidate.SetReferenceImageGeometryParameterFromVolumeNode(label_node)
        slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(label_node, arterial)
        imported = arterial.GetSegmentation().GetNthSegmentID(arterial.GetSegmentation().GetNumberOfSegments() - 1)
        arterial.GetSegmentation().GetSegment(imported).SetName(name)
        slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(label_node, candidate)
        imported_candidate = candidate.GetSegmentation().GetNthSegmentID(candidate.GetSegmentation().GetNumberOfSegments() - 1)
        candidate.GetSegmentation().GetSegment(imported_candidate).SetName(f"candidate_{name}")
        slicer.mrmlScene.RemoveNode(label_node)

    out_dir.mkdir(parents=True, exist_ok=True)
    if not slicer.util.saveNode(arterial, str(out_dir / "arterial_labels.seg.nrrd")):
        raise RuntimeError("Failed to save arterial_labels.seg.nrrd")
    if not slicer.util.saveNode(candidate, str(out_dir / "lumen_candidate.seg.nrrd")):
        raise RuntimeError("Failed to save lumen_candidate.seg.nrrd")
    print("EXPORT_OK", str(out_dir))
except Exception:
    out_dir.mkdir(parents=True, exist_ok=True)
    error_path.write_text(traceback.format_exc(), encoding="utf-8")
    raise
finally:
    slicer.util.exit()
