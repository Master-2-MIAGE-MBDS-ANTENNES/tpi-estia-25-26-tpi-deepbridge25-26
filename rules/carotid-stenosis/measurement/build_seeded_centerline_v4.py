"""Build a 3D candidate mask and centerline from a seeded pair curve.

The mask is assembled from local threshold components around the candidate
curve. It is useful for reviewing 3D continuity, but it is not an expert lumen
segmentation and must not be used as a clinical measurement result.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pydicom
from scipy import ndimage
from skimage.morphology import skeletonize

from carotid_geometry_prototype import read_hu, read_series_records
from carotid_tree_prototype import load_geometry, voxel_to_patient


VERSION = "seeded_centerline_candidate_v4"


def local_component(
    hu: np.ndarray,
    center_x: float,
    center_y: float,
    low_hu: float,
    high_hu: float,
    radius_px: int,
    min_area_px: int,
    max_area_px: int,
) -> dict[str, Any]:
    x = int(round(center_x))
    y = int(round(center_y))
    y0 = max(0, y - radius_px)
    y1 = min(hu.shape[0], y + radius_px + 1)
    x0 = max(0, x - radius_px)
    x1 = min(hu.shape[1], x + radius_px + 1)
    patch = hu[y0:y1, x0:x1]
    mask = (patch >= low_hu) & (patch <= high_hu)
    labels, _ = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    cy = min(max(y - y0, 0), labels.shape[0] - 1)
    cx = min(max(x - x0, 0), labels.shape[1] - 1)
    label_id = int(labels[cy, cx])
    if not label_id:
        ys, xs = np.where(mask)
        if len(xs):
            distances = (xs - cx) ** 2 + (ys - cy) ** 2
            nearest = int(np.argmin(distances))
            if distances[nearest] <= 36:
                label_id = int(labels[ys[nearest], xs[nearest]])
    if not label_id:
        return {"status": "not_detected"}
    component = labels == label_id
    area_px = int(component.sum())
    if area_px < min_area_px or area_px > max_area_px:
        return {"status": "area_rejected", "area_px": area_px}
    local_y, local_x = np.where(component)
    return {
        "status": "candidate_component",
        "area_px": area_px,
        "mask": component,
        "origin_x": x0,
        "origin_y": y0,
        "center_x_px": float(local_x.mean() + x0),
        "center_y_px": float(local_y.mean() + y0),
    }


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def as_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def image_lateral_mapping(first_path: str) -> dict[str, Any]:
    ds = pydicom.dcmread(first_path, stop_before_pixels=True)
    orientation = getattr(ds, "ImageOrientationPatient", None)
    if orientation is None or len(orientation) < 6:
        return {
            "status": "NOT_EVALUABLE",
            "reason": "ImageOrientationPatient is missing",
        }
    column_direction = np.asarray([float(value) for value in orientation[:3]], dtype=np.float64)
    if abs(column_direction[0]) < 0.9:
        return {
            "status": "NOT_EVALUABLE",
            "reason": "Image column axis is not aligned closely enough with patient left-right",
            "image_column_direction": column_direction.tolist(),
        }
    if column_direction[0] > 0:
        image_left = "patient_right"
        image_right = "patient_left"
    else:
        image_left = "patient_left"
        image_right = "patient_right"
    return {
        "status": "PASS",
        "image_column_direction": column_direction.tolist(),
        "image_left_maps_to": image_left,
        "image_right_maps_to": image_right,
        "caveat": "This maps image coordinates only; it does not establish carotid anatomy.",
    }


def run_side(
    rows: list[dict[str, str]],
    records_by_name: dict[str, Any],
    side: str,
    low_hu: float,
    high_hu: float,
    radius_px: int,
    min_area_px: int,
    max_area_px: int,
) -> tuple[dict[str, Any], np.ndarray, list[dict[str, Any]]]:
    local_values: list[dict[str, Any]] = []
    x_values = [float(row[f"{side}_x_original_px"]) for row in rows]
    y_values = [float(row[f"{side}_y_original_px"]) for row in rows]
    x_origin = max(0, int(math.floor(min(x_values))) - radius_px - 2)
    y_origin = max(0, int(math.floor(min(y_values))) - radius_px - 2)
    x_end = min(512, int(math.ceil(max(x_values))) + radius_px + 3)
    y_end = min(512, int(math.ceil(max(y_values))) + radius_px + 3)
    height = max(1, y_end - y_origin)
    width = max(1, x_end - x_origin)
    mask_volume = np.zeros((len(rows), height, width), dtype=bool)
    for index, row in enumerate(rows):
        hu = read_hu(Path(records_by_name[row["file_name"]].path))
        value = local_component(
            hu,
            float(row[f"{side}_x_original_px"]),
            float(row[f"{side}_y_original_px"]),
            low_hu,
            high_hu,
            radius_px,
            min_area_px,
            max_area_px,
        )
        local_values.append(value)
        if value.get("mask") is None:
            continue
        mask = value["mask"]
        y_start = value["origin_y"] - y_origin
        x_start = value["origin_x"] - x_origin
        y_stop = min(height, y_start + mask.shape[0])
        x_stop = min(width, x_start + mask.shape[1])
        if y_start < 0 or x_start < 0 or y_start >= height or x_start >= width:
            continue
        mask_volume[index, y_start:y_stop, x_start:x_stop] |= mask[: y_stop - y_start, : x_stop - x_start]

    labels, count = ndimage.label(mask_volume, structure=np.ones((3, 3, 3), dtype=np.uint8))
    if count:
        sizes = np.bincount(labels.ravel())
        largest_label = int(np.argmax(sizes[1:]) + 1) if len(sizes) > 1 else 0
        largest = labels == largest_label
    else:
        largest_label = 0
        largest = np.zeros_like(mask_volume)
    skeleton = skeletonize(largest) if largest.any() else np.zeros_like(largest)
    geometry = load_geometry(Path(records_by_name[rows[0]["file_name"]].path))
    positions = [as_float(row.get("position_mm")) for row in rows]
    valid_positions = [position for position in positions if position is not None]
    z_step = float(np.median(np.abs(np.diff(valid_positions)))) if len(valid_positions) > 1 else 1.0
    centerline: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        points = np.argwhere(skeleton[index])
        if len(points) == 0:
            continue
        value = local_values[index]
        target_y = float(value.get("center_y_px", row[f"{side}_y_original_px"])) - y_origin
        target_x = float(value.get("center_x_px", row[f"{side}_x_original_px"])) - x_origin
        distances = (points[:, 0] - target_y) ** 2 + (points[:, 1] - target_x) ** 2
        point = points[int(np.argmin(distances))]
        full_y = float(point[0] + y_origin)
        full_x = float(point[1] + x_origin)
        patient = voxel_to_patient((index, round(full_y), round(full_x)), geometry, z_step, 1)
        centerline.append(
            {
                "side": side,
                "slice_index": int(row["slice_index"]),
                "file_name": row.get("file_name"),
                "sop_instance_uid": row.get("sop_instance_uid"),
                "position_mm": positions[index],
                "x_px": round(full_x, 4),
                "y_px": round(full_y, 4),
                "patient_x_mm": round(float(patient[0]), 4),
                "patient_y_mm": round(float(patient[1]), 4),
                "patient_z_mm": round(float(patient[2]), 4),
            }
        )
    component_slice_coverage = int(np.count_nonzero(np.any(largest, axis=(1, 2))))
    skeleton_slice_coverage = int(np.count_nonzero(np.any(skeleton, axis=(1, 2))))
    path_length = None
    if len(centerline) > 1:
        coords = np.asarray(
            [[item["patient_x_mm"], item["patient_y_mm"], item["patient_z_mm"]] for item in centerline],
            dtype=np.float64,
        )
        path_length = float(np.linalg.norm(np.diff(coords, axis=0), axis=1).sum())
    summary = {
        "side": side,
        "candidate_slice_count": len(rows),
        "local_component_count": sum(value.get("status") == "candidate_component" for value in local_values),
        "local_component_coverage_percent": round(
            sum(value.get("status") == "candidate_component" for value in local_values) / len(rows) * 100,
            2,
        ),
        "crop_origin_xy_px": [x_origin, y_origin],
        "crop_shape_yx_px": [height, width],
        "largest_3d_component_voxels": int(largest.sum()),
        "largest_3d_component_slice_coverage": component_slice_coverage,
        "skeleton_slice_coverage": skeleton_slice_coverage,
        "skeleton_coverage_percent": round(skeleton_slice_coverage / len(rows) * 100, 2),
        "centerline_point_count": len(centerline),
        "centerline_path_length_mm": round(path_length, 4) if path_length is not None else None,
        "status": "candidate_centerline_ready" if skeleton_slice_coverage >= 0.8 * len(rows) else "candidate_centerline_incomplete",
    }
    return summary, mask_volume, centerline


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        fieldnames = list(rows[0].keys()) if rows else ["side"]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.curve_csv)
    records, counters = read_series_records(args.cab_dir, args.series_uid)
    records_by_name = {Path(record.path).name: record for record in records}
    if not rows:
        raise SystemExit("Candidate curve CSV is empty")
    missing = [row["file_name"] for row in rows if row.get("file_name") not in records_by_name]
    if missing:
        raise SystemExit(f"Candidate curve contains files outside the requested series: {missing[:3]}")
    summaries: dict[str, Any] = {}
    masks: dict[str, np.ndarray] = {}
    centerline_rows: list[dict[str, Any]] = []
    for side in ("image_left", "image_right"):
        summary, mask, centerline = run_side(
            rows,
            records_by_name,
            side,
            args.low_hu,
            args.high_hu,
            args.roi_radius_px,
            args.min_area_px,
            args.max_area_px,
        )
        summaries[side] = summary
        masks[side] = mask
        centerline_rows.extend(centerline)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    mask_path = args.output_dir / "candidate_lumen_like_masks.npz"
    centerline_path = args.output_dir / "candidate_centerline_points.csv"
    result_path = args.output_dir / "seeded_centerline_candidate_v4_result.json"
    np.savez_compressed(
        mask_path,
        image_left_mask=masks["image_left"],
        image_right_mask=masks["image_right"],
        series_positions_mm=np.asarray([as_float(row.get("position_mm")) for row in rows], dtype=np.float64),
    )
    write_csv(centerline_path, centerline_rows)
    result = {
        "version": VERSION,
        "status": "candidate_centerline_ready_for_review",
        "medical_annotation_status": "not_medical_annotation",
        "clinical_measurement_ready": False,
        "source": {
            "cab_dir": str(args.cab_dir),
            "series_uid": args.series_uid,
            "candidate_curve_csv": str(args.curve_csv),
            "dicom_files_seen": counters["dicom_files_seen"],
            "candidate_slices": len(rows),
        },
        "parameters": {
            "hu_range": [args.low_hu, args.high_hu],
            "roi_radius_px": args.roi_radius_px,
            "component_area_px": [args.min_area_px, args.max_area_px],
        },
        "image_lateral_mapping": image_lateral_mapping(records_by_name[rows[0]["file_name"]].path),
        "sides": summaries,
        "checks": [
            {
                "name": "exact_series_and_file_binding",
                "status": "PASS",
                "detail": f"all {len(rows)} curve rows belong to the requested SeriesInstanceUID",
            },
            {
                "name": "3d_component_continuity",
                "status": "PASS" if all(item["largest_3d_component_slice_coverage"] >= 0.8 * len(rows) for item in summaries.values()) else "WARN",
                "detail": "largest component coverage is reported separately for each candidate branch",
            },
            {
                "name": "candidate_centerline_extraction",
                "status": "PASS" if all(item["status"] == "candidate_centerline_ready" for item in summaries.values()) else "WARN",
                "detail": "skeleton points are derived from candidate masks, not validated lumen masks",
            },
            {
                "name": "anatomical_identity",
                "status": "NOT_EVALUABLE",
                "detail": "no expert landmark confirms carotid root, bifurcation, ICA, or ECA",
            },
            {
                "name": "formal_diameter_and_stenosis",
                "status": "NOT_EVALUABLE",
                "detail": "orthogonal lumen cross-sections and clinical reference segment are not available",
            },
        ],
        "warnings": [
            "The masks are local threshold candidates seeded by a heuristic curve.",
            "The skeleton is a geometric candidate centerline, not a confirmed carotid centerline.",
            "No clinical stenosis percentage is produced.",
        ],
        "artifacts": {
            "candidate_masks_npz": str(mask_path),
            "candidate_centerline_csv": str(centerline_path),
        },
    }
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--curve-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--low-hu", type=float, default=250.0)
    parser.add_argument("--high-hu", type=float, default=800.0)
    parser.add_argument("--roi-radius-px", type=int, default=18)
    parser.add_argument("--min-area-px", type=int, default=20)
    parser.add_argument("--max-area-px", type=int, default=700)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.roi_radius_px <= 0 or args.min_area_px <= 0 or args.max_area_px < args.min_area_px:
        raise SystemExit("Invalid ROI or component area parameters")
    run(args)


if __name__ == "__main__":
    main()
