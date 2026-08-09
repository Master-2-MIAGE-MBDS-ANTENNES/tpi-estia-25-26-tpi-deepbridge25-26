"""Validate the evidence contract of one target-mvp-v2 result package."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED_RELATIVE_FILES = (
    "00_source/series_manifest.json",
    "01_volume/volume_index.json",
    "01_volume/volume.npz",
    "02_vessel_localization/vessel_candidate_mask.npz",
    "02_vessel_localization/localization_overlay.png",
    "02_vessel_localization/review_contact_sheet.png",
    "03_lumen/lumen_mask.npz",
    "03_lumen/lumen_review.png",
    "04_centerline/centerline_points.csv",
    "04_centerline/centerline_overlay.png",
    "05_tree/carotid_tree.json",
    "05_tree/tree_nodes.csv",
    "05_tree/tree_edges.csv",
    "06_measurement/diameter_profile.csv",
    "06_measurement/diameter_overlay.png",
    "07_final/final_measurement.json",
    "result.json",
)


def run(result_dir: Path) -> dict[str, object]:
    result_path = result_dir / "result.json"
    if not result_path.exists():
        raise SystemExit(f"Missing result.json: {result_path}")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    missing = [relative for relative in REQUIRED_RELATIVE_FILES if not (result_dir / relative).exists()]
    source = result.get("source", {})
    acceptance = result.get("acceptance", {})
    final = result.get("final_measurement", {})
    checks = [
        {
            "name": "required_artifacts",
            "status": "PASS" if not missing else "FAIL",
            "detail": missing,
        },
        {
            "name": "complete_series",
            "status": "PASS" if int(source.get("ordered_series_slice_count", 0)) >= 1000 and acceptance.get("complete_series_reconstructed") else "FAIL",
            "detail": {
                "ordered_series_slice_count": source.get("ordered_series_slice_count"),
                "complete_series_reconstructed": acceptance.get("complete_series_reconstructed"),
            },
        },
        {
            "name": "formal_percentage_gate",
            "status": "PASS" if not acceptance.get("formal_stenosis_available") and final.get("stenosis_percent") is None else "FAIL",
            "detail": {
                "formal_stenosis_available": acceptance.get("formal_stenosis_available"),
                "stenosis_percent": final.get("stenosis_percent"),
            },
        },
        {
            "name": "source_traceability",
            "status": "PASS" if source.get("series_uid") and int(source.get("ordered_series_slice_count", 0)) > 0 else "FAIL",
            "detail": {
                "series_uid": source.get("series_uid"),
                "patient_id": source.get("patient_id"),
            },
        },
        {
            "name": "automatic_localization_contract",
            "status": "PASS"
            if source.get("seed_file") is None
            and source.get("localization_input") == "complete_reconstructed_3d_series"
            and source.get("localization_method") == "automatic_3d_bounded_motion_track"
            else "FAIL",
            "detail": {
                "seed_file": source.get("seed_file"),
                "localization_input": source.get("localization_input"),
                "localization_method": source.get("localization_method"),
            },
        },
    ]
    overall = "PASS" if all(check["status"] == "PASS" for check in checks) else "FAIL"
    report = {"result_dir": str(result_dir), "overall_status": overall, "checks": checks}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if overall != "PASS":
        raise SystemExit(1)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.result_dir)


if __name__ == "__main__":
    main()
