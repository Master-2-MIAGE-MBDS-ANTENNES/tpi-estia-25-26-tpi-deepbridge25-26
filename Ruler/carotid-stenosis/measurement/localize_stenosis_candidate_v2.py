"""Rank and render candidate stenosis locations from a geometry candidate tree.

This version does not create a new anatomical segmentation. It combines the
candidate diameter profile, local persistence, threshold stability, and source
provenance to produce a review target. Every location remains a candidate until
an expert-reviewed lumen mask and anatomical landmarks are available.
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


VERSION = "stenosis_candidate_localization_v2"


def as_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def smooth_numeric_profile(values: list[float | None]) -> tuple[np.ndarray, np.ndarray]:
    values_array = np.asarray(
        [value if value is not None else np.nan for value in values],
        dtype=np.float64,
    )
    valid = np.isfinite(values_array)
    if not valid.any():
        return values_array, valid
    filled = values_array.copy()
    indices = np.arange(len(values_array))
    filled[~valid] = np.interp(indices[~valid], indices[valid], values_array[valid])
    size = min(5, len(filled))
    smoothed = ndimage.median_filter(filled, size=size, mode="nearest")
    return smoothed, valid


def smooth_profile(points: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    values = [as_float(point.get("diameter_proxy_mm")) for point in points]
    return smooth_numeric_profile(values)


def threshold_position_stability(
    branch: dict[str, Any],
    edge_margin_points: int,
    max_position_spread_mm: float,
) -> dict[str, Any]:
    points = branch.get("points", [])
    threshold_keys = sorted(
        {
            key
            for point in points
            for key in point.get("threshold_measurements", {})
        }
    )
    minima: dict[str, dict[str, Any]] = {}
    for threshold_key in threshold_keys:
        values = [
            as_float(point.get("threshold_measurements", {}).get(threshold_key, {}).get("diameter_mm"))
            for point in points
        ]
        profile, valid = smooth_numeric_profile(values)
        valid_indices = [
            index
            for index in range(edge_margin_points, max(edge_margin_points, len(points) - edge_margin_points))
            if valid[index]
        ]
        if not valid_indices:
            continue
        minimum_index = min(valid_indices, key=lambda index: float(profile[index]))
        position_mm = as_float(points[minimum_index].get("position_mm"))
        if position_mm is None:
            continue
        minima[threshold_key] = {
            "sequence_index": points[minimum_index].get("sequence_index"),
            "slice_index": points[minimum_index].get("slice_index"),
            "position_mm": round(position_mm, 6),
            "diameter_mm": round(float(profile[minimum_index]), 6),
        }
    positions = [item["position_mm"] for item in minima.values()]
    spread = max(positions) - min(positions) if positions else None
    status = (
        "CANDIDATE_STABLE"
        if len(positions) >= 3 and spread is not None and spread <= max_position_spread_mm
        else "UNSTABLE"
    )
    return {
        "status": status,
        "minimum_count": len(positions),
        "minimum_positions": minima,
        "position_spread_mm": round(spread, 6) if spread is not None else None,
        "max_position_spread_mm": max_position_spread_mm,
    }
def local_minima(profile: np.ndarray, edge_margin: int) -> list[int]:
    if len(profile) <= edge_margin * 2 + 2:
        return []
    candidates: list[int] = []
    for index in range(edge_margin, len(profile) - edge_margin):
        left = profile[index - 1]
        current = profile[index]
        right = profile[index + 1]
        if current <= left and current <= right:
            candidates.append(index)
    return sorted(candidates, key=lambda index: float(profile[index]))


def candidate_record(
    branch: dict[str, Any],
    index: int,
    profile: np.ndarray,
    args: argparse.Namespace,
    position_stability: dict[str, Any],
) -> dict[str, Any]:
    points = branch["points"]
    point = points[index]
    valid_diameters = profile[np.isfinite(profile)]
    baseline = float(np.percentile(valid_diameters, args.reference_percentile))
    minimum = float(profile[index])
    drop_percent = max(0.0, (1.0 - minimum / baseline) * 100.0) if baseline > 0 else 0.0
    start = max(args.edge_margin_points, index - args.persistence_radius_points)
    stop = min(len(points), index + args.persistence_radius_points + 1)
    local = profile[start:stop]
    persistence_threshold = baseline * (1.0 - args.minimum_drop_percent / 100.0)
    persistence_fraction = float(np.mean(local <= persistence_threshold)) if len(local) else 0.0
    spread = as_float(point.get("diameter_threshold_spread_mm"))
    stability_score = 1.0 - min(spread / args.max_diameter_spread_mm, 1.0) if spread is not None else 0.0
    position_spread = as_float(position_stability.get("position_spread_mm"))
    position_stability_score = (
        1.0 - min(position_spread / args.max_minimum_position_spread_mm, 1.0)
        if position_spread is not None
        else 0.0
    )
    drop_score = min(drop_percent / max(args.minimum_drop_percent * 2.0, 1.0), 1.0)
    continuity_score = min(1.0, args.max_adjacent_step_mm / max(branch.get("max_adjacent_step_mm") or math.inf, 1e-6))
    score = (
        0.30 * drop_score
        + 0.20 * persistence_fraction
        + 0.20 * stability_score
        + 0.20 * position_stability_score
        + 0.10 * continuity_score
    )
    if (
        drop_percent >= args.minimum_drop_percent
        and persistence_fraction >= args.minimum_persistence_fraction
        and spread is not None
        and spread <= args.max_diameter_spread_mm
        and position_stability.get("status") == "CANDIDATE_STABLE"
        and branch["point_count"] >= args.minimum_branch_points
    ):
        status = "CANDIDATE_STABLE"
    else:
        status = "CANDIDATE_WEAK"
    coordinates = point["patient_coordinates_mm"]
    return {
        "rank": None,
        "branch_id": branch["id"],
        "point_id": point["id"],
        "sequence_index": point["sequence_index"],
        "slice_index": point["slice_index"],
        "position_mm": point["position_mm"],
        "file_name": point["file_name"],
        "sop_instance_uid": point["sop_instance_uid"],
        "image_x_px": point["image_coordinates_px"]["x"],
        "image_y_px": point["image_coordinates_px"]["y"],
        "patient_x_mm": coordinates["x"],
        "patient_y_mm": coordinates["y"],
        "patient_z_mm": coordinates["z"],
        "diameter_proxy_mm": round(minimum, 6),
        "reference_diameter_proxy_mm": round(baseline, 6),
        "relative_drop_proxy_percent": round(drop_percent, 4),
        "diameter_threshold_spread_mm": spread,
        "threshold_minimum_count": position_stability.get("minimum_count"),
        "threshold_minimum_position_spread_mm": position_spread,
        "threshold_minimum_positions": position_stability.get("minimum_positions", {}),
        "persistence_fraction": round(persistence_fraction, 4),
        "candidate_score": round(score, 4),
        "status": status,
        "medical_status": "not_medical_annotation",
        "reason": "Profile evidence only; anatomy and lumen boundary are not validated.",
    }


def render_review_sheet(
    branch: dict[str, Any],
    candidate: dict[str, Any],
    records_by_name: dict[str, Any],
    output_path: Path,
    radius: int,
) -> None:
    points = branch["points"]
    target_index = int(candidate["sequence_index"])
    selected = points[max(0, target_index - radius) : min(len(points), target_index + radius + 1)]
    tile_size = 512
    canvas = Image.new("RGB", (tile_size * 3, tile_size * 3), "black")
    draw_canvas = ImageDraw.Draw(canvas)
    for tile_index in range(9):
        if tile_index < len(selected):
            point = selected[tile_index]
            record = records_by_name.get(point["file_name"])
            if record is not None:
                image = Image.fromarray(window_image(read_hu(Path(record.path)), -100.0, 700.0), mode="L").convert("RGB")
                draw = ImageDraw.Draw(image)
                x = int(round(point["image_coordinates_px"]["x"]))
                y = int(round(point["image_coordinates_px"]["y"]))
                color = (255, 55, 55) if point["id"] == candidate["point_id"] else (255, 210, 40)
                draw.ellipse((x - 8, y - 8, x + 8, y + 8), outline=color, width=3)
                draw.line((x - 18, y, x + 18, y), fill=color, width=2)
                draw.line((x, y - 18, x, y + 18), fill=color, width=2)
                draw.rectangle((6, 6, 300, 42), fill=(0, 0, 0))
                draw.text(
                    (12, 14),
                    f"slice {point['slice_index']} z={point['position_mm']}mm",
                    fill=color,
                )
                left = tile_index % 3 * tile_size
                top = tile_index // 3 * tile_size
                canvas.paste(image, (left, top))
        else:
            left = tile_index % 3 * tile_size
            top = tile_index // 3 * tile_size
            draw_canvas.rectangle((left, top, left + tile_size, top + tile_size), fill=(15, 15, 15))
    footer = ImageDraw.Draw(canvas)
    footer.rectangle((0, tile_size * 3 - 38, tile_size * 3, tile_size * 3), fill=(0, 0, 0))
    footer.text(
        (10, tile_size * 3 - 28),
        f"CANDIDATE {candidate['branch_id']} slice={candidate['slice_index']} score={candidate['candidate_score']}",
        fill=(255, 55, 55),
    )
    canvas.save(output_path)


def markdown_report(result: dict[str, Any]) -> str:
    lines = [
        "# Candidate review v2 review",
        "",
        f"- reviewstatus:`{result['status']}`",
        f"- reviewstatus:`{result['medical_annotation_status']}`",
        f"- manualreview:`{result['review_ready']}`",
        f"- review:`{result['formal_stenosis_location_ready']}`",
        "",
        "## review",
        "",
        "Candidate review itemslocaldiameterreview,reviewslicereview,reviewlocationand SOP UID,reviewgeneratedreviewslicereview.cannotpointsiscarotid arteryreview,reviewinputiscandidate reviewlineandreviewcomponent,notconfirmreviewlumenreview.",
        "",
        "## candidatelocation",
        "",
        "| review | status | slice | location mm | diameterreview mm | review | review |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in result["ranked_candidates"]:
        lines.append(
            f"| {item['branch_id']} | {item['status']} | {item['slice_index']} | {item['position_mm']} | {item['diameter_proxy_mm']} | {item['relative_drop_proxy_percent']}% | {item['candidate_score']} |"
        )
    lines.extend(
        [
            "",
            "## review",
            "",
            "- `CANDIDATE_STABLE` reviewdiameterreview,localandreview.",
            "- `formal_stenosis_location_ready` confirm lumen mask,reviewSide,carotid arterybifurcationandreferencereview `true`.",
            "- iscandidatelocation,notreview,reviewnotresult.",
            "",
            "## review",
            "",
        ]
    )
    for item in result["ranked_candidates"]:
        if item.get("review_image"):
            lines.append(f"- `{item['branch_id']}`:`{item['review_image']}`")
    lines.extend(
        [
            "",
            "## Cross-threshold position stability",
            "",
            "| Branch | Minimum count | Position spread mm |",
            "| --- | ---: | ---: |",
        ]
    )
    seen_branches: set[str] = set()
    for item in result["ranked_candidates"]:
        branch_id = item["branch_id"]
        if branch_id in seen_branches:
            continue
        seen_branches.add(branch_id)
        lines.append(
            f"| {branch_id} | {item.get('threshold_minimum_count')} | {item.get('threshold_minimum_position_spread_mm')} |"
        )
    return "\n".join(lines)


def write_csv(path: Path, candidates: list[dict[str, Any]]) -> None:
    fields = [
        "rank",
        "branch_id",
        "point_id",
        "slice_index",
        "position_mm",
        "file_name",
        "sop_instance_uid",
        "patient_x_mm",
        "patient_y_mm",
        "patient_z_mm",
        "diameter_proxy_mm",
        "reference_diameter_proxy_mm",
        "relative_drop_proxy_percent",
        "diameter_threshold_spread_mm",
        "threshold_minimum_count",
        "threshold_minimum_position_spread_mm",
        "threshold_minimum_positions",
        "persistence_fraction",
        "candidate_score",
        "status",
        "medical_status",
        "review_image",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in candidates:
            writer.writerow({field: item.get(field) for field in fields})


def run(args: argparse.Namespace) -> dict[str, Any]:
    tree = read_json(args.tree_json)
    records, counters = read_series_records(args.cab_dir, args.series_uid)
    records_by_name = {Path(record.path).name: record for record in records}
    branches = tree.get("topology", {}).get("branches", [])
    ranked: list[dict[str, Any]] = []
    for branch in branches:
        profile, valid = smooth_profile(branch.get("points", []))
        if not valid.any():
            continue
        position_stability = threshold_position_stability(
            branch,
            args.edge_margin_points,
            args.max_minimum_position_spread_mm,
        )
        minima = local_minima(profile, args.edge_margin_points)
        if not minima:
            minima = [int(np.nanargmin(profile))]
        for index in minima[: args.max_candidates_per_branch]:
            candidate = candidate_record(branch, index, profile, args, position_stability)
            if candidate["file_name"] not in records_by_name:
                candidate["status"] = "SOURCE_BINDING_FAILED"
                continue
            ranked.append(candidate)
    ranked.sort(key=lambda item: (-item["candidate_score"], item["diameter_proxy_mm"]))
    for rank, item in enumerate(ranked, 1):
        item["rank"] = rank

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for item in ranked:
        image_name = f"{item['rank']:02d}_{item['branch_id']}_candidate_review.png"
        image_path = args.output_dir / image_name
        branch = next(branch for branch in branches if branch["id"] == item["branch_id"])
        render_review_sheet(branch, item, records_by_name, image_path, args.review_radius_points)
        item["review_image"] = str(image_path)

    stable = [item for item in ranked if item["status"] == "CANDIDATE_STABLE"]
    checks = [
        {
            "name": "source_binding",
            "status": "PASS" if ranked and all(item["file_name"] in records_by_name for item in ranked) else "FAIL",
            "detail": f"{len(records)} slices matched the requested SeriesInstanceUID; ranked points retain source files.",
        },
        {
            "name": "candidate_location_generation",
            "status": "PASS" if ranked else "WARN",
            "detail": "At least one interior profile minimum is exported with slice and spatial provenance." if ranked else "No interior minimum could be generated.",
        },
        {
            "name": "stable_candidate_gate",
            "status": "PASS" if stable else "WARN",
            "detail": "A stable candidate requires drop, persistence, diameter spread, cross-threshold minimum-position spread, and branch-length gates.",
        },
        {
            "name": "anatomical_identity",
            "status": "NOT_EVALUABLE",
            "detail": "No expert landmark confirms the selected structure as a carotid segment.",
        },
        {
            "name": "formal_stenosis_location",
            "status": "NOT_EVALUABLE",
            "detail": "No expert lumen mask, side label, bifurcation, or reference segment is available.",
        },
    ]
    result = {
        "version": VERSION,
        "status": "candidate_location_ready_for_review" if ranked else "candidate_location_unavailable",
        "medical_annotation_status": "not_medical_annotation",
        "review_ready": bool(ranked),
        "formal_stenosis_location_ready": False,
        "source": {
            "cab_dir": str(args.cab_dir),
            "series_uid": args.series_uid,
            "tree_json": str(args.tree_json),
            "dicom_files_seen": counters["dicom_files_seen"],
        },
        "parameters": {
            "reference_percentile": args.reference_percentile,
            "minimum_drop_percent": args.minimum_drop_percent,
            "minimum_persistence_fraction": args.minimum_persistence_fraction,
            "persistence_radius_points": args.persistence_radius_points,
            "max_diameter_spread_mm": args.max_diameter_spread_mm,
            "max_minimum_position_spread_mm": args.max_minimum_position_spread_mm,
            "minimum_branch_points": args.minimum_branch_points,
        },
        "ranked_candidates": ranked,
        "checks": checks,
        "warnings": [
            "Candidate locations are profile-based review targets, not medical annotations.",
            "The diameter is an axial equivalent-area proxy and may be contaminated by adjacent structures.",
            "Cross-threshold minimum-position spread is a stability gate, not anatomical validation.",
            "No stenosis percentage or diagnosis is produced.",
        ],
    }
    result_path = args.output_dir / "candidate_stenosis_localization_v2.json"
    csv_path = args.output_dir / "candidate_stenosis_localization_v2.csv"
    report_path = args.output_dir / "candidate_stenosis_localization_v2_evaluation.md"
    result["artifacts"] = {
        "result_json": str(result_path),
        "candidate_csv": str(csv_path),
        "evaluation_report": str(report_path),
    }
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(csv_path, ranked)
    report_path.write_text(markdown_report(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--tree-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-percentile", type=float, default=75.0)
    parser.add_argument("--minimum-drop-percent", type=float, default=20.0)
    parser.add_argument("--minimum-persistence-fraction", type=float, default=0.5)
    parser.add_argument("--persistence-radius-points", type=int, default=3)
    parser.add_argument("--max-diameter-spread-mm", type=float, default=2.0)
    parser.add_argument("--max-minimum-position-spread-mm", type=float, default=5.0)
    parser.add_argument("--minimum-branch-points", type=int, default=40)
    parser.add_argument("--edge-margin-points", type=int, default=10)
    parser.add_argument("--max-adjacent-step-mm", type=float, default=8.0)
    parser.add_argument("--max-candidates-per-branch", type=int, default=3)
    parser.add_argument("--review-radius-points", type=int, default=4)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.reference_percentile <= 0 or args.reference_percentile >= 100:
        raise SystemExit("reference percentile must be between 0 and 100")
    if args.minimum_drop_percent <= 0 or not 0 < args.minimum_persistence_fraction <= 1:
        raise SystemExit("invalid candidate gate parameters")
    if args.persistence_radius_points < 1 or args.max_candidates_per_branch < 1 or args.review_radius_points < 1:
        raise SystemExit("point counts must be positive")
    run(args)


if __name__ == "__main__":
    main()
