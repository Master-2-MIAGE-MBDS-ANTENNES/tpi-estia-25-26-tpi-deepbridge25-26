"""Measure orthogonal diameter candidates along seeded 3D centerlines.

This is the next engineering gate after the seeded candidate centerline. It
uses local threshold masks, not expert lumen annotations, so every result is
still a review candidate and never a clinical stenosis measurement.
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
from scipy.ndimage import map_coordinates

from build_seeded_centerline_v4 import read_rows, run_side
from carotid_geometry_prototype import read_series_records
from carotid_tree_prototype import load_geometry


VERSION = "orthogonal_centerline_candidate_v5"
THRESHOLD_CONFIGS = (
    (250.0, 800.0),
    (300.0, 900.0),
    (350.0, 1000.0),
)


def as_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def config_key(low_hu: float, high_hu: float) -> str:
    return f"hu_{int(low_hu)}_{int(high_hu)}"


def normalize(vector: np.ndarray) -> np.ndarray | None:
    length = float(np.linalg.norm(vector))
    if length <= 1e-8:
        return None
    return vector / length


def orthogonal_basis(
    tangent: np.ndarray,
    geometry: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray] | None:
    tangent = normalize(tangent)
    if tangent is None:
        return None
    normal = np.asarray(geometry["normal_direction"], dtype=np.float64)
    first = normalize(np.cross(tangent, normal))
    if first is None:
        first = normalize(np.cross(tangent, np.asarray(geometry["row_direction"], dtype=np.float64)))
    if first is None:
        return None
    second = normalize(np.cross(tangent, first))
    if second is None:
        return None
    return first, second


def patient_to_mask_coordinates(
    patient_points: np.ndarray,
    geometry: dict[str, Any],
    positions: np.ndarray,
    first_position_mm: float,
    crop_origin_xy_px: tuple[float, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    origin = np.asarray(geometry["origin_patient_mm"], dtype=np.float64)
    normal = np.asarray(geometry["normal_direction"], dtype=np.float64)
    row_direction = np.asarray(geometry["row_direction"], dtype=np.float64)
    column_direction = np.asarray(geometry["column_direction"], dtype=np.float64)
    # DICOM position_mm is an absolute projection on the slice normal.
    scalar_positions = patient_points @ normal
    in_range = (scalar_positions >= positions[0]) & (scalar_positions <= positions[-1])
    slice_indices = np.interp(scalar_positions, positions, np.arange(len(positions), dtype=np.float64))
    slice_origins = origin + (scalar_positions - first_position_mm)[:, None] * normal
    in_plane = patient_points - slice_origins
    row_px = in_plane @ column_direction / float(geometry["pixel_spacing_row_mm"])
    col_px = in_plane @ row_direction / float(geometry["pixel_spacing_col_mm"])
    col_px = col_px - float(crop_origin_xy_px[0])
    row_px = row_px - float(crop_origin_xy_px[1])
    return slice_indices, row_px, col_px, in_range


def sample_orthogonal_component(
    mask_volume: np.ndarray,
    center_patient: np.ndarray,
    tangent: np.ndarray,
    geometry: dict[str, Any],
    positions: np.ndarray,
    first_position_mm: float,
    crop_origin_xy_px: tuple[float, float],
    radius_mm: float,
    sample_step_mm: float,
) -> dict[str, Any]:
    basis = orthogonal_basis(tangent, geometry)
    if basis is None:
        return {"status": "invalid_tangent"}
    first_axis, second_axis = basis
    axis = np.arange(-radius_mm, radius_mm + sample_step_mm * 0.5, sample_step_mm, dtype=np.float64)
    grid_u, grid_v = np.meshgrid(axis, axis, indexing="xy")
    circle = grid_u * grid_u + grid_v * grid_v <= radius_mm * radius_mm
    patient_points = (
        center_patient[None, None, :]
        + grid_u[:, :, None] * first_axis[None, None, :]
        + grid_v[:, :, None] * second_axis[None, None, :]
    ).reshape(-1, 3)
    slice_indices, row_px, col_px, in_range = patient_to_mask_coordinates(
        patient_points,
        geometry,
        positions,
        first_position_mm,
        crop_origin_xy_px,
    )
    coords = np.vstack((slice_indices, row_px, col_px))
    sampled = map_coordinates(
        mask_volume.astype(np.uint8),
        coords,
        order=0,
        mode="constant",
        cval=0,
    ).reshape(circle.shape) > 0
    sampled &= in_range.reshape(circle.shape)
    sampled &= circle
    labels, count = ndimage.label(sampled, structure=np.ones((3, 3), dtype=np.uint8))
    center_index = len(axis) // 2
    label_id = int(labels[center_index, center_index])
    if not label_id:
        ys, xs = np.where(labels > 0)
        if len(xs):
            distances = grid_u[ys, xs] ** 2 + grid_v[ys, xs] ** 2
            nearest = int(np.argmin(distances))
            if float(distances[nearest]) <= 9.0:
                label_id = int(labels[ys[nearest], xs[nearest]])
    if not label_id:
        return {
            "status": "component_not_found",
            "sampled_voxels": int(sampled.sum()),
        }
    component = labels == label_id
    area_mm2 = float(component.sum()) * sample_step_mm * sample_step_mm
    diameter_mm = 2.0 * math.sqrt(area_mm2 / math.pi)
    return {
        "status": "orthogonal_candidate_component",
        "area_mm2": round(area_mm2, 6),
        "diameter_mm": round(diameter_mm, 6),
        "sampled_voxels": int(component.sum()),
        "component_count": int(count),
        "radius_mm": radius_mm,
        "sample_step_mm": sample_step_mm,
    }


def smooth_values(values: list[float | None]) -> tuple[np.ndarray, np.ndarray]:
    array = np.asarray(
        [value if value is not None else np.nan for value in values],
        dtype=np.float64,
    )
    valid = np.isfinite(array)
    if not valid.any():
        return array, valid
    filled = array.copy()
    indices = np.arange(len(array))
    filled[~valid] = np.interp(indices[~valid], indices[valid], array[valid])
    return ndimage.median_filter(filled, size=min(5, len(filled)), mode="nearest"), valid


def centerline_measurements(
    centerline: list[dict[str, Any]],
    curve_index_by_file: dict[str, int],
    mask_volume: np.ndarray,
    summary: dict[str, Any],
    geometry: dict[str, Any],
    positions: np.ndarray,
    first_position_mm: float,
    radius_mm: float,
    sample_step_mm: float,
) -> list[dict[str, Any]]:
    if not centerline:
        return []
    points = [
        np.asarray(
            [
                as_float(item.get("patient_x_mm")),
                as_float(item.get("patient_y_mm")),
                as_float(item.get("patient_z_mm")),
            ],
            dtype=np.float64,
        )
        for item in centerline
    ]
    crop_origin = tuple(float(value) for value in summary["crop_origin_xy_px"])
    output: list[dict[str, Any]] = []
    for index, item in enumerate(centerline):
        previous = points[max(0, index - 2)]
        following = points[min(len(points) - 1, index + 2)]
        tangent = following - previous
        measurement = sample_orthogonal_component(
            mask_volume,
            points[index],
            tangent,
            geometry,
            positions,
            first_position_mm,
            crop_origin,
            radius_mm,
            sample_step_mm,
        )
        row = dict(item)
        row["centerline_index"] = index
        row["curve_index"] = curve_index_by_file.get(str(item.get("file_name")))
        row["tangent_x"] = round(float(normalize(tangent)[0]), 6) if normalize(tangent) is not None else None
        row["tangent_y"] = round(float(normalize(tangent)[1]), 6) if normalize(tangent) is not None else None
        row["tangent_z"] = round(float(normalize(tangent)[2]), 6) if normalize(tangent) is not None else None
        row.update(measurement)
        output.append(row)
    return output


def profile_summary(
    measurements: list[dict[str, Any]],
    edge_margin_points: int,
    minimum_drop_percent: float,
    persistence_radius_points: int,
) -> dict[str, Any]:
    values = [as_float(item.get("diameter_mm")) for item in measurements]
    profile, valid = smooth_values(values)
    valid_count = int(valid.sum())
    result: dict[str, Any] = {
        "status": "INSUFFICIENT_PROFILE",
        "point_count": len(measurements),
        "valid_count": valid_count,
        "coverage_percent": round(valid_count / len(measurements) * 100.0, 2) if measurements else 0.0,
        "minimum": None,
    }
    if valid_count < 10 or len(measurements) <= edge_margin_points * 2:
        return result
    interior = [
        index
        for index in range(edge_margin_points, len(measurements) - edge_margin_points)
        if valid[index]
    ]
    if not interior:
        return result
    minimum_index = min(interior, key=lambda index: float(profile[index]))
    valid_profile = profile[valid]
    reference = float(np.percentile(valid_profile, 75.0))
    minimum = float(profile[minimum_index])
    drop = max(0.0, (1.0 - minimum / reference) * 100.0) if reference > 0 else 0.0
    start = max(edge_margin_points, minimum_index - persistence_radius_points)
    stop = min(len(measurements), minimum_index + persistence_radius_points + 1)
    local = profile[start:stop]
    persistence_threshold = reference * (1.0 - minimum_drop_percent / 100.0)
    persistence = float(np.mean(local <= persistence_threshold)) if len(local) else 0.0
    point = measurements[minimum_index]
    result.update(
        {
            "status": "INTERIOR_CANDIDATE_MINIMUM",
            "minimum": {
                "centerline_index": point.get("centerline_index"),
                "curve_index": point.get("curve_index"),
                "slice_index": point.get("slice_index"),
                "position_mm": as_float(point.get("position_mm")),
                "file_name": point.get("file_name"),
                "sop_instance_uid": point.get("sop_instance_uid"),
                "patient_x_mm": as_float(point.get("patient_x_mm")),
                "patient_y_mm": as_float(point.get("patient_y_mm")),
                "patient_z_mm": as_float(point.get("patient_z_mm")),
                "diameter_mm": round(minimum, 6),
                "reference_diameter_mm": round(reference, 6),
                "relative_drop_proxy_percent": round(drop, 4),
                "persistence_fraction": round(persistence, 4),
            },
        }
    )
    return result


def stability_summary(summaries: dict[str, dict[str, Any]], max_spread_mm: float) -> dict[str, Any]:
    minima = {
        key: value["minimum"]
        for key, value in summaries.items()
        if value.get("minimum") is not None and value["minimum"].get("position_mm") is not None
    }
    positions = [float(item["position_mm"]) for item in minima.values()]
    spread = max(positions) - min(positions) if positions else None
    return {
        "status": "CANDIDATE_STABLE" if len(positions) >= 3 and spread is not None and spread <= max_spread_mm else "UNSTABLE",
        "minimum_count": len(positions),
        "minimum_positions_mm": {key: item["position_mm"] for key, item in minima.items()},
        "position_spread_mm": round(spread, 6) if spread is not None else None,
        "max_position_spread_mm": max_spread_mm,
    }


def candidate_from_profiles(
    side: str,
    summaries: dict[str, dict[str, Any]],
    stability: dict[str, Any],
    primary_key: str,
    primary_measurements: list[dict[str, Any]],
    max_spread_mm: float,
) -> dict[str, Any] | None:
    primary = summaries.get(primary_key, {}).get("minimum")
    if primary is None:
        return None
    stable_positions = [float(value) for value in stability["minimum_positions_mm"].values()]
    consensus_position = float(np.median(stable_positions)) if stable_positions else float(primary["position_mm"])
    candidates = [
        item
        for item in primary_measurements
        if as_float(item.get("position_mm")) is not None
    ]
    consensus_point = min(candidates, key=lambda item: abs(float(item["position_mm"]) - consensus_position)) if candidates else primary
    drop = float(primary.get("relative_drop_proxy_percent") or 0.0)
    persistence = float(primary.get("persistence_fraction") or 0.0)
    stability_score = (
        1.0 - min(float(stability["position_spread_mm"]) / max_spread_mm, 1.0)
        if stability.get("position_spread_mm") is not None
        else 0.0
    )
    score = 0.45 * min(drop / 50.0, 1.0) + 0.25 * persistence + 0.30 * stability_score
    return {
        "side": side,
        "status": stability["status"],
        "consensus_position_mm": round(consensus_position, 6),
        "consensus_distance_from_primary_minimum_mm": round(abs(consensus_position - float(primary["position_mm"])), 6),
        "slice_index": consensus_point.get("slice_index"),
        "file_name": consensus_point.get("file_name"),
        "sop_instance_uid": consensus_point.get("sop_instance_uid"),
        "patient_x_mm": as_float(consensus_point.get("patient_x_mm")),
        "patient_y_mm": as_float(consensus_point.get("patient_y_mm")),
        "patient_z_mm": as_float(consensus_point.get("patient_z_mm")),
        "orthogonal_diameter_mm": primary.get("diameter_mm"),
        "reference_orthogonal_diameter_mm": primary.get("reference_diameter_mm"),
        "relative_drop_proxy_percent": primary.get("relative_drop_proxy_percent"),
        "persistence_fraction": primary.get("persistence_fraction"),
        "threshold_minimum_count": stability.get("minimum_count"),
        "threshold_minimum_position_spread_mm": stability.get("position_spread_mm"),
        "threshold_minimum_positions_mm": stability.get("minimum_positions_mm"),
        "candidate_score": round(score, 4),
        "medical_status": "not_medical_annotation",
        "reason": "Orthogonal profile from threshold candidate masks; anatomy and lumen boundary are not validated.",
    }


def render_review_sheet(
    candidate: dict[str, Any],
    measurements: list[dict[str, Any]],
    records_by_name: dict[str, Any],
    output_path: Path,
    radius_points: int,
) -> None:
    target_position = float(candidate["consensus_position_mm"])
    ordered = sorted(
        [item for item in measurements if item.get("file_name") in records_by_name],
        key=lambda item: abs(float(item["position_mm"]) - target_position),
    )
    selected = sorted(ordered[: radius_points * 2 + 1], key=lambda item: float(item["position_mm"]))
    tile_size = 512
    canvas = Image.new("RGB", (tile_size * 3, tile_size * 3), "black")
    for tile_index, point in enumerate(selected[:9]):
        record = records_by_name[point["file_name"]]
        from carotid_geometry_prototype import read_hu, window_image

        image = Image.fromarray(window_image(read_hu(Path(record.path)), -100.0, 700.0), mode="L").convert("RGB")
        draw = ImageDraw.Draw(image)
        x = int(round(float(point.get("x_px") or 0)))
        y = int(round(float(point.get("y_px") or 0)))
        color = (255, 55, 55) if abs(float(point["position_mm"]) - target_position) < 0.01 else (255, 210, 40)
        draw.ellipse((x - 8, y - 8, x + 8, y + 8), outline=color, width=3)
        draw.line((x - 18, y, x + 18, y), fill=color, width=2)
        draw.line((x, y - 18, x, y + 18), fill=color, width=2)
        draw.rectangle((6, 6, 330, 42), fill=(0, 0, 0))
        draw.text((12, 14), f"slice {point['slice_index']} z={point['position_mm']}mm", fill=color)
        left = tile_index % 3 * tile_size
        top = tile_index // 3 * tile_size
        canvas.paste(image, (left, top))
    footer = ImageDraw.Draw(canvas)
    footer.rectangle((0, tile_size * 3 - 38, tile_size * 3, tile_size * 3), fill=(0, 0, 0))
    footer.text(
        (10, tile_size * 3 - 28),
        f"{candidate['side']} consensus_z={candidate['consensus_position_mm']}mm",
        fill=(255, 55, 55),
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "side",
        "threshold_config",
        "centerline_index",
        "curve_index",
        "slice_index",
        "position_mm",
        "file_name",
        "sop_instance_uid",
        "patient_x_mm",
        "patient_y_mm",
        "patient_z_mm",
        "diameter_mm",
        "area_mm2",
        "status",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field) for field in fieldnames})


def run(args: argparse.Namespace) -> dict[str, Any]:
    curve_rows = read_rows(args.curve_csv)
    records, counters = read_series_records(args.cab_dir, args.series_uid)
    records_by_name = {Path(record.path).name: record for record in records}
    missing = [row.get("file_name") for row in curve_rows if row.get("file_name") not in records_by_name]
    if not curve_rows:
        raise SystemExit("Candidate curve CSV is empty")
    if missing:
        raise SystemExit(f"Candidate curve contains files outside the requested series: {missing[:3]}")
    for row in curve_rows:
        for side in ("image_left", "image_right"):
            source_x = f"{side}_x_original_px"
            source_y = f"{side}_y_original_px"
            if source_x not in row:
                row[source_x] = row.get(f"{side}_seed_x_px", "")
            if source_y not in row:
                row[source_y] = row.get(f"{side}_seed_y_px", "")
    positions = np.asarray([float(row["position_mm"]) for row in curve_rows], dtype=np.float64)
    if len(positions) < 20 or not np.all(np.diff(positions) > 0):
        raise SystemExit("Candidate curve must contain at least 20 strictly ordered slices")
    curve_index_by_file = {row["file_name"]: index for index, row in enumerate(curve_rows)}
    geometry = load_geometry(Path(records_by_name[curve_rows[0]["file_name"]].path))
    first_position = float(curve_rows[0]["position_mm"])
    all_measurements: list[dict[str, Any]] = []
    side_results: dict[str, Any] = {}
    for side in ("image_left", "image_right"):
        config_measurements: dict[str, list[dict[str, Any]]] = {}
        config_summaries: dict[str, dict[str, Any]] = {}
        for low_hu, high_hu in THRESHOLD_CONFIGS:
            key = config_key(low_hu, high_hu)
            summary, mask, centerline = run_side(
                curve_rows,
                records_by_name,
                side,
                low_hu,
                high_hu,
                args.roi_radius_px,
                args.min_area_px,
                args.max_area_px,
            )
            measurements = centerline_measurements(
                centerline,
                curve_index_by_file,
                mask,
                summary,
                geometry,
                positions,
                first_position,
                args.radius_mm,
                args.sample_step_mm,
            )
            for item in measurements:
                item["side"] = side
                item["threshold_config"] = key
            config_measurements[key] = measurements
            config_summaries[key] = profile_summary(
                measurements,
                args.edge_margin_points,
                args.minimum_drop_percent,
                args.persistence_radius_points,
            )
            all_measurements.extend(measurements)
        stability = stability_summary(config_summaries, args.max_position_spread_mm)
        primary_key = config_key(*THRESHOLD_CONFIGS[0])
        candidate = candidate_from_profiles(
            side,
            config_summaries,
            stability,
            primary_key,
            config_measurements[primary_key],
            args.max_position_spread_mm,
        )
        side_results[side] = {
            "threshold_profiles": config_summaries,
            "stability": stability,
            "candidate": candidate,
        }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "orthogonal_centerline_measurements_v5.csv"
    json_path = args.output_dir / "orthogonal_centerline_candidate_v5_result.json"
    write_csv(csv_path, all_measurements)
    review_images: dict[str, str] = {}
    for side, result in side_results.items():
        candidate = result.get("candidate")
        if candidate is None:
            continue
        primary_key = config_key(*THRESHOLD_CONFIGS[0])
        image_path = args.output_dir / f"{side}_orthogonal_candidate_review_v5.png"
        render_review_sheet(candidate, [item for item in all_measurements if item.get("side") == side and item.get("threshold_config") == primary_key], records_by_name, image_path, args.review_radius_points)
        review_images[side] = str(image_path)
        candidate["review_image"] = str(image_path)

    stable_count = sum(
        result.get("candidate", {}).get("status") == "CANDIDATE_STABLE"
        for result in side_results.values()
        if result.get("candidate") is not None
    )
    final_measurements: dict[str, dict[str, Any]] = {}
    for side, side_result in side_results.items():
        candidate = side_result.get("candidate") or {}
        final_measurements[side] = {
            "status": "NOT_EVALUABLE",
            "method": "NASCET_like",
            "stenosis_percent": None,
            "candidate_proxy_percent": candidate.get("relative_drop_proxy_percent"),
            "minimum_lumen_diameter_mm": None,
            "reference_diameter_mm": None,
            "candidate_minimum_location": {
                "slice_index": candidate.get("slice_index"),
                "position_mm": candidate.get("consensus_position_mm"),
                "file_name": candidate.get("file_name"),
                "sop_instance_uid": candidate.get("sop_instance_uid"),
            },
            "formula": "(1 - minimum_lumen_diameter_mm / reference_diameter_mm) * 100",
            "missing_evidence": [
                "expert_confirmed_carotid_anatomy",
                "validated_lumen_boundary",
                "validated_normal_reference_segment",
            ],
        }
    pipeline_stages = [
        {
            "stage": "R0_series_binding",
            "status": "PASS",
            "outputs": ["source.series_uid", "source.candidate_curve_csv", "source.sop_instance_uids"],
        },
        {
            "stage": "R1_candidate_mask",
            "status": "CANDIDATE_ONLY",
            "outputs": ["sides.*.threshold_profiles"],
            "note": "HU threshold components are candidates, not validated lumen masks.",
        },
        {
            "stage": "R2_candidate_centerline",
            "status": "CANDIDATE_ONLY",
            "outputs": ["source.candidate_curve_csv", "sides.*.candidate"],
            "note": "The current runner consumes an ordered candidate curve; anatomy is not confirmed.",
        },
        {
            "stage": "R3_orthogonal_profile",
            "status": "PASS" if side_results else "NOT_EVALUABLE",
            "outputs": ["artifacts.measurements_csv", "artifacts.review_images"],
        },
        {
            "stage": "R4_candidate_minimum",
            "status": "CANDIDATE_ONLY" if side_results else "NOT_EVALUABLE",
            "outputs": ["sides.*.candidate", "final_measurement.candidate_proxy_percent_by_side"],
        },
        {
            "stage": "R5_reference_segment",
            "status": "NOT_EVALUABLE",
            "outputs": ["final_measurement.reference_diameter_mm"],
            "note": "A percentile of a candidate profile is retained only as a proxy and is not the clinical reference segment.",
        },
        {
            "stage": "R6_formal_stenosis",
            "status": "NOT_EVALUABLE",
            "outputs": ["final_measurement.stenosis_percent"],
            "note": "The final field is present but remains null until R5 evidence is validated.",
        },
    ]
    result = {
        "version": VERSION,
        "status": "orthogonal_candidate_ready_for_review" if side_results else "orthogonal_candidate_unavailable",
        "medical_annotation_status": "not_medical_annotation",
        "formal_stenosis_location_ready": False,
        "final_measurement_status": "NOT_EVALUABLE",
        "pipeline_stages": pipeline_stages,
        "source": {
            "cab_dir": str(args.cab_dir),
            "series_uid": args.series_uid,
            "candidate_curve_csv": str(args.curve_csv),
            "dicom_files_seen": counters["dicom_files_seen"],
            "candidate_slices": len(curve_rows),
        },
        "parameters": {
            "threshold_configs_hu": [list(config) for config in THRESHOLD_CONFIGS],
            "roi_radius_px": args.roi_radius_px,
            "component_area_px": [args.min_area_px, args.max_area_px],
            "orthogonal_radius_mm": args.radius_mm,
            "orthogonal_sample_step_mm": args.sample_step_mm,
            "max_position_spread_mm": args.max_position_spread_mm,
        },
        "sides": side_results,
        "final_measurement": {
            "status": "NOT_EVALUABLE",
            "method": "NASCET_like",
            "stenosis_percent_by_side": {
                side: item["stenosis_percent"] for side, item in final_measurements.items()
            },
            "candidate_proxy_percent_by_side": {
                side: item["candidate_proxy_percent"] for side, item in final_measurements.items()
            },
            "by_side": final_measurements,
            "formula": "(1 - minimum_lumen_diameter_mm / reference_diameter_mm) * 100",
            "note": "The formal percentage field is part of the MVP output contract but is null until anatomy, lumen, and reference evidence are validated.",
        },
        "checks": [
            {
                "name": "exact_series_and_source_binding",
                "status": "PASS",
                "detail": f"all {len(curve_rows)} candidate curve slices belong to the requested SeriesInstanceUID",
            },
            {
                "name": "orthogonal_profile_generation",
                "status": "PASS" if any(item["threshold_profiles"] for item in side_results.values()) else "WARN",
                "detail": "Candidate diameters are sampled on planes orthogonal to the local candidate tangent.",
            },
            {
                "name": "cross_threshold_location_stability",
                "status": "CANDIDATE" if stable_count else "UNSTABLE",
                "detail": "At least three threshold profiles must place their interior minima within the configured physical spread.",
            },
            {
                "name": "anatomical_identity",
                "status": "NOT_EVALUABLE",
                "detail": "No expert landmark confirms the candidate as common carotid, ICA, or ECA.",
            },
            {
                "name": "formal_diameter_and_stenosis",
                "status": "NOT_EVALUABLE",
                "detail": "The mask is threshold-derived and no validated lumen mask or reference segment exists.",
            },
            {
                "name": "formal_stenosis_percentage_output_contract",
                "status": "PASS",
                "detail": "The final stenosis percentage field is present and explicitly null when formal evidence is unavailable.",
            },
        ],
        "warnings": [
            "Orthogonal sampling improves geometric measurement but does not validate the vessel identity.",
            "The candidate mask may include bone, adjacent vessels, or other enhanced structures.",
            "The formal stenosis percentage is present in the output schema but remains null; the candidate proxy percentage is not a diagnosis.",
        ],
        "artifacts": {
            "measurements_csv": str(csv_path),
            "review_images": review_images,
        },
    }
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    result["artifacts"]["result_json"] = str(json_path)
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
    parser.add_argument("--radius-mm", type=float, default=12.0)
    parser.add_argument("--sample-step-mm", type=float, default=0.5)
    parser.add_argument("--edge-margin-points", type=int, default=10)
    parser.add_argument("--minimum-drop-percent", type=float, default=20.0)
    parser.add_argument("--persistence-radius-points", type=int, default=3)
    parser.add_argument("--max-position-spread-mm", type=float, default=5.0)
    parser.add_argument("--review-radius-points", type=int, default=4)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.roi_radius_px <= 0 or args.min_area_px <= 0 or args.max_area_px < args.min_area_px:
        raise SystemExit("Invalid ROI or component area parameters")
    if args.radius_mm <= 0 or args.sample_step_mm <= 0 or args.sample_step_mm > args.radius_mm:
        raise SystemExit("Invalid orthogonal sampling parameters")
    if args.edge_margin_points < 1 or args.persistence_radius_points < 1 or args.review_radius_points < 1:
        raise SystemExit("Point margins must be positive")
    run(args)


if __name__ == "__main__":
    main()
