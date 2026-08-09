"""Validate the fixed patient-level MVP split manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = (
    REPOSITORY_ROOT
    / "rules"
    / "carotid-stenosis"
    / "config"
    / "mvp-patient-split-v1.json"
)


def load_manifest(path: Path) -> dict[str, object]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate(manifest: dict[str, object]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if manifest.get("split_unit") != "patient":
        errors.append("split_unit must be patient")

    development = manifest.get("development_cases")
    test = manifest.get("test_cases")
    if not isinstance(development, list) or not isinstance(test, list):
        return ["development_cases and test_cases must be arrays"], warnings

    all_cases = development + test
    expected_total = manifest.get("dataset_context", {}).get("expanded_scan_case_count")
    if expected_total != len(all_cases):
        errors.append(
            f"case count mismatch: expected {expected_total}, found {len(all_cases)}"
        )

    def values(key: str) -> list[str]:
        return [str(case.get(key, "")) for case in all_cases]

    for key in ("case_id", "patient_id", "scan_dir_name"):
        items = values(key)
        if any(not item for item in items):
            errors.append(f"{key} must be present for every case")
        if len(items) != len(set(items)):
            errors.append(f"{key} must be unique across development and test")

    development_patients = {str(case.get("patient_id", "")) for case in development}
    test_patients = {str(case.get("patient_id", "")) for case in test}
    overlap = development_patients & test_patients
    if overlap:
        errors.append(f"patient leakage between development and test: {sorted(overlap)}")

    mvp_case_id = str(manifest.get("mvp_case_id", ""))
    development_ids = {str(case.get("case_id", "")) for case in development}
    if mvp_case_id not in development_ids:
        errors.append("mvp_case_id must belong to development_cases")

    identity_evidence = manifest.get("identity_evidence", {})
    if identity_evidence.get("patient_id_uniqueness") != "PASS":
        errors.append("patient_id_uniqueness must be PASS before test release")
    if identity_evidence.get("full_directory_audit_required_before_test_release", True):
        warnings.append("full DICOM directory identity audit is still pending")

    for case in all_cases:
        status = case.get("target_series_status")
        uid = case.get("target_series_uid")
        if status == "confirmed_for_mvp" and not uid:
            errors.append(f"confirmed MVP case has no target_series_uid: {case.get('case_id')}")

    return errors, warnings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    manifest_path = args.manifest
    if not manifest_path.is_absolute():
        manifest_path = REPOSITORY_ROOT / manifest_path
    try:
        manifest = load_manifest(manifest_path)
        errors, warnings = validate(manifest)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "ERROR", "detail": str(exc)}, indent=2))
        return 1

    result = {
        "status": "FAIL" if errors else "PASS",
        "manifest": str(manifest_path),
        "development_case_count": len(manifest.get("development_cases", [])),
        "test_case_count": len(manifest.get("test_cases", [])),
        "mvp_case_id": manifest.get("mvp_case_id"),
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
