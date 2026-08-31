"""Create a lower-resolution raw-CTA-only preview candidate."""

import os
from pathlib import Path

import numpy as np
import SimpleITK as sitk


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
out_dir = case_root / "09_lumen_export" / "slicer_native_label_free"
source = case_root / "08_totalsegmentator" / "input" / "volume_fullres.nii.gz"
volume = sitk.ReadImage(str(source))
preview = sitk.Shrink(volume, [2, 2, 2])
values = sitk.GetArrayFromImage(preview).astype(np.float32)
# Keep the contrast-positive lumen range while suppressing high-density bone.
mask = sitk.GetImageFromArray(((values >= 150.0) & (values <= 650.0)).astype(np.uint8))
mask.CopyInformation(preview)
components = sitk.RelabelComponent(sitk.ConnectedComponent(mask, True), sortByObjectSize=True)
candidate = sitk.Cast(components == 1, sitk.sitkUInt8)
target = out_dir / "cta_largest_hu_component_preview.nrrd"
sitk.WriteImage(candidate, str(target), useCompression=True)
print(target)
