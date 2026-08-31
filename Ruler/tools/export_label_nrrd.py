"""Convert case label NIfTIs to analysis-ready NRRD masks."""

import argparse
import json
from pathlib import Path

import numpy as np
import SimpleITK as sitk


LABELS = (
    (1, "aorta", "aorta.nii.gz"),
    (2, "brachiocephalic_trunk", "brachiocephalic_trunk.nii.gz"),
    (3, "common_carotid_artery_left", "common_carotid_artery_left.nii.gz"),
    (4, "common_carotid_artery_right", "common_carotid_artery_right.nii.gz"),
    (5, "internal_carotid_artery_left", "internal_carotid_artery_left.nii.gz"),
    (6, "internal_carotid_artery_right", "internal_carotid_artery_right.nii.gz"),
)


def locate(root, filename):
    for folder in (root / "full_total", root / "headneck_bones_vessels"):
        path = folder / filename
        if path.exists():
            return path
    raise FileNotFoundError(filename)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-root", type=Path, required=True)
    args = parser.parse_args()
    case_root = args.case_root
    out = case_root / "09_lumen_export"
    out.mkdir(parents=True, exist_ok=True)
    root = case_root / "08_totalsegmentator" / "output"
    merged = None
    reference = None
    outputs = {}
    for label_id, name, filename in LABELS:
        path = locate(root, filename)
        image = sitk.ReadImage(str(path))
        array = sitk.GetArrayFromImage(image) != 0
        if reference is None:
            reference = image
            merged = np.zeros(array.shape, dtype=np.uint8)
        if array.shape != merged.shape:
            raise ValueError(f"Grid mismatch for {name}: {array.shape} != {merged.shape}")
        merged[array] = label_id
        single = sitk.GetImageFromArray(array.astype(np.uint8))
        single.CopyInformation(reference)
        target = out / f"{name}.nrrd"
        sitk.WriteImage(single, str(target), useCompression=True)
        outputs[name] = str(target)
    combined = sitk.GetImageFromArray(merged)
    combined.CopyInformation(reference)
    merged_path = out / "arterial_labels.nrrd"
    candidate_path = out / "lumen_candidate.nrrd"
    sitk.WriteImage(combined, str(merged_path), useCompression=True)
    sitk.WriteImage(combined, str(candidate_path), useCompression=True)
    manifest_path = out / "export_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["status"] = "CANDIDATE_EXPORT_ONLY"
    manifest["conversion"] = {"tool": "SimpleITK", "preserved_geometry": True}
    manifest["outputs"] = {
        "combined_arterial_labels": str(merged_path),
        "lumen_candidate": str(candidate_path),
        "individual_label_nrrd": outputs,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest["outputs"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
