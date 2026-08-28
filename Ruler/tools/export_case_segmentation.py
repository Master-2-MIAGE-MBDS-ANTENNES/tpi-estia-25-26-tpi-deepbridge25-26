"""Export case artery labels to Slicer segmentation files.

This is an export/inspection step only. TotalSegmentator artery labels are
kept as candidate anatomy and are not promoted to a validated lumen mask.
"""

import argparse
import json
from pathlib import Path


LABELS = {
    "aorta": "aorta.nii.gz",
    "brachiocephalic_trunk": "brachiocephalic_trunk.nii.gz",
    "common_carotid_artery_left": "common_carotid_artery_left.nii.gz",
    "common_carotid_artery_right": "common_carotid_artery_right.nii.gz",
    "internal_carotid_artery_left": "internal_carotid_artery_left.nii.gz",
    "internal_carotid_artery_right": "internal_carotid_artery_right.nii.gz",
}


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--slicer-script", type=Path, required=True)
    return parser.parse_args()


def main():
    args = parse_args()
    out_dir = args.case_root / "09_lumen_export"
    out_dir.mkdir(parents=True, exist_ok=True)
    label_root = args.case_root / "08_totalsegmentator" / "output"
    paths = {}
    for name, filename in LABELS.items():
        search_roots = [label_root / "full_total", label_root / "headneck_bones_vessels"]
        match = next((root / filename for root in search_roots if (root / filename).exists()), None)
        if match is None:
            raise FileNotFoundError(f"Missing required label: {name}")
        paths[name] = match

    payload = {
        "case_id": args.case_root.name,
        "status": "CANDIDATE_EXPORT_ONLY",
        "source": "TotalSegmentator artery labels from the bound TSA series",
        "validated_lumen": False,
        "formal_stenosis_ready": False,
        "required_review": [
            "review lumen boundary against original CTA",
            "Confirm carotid anatomy and bifurcation",
            "Confirm a normal reference segment before measuring stenosis",
        ],
        "label_sources": {name: str(path) for name, path in paths.items()},
        "outputs": {
            "arterial_labels": "arterial_labels.seg.nrrd",
            "lumen_candidate": "lumen_candidate.seg.nrrd",
        },
    }
    (out_dir / "export_manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    args.slicer_script.write_text(
        "# generated Slicer export script\n"
        + "LABELS = " + repr({k: str(v) for k, v in paths.items()}) + "\n"
        + "OUT_DIR = " + repr(str(out_dir)) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"manifest": str(out_dir / "export_manifest.json"), "script": str(args.slicer_script)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
