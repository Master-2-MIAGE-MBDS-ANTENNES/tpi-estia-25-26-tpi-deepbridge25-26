"""Build an inspectable candidate tree from the pair-curve prototype output.

This is a topology/provenance export for engineering review. It deliberately
does not infer an anatomical root, bifurcation, patient side, lumen boundary,
or clinical stenosis measurement from thresholded components.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any


VERSION = "carotid_candidate_tree_v1"
MEDICAL_STATUS = "not_medical_annotation"


def as_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def as_int(value: Any) -> int | None:
    number = as_float(value)
    return int(number) if number is not None else None


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_branch(rows: list[dict[str, str]], side: str) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    for point_index, row in enumerate(rows):
        prefix = f"{side}_"
        coordinates = {
            axis: as_float(row.get(f"{prefix}{axis}_mm"))
            for axis in ("x", "y", "z")
        }
        points.append(
            {
                "id": f"{side}_point_{point_index + 1:04d}",
                "slice_index": as_int(row.get("slice_index")),
                "sop_instance_uid": row.get("sop_instance_uid"),
                "file_name": row.get("file_name"),
                "patient_coordinates_mm": coordinates,
                "equivalent_diameter_mm": as_float(row.get(f"{prefix}diameter_mm")),
                "thresholded_area_px": as_int(row.get(f"{prefix}area_px")),
                "mean_hu": as_float(row.get(f"{prefix}mean_hu")),
                "distance_along_curve_mm": as_float(
                    row.get(f"{prefix}distance_along_curve_mm")
                ),
            }
        )

    finite_diameters = [
        point["equivalent_diameter_mm"]
        for point in points
        if point["equivalent_diameter_mm"] is not None
    ]
    minimum = min(
        (point for point in points if point["equivalent_diameter_mm"] is not None),
        key=lambda point: point["equivalent_diameter_mm"],
        default=None,
    )
    path_length = max(
        (
            point["distance_along_curve_mm"]
            for point in points
            if point["distance_along_curve_mm"] is not None
        ),
        default=None,
    )
    edges = [
        {
            "id": f"{side}_edge_{index:04d}",
            "from": points[index]["id"],
            "to": points[index + 1]["id"],
            "distance_mm": points[index + 1]["distance_along_curve_mm"]
            - points[index]["distance_along_curve_mm"]
            if points[index]["distance_along_curve_mm"] is not None
            and points[index + 1]["distance_along_curve_mm"] is not None
            else None,
        }
        for index in range(max(0, len(points) - 1))
    ]
    return {
        "id": side,
        "label": side.replace("_", "-"),
        "semantic_status": "image_axis_candidate_only",
        "patient_side": None,
        "anatomical_structure": None,
        "point_count": len(points),
        "path_length_mm": path_length,
        "diameter_range_mm": {
            "min": min(finite_diameters) if finite_diameters else None,
            "max": max(finite_diameters) if finite_diameters else None,
        },
        "candidate_minimum": minimum,
        "points": points,
        "edges": edges,
    }


def excel_metadata(workbook: Path | None, cab_code: str | None) -> dict[str, Any]:
    if workbook is None or not cab_code:
        return {
            "status": "NOT_EVALUABLE",
            "reason": "Workbook and CAB code were not provided",
        }
    try:
        import openpyxl
    except ImportError as error:  # pragma: no cover - environment-specific
        return {"status": "NOT_EVALUABLE", "reason": f"openpyxl unavailable: {error}"}

    sheet = openpyxl.load_workbook(workbook, read_only=True, data_only=True).active
    values = list(sheet.iter_rows(values_only=True))
    if not values:
        return {"status": "FAIL", "reason": "Workbook has no rows"}
    headers = list(values[0])
    try:
        code_index = headers.index("CODES")
    except ValueError:
        return {"status": "FAIL", "reason": "Workbook has no CODES column"}

    matches = [row for row in values[1:] if code_index < len(row) and row[code_index] == cab_code]
    if len(matches) != 1:
        return {
            "status": "FAIL",
            "matched_rows": len(matches),
            "cab_code": cab_code,
        }

    row = dict(zip(headers, matches[0]))
    selected_fields = {
        key: row.get(key)
        for key in (
            "S+",
            "Arterio",
            "Anomalie",
            "Anomalie comm",
            "AIT/AVC",
            "commentaires ",
        )
    }
    return {
        "status": "PASS",
        "matched_rows": 1,
        "cab_code": cab_code,
        "row_number": values.index(matches[0]) + 1,
        "selected_fields": selected_fields,
        "missing_for_geometry_validation": [
            "patient_left_or_right_side",
            "lesion_location",
            "lumen_boundary_or_segmentation_mask",
            "reference_diameter_mm",
        ],
    }


def check(name: str, status: str, detail: str) -> dict[str, str]:
    return {"name": name, "status": status, "detail": detail}


def build_evaluation(
    curve_rows: list[dict[str, str]],
    pair_result: dict[str, Any],
    case_id: str,
    series_uid: str,
    cab_code: str | None,
    workbook: Path | None,
    pair_result_path: Path,
    curve_csv_path: Path,
) -> dict[str, Any]:
    branches = [build_branch(curve_rows, "image_left"), build_branch(curve_rows, "image_right")]
    coordinate_points = [
        point
        for branch in branches
        for point in branch["points"]
    ]
    coordinates_valid = all(
        all(value is not None for value in point["patient_coordinates_mm"].values())
        for point in coordinate_points
    )
    pair_check = next(
        (item for item in pair_result.get("checks", []) if item.get("name") == "exact_series_match"),
        {},
    )
    metadata = excel_metadata(workbook, cab_code)
    checks = [
        check(
            "exact_series_match",
            "PASS" if pair_check.get("status") == "PASS" and series_uid else "FAIL",
            "Inherited from the pair-curve run and tied to the explicitly supplied SeriesInstanceUID",
        ),
        check(
            "patient_coordinate_mapping",
            "PASS" if coordinate_points and coordinates_valid else "FAIL",
            f"{len(coordinate_points)} points contain finite x/y/z patient coordinates",
        ),
        check(
            "two_candidate_branches",
            "PASS" if all(branch["point_count"] >= 20 for branch in branches) else "FAIL",
            ", ".join(f"{branch['id']}={branch['point_count']} points" for branch in branches),
        ),
        check(
            "source_record_binding",
            metadata.get("status", "NOT_EVALUABLE"),
            "CAB code was matched against the CODES column" if metadata.get("status") == "PASS" else metadata.get("reason", "No source record check"),
        ),
        check(
            "anatomical_root_and_bifurcation",
            "NOT_EVALUABLE",
            "The heuristic curves do not establish the carotid root, bifurcation, ICA, or ECA",
        ),
        check(
            "validated_lumen_boundary",
            "NOT_EVALUABLE",
            "No expert-reviewed lumen mask is available for this case",
        ),
        check(
            "formal_stenosis_measurement",
            "NOT_EVALUABLE",
            "Diameter values are thresholded 2D component equivalents, not orthogonal lumen diameters",
        ),
    ]
    return {
        "version": VERSION,
        "status": "candidate_tree_ready_for_review" if all(branch["point_count"] >= 20 for branch in branches) else "candidate_tree_insufficient",
        "medical_annotation_status": MEDICAL_STATUS,
        "clinical_measurement_ready": False,
        "case_id": case_id,
        "series_uid": series_uid,
        "cab_code": cab_code,
        "topology": {
            "root": None,
            "root_status": "not_identified",
            "branch_count": len(branches),
            "branches": branches,
        },
        "checks": checks,
        "source_record": metadata,
        "provenance": {
            "pair_curve_version": pair_result.get("version"),
            "pair_curve_result": str(pair_result_path),
            "curve_csv": str(curve_csv_path),
        },
        "warnings": [
            "image-left/image-right are image-axis labels, not patient anatomical sides.",
            "The root and bifurcation are intentionally left unresolved.",
            "Visual review shows candidate contamination by non-target enhanced or bony structures in parts of the run.",
            "Candidate minima must be confirmed on a validated lumen mask and centerline.",
            "S+ and Arterio are source-record fields; they are not converted here into a stenosis location or grade.",
        ],
    }


def markdown_report(tree: dict[str, Any]) -> str:
    checks = tree["checks"]
    passed = sum(item["status"] == "PASS" for item in checks)
    total = len(checks)
    percent = round(passed / total * 100, 2) if total else 0.0
    lines = [
        "# Candidate carotid tree v1 evaluation",
        "",
        f"- Status: `{tree['status']}`",
        f"- Medical annotation status: `{tree['medical_annotation_status']}`",
        f"- Checklist: `{passed}/{total}` PASS (`{percent}%`)",
        f"- Clinical measurement ready: `{tree['clinical_measurement_ready']}`",
        "",
        "## First-version output",
        "",
        "This version converts the pair-curve result into a structured candidate tree with two image-axis branches. Each point retains its DICOM slice UID, patient-space coordinates, thresholded area, equivalent diameter, and along-curve distance.",
        "",
        "The root and bifurcation are deliberately null. This is an explicit result, not a missing serialization field: the current heuristic does not prove which connected structure is the carotid tree.",
        "",
        "## Evaluation",
        "",
        "| Check | Status | Meaning |",
        "| --- | --- | --- |",
    ]
    lines.extend(f"| {item['name']} | {item['status']} | {item['detail']} |" for item in checks)
    lines.extend(
        [
            "",
            "## Conclusion",
            "",
            "The first version is technically usable as an inspectable review queue and as an input to manual lumen annotation. It is not yet a validated carotid tree, and its minimum diameter values cannot be reported as NASCET/ECST stenosis percentages.",
            "",
            "The next acceptance gate is a reviewer-confirmed lumen mask and anatomical landmarks. Only after that gate should we extract an orthogonal centerline, calculate true cross-sectional diameters, and decide whether a tree branch is anatomically valid.",
            "",
        ]
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curve-csv", type=Path, required=True)
    parser.add_argument("--pair-result-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--cab-code")
    parser.add_argument("--workbook", type=Path)
    return parser


def main() -> None:
    global args_pair_result_path, args_curve_csv_path
    args = build_parser().parse_args()
    args_pair_result_path = args.pair_result_json
    args_curve_csv_path = args.curve_csv
    rows = read_csv(args.curve_csv)
    pair_result = load_json(args.pair_result_json)
    tree = build_evaluation(
        rows,
        pair_result,
        args.case_id,
        args.series_uid,
        args.cab_code,
        args.workbook,
        args.pair_result_json,
        args.curve_csv,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    tree_path = args.output_dir / "candidate_tree_v1.json"
    evaluation_path = args.output_dir / "candidate_tree_v1_evaluation.json"
    report_path = args.output_dir / "candidate_tree_v1_evaluation.md"
    tree["provenance"]["pair_curve_result"] = str(args.pair_result_json)
    tree["provenance"]["curve_csv"] = str(args.curve_csv)
    tree_path.write_text(json.dumps(tree, ensure_ascii=False, indent=2), encoding="utf-8")
    evaluation = {
        "version": VERSION,
        "status": tree["status"],
        "clinical_measurement_ready": tree["clinical_measurement_ready"],
        "checks": tree["checks"],
        "source_record": tree["source_record"],
        "warnings": tree["warnings"],
        "artifacts": {"candidate_tree": str(tree_path), "evaluation_report": str(report_path)},
    }
    evaluation_path.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path.write_text(markdown_report(tree), encoding="utf-8")
    print(json.dumps(evaluation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
