"""Validate the automatic-input and evidence contract of a v3 result package."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


REQUIRED_RELATIVE_FILES = (
    "00_source/series_manifest.json",
    "01_volume/volume_index.json",
    "01_volume/volume.npz",
    "02_localization/candidate_tracks.json",
    "03_lumen/lumen_mask.npz",
    "04_centerline/centerline_points.csv",
    "05_tree/carotid_tree.json",
    "06_measurement/diameter_profile.csv",
    "07_final/final_measurement.json",
    "result.json",
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def run(result_dir: Path) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    result = _read_json(result_dir / "result.json")
    manifest = _read_json(result_dir / "00_source" / "series_manifest.json")
    final = _read_json(result_dir / "07_final" / "final_measurement.json")
    missing = [relative for relative in REQUIRED_RELATIVE_FILES if not (result_dir / relative).exists()]
    source = result.get("source", {})
    manifest_source = manifest.get("source", {})
    records = manifest.get("records", [])
    centerline_rows = _read_csv(result_dir / "04_centerline" / "centerline_points.csv") if not missing else []
    profile_rows = _read_csv(result_dir / "06_measurement" / "diameter_profile.csv") if not missing else []
    selected_sops = source.get("selected_sop_uids", [])
    source_count = int(source.get("ordered_series_slice_count", 0) or 0)
    formal_gates = {stage.get("stage"): stage.get("status") for stage in result.get("stages", [])}
    formal_gate_pass = formal_gates.get("T7_formal_reference_and_stenosis") == "PASS"
    centerline_sops = {row.get("source_sop_uid") for row in centerline_rows}
    profile_sops = {row.get("source_sop_uid") for row in profile_rows}
    expected_profile_sops = {row.get("source_sop_uid") for row in profile_rows if row.get("source_series_index") not in {None, ""}}
    checks = [
        {
            "name": "required_artifacts",
            "status": "PASS" if not missing else "FAIL",
            "detail": missing,
        },
        {
            "name": "exact_source_binding",
            "status": "PASS"
            if source.get("series_uid")
            and manifest_source.get("series_uid") == source.get("series_uid")
            and source_count == len(records) == len(selected_sops)
            and source_count > 0
            and all(record.get("sop_instance_uid") for record in records)
            else "FAIL",
            "detail": {"source_count": source_count, "manifest_records": len(records), "selected_sops": len(selected_sops)},
        },
        {
            "name": "automatic_localization_contract",
            "status": "PASS"
            if source.get("seed_file") is None
            and source.get("localization_input") == "complete_reconstructed_3d_series"
            and source.get("localization_method") == "automatic_3d_bilateral_candidate_search"
            else "FAIL",
            "detail": {
                "seed_file": source.get("seed_file"),
                "localization_input": source.get("localization_input"),
                "localization_method": source.get("localization_method"),
            },
        },
        {
            "name": "centerline_sop_provenance",
            "status": "PASS" if centerline_rows and all(row.get("source_sop_uid") in selected_sops for row in centerline_rows) else "FAIL",
            "detail": {"rows": len(centerline_rows), "unique_sops": len(centerline_sops)},
        },
        {
            "name": "profile_sop_provenance",
            "status": "PASS"
            if profile_rows and expected_profile_sops == profile_sops and all(row.get("source_sop_uid") in selected_sops for row in profile_rows)
            else "FAIL",
            "detail": {"rows": len(profile_rows), "unique_sops": len(profile_sops)},
        },
        {
            "name": "formal_percentage_gate",
            "status": "PASS" if formal_gate_pass or final.get("stenosis_percent") is None else "FAIL",
            "detail": {"formal_gate_pass": formal_gate_pass, "stenosis_percent": final.get("stenosis_percent")},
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
