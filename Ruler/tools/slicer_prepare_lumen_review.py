"""Prepare a 3D Slicer review scene for lumen segmentation."""

import os
from pathlib import Path

import slicer


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
out_dir = case_root / "09_lumen_export"
volume_path = case_root / "08_totalsegmentator" / "input" / "volume_fullres.nii.gz"
candidate_path = out_dir / "lumen_candidate.seg.nrrd"
scene_path = out_dir / "lumen_review_scene.mrb"

volume = slicer.util.loadVolume(str(volume_path))
if volume is None:
    raise RuntimeError("Could not load CTA volume")
volume.SetName("CTA TSA full resolution")

label = slicer.util.loadSegmentation(str(candidate_path))
if label is None:
    raise RuntimeError("Could not load lumen candidate")
label.SetName("Lumen candidate HU 150-900 (unvalidated)")

volume.GetDisplayNode().SetVisibility(True)
label.GetDisplayNode().SetVisibility(True)
label.GetDisplayNode().SetOpacity(0.55)
slicer.util.saveScene(str(scene_path))
print("REVIEW_SCENE_OK", str(scene_path))
slicer.util.exit()
