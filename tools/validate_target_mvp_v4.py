"""Validate the v4 source, candidate-geometry, and evidence contract."""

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
    "02_candidates/candidate_hypotheses.json",
    "02_candidates/candidate_mask.npz",
    "03_graph/candidate_tree.json",
    "04_measurement/centerline_points.csv",
    "04_measurement/diameter_profile.csv",
    "05_review/review_manifest.json",
    "06_final/final_measurement.json",
    "result.json",
)

ALLOWED_LEVELS = {"L0_source_ready", "L1_candidate_geometry", "L1.5_candidate_tree_review", "L2_formal_measurement"}
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "rules" / "carotid-stenosis" / "config" / "target-mvp-v4.json"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _check(name: str, status: str, detail: Any) -> dict[str, Any]:
    return {"name": name, "status": status, "detail": detail}


def run(result_dir: Path, config_path: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    config = _read_json((config_path or DEFAULT_CONFIG).resolve())
    result = _read_json(result_dir / "result.json")
    final = _read_json(result_dir / "06_final" / "final_measurement.json")
    manifest = _read_json(result_dir / "00_source" / "series_manifest.json")
    hypotheses = _read_json(result_dir / "02_candidates" / "candidate_hypotheses.json")
    tree = _read_json(result_dir / "03_graph" / "candidate_tree.json")
    missing = [relative for relative in REQUIRED_RELATIVE_FILES if not (result_dir / relative).exists()]
    source = result.get("source", {})
    manifest_source = manifest.get("source", {})
    records = manifest.get("records", [])
    selected_sops = source.get("selected_sop_uids", [])
    centerline_rows = _read_csv(result_dir / "04_measurement" / "centerline_points.csv") if not missing else []
    profile_rows = _read_csv(result_dir / "04_measurement" / "diameter_profile.csv") if not missing else []
    release_level = str(result.get("release_level", ""))
    formal_status = str(result.get("formal_status", final.get("status", "")))
    stenosis_percent = final.get("stenosis_percent")
    output_contract = config.get("output_contract", {})
    required_result_fields = output_contract.get("result_required_fields", [])
    required_source_fields = output_contract.get("source_required_fields", [])
    formal_fields = output_contract.get("formal_measurement_fields", [])
    candidate_fields = output_contract.get("candidate_measurement_fields", [])
    html_artifacts = [item for item in output_contract.get("final_artifacts", []) if item.get("format") in {None, "html"}]
    html_paths = [item.get("path") for item in html_artifacts if item.get("path")]
    missing_result_fields = [field for field in required_result_fields if field not in result]
    missing_source_fields = [field for field in required_source_fields if field not in source]
    missing_final_fields = [field for field in [*formal_fields, *candidate_fields] if field not in final]
    missing_html_paths = [path for path in html_paths if not (result_dir / path).exists()]

    technical_checks = [
        _check("required_artifacts", "PASS" if not missing else "FAIL", missing),
        _check(
            "release_level_contract",
            "PASS" if release_level in ALLOWED_LEVELS else "FAIL",
            {"release_level": release_level, "allowed": sorted(ALLOWED_LEVELS)},
        ),
        _check(
            "exact_source_binding",
            "PASS"
            if source.get("series_uid")
            and manifest_source.get("series_uid") == source.get("series_uid")
            and int(source.get("ordered_series_slice_count", 0) or 0) == len(records) == len(selected_sops)
            and records
            and all(record.get("sop_instance_uid") for record in records)
            else "FAIL",
            {"records": len(records), "selected_sops": len(selected_sops)},
        ),
        _check(
            "automatic_input_contract",
            "PASS"
            if source.get("seed_file") is None
            and source.get("manual_carotid_coordinate") is None
            and source.get("localization_input") == "complete_reconstructed_3d_series"
            and source.get("legacy_curve_csv") is None
            else "FAIL",
            {
                "seed_file": source.get("seed_file"),
                "manual_carotid_coordinate": source.get("manual_carotid_coordinate"),
                "localization_input": source.get("localization_input"),
                "legacy_curve_csv": source.get("legacy_curve_csv"),
            },
        ),
        _check(
            "output_contract_schema",
            "PASS"
            if not missing_result_fields
            and not missing_source_fields
            and not missing_final_fields
            and not missing_html_paths
            else "FAIL",
            {
                "missing_result_fields": missing_result_fields,
                "missing_source_fields": missing_source_fields,
                "missing_final_fields": missing_final_fields,
                "missing_html_paths": missing_html_paths,
            },
        ),
        _check(
            "candidate_hypotheses",
            "PASS" if isinstance(hypotheses.get("hypotheses"), list) else "FAIL",
            {"count": len(hypotheses.get("hypotheses", [])) if isinstance(hypotheses.get("hypotheses"), list) else None},
        ),
        _check(
            "candidate_graph_serialized",
            "PASS" if isinstance(tree.get("nodes"), list) and isinstance(tree.get("edges"), list) else "FAIL",
            {"nodes": len(tree.get("nodes", [])), "edges": len(tree.get("edges", []))},
        ),
        _check(
            "centerline_sop_provenance",
            "PASS" if centerline_rows and all(row.get("source_sop_uid") in selected_sops for row in centerline_rows) else "FAIL",
            {"rows": len(centerline_rows)},
        ),
        _check(
            "profile_sop_provenance",
            "PASS" if profile_rows and all(row.get("source_sop_uid") in selected_sops for row in profile_rows) else "FAIL",
            {"rows": len(profile_rows)},
        ),
    ]

    formal_pass = formal_status == "PASS"
    medical_checks = [
        _check(
            "formal_percentage_gate",
            "PASS" if formal_pass or stenosis_percent is None else "FAIL",
            {"formal_status": formal_status, "stenosis_percent": stenosis_percent},
        ),
        _check(
            "candidate_minimum_is_not_formal",
            "PASS"
            if release_level not in {"L1_candidate_geometry", "L1.5_candidate_tree_review"}
            or stenosis_percent is None
            else "FAIL",
            {
                "release_level": release_level,
                "candidate_minimum_diameter_mm": final.get("candidate_minimum_diameter_mm"),
                "stenosis_percent": stenosis_percent,
            },
        ),
        _check(
            "formal_required_gates",
            "PASS" if not formal_pass or not final.get("required_gates_missing") else "FAIL",
            {"required_gates_missing": final.get("required_gates_missing", [])},
        ),
    ]
    technical_status = "PASS" if all(item["status"] == "PASS" for item in technical_checks) else "FAIL"
    medical_status = "PASS" if all(item["status"] == "PASS" for item in medical_checks) else "FAIL"
    report = {
        "result_dir": str(result_dir),
        "overall_status": "PASS" if technical_status == "PASS" and medical_status == "PASS" else "FAIL",
        "technical_status": technical_status,
        "medical_status": medical_status,
        "release_level": release_level,
        "checks": technical_checks + medical_checks,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["overall_status"] != "PASS":
        raise SystemExit(1)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    run(args.result_dir, args.config)


if __name__ == "__main__":
    main()
