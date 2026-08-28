"""Calculate a reviewed stenosis result without overwriting the formal package.

The command is intentionally downstream of manual review and the reviewed tree
builder. It consumes the existing CT-derived diameter profile, checks the
source-bound review gate, and writes a review-scoped result only. Formal release
promotion remains a separate governed action.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT_ROOT = ROOT / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(MEASUREMENT_ROOT))

from carotid_tree_v3 import TreeResult  # noqa: E402
from stenosis_measurement_v3 import ProfileResult, calculate_formal_stenosis  # noqa: E402
from validate_manual_anatomy_review import run as validate_review  # noqa: E402


VERSION = "reviewed_stenosis_measurement_v1"
DEFAULT_CONFIG = ROOT / "carotid-stenosis" / "config" / "target-mvp-v4.json"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_profile(result_dir: Path) -> ProfileResult:
    profile_path = result_dir / "04_measurement" / "diameter_profile.csv"
    summary_path = result_dir / "04_measurement" / "profile_summary.json"
    rows: list[dict[str, Any]] = []
    with profile_path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            row: dict[str, Any] = dict(raw)
            for key in (
                "profile_index",
                "centerline_point_id",
                "component_id",
                "source_series_index",
                "valid_samples",
            ):
                if row.get(key) not in (None, ""):
                    row[key] = int(float(row[key]))
            for key in (
                "lumen_area_mm2",
                "equivalent_diameter_mm",
                "distance_along_centerline_mm",
            ):
                value = row.get(key)
                row[key] = None if value in (None, "", "None") else float(value)
            rows.append(row)
    summary = _read_json(summary_path) if summary_path.exists() else {}
    status = str(summary.get("status") or ("PASS" if rows else "NOT_EVALUABLE"))
    return ProfileResult(
        status=status,
        rows=rows,
        gates=summary.get("gates", {}),
        warnings=summary.get("warnings", []),
    )


def _reviewed_tree(path: Path) -> TreeResult:
    payload = _read_json(path)
    return TreeResult(
        status=str(payload.get("status")),
        anatomy_gate_status=str(payload.get("anatomy_gate_status")),
        nodes=list(payload.get("nodes", [])),
        edges=list(payload.get("edges", [])),
        gates=dict(payload.get("gates", {})),
        warnings=list(payload.get("warnings", [])),
        candidate_branch_evidence=[],
    )


def _measurement_config(config_path: Path) -> dict[str, Any]:
    config = _read_json(config_path)
    defaults = dict(config.get("defaults", {}))
    defaults.setdefault("formal_reference_window_mm", 20.0)
    defaults.setdefault("formal_min_reference_samples", 12)
    defaults.setdefault("candidate_edge_exclusion_points", 5)
    return defaults


def run(
    result_dir: Path,
    review_file: Path,
    output_file: Path | None = None,
    config_path: Path | None = None,
) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    review_file = review_file.resolve()
    result = _read_json(result_dir / "result.json")
    source = result.get("source") or {}
    reviewed_tree_path = result_dir / "03_graph" / "reviewed_tree_candidate.json"
    if not reviewed_tree_path.exists():
        raise ValueError("reviewed_tree_candidate.json is required before measurement")

    validation_path = result_dir / "05_review" / "manual_anatomy_review.validation.json"
    validation = validate_review(result_dir, review_file, validation_path)
    if validation.get("status") != "PASS":
        raise ValueError(f"manual review is not eligible: {validation.get('status')}")

    profile = _read_profile(result_dir)
    tree = _reviewed_tree(reviewed_tree_path)
    measurement_config = _measurement_config((config_path or DEFAULT_CONFIG).resolve())
    side_measurements: dict[str, dict[str, Any]] = {}
    for side in ("image_left", "image_right"):
        side_rows = [row for row in profile.rows if row.get("track_side") == side]
        side_profile = ProfileResult(
            status=profile.status if side_rows else "NOT_EVALUABLE",
            rows=side_rows,
            gates=profile.gates,
            warnings=profile.warnings,
        )
        side_final = calculate_formal_stenosis(side_profile, tree, measurement_config)
        side_measurements[side] = asdict(side_final)
    overall_status = "PASS" if side_measurements and all(item["status"] == "PASS" for item in side_measurements.values()) else "NOT_EVALUABLE"
    review = _read_json(review_file)
    payload = {
        "version": VERSION,
        "status": overall_status,
        "release_status": "PENDING_RELEASE_PROMOTION",
        "formal_status": overall_status,
        "stenosis_percent": None,
        "stenosis_percent_by_side": {
            side: item["stenosis_percent"] for side, item in side_measurements.items()
        },
        "side_measurements": side_measurements,
        "required_gates_missing": {
            side: item["required_gates_missing"] for side, item in side_measurements.items()
        },
        "source_binding": {
            "case_id": source.get("case_id"),
            "series_uid": source.get("series_uid"),
            "profile": "04_measurement/diameter_profile.csv",
            "reviewed_tree": "03_graph/reviewed_tree_candidate.json",
        },
        "review_provenance": {
            "reviewer_ref": review.get("reviewer_ref"),
            "review_status": review.get("review_status"),
        },
        "warnings": [
            warning
            for item in side_measurements.values()
            for warning in item["warnings"]
        ],
    }
    output_file = (output_file or result_dir / "05_review" / "reviewed_stenosis_measurement.json").resolve()
    if output_file.exists():
        raise FileExistsError(f"refusing to overwrite existing reviewed measurement: {output_file}")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--review-file", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    print(json.dumps(run(args.result_dir, args.review_file, args.output, args.config), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
