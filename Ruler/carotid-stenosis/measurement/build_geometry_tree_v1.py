"""Build and evaluate an inspectable candidate geometry tree.

This first-version assembly step consumes the v4 candidate centerline and
re-measures a local 2D component at each centerline point. The resulting
diameter is an equivalent-area proxy. It is useful for review and for planning
manual annotation, but it is not an orthogonal lumen diameter or a clinical
stenosis measurement.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage

from carotid_geometry_prototype import read_hu, read_series_records


VERSION = "geometry_tree_candidate_v1"
THRESHOLD_CONFIGS = ((250.0, 800.0), (300.0, 900.0), (350.0, 1000.0))


def as_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def config_key(low_hu: float, high_hu: float) -> str:
    return f"hu_{int(low_hu)}_{int(high_hu)}"


def extract_component(
    hu: np.ndarray,
    center_x: float,
    center_y: float,
    pixel_spacing_row_mm: float | None,
    pixel_spacing_col_mm: float | None,
    low_hu: float,
    high_hu: float,
    radius_px: int,
    min_area_px: int,
    max_area_px: int,
) -> dict[str, Any]:
    """Return the component nearest a centerline point in one axial slice."""

    x = int(round(center_x))
    y = int(round(center_y))
    y0 = max(0, y - radius_px)
    y1 = min(hu.shape[0], y + radius_px + 1)
    x0 = max(0, x - radius_px)
    x1 = min(hu.shape[1], x + radius_px + 1)
    patch = hu[y0:y1, x0:x1]
    mask = (patch >= low_hu) & (patch <= high_hu)
    labels, _ = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    local_y = min(max(y - y0, 0), labels.shape[0] - 1)
    local_x = min(max(x - x0, 0), labels.shape[1] - 1)
    label_id = int(labels[local_y, local_x])
    if not label_id:
        ys, xs = np.where(mask)
        if len(xs):
            distances = (xs - local_x) ** 2 + (ys - local_y) ** 2
            nearest = int(np.argmin(distances))
            if distances[nearest] <= 36:
                label_id = int(labels[ys[nearest], xs[nearest]])
    if not label_id:
        return {"status": "not_detected"}

    component = labels == label_id
    area_px = int(component.sum())
    if area_px < min_area_px or area_px > max_area_px:
        return {"status": "area_rejected", "area_px": area_px}
    if not pixel_spacing_row_mm or not pixel_spacing_col_mm:
        return {"status": "missing_pixel_spacing", "area_px": area_px}

    ys, xs = np.where(component)
    area_mm2 = area_px * pixel_spacing_row_mm * pixel_spacing_col_mm
    return {
        "status": "candidate_component",
        "area_px": area_px,
        "area_mm2": round(float(area_mm2), 6),
        "diameter_mm": round(2.0 * math.sqrt(area_mm2 / math.pi), 6),
        "mean_hu": round(float(patch[component].mean()), 4),
        "center_x_px": round(float(xs.mean() + x0), 4),
        "center_y_px": round(float(ys.mean() + y0), 4),
        "bbox_px": [
            int(xs.min() + x0),
            int(ys.min() + y0),
            int(xs.max() + x0),
            int(ys.max() + y0),
        ],
    }


def finite_patient_coordinates(point: dict[str, Any]) -> bool:
    coordinates = point.get("patient_coordinates_mm", {})
    return all(as_float(coordinates.get(axis)) is not None for axis in ("x", "y", "z"))


def distance_along(points: list[dict[str, Any]]) -> None:
    distance = 0.0
    previous: np.ndarray | None = None
    for point in points:
        coordinates = point["patient_coordinates_mm"]
        current = np.asarray(
            [coordinates["x"], coordinates["y"], coordinates["z"]],
            dtype=np.float64,
        )
        if previous is not None:
            distance += float(np.linalg.norm(current - previous))
        point["distance_along_candidate_mm"] = round(distance, 6)
        previous = current


def candidate_minimum(
    points: list[dict[str, Any]],
    edge_margin_points: int,
) -> dict[str, Any] | None:
    values = [as_float(point["diameter_proxy_mm"]) for point in points]
    valid_indices = [index for index, value in enumerate(values) if value is not None]
    eligible = [
        index
        for index in valid_indices
        if edge_margin_points <= index < len(points) - edge_margin_points
    ]
    if not eligible:
        return None
    raw = np.asarray([values[index] for index in eligible], dtype=np.float64)
    smoothed = ndimage.median_filter(raw, size=min(5, len(raw)), mode="nearest")
    minimum_index = eligible[int(np.argmin(smoothed))]
    point = points[minimum_index]
    return {
        "point_id": point["id"],
        "slice_index": point["slice_index"],
        "position_mm": point["position_mm"],
        "diameter_proxy_mm": point["diameter_proxy_mm"],
        "distance_along_candidate_mm": point["distance_along_candidate_mm"],
        "status": "candidate_minimum_only",
    }


def build_branch(
    side: str,
    rows: list[dict[str, str]],
    records_by_name: dict[str, Any],
    hu_cache: dict[str, np.ndarray],
    args: argparse.Namespace,
) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    sorted_rows = sorted(rows, key=lambda row: int(row["slice_index"]))
    for sequence_index, row in enumerate(sorted_rows):
        file_name = row.get("file_name", "")
        record = records_by_name.get(file_name)
        if record is None:
            continue
        if file_name not in hu_cache:
            hu_cache[file_name] = read_hu(Path(record.path))
        hu = hu_cache[file_name]
        x_px = as_float(row.get("x_px"))
        y_px = as_float(row.get("y_px"))
        if x_px is None or y_px is None:
            continue
        measurements: dict[str, dict[str, Any]] = {}
        for low_hu, high_hu in THRESHOLD_CONFIGS:
            measurements[config_key(low_hu, high_hu)] = extract_component(
                hu,
                x_px,
                y_px,
                record.pixel_spacing_row_mm,
                record.pixel_spacing_col_mm,
                low_hu,
                high_hu,
                args.roi_radius_px,
                args.min_area_px,
                args.max_area_px,
            )
        primary = measurements[config_key(*THRESHOLD_CONFIGS[0])]
        valid_diameters = [
            value["diameter_mm"]
            for value in measurements.values()
            if value.get("status") == "candidate_component"
        ]
        spread = max(valid_diameters) - min(valid_diameters) if valid_diameters else None
        points.append(
            {
                "id": f"{side}_point_{sequence_index + 1:04d}",
                "sequence_index": sequence_index,
                "slice_index": int(row["slice_index"]),
                "position_mm": as_float(row.get("position_mm")),
                "file_name": file_name,
                "sop_instance_uid": row.get("sop_instance_uid"),
                "image_coordinates_px": {
                    "x": round(x_px, 4),
                    "y": round(y_px, 4),
                },
                "patient_coordinates_mm": {
                    "x": as_float(row.get("patient_x_mm")),
                    "y": as_float(row.get("patient_y_mm")),
                    "z": as_float(row.get("patient_z_mm")),
                },
                "diameter_proxy_mm": primary.get("diameter_mm"),
                "diameter_proxy_status": primary.get("status"),
                "diameter_threshold_spread_mm": round(spread, 6) if spread is not None else None,
                "diameter_threshold_stability": (
                    "candidate_stable"
                    if spread is not None and spread <= args.max_diameter_spread_mm
                    else "candidate_unstable"
                ),
                "primary_component": primary,
                "threshold_measurements": measurements,
            }
        )

    distance_along(points)
    valid_primary = [point for point in points if point["diameter_proxy_mm"] is not None]
    coverage = len(valid_primary) / len(points) * 100 if points else 0.0
    stable = [
        point
        for point in valid_primary
        if point["diameter_threshold_stability"] == "candidate_stable"
    ]
    minimum = candidate_minimum(points, args.edge_margin_points)
    max_step = None
    if len(points) > 1:
        coordinates = np.asarray(
            [
                [point["patient_coordinates_mm"][axis] for axis in ("x", "y", "z")]
                for point in points
            ],
            dtype=np.float64,
        )
        max_step = float(np.linalg.norm(np.diff(coordinates, axis=0), axis=1).max())
    return {
        "id": side,
        "label": f"{side.replace('_', '-')}-candidate-branch",
        "parent_id": "root_candidate_unverified",
        "semantic_status": "image_axis_candidate_only",
        "patient_side": None,
        "anatomical_structure": None,
        "point_count": len(points),
        "diameter_proxy_coverage_percent": round(coverage, 2),
        "diameter_proxy_stable_percent": round(len(stable) / len(valid_primary) * 100, 2) if valid_primary else 0.0,
        "max_adjacent_step_mm": round(max_step, 6) if max_step is not None else None,
        "candidate_minimum": minimum,
        "points": points,
        "status": "candidate_branch_ready" if len(points) >= 20 and coverage >= 80.0 else "candidate_branch_incomplete",
    }


def evaluate_tree(tree: dict[str, Any], max_step_mm: float) -> dict[str, Any]:
    branches = tree["topology"]["branches"]
    source = tree["source"]
    all_points = [point for branch in branches for point in branch["points"]]
    checks = [
        {
            "name": "exact_series_and_file_binding",
            "status": "PASS" if source["series_uid"] and all(point["file_name"] and point["sop_instance_uid"] for point in all_points) else "FAIL",
            "detail": "Every exported point retains a file name and SOP Instance UID for the requested series.",
        },
        {
            "name": "patient_coordinate_mapping",
            "status": "PASS" if all_points and all(finite_patient_coordinates(point) for point in all_points) else "FAIL",
            "detail": f"{len(all_points)} points were checked for finite patient-space coordinates.",
        },
        {
            "name": "branch_continuity",
            "status": "PASS" if branches and all(branch["max_adjacent_step_mm"] is not None and branch["max_adjacent_step_mm"] <= max_step_mm for branch in branches if branch["point_count"] > 1) else "WARN",
            "detail": f"Maximum adjacent patient-space step is compared with {max_step_mm:g} mm.",
        },
        {
            "name": "diameter_proxy_coverage",
            "status": "PASS" if branches and all(branch["diameter_proxy_coverage_percent"] >= 80.0 for branch in branches) else "WARN",
            "detail": "The primary value is an equivalent-area diameter proxy, not a lumen diameter.",
        },
        {
            "name": "interior_candidate_minimum",
            "status": "PASS" if branches and all(branch["candidate_minimum"] is not None for branch in branches) else "WARN",
            "detail": "An interior minimum can be reported only as a review candidate.",
        },
        {
            "name": "root_and_bifurcation_identity",
            "status": "NOT_EVALUABLE",
            "detail": "No expert landmark confirms the carotid root, bifurcation, ICA, or ECA.",
        },
        {
            "name": "orthogonal_lumen_diameter",
            "status": "NOT_EVALUABLE",
            "detail": "The current value is measured on an axial threshold component, not a centerline-orthogonal lumen section.",
        },
        {
            "name": "formal_stenosis_measurement",
            "status": "NOT_EVALUABLE",
            "detail": "No validated lumen mask and clinical reference segment are available.",
        },
    ]
    pass_count = sum(check["status"] == "PASS" for check in checks)
    technical_checks = [check for check in checks if check["status"] != "NOT_EVALUABLE"]
    technical_pass_count = sum(check["status"] == "PASS" for check in technical_checks)
    return {
        "version": VERSION,
        "status": "candidate_only",
        "clinical_measurement_ready": False,
        "checks": checks,
        "pass_count": pass_count,
        "check_count": len(checks),
        "pass_percent_including_not_evaluable": round(pass_count / len(checks) * 100, 2),
        "technical_pass_count": technical_pass_count,
        "technical_check_count": len(technical_checks),
        "technical_pass_percent": round(technical_pass_count / len(technical_checks) * 100, 2) if technical_checks else 0.0,
        "decision": "ENGINEERING_CANDIDATE_READY_FOR_MANUAL_REVIEW",
        "reason": "Technical candidate checks are reported separately; anatomy and clinical measurement remain unvalidated.",
    }


def markdown_report(tree: dict[str, Any], evaluation: dict[str, Any]) -> str:
    lines = [
        "# Candidate reviewNo. review",
        "",
        f"- review:`{VERSION}`",
        f"- review:`{evaluation['decision']}`",
        f"- reviewpassedreview:`{evaluation['technical_pass_count']}/{evaluation['technical_check_count']}`(`{evaluation['technical_pass_percent']}%`)",
        f"- allreview(review):`{evaluation['pass_count']}/{evaluation['check_count']}`(`{evaluation['pass_percent_including_not_evaluable']}%`)",
        "- reviewmeasurement:`False`",
        "",
        "## No. review",
        "",
        "1. review v4 candidate centerline,review `SeriesInstanceUID` native DICOM.",
        "2. review itemsCenterlinespointsreviewslicelocal ROI review HU reviewcomponent.",
        "3. reviewcomponentandreviewdiameterreview,review 3 review HU review.",
        "4. outputreviewimagecoordinatescandidate review,reviewcoordinates,DICOM/SOP sourceandcandidate reviewpoints.",
        "",
        "## review",
        "",
        "current reviewrootpointsisreview,cannotaortaroot;is `image-left/image-right` candidate,cannotreviewleftrightcarotid artery.diameterisreviewcomponentreviewdiameter,notcenterline review;candidate reviewpointsreviewnotconfirmreviewlocation.",
        "",
        "## review",
        "",
        "| review | status | description |",
        "| --- | --- | --- |",
    ]
    lines.extend(
        f"| {check['name']} | {check['status']} | {check['detail']} |"
        for check in evaluation["checks"]
    )
    lines.extend(
        [
            "",
            "## outputreview",
            "",
            f"- review:`{len(tree['topology']['branches'])}`",
            f"- pointsreview:`{sum(branch['point_count'] for branch in tree['topology']['branches'])}`",
            "- rootpoints:`root_candidate_unverified`,points",
            "- reviewstatus:manualandreview lumen mask,cannotreviewmeasurementresult.",
            "",
        ]
    )
    return "\n".join(lines)


def write_csv(path: Path, branches: list[dict[str, Any]]) -> None:
    rows: list[dict[str, Any]] = []
    for branch in branches:
        for point in branch["points"]:
            rows.append(
                {
                    "branch_id": branch["id"],
                    "point_id": point["id"],
                    "slice_index": point["slice_index"],
                    "position_mm": point["position_mm"],
                    "file_name": point["file_name"],
                    "sop_instance_uid": point["sop_instance_uid"],
                    "patient_x_mm": point["patient_coordinates_mm"]["x"],
                    "patient_y_mm": point["patient_coordinates_mm"]["y"],
                    "patient_z_mm": point["patient_coordinates_mm"]["z"],
                    "distance_along_candidate_mm": point["distance_along_candidate_mm"],
                    "diameter_proxy_mm": point["diameter_proxy_mm"],
                    "diameter_proxy_status": point["diameter_proxy_status"],
                    "diameter_threshold_spread_mm": point["diameter_threshold_spread_mm"],
                    "diameter_threshold_stability": point["diameter_threshold_stability"],
                }
            )
    fieldnames = list(rows[0].keys()) if rows else ["branch_id", "point_id"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    centerline_result = read_json(args.centerline_result_json)
    rows = read_csv(args.centerline_csv)
    records, counters = read_series_records(args.cab_dir, args.series_uid)
    records_by_name = {Path(record.path).name: record for record in records}
    records_by_sop = {record.sop_instance_uid: record for record in records}
    missing = [
        row.get("file_name") or row.get("sop_instance_uid")
        for row in rows
        if row.get("file_name") not in records_by_name
        and row.get("sop_instance_uid") not in records_by_sop
    ]
    if missing:
        raise SystemExit(f"Centerline contains files outside the requested series: {missing[:3]}")

    for row in rows:
        file_name = row.get("file_name")
        if file_name in records_by_name:
            continue
        record = records_by_sop.get(row.get("sop_instance_uid"))
        if record is not None:
            row["file_name"] = Path(record.path).name

    rows_by_side = {
        side: [row for row in rows if row.get("side") == side]
        for side in ("image_left", "image_right")
    }
    hu_cache: dict[str, np.ndarray] = {}
    branches = [
        build_branch(side, rows_by_side[side], records_by_name, hu_cache, args)
        for side in ("image_left", "image_right")
    ]
    source = {
        "cab_dir": str(args.cab_dir),
        "series_uid": args.series_uid,
        "centerline_csv": str(args.centerline_csv),
        "centerline_result_json": str(args.centerline_result_json),
        "dicom_files_seen": counters["dicom_files_seen"],
        "centerline_rows": len(rows),
        "v4_status": centerline_result.get("status"),
    }
    tree = {
        "version": VERSION,
        "status": "candidate_only",
        "medical_annotation_status": "not_medical_annotation",
        "clinical_measurement_ready": False,
        "source": source,
        "parameters": {
            "threshold_configs_hu": [list(config) for config in THRESHOLD_CONFIGS],
            "roi_radius_px": args.roi_radius_px,
            "component_area_px": [args.min_area_px, args.max_area_px],
            "max_diameter_spread_mm": args.max_diameter_spread_mm,
            "edge_margin_points": args.edge_margin_points,
        },
        "topology": {
            "root": {
                "id": "root_candidate_unverified",
                "status": "unverified",
                "anatomical_structure": None,
                "point_id": None,
            },
            "forks": [],
            "branches": branches,
        },
        "warnings": [
            "The root is a structural placeholder and is not an identified aortic or carotid root.",
            "image-left/image-right are image-axis labels, not confirmed patient anatomical sides.",
            "Diameter values are axial equivalent-area proxies, not centerline-orthogonal lumen diameters.",
            "Candidate minima are review targets, not stenosis diagnoses.",
        ],
    }
    evaluation = evaluate_tree(tree, args.max_adjacent_step_mm)
    tree["evaluation"] = evaluation
    args.output_dir.mkdir(parents=True, exist_ok=True)
    tree_path = args.output_dir / "candidate_geometry_tree_v1.json"
    points_path = args.output_dir / "candidate_geometry_tree_v1_points.csv"
    evaluation_path = args.output_dir / "candidate_geometry_tree_v1_evaluation.json"
    report_path = args.output_dir / "candidate_geometry_tree_v1_evaluation.md"
    tree_path.write_text(json.dumps(tree, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(points_path, branches)
    evaluation_output = {
        **evaluation,
        "artifacts": {
            "tree": str(tree_path),
            "points": str(points_path),
            "report": str(report_path),
        },
    }
    evaluation_path.write_text(json.dumps(evaluation_output, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path.write_text(markdown_report(tree, evaluation_output), encoding="utf-8")
    print(json.dumps(evaluation_output, ensure_ascii=False, indent=2))
    return tree


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--centerline-csv", type=Path, required=True)
    parser.add_argument("--centerline-result-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--roi-radius-px", type=int, default=18)
    parser.add_argument("--min-area-px", type=int, default=20)
    parser.add_argument("--max-area-px", type=int, default=700)
    parser.add_argument("--max-diameter-spread-mm", type=float, default=2.0)
    parser.add_argument("--edge-margin-points", type=int, default=10)
    parser.add_argument("--max-adjacent-step-mm", type=float, default=8.0)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.roi_radius_px <= 0 or args.min_area_px <= 0 or args.max_area_px < args.min_area_px:
        raise SystemExit("Invalid ROI or component area parameters")
    if args.max_diameter_spread_mm <= 0 or args.edge_margin_points < 0 or args.max_adjacent_step_mm <= 0:
        raise SystemExit("Invalid stability or continuity parameters")
    run(args)


if __name__ == "__main__":
    main()
