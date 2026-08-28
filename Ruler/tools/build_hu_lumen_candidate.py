"""Build a conservative CTA-lumen candidate inside artery label masks."""

import argparse
import json
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage


LABELS = (
    (1, "aorta", "aorta.nii.gz"),
    (2, "brachiocephalic_trunk", "brachiocephalic_trunk.nii.gz"),
    (3, "common_carotid_artery_left", "common_carotid_artery_left.nii.gz"),
    (4, "common_carotid_artery_right", "common_carotid_artery_right.nii.gz"),
    (5, "internal_carotid_artery_left", "internal_carotid_artery_left.nii.gz"),
    (6, "internal_carotid_artery_right", "internal_carotid_artery_right.nii.gz"),
)


def find_label(root, filename):
    for folder in (root / "full_total", root / "headneck_bones_vessels"):
        path = folder / filename
        if path.exists():
            return path
    raise FileNotFoundError(filename)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--lower-hu", type=float, default=150.0)
    parser.add_argument("--upper-hu", type=float, default=900.0)
    args = parser.parse_args()
    case = args.case_root
    out = case / "09_lumen_export"
    out.mkdir(parents=True, exist_ok=True)
    volume = sitk.ReadImage(str(case / "08_totalsegmentator" / "input" / "volume_fullres.nii.gz"))
    values = sitk.GetArrayFromImage(volume).astype(np.float32)
    merged = np.zeros(values.shape, dtype=np.uint8)
    per_label = {}
    for label_id, name, filename in LABELS:
        mask_image = sitk.ReadImage(str(find_label(case / "08_totalsegmentator" / "output", filename)))
        mask = sitk.GetArrayFromImage(mask_image) > 0
        candidate = mask & (values >= args.lower_hu) & (values <= args.upper_hu)
        # Remove isolated noise while preserving the CTA-derived boundary.
        candidate = ndimage.binary_opening(candidate, structure=np.ones((1, 3, 3), dtype=bool))
        candidate = ndimage.binary_closing(candidate, structure=np.ones((1, 3, 3), dtype=bool))
        merged[candidate] = label_id
        per_label[name] = {
            "label_id": label_id,
            "source_label": str(find_label(case / "08_totalsegmentator" / "output", filename)),
            "source_voxels": int(mask.sum()),
            "candidate_voxels": int(candidate.sum()),
            "lower_hu": args.lower_hu,
            "upper_hu": args.upper_hu,
        }
    result = sitk.GetImageFromArray(merged)
    result.CopyInformation(volume)
    target = out / "lumen_candidate_hu.nrrd"
    sitk.WriteImage(result, str(target), useCompression=True)
    manifest_path = out / "export_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["hu_lumen_candidate"] = {
        "path": str(target),
        "status": "CANDIDATE_NOT_VALIDATED",
        "method": "native CTA HU threshold restricted to TotalSegmentator artery labels",
        "parameters": {"lower_hu": args.lower_hu, "upper_hu": args.upper_hu},
        "labels": per_label,
        "limitations": [
            "This is not an expert-reviewed lumen boundary.",
            "Calcification and partial-volume effects can remain in the candidate.",
            "Formal stenosis remains NOT_EVALUABLE until lumen and reference segment review pass.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest["hu_lumen_candidate"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
