"""Create a raw-CTA-only connected candidate without any anatomy labels."""

import json
import os
from pathlib import Path

import numpy as np
import SimpleITK as sitk


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
out_dir = case_root / "09_lumen_export" / "slicer_native_label_free"
out_dir.mkdir(parents=True, exist_ok=True)
source = case_root / "08_totalsegmentator" / "input" / "volume_fullres.nii.gz"
volume = sitk.ReadImage(str(source))
values = sitk.GetArrayFromImage(volume).astype(np.float32)
mask = sitk.GetImageFromArray(((values >= 150.0) & (values <= 650.0)).astype(np.uint8))
mask.CopyInformation(volume)
components = sitk.ConnectedComponent(mask, True)
ordered = sitk.RelabelComponent(components, sortByObjectSize=True)
candidate = sitk.Cast(ordered == 1, sitk.sitkUInt8)
target = out_dir / "cta_largest_hu_component.nrrd"
sitk.WriteImage(candidate, str(target), useCompression=True)
manifest = {
    "status": "RAW_CTA_CONNECTED_CANDIDATE_READY",
    "source_volume": str(source),
    "method": "HU threshold 150-900 followed by largest connected component",
    "output": str(target),
    "forbidden_inputs": ["TotalSegmentator masks", "TotalSegmentator labels", "anatomy-derived ROI", "anatomy-derived seeds"],
}
(out_dir / "connected_candidate_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"output": str(target), "voxels": int(sitk.GetArrayFromImage(candidate).sum())}, ensure_ascii=False))
