"""Track a pair of carotid-like curves through a CTA focus window.

This is an intermediate, review-oriented prototype between 2D candidates and
a validated 3D carotid tree. It uses symmetry, continuity, and high-HU
connected components to propose two image-axis curves. It does not assign
anatomical left/right sides or diagnose stenosis.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.signal import find_peaks

from carotid_geometry_prototype import read_hu, read_series_records, window_image
from carotid_tree_prototype import load_geometry, voxel_to_patient


VERSION = "carotid_pair_curve_prototype_v1"
STATUS = "pair_curve_candidate_only"
MEDICAL_STATUS = "not_medical_annotation"


@dataclass(frozen=True)
class Component:
    x: float
    y: float
    area_px: int
    mean_hu: float
    diameter_mm: float | None


@dataclass(frozen=True)
class PairCandidate:
    left: Component
    right: Component
    base_score: float


def diameter_mm(area_px: int, record: Any, xy_stride: int) -> float | None:
    if record.pixel_spacing_row_mm is None or record.pixel_spacing_col_mm is None:
        return None
    area_mm2 = area_px * record.pixel_spacing_row_mm * xy_stride * record.pixel_spacing_col_mm * xy_stride
    return float(2.0 * math.sqrt(area_mm2 / math.pi))


def slice_components(
    hu: np.ndarray,
    record: Any,
    xy_stride: int,
    low_hu: float,
    high_hu: float,
    min_area_px: int,
    max_area_px: int,
) -> list[Component]:
    height, width = hu.shape
    mask = (hu >= low_hu) & (hu <= high_hu)
    mask[: round(height * 0.15), :] = False
    mask[round(height * 0.85) :, :] = False
    mask[:, : round(width * 0.15)] = False
    mask[:, round(width * 0.85) :] = False
    labels, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    sizes = np.bincount(labels.ravel())
    objects = ndimage.find_objects(labels)
    components: list[Component] = []
    for label_id in range(1, count + 1):
        area = int(sizes[label_id]) if label_id < len(sizes) else 0
        if area < min_area_px or area > max_area_px:
            continue
        region = objects[label_id - 1]
        if region is None:
            continue
        local_y, local_x = np.where(labels[region] == label_id)
        if len(local_x) == 0:
            continue
        y0, x0 = region[0].start, region[1].start
        components.append(
            Component(
                x=float(local_x.mean() + x0),
                y=float(local_y.mean() + y0),
                area_px=area,
                mean_hu=float(hu[region][labels[region] == label_id].mean()),
                diameter_mm=diameter_mm(area, record, xy_stride),
            )
        )
    return components


def size_score(component: Component) -> float:
    return math.exp(-abs(math.log(max(component.area_px, 1) / 80.0)) / 1.8)


def pair_candidates(components: list[Component], shape: tuple[int, int]) -> list[PairCandidate]:
    height, width = shape
    center_x = width / 2.0
    left = [item for item in components if item.x < center_x - 6]
    right = [item for item in components if item.x > center_x + 6]
    pairs: list[PairCandidate] = []
    for left_item in left:
        for right_item in right:
            separation = right_item.x - left_item.x
            mean_y = (left_item.y + right_item.y) / 2.0
            if separation < 14 or separation > width * 0.55:
                continue
            if abs(left_item.y - right_item.y) > height * 0.18:
                continue
            if not height * 0.25 <= mean_y <= height * 0.80:
                continue
            symmetry = math.exp(-abs((left_item.x + right_item.x) / 2.0 - center_x) / 24.0)
            separation_score = math.exp(-abs(separation - width * 0.22) / (width * 0.22))
            y_score = math.exp(-abs(mean_y - height * 0.56) / (height * 0.24))
            parallel_score = math.exp(-abs(left_item.y - right_item.y) / 22.0)
            signal_score = min(1.0, (left_item.mean_hu + right_item.mean_hu) / 1200.0)
            area_score = (size_score(left_item) + size_score(right_item)) / 2.0
            score = (
                0.25 * symmetry
                + 0.17 * separation_score
                + 0.16 * y_score
                + 0.16 * parallel_score
                + 0.14 * signal_score
                + 0.12 * area_score
            )
            pairs.append(PairCandidate(left_item, right_item, float(score)))
    return sorted(pairs, key=lambda item: item.base_score, reverse=True)[:20]


def continuity_score(previous: PairCandidate | None, current: PairCandidate) -> float:
    if previous is None:
        return 0.5
    left_distance = math.hypot(current.left.x - previous.left.x, current.left.y - previous.left.y)
    right_distance = math.hypot(current.right.x - previous.right.x, current.right.y - previous.right.y)
    return math.exp(-((left_distance + right_distance) / 2.0) / 24.0)


def select_curve(
    candidates_per_slice: list[list[PairCandidate]],
    minimum_score: float,
) -> list[PairCandidate | None]:
    selected: list[PairCandidate | None] = []
    previous: PairCandidate | None = None
    for candidates in candidates_per_slice:
        if not candidates:
            selected.append(None)
            continue
        scored = [
            (candidate, 0.78 * candidate.base_score + 0.22 * continuity_score(previous, candidate))
            for candidate in candidates
        ]
        candidate, score = max(scored, key=lambda item: item[1])
        if score < minimum_score:
            selected.append(None)
            continue
        selected.append(candidate)
        previous = candidate
    return selected


def longest_run(values: list[PairCandidate | None]) -> tuple[int, int] | None:
    best: tuple[int, int] | None = None
    start: int | None = None
    for index, value in enumerate(values + [None]):
        if value is not None and start is None:
            start = index
        if value is None and start is not None:
            current = (start, index - 1)
            if best is None or current[1] - current[0] > best[1] - best[0]:
                best = current
            start = None
    return best


def point_row(
    index: int,
    record: Any,
    pair: PairCandidate,
    geometry: dict[str, Any],
    z_step: float,
    xy_stride: int,
    left_distance: float,
    right_distance: float,
) -> dict[str, Any]:
    left_patient = voxel_to_patient((index, round(pair.left.y), round(pair.left.x)), geometry, z_step, xy_stride)
    right_patient = voxel_to_patient((index, round(pair.right.y), round(pair.right.x)), geometry, z_step, xy_stride)
    return {
        "slice_index": index,
        "sop_instance_uid": record.sop_instance_uid,
        "file_name": Path(record.path).name,
        "position_mm": record.position_mm,
        "pair_score": round(pair.base_score, 6),
        "image_left_x_downsampled_px": round(pair.left.x, 4),
        "image_left_y_downsampled_px": round(pair.left.y, 4),
        "image_left_x_original_px": round(pair.left.x * xy_stride, 4),
        "image_left_y_original_px": round(pair.left.y * xy_stride, 4),
        "image_left_x_mm": round(float(left_patient[0]), 4),
        "image_left_y_mm": round(float(left_patient[1]), 4),
        "image_left_z_mm": round(float(left_patient[2]), 4),
        "image_left_area_px": pair.left.area_px,
        "image_left_diameter_mm": round(pair.left.diameter_mm, 4) if pair.left.diameter_mm else None,
        "image_left_mean_hu": round(pair.left.mean_hu, 4),
        "image_left_distance_along_curve_mm": round(left_distance, 4),
        "image_right_x_downsampled_px": round(pair.right.x, 4),
        "image_right_y_downsampled_px": round(pair.right.y, 4),
        "image_right_x_original_px": round(pair.right.x * xy_stride, 4),
        "image_right_y_original_px": round(pair.right.y * xy_stride, 4),
        "image_right_x_mm": round(float(right_patient[0]), 4),
        "image_right_y_mm": round(float(right_patient[1]), 4),
        "image_right_z_mm": round(float(right_patient[2]), 4),
        "image_right_area_px": pair.right.area_px,
        "image_right_diameter_mm": round(pair.right.diameter_mm, 4) if pair.right.diameter_mm else None,
        "image_right_mean_hu": round(pair.right.mean_hu, 4),
        "image_right_distance_along_curve_mm": round(right_distance, 4),
    }


def curve_summary(rows: list[dict[str, Any]], side: str) -> dict[str, Any]:
    key = f"{side}_diameter_mm"
    values = np.asarray([float(row[key]) for row in rows if row.get(key) not in (None, "")], dtype=np.float64)
    summary: dict[str, Any] = {
        "sample_count": int(len(values)),
        "min_diameter_mm": None,
        "reference_diameter_mm": None,
        "relative_diameter_drop_proxy_percent": None,
        "min_slice_index": None,
        "min_position_mm": None,
        "local_minima": [],
    }
    if len(values) < 7:
        return summary
    smoothed = ndimage.median_filter(values, size=7, mode="nearest")
    peaks, properties = find_peaks(-smoothed, distance=8, prominence=0.1)
    minima = sorted(peaks.tolist(), key=lambda index: float(smoothed[index]))[:5]
    reference = float(np.percentile(smoothed, 75))
    minimum_index = int(np.argmin(smoothed))
    minimum = float(smoothed[minimum_index])
    summary.update(
        {
            "min_diameter_mm": round(minimum, 4),
            "reference_diameter_mm": round(reference, 4),
            "relative_diameter_drop_proxy_percent": round(max(0.0, (1.0 - minimum / reference) * 100.0), 2)
            if reference > 0
            else None,
            "min_slice_index": int(rows[minimum_index]["slice_index"]),
            "min_position_mm": rows[minimum_index]["position_mm"],
            "local_minima": [
                {
                    "curve_row_index": int(index),
                    "slice_index": int(rows[index]["slice_index"]),
                    "position_mm": rows[index]["position_mm"],
                    "diameter_mm": round(float(smoothed[index]), 4),
                }
                for index in minima
            ],
        }
    )
    return summary


def save_contact_sheet(
    records: list[Any], rows_by_index: dict[int, dict[str, Any]], indices: list[int], path: Path
) -> None:
    cell_size = 320
    footer = 28
    sheet = Image.new("RGB", (cell_size * 3, (cell_size + footer) * 3), "black")
    label_draw = ImageDraw.Draw(sheet)
    for cell, index in enumerate(indices[:9]):
        image = Image.fromarray(window_image(read_hu(Path(records[index].path))), mode="L")
        image = image.resize((cell_size, cell_size), Image.Resampling.BILINEAR).convert("RGB")
        draw = ImageDraw.Draw(image)
        row = rows_by_index[index]
        for x_key, y_key, color, label in (
            ("image_left_x_original_px", "image_left_y_original_px", "red", "image-left"),
            ("image_right_x_original_px", "image_right_y_original_px", "cyan", "image-right"),
        ):
            x = float(row[x_key]) * cell_size / 512.0
            y = float(row[y_key]) * cell_size / 512.0
            radius = 7
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=2)
            draw.text((x + radius + 2, y - radius), label, fill=color)
        x_offset = (cell % 3) * cell_size
        y_offset = (cell // 3) * (cell_size + footer)
        sheet.paste(image, (x_offset, y_offset))
        label_draw.text(
            (x_offset + 4, y_offset + cell_size + 5),
            f"slice {index + 1}/{len(records)} z={records[index].position_mm}mm",
            fill="white",
        )
    sheet.save(path)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = list(rows[0].keys()) if rows else ["slice_index"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    all_records, counters = read_series_records(Path(args.cab_dir), args.series_uid)
    records = [
        record
        for record in all_records
        if args.focus_position_min_mm is None
        or args.focus_position_min_mm <= record.position_mm <= args.focus_position_max_mm
    ]
    if not records:
        raise SystemExit("No ordered slices found in the focus window")
    geometry = load_geometry(Path(records[0].path))
    positions = [record.position_mm for record in records if record.position_mm is not None]
    z_step = float(np.median(np.abs(np.diff(positions)))) if len(positions) > 1 else 1.0
    previous: PairCandidate | None = None
    candidates_per_slice: list[list[PairCandidate]] = []
    read_failures = 0
    for index, record in enumerate(records):
        try:
            hu = read_hu(Path(record.path))
            if args.xy_stride > 1:
                hu = hu[:: args.xy_stride, :: args.xy_stride]
            components = slice_components(
                hu,
                record,
                args.xy_stride,
                args.low_hu,
                args.high_hu,
                args.min_area_px,
                args.max_area_px,
            )
            candidates_per_slice.append(pair_candidates(components, hu.shape))
        except Exception:
            read_failures += 1
            candidates_per_slice.append([])
        if index % 100 == 0 or index == len(records) - 1:
            print(f"scanned {index + 1}/{len(records)} slices", flush=True)

    selected = select_curve(candidates_per_slice, args.minimum_pair_score)
    run_range = longest_run(selected)
    rows: list[dict[str, Any]] = []
    if run_range is not None:
        left_distance = 0.0
        right_distance = 0.0
        previous_left: np.ndarray | None = None
        previous_right: np.ndarray | None = None
        for index in range(run_range[0], run_range[1] + 1):
            pair = selected[index]
            if pair is None:
                continue
            left = voxel_to_patient((index, round(pair.left.y), round(pair.left.x)), geometry, z_step, args.xy_stride)
            right = voxel_to_patient((index, round(pair.right.y), round(pair.right.x)), geometry, z_step, args.xy_stride)
            if previous_left is not None:
                left_distance += float(np.linalg.norm(left - previous_left))
            if previous_right is not None:
                right_distance += float(np.linalg.norm(right - previous_right))
            rows.append(point_row(index, records[index], pair, geometry, z_step, args.xy_stride, left_distance, right_distance))
            previous_left, previous_right = left, right

    rows_by_index = {int(row["slice_index"]): row for row in rows}
    summary = {
        "image_left": curve_summary(rows, "image_left"),
        "image_right": curve_summary(rows, "image_right"),
    }
    review_reasons: dict[int, set[str]] = {}
    for side, side_summary in summary.items():
        minimum_index = side_summary.get("min_slice_index")
        if minimum_index is None:
            continue
        for offset in (-10, -5, 0, 5, 10):
            review_index = int(minimum_index) + offset
            if review_index in rows_by_index:
                review_reasons.setdefault(review_index, set()).add(
                    f"{side}_candidate_minimum_neighborhood"
                )
    review_queue_rows = []
    for index in sorted(review_reasons):
        row = dict(rows_by_index[index])
        row["review_reason"] = "|".join(sorted(review_reasons[index]))
        review_queue_rows.append(row)
    review_queue_path = out_dir / "review_queue.csv"
    write_csv(review_queue_path, review_queue_rows)
    contact_indices: list[int] = []
    if rows:
        candidates = [int(rows[0]["slice_index"]), int(rows[-1]["slice_index"])]
        for side in ("image_left", "image_right"):
            minimum_index = summary[side]["min_slice_index"]
            if minimum_index is not None:
                candidates.append(int(minimum_index))
        candidates.extend(np.linspace(int(rows[0]["slice_index"]), int(rows[-1]["slice_index"]), 9, dtype=int).tolist())
        contact_indices = list(dict.fromkeys(candidates))[:9]
    contact_path = out_dir / "candidate_pair_curve_contact_sheet.png"
    if contact_indices:
        save_contact_sheet(records, rows_by_index, contact_indices, contact_path)

    curve_path = out_dir / "candidate_pair_curve.csv"
    write_csv(curve_path, rows)
    evaluation = {
        "version": VERSION,
        "overall_status": "candidate_curve_ready_for_review" if len(rows) >= 20 else "candidate_curve_insufficient",
        "checks": [
            {
                "name": "exact_series_match",
                "status": "PASS" if len(records) else "FAIL",
                "detail": f"{len(records)} ordered focus slices from the requested SeriesInstanceUID",
            },
            {
                "name": "patient_coordinate_mapping",
                "status": "PASS" if rows and all(row["image_left_z_mm"] is not None for row in rows) else "FAIL",
                "detail": "Each candidate point has patient-space x/y/z coordinates",
            },
            {
                "name": "continuous_pair_curve",
                "status": "PASS" if len(rows) >= 20 else "FAIL",
                "detail": f"primary contiguous run has {len(rows)} paired samples",
            },
            {
                "name": "stenosis_localization",
                "status": "NOT_EVALUABLE",
                "detail": "A local minimum is reported as a candidate only; no validated lumen or expert label exists",
            },
            {
                "name": "anatomical_side_mapping",
                "status": "NOT_EVALUABLE",
                "detail": "image-left/image-right have not been mapped to patient-left/patient-right",
            },
        ],
        "source": {
            "cab_dir": str(args.cab_dir),
            "dicom_files_seen": counters["dicom_files_seen"],
            "series_slices": len(all_records),
            "focus_slices": len(records),
            "pixel_read_failures": read_failures,
        },
        "focus_window_mm": [args.focus_position_min_mm, args.focus_position_max_mm],
        "parameters": {
            "xy_stride": args.xy_stride,
            "hu_range": [args.low_hu, args.high_hu],
            "component_area_px": [args.min_area_px, args.max_area_px],
            "minimum_pair_score": args.minimum_pair_score,
        },
        "curve_run": {"start_slice": run_range[0], "end_slice": run_range[1]} if run_range else None,
        "sides": summary,
        "artifacts": {
            "curve_csv": str(curve_path),
            "review_queue_csv": str(review_queue_path),
            "contact_sheet": str(contact_path) if contact_indices else None,
        },
        "warnings": [
            "The curves are image-axis candidates, not confirmed carotid centerlines.",
            "Equivalent diameters are based on 2D thresholded component area.",
            "Candidate local minima must be confirmed on a 3D lumen segmentation before being called stenosis locations.",
        ],
    }
    result_path = out_dir / "candidate_pair_curve_result.json"
    result_path.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(evaluation, ensure_ascii=False, indent=2))
    return evaluation


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--focus-position-min-mm", type=float, required=True)
    parser.add_argument("--focus-position-max-mm", type=float, required=True)
    parser.add_argument("--xy-stride", type=int, default=2)
    parser.add_argument("--low-hu", type=float, default=350.0)
    parser.add_argument("--high-hu", type=float, default=1400.0)
    parser.add_argument("--min-area-px", type=int, default=8)
    parser.add_argument("--max-area-px", type=int, default=500)
    parser.add_argument("--minimum-pair-score", type=float, default=0.48)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.xy_stride <= 0:
        raise SystemExit("--xy-stride must be positive")
    run(args)


if __name__ == "__main__":
    main()
