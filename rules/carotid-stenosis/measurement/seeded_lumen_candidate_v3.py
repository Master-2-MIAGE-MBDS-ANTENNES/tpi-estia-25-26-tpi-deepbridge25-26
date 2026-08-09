"""Extract local lumen-like components around a candidate curve.

The curve supplies a seed, not a label. This version measures local connected
components under several HU thresholds and rejects minima at the curve edges.
It is intended to expose parameter stability before any formal measurement.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from carotid_geometry_prototype import read_hu, read_series_records, window_image


VERSION = "seeded_lumen_candidate_v3"
THRESHOLD_CONFIGS = ((200.0, 700.0), (250.0, 800.0), (300.0, 900.0), (350.0, 1000.0), (400.0, 1200.0))


def finite(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def config_key(low: float, high: float) -> str:
    return f"hu_{int(low)}_{int(high)}"


def nearest_label(labels: np.ndarray, mask: np.ndarray, center_y: int, center_x: int) -> int:
    center_label = int(labels[center_y, center_x])
    if center_label:
        return center_label
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return 0
    distances = (xs - center_x) ** 2 + (ys - center_y) ** 2
    nearest = int(np.argmin(distances))
    return int(labels[ys[nearest], xs[nearest]]) if distances[nearest] <= 36 else 0


def extract_component(
    hu: np.ndarray,
    center_x: float,
    center_y: float,
    pixel_spacing_row_mm: float,
    pixel_spacing_col_mm: float,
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
    label_id = nearest_label(labels, mask, min(max(y - y0, 0), labels.shape[0] - 1), min(max(x - x0, 0), labels.shape[1] - 1))
    if not label_id:
        return {"status": "not_detected", "area_px": None, "diameter_mm": None}
    component = labels == label_id
    area_px = int(component.sum())
    if area_px < min_area_px or area_px > max_area_px:
        return {
            "status": "area_rejected",
            "area_px": area_px,
            "diameter_mm": None,
        }
    local_y, local_x = np.where(component)
    area_mm2 = area_px * pixel_spacing_row_mm * pixel_spacing_col_mm
    return {
        "status": "candidate_component",
        "area_px": area_px,
        "diameter_mm": 2.0 * math.sqrt(area_mm2 / math.pi),
        "center_x_px": float(local_x.mean() + x0),
        "center_y_px": float(local_y.mean() + y0),
        "mean_hu": float(patch[component].mean()),
        "component_bbox": [
            int(local_x.min() + x0),
            int(local_y.min() + y0),
            int(local_x.max() + x0),
            int(local_y.max() + y0),
        ],
    }


def summarize(values: list[dict[str, Any]], rows: list[dict[str, str]], edge_margin: int) -> dict[str, Any]:
    diameters = np.asarray(
        [finite(value.get("diameter_mm")) or np.nan for value in values],
        dtype=np.float64,
    )
    valid = np.isfinite(diameters)
    result: dict[str, Any] = {
        "coverage_percent": round(float(valid.mean() * 100.0), 2) if len(valid) else 0.0,
        "valid_count": int(valid.sum()),
        "minimum": None,
        "edge_margin_points": edge_margin,
        "status": "insufficient_candidate_components",
    }
    if valid.sum() < 10:
        return result
    indices = np.arange(len(diameters))
    filled = diameters.copy()
    filled[~valid] = np.interp(indices[~valid], indices[valid], diameters[valid])
    smoothed = ndimage.median_filter(filled, size=5, mode="nearest")
    search = indices[(indices >= edge_margin) & (indices < len(indices) - edge_margin) & valid]
    if len(search) == 0:
        return result
    minimum_index = int(search[np.argmin(smoothed[search])])
    reference = float(np.percentile(smoothed[indices[valid]], 75))
    minimum = float(smoothed[minimum_index])
    result.update(
        {
            "status": "interior_candidate_minimum",
            "minimum": {
                "row_index": minimum_index,
                "slice_index": int(rows[minimum_index]["slice_index"]),
                "position_mm": finite(rows[minimum_index].get("position_mm")),
                "diameter_mm": round(minimum, 4),
                "reference_diameter_mm": round(reference, 4),
                "relative_drop_proxy_percent": round(max(0.0, (1 - minimum / reference) * 100), 2)
                if reference > 0
                else None,
            },
        }
    )
    return result


def evaluate_stability(config_summaries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    minima = [
        summary["minimum"]
        for summary in config_summaries.values()
        if summary.get("minimum") is not None
    ]
    positions = [float(item["position_mm"]) for item in minima if item.get("position_mm") is not None]
    if len(positions) < 3:
        return {"status": "NOT_EVALUABLE", "minimum_count": len(positions), "position_spread_mm": None}
    spread = max(positions) - min(positions)
    return {
        "status": "CANDIDATE_STABLE" if spread <= 5.0 else "UNSTABLE",
        "minimum_count": len(positions),
        "positions_mm": positions,
        "position_spread_mm": round(spread, 4),
        "rule": "candidate stable only when at least 3 interior minima are within 5 mm",
    }


def write_measurements(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = list(rows[0].keys()) if rows else ["slice_index"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def render_contact_sheet(
    records_by_name: dict[str, Any],
    rows: list[dict[str, str]],
    measurements: dict[str, list[dict[str, Any]]],
    config: str,
    output: Path,
) -> None:
    indices = np.linspace(0, len(rows) - 1, min(9, len(rows)), dtype=int).tolist()
    cell = 320
    footer = 30
    sheet = Image.new("RGB", (cell * 3, (cell + footer) * 3), "black")
    footer_draw = ImageDraw.Draw(sheet)
    for position, index in enumerate(indices):
        row = rows[index]
        image = Image.fromarray(
            window_image(read_hu(Path(records_by_name[row["file_name"]].path))),
            mode="L",
        )
        image = image.resize((cell, cell), Image.Resampling.BILINEAR).convert("RGB")
        draw = ImageDraw.Draw(image)
        for side, color in (("image_left", "red"), ("image_right", "cyan")):
            value = measurements[config][index * 2 + (0 if side == "image_left" else 1)]
            if value.get("center_x_px") is None:
                continue
            x = float(value["center_x_px"]) * cell / 512
            y = float(value["center_y_px"]) * cell / 512
            draw.ellipse((x - 8, y - 8, x + 8, y + 8), outline=color, width=3)
            bbox = value.get("component_bbox")
            if bbox:
                draw.rectangle(tuple(float(v) * cell / 512 for v in bbox), outline=color, width=1)
        x_offset = (position % 3) * cell
        y_offset = (position // 3) * (cell + footer)
        sheet.paste(image, (x_offset, y_offset))
        footer_draw.text(
            (x_offset + 4, y_offset + cell + 5),
            f"slice {row['slice_index']} z={row['position_mm']}mm {config}",
            fill="white",
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output)


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.curve_csv)
    records, counters = read_series_records(args.cab_dir, args.series_uid)
    records_by_name = {Path(record.path).name: record for record in records}
    if not rows:
        raise SystemExit("Candidate curve CSV is empty")
    if any(row.get("file_name") not in records_by_name for row in rows):
        raise SystemExit("Candidate curve contains a file outside the requested SeriesInstanceUID")
    first_record = records_by_name[rows[0]["file_name"]]
    spacing_row = float(first_record.pixel_spacing_row_mm or 0)
    spacing_col = float(first_record.pixel_spacing_col_mm or 0)
    if spacing_row <= 0 or spacing_col <= 0:
        raise SystemExit("Pixel spacing is required for physical diameter output")

    measurements: dict[str, list[dict[str, Any]]] = {config_key(*config): [] for config in THRESHOLD_CONFIGS}
    csv_rows: list[dict[str, Any]] = []
    for row_index, row in enumerate(rows):
        hu = read_hu(Path(records_by_name[row["file_name"]].path))
        base = {
            "slice_index": row["slice_index"],
            "position_mm": row["position_mm"],
            "file_name": row["file_name"],
            "sop_instance_uid": row.get("sop_instance_uid"),
        }
        for side in ("image_left", "image_right"):
            base[f"{side}_seed_x_px"] = row[f"{side}_x_original_px"]
            base[f"{side}_seed_y_px"] = row[f"{side}_y_original_px"]
        for low_hu, high_hu in THRESHOLD_CONFIGS:
            key = config_key(low_hu, high_hu)
            for side in ("image_left", "image_right"):
                value = extract_component(
                    hu,
                    float(row[f"{side}_x_original_px"]),
                    float(row[f"{side}_y_original_px"]),
                    spacing_row,
                    spacing_col,
                    low_hu,
                    high_hu,
                    args.roi_radius_px,
                    args.min_area_px,
                    args.max_area_px,
                )
                measurements[key].append(value)
                base[f"{key}_{side}_status"] = value["status"]
                base[f"{key}_{side}_area_px"] = value.get("area_px")
                base[f"{key}_{side}_diameter_mm"] = value.get("diameter_mm")
        csv_rows.append(base)
        if row_index % 25 == 0 or row_index == len(rows) - 1:
            print(f"processed {row_index + 1}/{len(rows)} candidate slices", flush=True)

    summaries = {
        side: {
            config: summarize(
                [values[index * 2 + (0 if side == "image_left" else 1)] for index in range(len(rows))],
                rows,
                args.edge_margin_points,
            )
            for config, values in measurements.items()
        }
        for side in ("image_left", "image_right")
    }
    stability = {side: evaluate_stability(configs) for side, configs in summaries.items()}
    chosen_config = config_key(*THRESHOLD_CONFIGS[1])
    review_indices: dict[int, set[str]] = {}
    for side, config_summaries in summaries.items():
        for config, summary in config_summaries.items():
            minimum = summary.get("minimum")
            if minimum is None:
                continue
            center = int(minimum["row_index"])
            for offset in (-10, -5, 0, 5, 10):
                index = center + offset
                if 0 <= index < len(rows):
                    review_indices.setdefault(index, set()).add(f"{side}:{config}")
    review_rows = []
    for index in sorted(review_indices):
        row = dict(csv_rows[index])
        row["review_reason"] = "|".join(sorted(review_indices[index]))
        review_rows.append(row)
    result = {
        "version": VERSION,
        "status": "seeded_candidate_ready_for_review",
        "medical_annotation_status": "not_medical_annotation",
        "clinical_measurement_ready": False,
        "source": {
            "cab_dir": str(args.cab_dir),
            "series_uid": args.series_uid,
            "candidate_curve_csv": str(args.curve_csv),
            "dicom_files_seen": counters["dicom_files_seen"],
            "series_slices": len(records),
            "candidate_slices": len(rows),
        },
        "parameters": {
            "threshold_configs_hu": [list(config) for config in THRESHOLD_CONFIGS],
            "roi_radius_px": args.roi_radius_px,
            "component_area_px": [args.min_area_px, args.max_area_px],
            "edge_margin_points": args.edge_margin_points,
            "pixel_spacing_mm": [spacing_row, spacing_col],
        },
        "sides": summaries,
        "stability": stability,
        "checks": [
            {
                "name": "exact_series_and_file_binding",
                "status": "PASS",
                "detail": f"all {len(rows)} candidate rows belong to the requested SeriesInstanceUID",
            },
            {
                "name": "local_component_coverage",
                "status": "PASS" if all(summaries[side][chosen_config]["coverage_percent"] >= 80 for side in summaries) else "WARN",
                "detail": f"selected review configuration {chosen_config} coverage is reported per side",
            },
            {
                "name": "interior_minimum_stability",
                "status": "CANDIDATE" if any(item["status"] == "CANDIDATE_STABLE" for item in stability.values()) else "UNSTABLE",
                "detail": "parameter stability is a review signal, not a medical validation",
            },
            {
                "name": "validated_lumen_mask",
                "status": "NOT_EVALUABLE",
                "detail": "local threshold components are not expert-reviewed lumen masks",
            },
            {
                "name": "formal_stenosis_location",
                "status": "NOT_EVALUABLE",
                "detail": "anatomical identity, reference segment, and centerline cross-sections are missing",
            },
        ],
        "warnings": [
            "The seed curve is a heuristic image-axis candidate.",
            "An interior minimum is not a confirmed stenosis location.",
            "The result cannot establish patient anatomical side or replace expert review.",
        ],
        "artifacts": {},
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "seeded_lumen_candidate_v3.csv"
    review_path = args.output_dir / "seeded_lumen_candidate_v3_review_queue.csv"
    json_path = args.output_dir / "seeded_lumen_candidate_v3_result.json"
    contact_path = args.output_dir / f"seeded_lumen_candidate_v3_{chosen_config}_contact_sheet.png"
    write_measurements(csv_path, csv_rows)
    write_measurements(review_path, review_rows)
    render_contact_sheet(records_by_name, rows, measurements, chosen_config, contact_path)
    result["artifacts"] = {
        "measurements_csv": str(csv_path),
        "review_queue_csv": str(review_path),
        "contact_sheet": str(contact_path),
    }
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--curve-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--roi-radius-px", type=int, default=18)
    parser.add_argument("--min-area-px", type=int, default=20)
    parser.add_argument("--max-area-px", type=int, default=700)
    parser.add_argument("--edge-margin-points", type=int, default=10)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.roi_radius_px <= 0 or args.min_area_px <= 0 or args.max_area_px < args.min_area_px:
        raise SystemExit("Invalid ROI or component area parameters")
    run(args)


if __name__ == "__main__":
    main()
