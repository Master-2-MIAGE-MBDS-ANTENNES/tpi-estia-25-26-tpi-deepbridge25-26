"""Run the 3D-first carotid-tree MVP.

This route starts with the complete target DICOM series. It reconstructs a
patient-space volume, searches the ordered volume for automatically linked
vascular candidates, creates a 3D candidate mask, extracts a centerline from
that mask, and measures orthogonal candidate profiles. The automatic anchor
and mask are engineering review inputs; they do not establish an anatomical
carotid label or a clinical stenosis result.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from skimage.morphology import skeletonize

MEASUREMENT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(MEASUREMENT_ROOT))

from carotid_geometry_prototype import (  # noqa: E402
    SliceRecord,
    read_hu,
    read_series_records,
    window_image,
)


VERSION = "target_mvp_v2"
STAGE_STATUS = "CANDIDATE_REVIEW_ONLY"
NOT_EVALUABLE = "NOT_EVALUABLE"


def parse_float_list(value: Any) -> list[float] | None:
    if value is None:
        return None
    try:
        return [float(item) for item in value]
    except (TypeError, ValueError):
        return None


def load_geometry(record_path: Path) -> dict[str, Any]:
    import pydicom

    ds = pydicom.dcmread(
        str(record_path),
        stop_before_pixels=True,
        specific_tags=["ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing"],
    )
    position = parse_float_list(getattr(ds, "ImagePositionPatient", None)) or [0.0, 0.0, 0.0]
    orientation = parse_float_list(getattr(ds, "ImageOrientationPatient", None)) or [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    spacing = parse_float_list(getattr(ds, "PixelSpacing", None)) or [1.0, 1.0]
    row_direction = np.asarray(orientation[:3], dtype=np.float64)
    column_direction = np.asarray(orientation[3:6], dtype=np.float64)
    normal_direction = np.cross(row_direction, column_direction)
    normal_norm = np.linalg.norm(normal_direction)
    if normal_norm == 0:
        raise RuntimeError("ImageOrientationPatient does not define a valid slice normal")
    normal_direction = normal_direction / normal_norm
    return {
        "origin_patient_mm": np.asarray(position[:3], dtype=np.float64),
        "row_direction": row_direction,
        "column_direction": column_direction,
        "normal_direction": normal_direction,
        "pixel_spacing_row_mm": float(spacing[0]),
        "pixel_spacing_col_mm": float(spacing[1]),
    }


def load_seed(path: Path, records: list[SliceRecord], series_uid: str) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("series_uid") != series_uid:
        raise ValueError("The seed file does not belong to the requested SeriesInstanceUID")
    seed = payload.get("seed", payload)
    x_px = float(seed["x_px"])
    y_px = float(seed["y_px"])
    if "series_index" in seed:
        series_index = int(seed["series_index"])
        if not 0 <= series_index < len(records):
            raise ValueError("seed.series_index is outside the ordered series")
    elif "position_mm" in seed:
        target = float(seed["position_mm"])
        series_index = min(
            range(len(records)),
            key=lambda index: abs(float(records[index].position_mm or 0.0) - target),
        )
    else:
        raise ValueError("Seed must provide series_index or position_mm")
    return {
        "series_index": series_index,
        "x_px": x_px,
        "y_px": y_px,
        "position_mm": records[series_index].position_mm,
        "seed_label": str(seed.get("seed_label", "manual_review_seed_unverified")),
        "source": str(path),
    }


def detect_auto_components(hu: np.ndarray, side: str, args: argparse.Namespace) -> list[dict[str, Any]]:
    """Find compact contrast components and retain features for 3D linking."""

    if hu.ndim != 2:
        return []
    height, width = hu.shape
    binary = (hu >= args.low_hu) & (hu <= args.high_hu)
    binary[: round(height * 0.08), :] = False
    binary[round(height * 0.92) :, :] = False
    binary[:, : round(width * 0.08)] = False
    binary[:, round(width * 0.92) :] = False
    labels, count = ndimage.label(binary, structure=np.ones((3, 3), dtype=np.uint8))
    if count == 0:
        return []
    sizes = np.bincount(labels.ravel())
    objects = ndimage.find_objects(labels)
    candidates: list[dict[str, Any]] = []
    for label_id in range(1, count + 1):
        area = int(sizes[label_id])
        min_area = int(getattr(args, "auto_min_component_area", args.min_component_area))
        max_area = int(getattr(args, "auto_max_component_area", args.max_component_area))
        if area < min_area or area > max_area:
            continue
        region = objects[label_id - 1]
        if region is None:
            continue
        ys, xs = region
        box_height = ys.stop - ys.start
        box_width = xs.stop - xs.start
        if box_height > args.auto_max_component_span_px or box_width > args.auto_max_component_span_px:
            continue
        aspect_ratio = max(box_height / max(box_width, 1), box_width / max(box_height, 1))
        if aspect_ratio > args.auto_max_aspect_ratio:
            continue
        points = np.argwhere(labels == label_id)
        if len(points) == 0:
            continue
        center_y, center_x = points.mean(axis=0)
        if side == "image_left" and not width * 0.15 <= center_x < width * 0.50:
            continue
        if side == "image_right" and not width * 0.50 < center_x <= width * 0.85:
            continue
        fill_ratio = area / max(box_height * box_width, 1)
        if fill_ratio < args.auto_min_fill_ratio:
            continue
        compactness = min(1.0, fill_ratio / 0.55)
        y_centrality = math.exp(-abs(center_y - height * 0.50) / max(height * 0.30, 1.0))
        area_score = math.exp(-abs(math.log(max(area, 1) / args.auto_target_area_px)) / 1.8)
        mean_hu = float(hu[region][labels[region] == label_id].mean())
        enhancement_score = math.exp(-abs(mean_hu - args.auto_target_hu) / 450.0)
        context_radius = int(getattr(args, "auto_bone_context_px", 8))
        context_x0 = max(0, int(round(center_x)) - context_radius)
        context_x1 = min(width, int(round(center_x)) + context_radius + 1)
        context_y0 = max(0, int(round(center_y)) - context_radius)
        context_y1 = min(height, int(round(center_y)) + context_radius + 1)
        context = hu[context_y0:context_y1, context_x0:context_x1]
        bone_context_fraction = float(
            (context >= float(getattr(args, "auto_bone_hu", 1400.0))).mean()
        )
        bone_context_score = math.exp(-4.0 * bone_context_fraction)
        shape_score = compactness * math.exp(-max(0.0, aspect_ratio - 1.0) / 2.0)
        base_score = (
            0.24 * area_score
            + 0.23 * shape_score
            + 0.13 * y_centrality
            + 0.22 * enhancement_score
            + 0.18 * bone_context_score
        )
        candidates.append(
            {
                "series_index": None,
                "center_x_px": float(center_x),
                "center_y_px": float(center_y),
                "area_px": area,
                "mean_hu": mean_hu,
                "base_score": float(base_score),
                "bone_context_fraction": round(bone_context_fraction, 6),
                "bone_context_score": round(float(bone_context_score), 6),
                "shape_score": round(float(shape_score), 6),
                "box_span_px": [box_height, box_width],
                "fill_ratio": round(float(fill_ratio), 6),
                "aspect_ratio": round(float(aspect_ratio), 6),
            }
        )
    return candidates


def build_automatic_3d_track(
    candidates: list[dict[str, Any]], args: argparse.Namespace
) -> list[dict[str, Any]]:
    """Link axial candidates with bounded motion across the 3D series."""

    if not candidates:
        return []
    by_slice: dict[int, list[dict[str, Any]]] = {}
    for candidate in candidates:
        by_slice.setdefault(int(candidate["series_index"]), []).append(candidate)
    sampled_indices = sorted(by_slice)
    stride = max(1, int(args.auto_scan_stride_slices))
    max_gap = stride * max(1, int(args.auto_persistence_window_slices))
    min_track_points = max(1, int(getattr(args, "auto_min_track_points", 8)))

    for series_index in sampled_indices:
        for candidate in by_slice[series_index]:
            candidate["track_score"] = float(candidate["base_score"])
            candidate["track_length"] = 1
            candidate["track_previous"] = None
            previous_indices = [
                index for index in sampled_indices if 0 < series_index - index <= max_gap
            ]
            for previous_index in previous_indices:
                for previous in by_slice[previous_index]:
                    gap_scale = (series_index - previous_index) / stride
                    distance = math.hypot(
                        candidate["center_x_px"] - previous["center_x_px"],
                        candidate["center_y_px"] - previous["center_y_px"],
                    )
                    max_distance = args.auto_link_distance_px * max(1.0, math.sqrt(gap_scale))
                    area_ratio = max(candidate["area_px"], previous["area_px"]) / max(
                        min(candidate["area_px"], previous["area_px"]), 1
                    )
                    if distance > max_distance or area_ratio > float(getattr(args, "auto_max_area_ratio", 4.0)):
                        continue
                    transition = previous["track_score"] + candidate["base_score"] - 0.03 * max(0.0, gap_scale - 1.0)
                    if transition > candidate["track_score"]:
                        candidate["track_score"] = transition
                        candidate["track_length"] = previous["track_length"] + 1
                        candidate["track_previous"] = previous

    terminal = max(
        (candidate for group in by_slice.values() for candidate in group),
        key=lambda candidate: (
            min(1.0, candidate["track_length"] / min_track_points),
            candidate["track_score"] / max(candidate["track_length"], 1),
            candidate["track_length"],
        ),
    )
    path: list[dict[str, Any]] = []
    cursor: dict[str, Any] | None = terminal
    while cursor is not None:
        path.append(cursor)
        cursor = cursor.get("track_previous")
    path.reverse()
    mean_score = float(terminal["track_score"] / max(terminal["track_length"], 1))
    for point in path:
        point["track_mean_score"] = mean_score
        point["track_length"] = int(terminal["track_length"])
        point["track_quality"] = float(
            0.55 * min(1.0, terminal["track_length"] / min_track_points)
            + 0.45 * mean_score
        )
    return path


def auto_find_seeds(records: list[SliceRecord], args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Select an automatic 3D-track anchor without human landmarks."""

    sampled: dict[str, list[dict[str, Any]]] = {"image_left": [], "image_right": []}
    for series_index in range(0, len(records), args.auto_scan_stride_slices):
        hu = read_hu(Path(records[series_index].path))
        for side in sampled:
            for item in detect_auto_components(hu, side, args):
                item["series_index"] = series_index
                item["position_mm"] = records[series_index].position_mm
                sampled[side].append(item)

    best_by_side: dict[str, dict[str, Any]] = {}
    for side, candidates in sampled.items():
        if not candidates:
            continue
        track = build_automatic_3d_track(candidates, args)
        if not track:
            continue
        best = max(track, key=lambda item: (item["track_quality"], item["base_score"]))
        positions = [float(item["position_mm"]) for item in track if item.get("position_mm") is not None]
        best_by_side[side] = {
            "side": side,
            "series_index": int(best["series_index"]),
            "x_px": round(float(best["center_x_px"]), 4),
            "y_px": round(float(best["center_y_px"]), 4),
            "position_mm": best["position_mm"],
            "area_px": best["area_px"],
            "mean_hu": round(float(best["mean_hu"]), 4),
            "bone_context_fraction": best["bone_context_fraction"],
            "track_length_points": len(track),
            "track_span_mm": round(max(positions) - min(positions), 4) if positions else None,
            "track_mean_score": round(float(best["track_mean_score"]), 6),
            "auto_score": round(float(best["track_quality"]), 6),
            "selection_method": "automatic_3d_bounded_motion_track_with_bone_penalty",
        }
    if not best_by_side:
        raise RuntimeError("Automatic 3D candidate localization found no usable side candidates")
    selected = max(best_by_side.values(), key=lambda item: (item["auto_score"], item["track_length_points"]))
    return {
        "series_index": selected["series_index"],
        "x_px": selected["x_px"],
        "y_px": selected["y_px"],
        "position_mm": selected["position_mm"],
        "seed_label": f"auto_{selected['side']}_candidate_unverified",
        "source": "automatic_3d_bounded_motion_track",
    }, best_by_side


def build_volume(records: list[SliceRecord], xy_stride: int) -> tuple[np.ndarray, int]:
    first = read_hu(Path(records[0].path))
    if first.ndim != 2:
        raise RuntimeError("The target series contains non-2D pixel data")
    expected_shape = first.shape
    sample = first[::xy_stride, ::xy_stride]
    volume = np.empty((len(records), sample.shape[0], sample.shape[1]), dtype=np.int16)
    failures = 0
    for index, record in enumerate(records):
        try:
            hu = read_hu(Path(record.path))
            if hu.shape != expected_shape:
                raise ValueError(f"inconsistent matrix: {hu.shape} != {expected_shape}")
            volume[index] = np.clip(hu[::xy_stride, ::xy_stride], -1024, 2000).astype(np.int16)
        except Exception:
            failures += 1
            volume[index] = 0
    return volume, failures


def connected_component_near_seed(
    hu: np.ndarray,
    center_x: float,
    center_y: float,
    low_hu: float,
    high_hu: float,
    search_radius_px: int,
    min_area_px: int,
    max_area_px: int,
    force_seed: tuple[float, float] | None = None,
    bone_hu: float | None = None,
    bone_context_px: int = 0,
    max_bone_context_fraction: float = 1.0,
) -> dict[str, Any] | None:
    height, width = hu.shape
    x0 = max(0, int(math.floor(center_x - search_radius_px)))
    x1 = min(width, int(math.ceil(center_x + search_radius_px + 1)))
    y0 = max(0, int(math.floor(center_y - search_radius_px)))
    y1 = min(height, int(math.ceil(center_y + search_radius_px + 1)))
    local_mask = (hu[y0:y1, x0:x1] >= low_hu) & (hu[y0:y1, x0:x1] <= high_hu)
    labels, count = ndimage.label(local_mask, structure=np.ones((3, 3), dtype=np.uint8))
    if count == 0:
        return None
    sizes = np.bincount(labels.ravel())
    candidates: list[dict[str, Any]] = []
    for label_id in range(1, count + 1):
        area = int(sizes[label_id])
        if area < min_area_px or area > max_area_px:
            continue
        points = np.argwhere(labels == label_id)
        if len(points) == 0:
            continue
        center_y_local, center_x_local = points.mean(axis=0)
        candidate = {
            "label": label_id,
            "area_px": area,
            "center_x_px": float(center_x_local + x0),
            "center_y_px": float(center_y_local + y0),
            "mask": labels == label_id,
            "origin_xy_px": [x0, y0],
        }
        if bone_hu is not None and bone_context_px > 0:
            context_radius = int(bone_context_px)
            context_x0 = max(0, int(round(candidate["center_x_px"])) - context_radius)
            context_x1 = min(width, int(round(candidate["center_x_px"])) + context_radius + 1)
            context_y0 = max(0, int(round(candidate["center_y_px"])) - context_radius)
            context_y1 = min(height, int(round(candidate["center_y_px"])) + context_radius + 1)
            context = hu[context_y0:context_y1, context_x0:context_x1]
            candidate["bone_context_fraction"] = float((context >= bone_hu).mean())
            if candidate["bone_context_fraction"] > max_bone_context_fraction:
                continue
        if force_seed is not None:
            sx, sy = force_seed
            local_x = int(round(sx)) - x0
            local_y = int(round(sy)) - y0
            if 0 <= local_y < labels.shape[0] and 0 <= local_x < labels.shape[1] and labels[local_y, local_x] == label_id:
                candidate["seed_match"] = True
            else:
                candidate["seed_match"] = False
        else:
            candidate["seed_match"] = False
        candidates.append(candidate)
    if not candidates:
        return None
    matched = [item for item in candidates if item["seed_match"]]
    if matched:
        return max(matched, key=lambda item: item["area_px"])

    def score(item: dict[str, Any]) -> float:
        distance = math.hypot(item["center_x_px"] - center_x, item["center_y_px"] - center_y)
        area_score = math.exp(-abs(math.log(max(item["area_px"], 1) / 80.0)) / 2.0)
        return math.exp(-distance / max(search_radius_px * 0.55, 1.0)) * (0.7 + 0.3 * area_score)

    best = max(candidates, key=score)
    if math.hypot(best["center_x_px"] - center_x, best["center_y_px"] - center_y) > search_radius_px:
        return None
    return best


def place_component(mask: np.ndarray, component: dict[str, Any], z_index: int) -> None:
    x0, y0 = [int(value) for value in component["origin_xy_px"]]
    local = component["mask"]
    dst_x0 = max(0, x0)
    dst_y0 = max(0, y0)
    dst_x1 = min(mask.shape[2], x0 + local.shape[1])
    dst_y1 = min(mask.shape[1], y0 + local.shape[0])
    if dst_x1 <= dst_x0 or dst_y1 <= dst_y0:
        return
    src_x0 = dst_x0 - x0
    src_y0 = dst_y0 - y0
    mask[z_index, dst_y0:dst_y1, dst_x0:dst_x1] |= local[
        src_y0 : src_y0 + dst_y1 - dst_y0,
        src_x0 : src_x0 + dst_x1 - dst_x0,
    ]


def track_direction(
    records: list[SliceRecord],
    seed: dict[str, Any],
    direction: int,
    z_min: int,
    z_max: int,
    crop_x0: int,
    crop_y0: int,
    crop_shape: tuple[int, int],
    low_hu: float,
    high_hu: float,
    search_radius_px: int,
    min_area_px: int,
    max_area_px: int,
    bone_hu: float,
    bone_context_px: int,
    max_bone_context_fraction: float,
    mask: np.ndarray,
) -> list[dict[str, Any]]:
    current_index = int(seed["series_index"])
    current_x = float(seed["x_px"])
    current_y = float(seed["y_px"])
    rows: list[dict[str, Any]] = []
    misses = 0
    while z_min <= current_index <= z_max:
        hu = read_hu(Path(records[current_index].path))
        force_seed = (current_x, current_y) if current_index == seed["series_index"] else None
        component = connected_component_near_seed(
            hu,
            current_x,
            current_y,
            low_hu,
            high_hu,
            search_radius_px,
            min_area_px,
            max_area_px,
            force_seed,
            bone_hu,
            bone_context_px,
            max_bone_context_fraction,
        )
        if component is None:
            misses += 1
            if misses >= 4:
                break
            current_index += direction
            continue
        misses = 0
        component["origin_xy_px"][0] -= crop_x0
        component["origin_xy_px"][1] -= crop_y0
        if 0 <= current_index - z_min < mask.shape[0]:
            place_component(mask, component, current_index - z_min)
        rows.append(
            {
                "track_direction": direction,
                "series_index": current_index,
                "x_px": component["center_x_px"],
                "y_px": component["center_y_px"],
                "area_px": component["area_px"],
                "position_mm": records[current_index].position_mm,
                "file_name": Path(records[current_index].path).name,
                "sop_instance_uid": records[current_index].sop_instance_uid,
            }
        )
        current_x = component["center_x_px"]
        current_y = component["center_y_px"]
        current_index += direction
    return rows


def build_candidate_mask(
    records: list[SliceRecord],
    seed: dict[str, Any],
    geometry: dict[str, Any],
    args: argparse.Namespace,
) -> tuple[np.ndarray, list[dict[str, Any]], dict[str, Any]]:
    positions = np.asarray([float(record.position_mm or 0.0) for record in records], dtype=np.float64)
    z_step = float(np.median(np.abs(np.diff(positions))))
    half_slices = max(1, int(round(args.focus_half_length_mm / z_step)))
    z_min = max(0, seed["series_index"] - half_slices)
    z_max = min(len(records) - 1, seed["series_index"] + half_slices)
    first_hu = read_hu(Path(records[seed["series_index"]].path))
    height, width = first_hu.shape
    crop_radius = int(args.crop_radius_px)
    crop_x0 = max(0, int(round(seed["x_px"])) - crop_radius)
    crop_y0 = max(0, int(round(seed["y_px"])) - crop_radius)
    crop_x1 = min(width, int(round(seed["x_px"])) + crop_radius + 1)
    crop_y1 = min(height, int(round(seed["y_px"])) + crop_radius + 1)
    mask = np.zeros((z_max - z_min + 1, crop_y1 - crop_y0, crop_x1 - crop_x0), dtype=bool)
    tracking_min_area = args.min_component_area if args.seed_json is not None else args.auto_min_component_area
    tracking_max_area = args.max_component_area if args.seed_json is not None else args.auto_max_component_area
    forward = track_direction(
        records,
        seed,
        1,
        z_min,
        z_max,
        crop_x0,
        crop_y0,
        mask.shape[1:],
        args.low_hu,
        args.high_hu,
        args.search_radius_px,
        tracking_min_area,
        tracking_max_area,
        args.auto_bone_hu,
        args.auto_bone_context_px,
        args.max_bone_context_fraction,
        mask,
    )
    backward = track_direction(
        records,
        seed,
        -1,
        z_min,
        z_max,
        crop_x0,
        crop_y0,
        mask.shape[1:],
        args.low_hu,
        args.high_hu,
        args.search_radius_px,
        tracking_min_area,
        tracking_max_area,
        args.auto_bone_hu,
        args.auto_bone_context_px,
        args.max_bone_context_fraction,
        mask,
    )
    rows = sorted(forward + backward, key=lambda row: (row["series_index"], row["track_direction"]))
    return mask, rows, {
        "z_index_min": z_min,
        "z_index_max": z_max,
        "z_step_mm": z_step,
        "crop_xy_px": [crop_x0, crop_y0, crop_x1, crop_y1],
        "voxel_spacing_mm": [z_step, geometry["pixel_spacing_row_mm"], geometry["pixel_spacing_col_mm"]],
        "seed": seed,
        "forward_track_points": len(forward),
        "backward_track_points": len(backward),
        "candidate_voxels": int(mask.sum()),
    }


def patient_point(
    series_index: int,
    y_px: float,
    x_px: float,
    records: list[SliceRecord],
    geometry: dict[str, Any],
) -> np.ndarray:
    first_position = float(records[0].position_mm or 0.0)
    position = float(records[series_index].position_mm or first_position)
    return (
        geometry["origin_patient_mm"]
        + y_px * geometry["pixel_spacing_row_mm"] * geometry["column_direction"]
        + x_px * geometry["pixel_spacing_col_mm"] * geometry["row_direction"]
        + (position - first_position) * geometry["normal_direction"]
    )


def inverse_patient_point(
    point: np.ndarray,
    records: list[SliceRecord],
    geometry: dict[str, Any],
    crop_x0: int,
    crop_y0: int,
    xy_stride: int,
) -> tuple[float, float, float]:
    delta = point - geometry["origin_patient_mm"]
    y_full = float(np.dot(delta, geometry["column_direction"]) / geometry["pixel_spacing_row_mm"])
    x_full = float(np.dot(delta, geometry["row_direction"]) / geometry["pixel_spacing_col_mm"])
    z_position = float(np.dot(delta, geometry["normal_direction"])) + float(records[0].position_mm or 0.0)
    z_index = min(range(len(records)), key=lambda index: abs(float(records[index].position_mm or 0.0) - z_position))
    return float(z_index - min(index for index, record in enumerate(records) if record is not None)), (y_full - crop_y0) / xy_stride, (x_full - crop_x0) / xy_stride


def choose_skeleton_centerline(
    mask: np.ndarray,
    records: list[SliceRecord],
    seed: dict[str, Any],
    geometry: dict[str, Any],
    info: dict[str, Any],
    xy_stride: int,
) -> tuple[np.ndarray, list[dict[str, Any]], dict[str, Any]]:
    lowres = mask[:, ::xy_stride, ::xy_stride]
    skeleton = skeletonize(lowres, method="lee") if lowres.any() else np.zeros_like(lowres, dtype=bool)
    labels, count = ndimage.label(skeleton, structure=ndimage.generate_binary_structure(3, 2))
    if count == 0:
        return skeleton, [], {"skeleton_voxels": 0, "component_count": 0}
    sizes = np.bincount(labels.ravel())
    z_min = info["z_index_min"]
    crop_x0, crop_y0 = info["crop_xy_px"][:2]
    seed_local = np.asarray(
        [
            seed["series_index"] - z_min,
            (seed["y_px"] - crop_y0) / xy_stride,
            (seed["x_px"] - crop_x0) / xy_stride,
        ],
        dtype=np.float64,
    )
    skeleton_points = np.argwhere(skeleton)
    nearest_index = int(np.argmin(np.sum((skeleton_points - seed_local) ** 2, axis=1))) if len(skeleton_points) else -1
    seed_label = int(labels[tuple(skeleton_points[nearest_index])]) if nearest_index >= 0 else 0
    main_label = seed_label if seed_label > 0 else int(np.argmax(sizes[1:]) + 1)
    main = labels == main_label
    rows: list[dict[str, Any]] = []
    for local_z in range(main.shape[0]):
        points = np.argwhere(main[local_z])
        if len(points) == 0:
            continue
        record_index = z_min + local_z
        expected_x = (seed["x_px"] - crop_x0) / xy_stride
        expected_y = (seed["y_px"] - crop_y0) / xy_stride
        distances = (points[:, 0] - expected_y) ** 2 + (points[:, 1] - expected_x) ** 2
        point = points[int(np.argmin(distances))]
        global_y = crop_y0 + float(point[0] * xy_stride)
        global_x = crop_x0 + float(point[1] * xy_stride)
        patient = patient_point(record_index, global_y, global_x, records, geometry)
        rows.append(
            {
                "branch_id": "candidate_branch_0",
                "sample_index": len(rows),
                "series_index": record_index,
                "sop_instance_uid": records[record_index].sop_instance_uid,
                "file_name": Path(records[record_index].path).name,
                "voxel_z": int(local_z),
                "voxel_y": int(point[0]),
                "voxel_x": int(point[1]),
                "x_px": round(global_x, 4),
                "y_px": round(global_y, 4),
                "patient_x_mm": round(float(patient[0]), 4),
                "patient_y_mm": round(float(patient[1]), 4),
                "patient_z_mm": round(float(patient[2]), 4),
            }
        )
    if len(rows) >= 2:
        coords = np.asarray([[row["patient_x_mm"], row["patient_y_mm"], row["patient_z_mm"]] for row in rows])
        distances = np.linalg.norm(np.diff(coords, axis=0), axis=1)
        cumulative = np.concatenate([[0.0], np.cumsum(distances)])
        for row, value in zip(rows, cumulative):
            row["distance_along_centerline_mm"] = round(float(value), 4)
    return main, rows, {
        "skeleton_voxels": int(main.sum()),
        "component_count": int(count),
        "main_component_label": main_label,
        "component_selection": "nearest_to_seed" if seed_label > 0 else "largest_fallback",
        "centerline_points": len(rows),
    }


def build_tracking_centerline(
    tracking_rows: list[dict[str, Any]],
    records: list[SliceRecord],
    geometry: dict[str, Any],
) -> list[dict[str, Any]]:
    """Use the tracked 3D-mask component centroids when skeletonization breaks.

    This is still a candidate centerline: every point comes from a component
    selected in the 3D candidate-mask search, not from an expert lumen mask.
    """

    by_index: dict[int, list[dict[str, Any]]] = {}
    for item in tracking_rows:
        by_index.setdefault(int(item["series_index"]), []).append(item)
    rows: list[dict[str, Any]] = []
    for series_index in sorted(by_index):
        items = by_index[series_index]
        x_px = float(np.mean([float(item["x_px"]) for item in items]))
        y_px = float(np.mean([float(item["y_px"]) for item in items]))
        patient = patient_point(series_index, y_px, x_px, records, geometry)
        rows.append(
            {
                "branch_id": "candidate_branch_0",
                "sample_index": len(rows),
                "series_index": series_index,
                "sop_instance_uid": records[series_index].sop_instance_uid,
                "file_name": Path(records[series_index].path).name,
                "voxel_z": series_index,
                "voxel_y": round(y_px, 4),
                "voxel_x": round(x_px, 4),
                "x_px": round(x_px, 4),
                "y_px": round(y_px, 4),
                "patient_x_mm": round(float(patient[0]), 4),
                "patient_y_mm": round(float(patient[1]), 4),
                "patient_z_mm": round(float(patient[2]), 4),
            }
        )
    if len(rows) >= 2:
        coords = np.asarray([[row["patient_x_mm"], row["patient_y_mm"], row["patient_z_mm"]] for row in rows])
        distances = np.linalg.norm(np.diff(coords, axis=0), axis=1)
        cumulative = np.concatenate([[0.0], np.cumsum(distances)])
        for row, value in zip(rows, cumulative):
            row["distance_along_centerline_mm"] = round(float(value), 4)
    return rows


def sample_orthogonal_profile(
    centerline: list[dict[str, Any]],
    mask: np.ndarray,
    records: list[SliceRecord],
    geometry: dict[str, Any],
    info: dict[str, Any],
    xy_stride: int,
    radius_mm: float,
    step_mm: float,
) -> list[dict[str, Any]]:
    if not centerline:
        return []
    lowres = mask[:, ::xy_stride, ::xy_stride].astype(np.float32)
    crop_x0, crop_y0 = info["crop_xy_px"][:2]
    z_step = info["z_step_mm"]
    origin = geometry["origin_patient_mm"]
    row_direction = geometry["row_direction"]
    col_direction = geometry["column_direction"]
    normal_direction = geometry["normal_direction"]
    grid = np.arange(-radius_mm, radius_mm + step_mm * 0.5, step_mm)
    uu, vv = np.meshgrid(grid, grid, indexing="xy")
    disk = uu * uu + vv * vv <= radius_mm * radius_mm
    result: list[dict[str, Any]] = []
    points = np.asarray([[row["patient_x_mm"], row["patient_y_mm"], row["patient_z_mm"]] for row in centerline], dtype=np.float64)
    positions = np.asarray([float(record.position_mm or 0.0) for record in records], dtype=np.float64)
    for index, row in enumerate(centerline):
        point = points[index]
        if len(points) == 1:
            tangent = normal_direction.copy()
        elif index == 0:
            tangent = points[1] - points[0]
        elif index == len(points) - 1:
            tangent = points[-1] - points[-2]
        else:
            tangent = points[index + 1] - points[index - 1]
        tangent = tangent / max(np.linalg.norm(tangent), 1e-9)
        basis = np.cross(tangent, normal_direction)
        if np.linalg.norm(basis) < 1e-6:
            basis = np.cross(tangent, row_direction)
        basis = basis / max(np.linalg.norm(basis), 1e-9)
        second = np.cross(tangent, basis)
        second = second / max(np.linalg.norm(second), 1e-9)
        sample_points = point[None, None, :] + uu[..., None] * basis + vv[..., None] * second
        delta = sample_points - origin
        y_full = np.tensordot(delta, col_direction, axes=([2], [0])) / geometry["pixel_spacing_row_mm"]
        x_full = np.tensordot(delta, row_direction, axes=([2], [0])) / geometry["pixel_spacing_col_mm"]
        z_position = np.tensordot(delta, normal_direction, axes=([2], [0])) + float(records[0].position_mm or 0.0)
        flat_indices = np.searchsorted(positions, z_position.ravel(), side="left")
        flat_indices = np.clip(flat_indices, 0, len(positions) - 1)
        previous_indices = np.clip(flat_indices - 1, 0, len(positions) - 1)
        use_previous = np.abs(positions[previous_indices] - z_position.ravel()) < np.abs(positions[flat_indices] - z_position.ravel())
        flat_indices[use_previous] = previous_indices[use_previous]
        z_index = flat_indices.reshape(z_position.shape)
        z_local = z_index - info["z_index_min"]
        y_local = (y_full - crop_y0) / xy_stride
        x_local = (x_full - crop_x0) / xy_stride
        valid = (
            (z_local >= 0)
            & (z_local < lowres.shape[0])
            & (y_local >= 0)
            & (y_local < lowres.shape[1])
            & (x_local >= 0)
            & (x_local < lowres.shape[2])
            & disk
        )
        sampled = ndimage.map_coordinates(lowres, [z_local, y_local, x_local], order=0, mode="constant", cval=0.0)
        inside = (sampled >= 0.5) & valid
        area = float(inside.sum()) * step_mm * step_mm
        diameter = 2.0 * math.sqrt(area / math.pi) if area > 0 else None
        result.append(
            {
                "branch_id": row["branch_id"],
                "sample_index": row["sample_index"],
                "series_index": row["series_index"],
                "sop_instance_uid": row["sop_instance_uid"],
                "distance_along_centerline_mm": row.get("distance_along_centerline_mm"),
                "patient_x_mm": row["patient_x_mm"],
                "patient_y_mm": row["patient_y_mm"],
                "patient_z_mm": row["patient_z_mm"],
                "cross_section_area_mm2": round(area, 4),
                "equivalent_diameter_mm": round(diameter, 4) if diameter is not None else None,
                "measurement_status": "candidate_orthogonal_mask_profile" if diameter is not None else "NO_MASK_INTERSECTION",
            }
        )
    return result


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = list(rows[0].keys()) if rows else ["status"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def save_review_contact_sheet(
    records: list[SliceRecord],
    mask: np.ndarray,
    tracking_rows: list[dict[str, Any]],
    info: dict[str, Any],
    path: Path,
) -> None:
    crop_x0, crop_y0, crop_x1, crop_y1 = info["crop_xy_px"]
    local_indices = np.linspace(0, mask.shape[0] - 1, num=min(9, mask.shape[0]), dtype=int).tolist()
    cell_size = 320
    footer = 26
    sheet = Image.new("RGB", (cell_size * 3, (cell_size + footer) * 3), "black")
    draw = ImageDraw.Draw(sheet)
    for cell, local_index in enumerate(local_indices):
        series_index = info["z_index_min"] + local_index
        hu = read_hu(Path(records[series_index].path))[crop_y0:crop_y1, crop_x0:crop_x1]
        base = Image.fromarray(window_image(hu, -100, 1200), mode="L").resize((cell_size, cell_size), Image.Resampling.BILINEAR).convert("RGB")
        overlay = Image.fromarray((mask[local_index].astype(np.uint8) * 255), mode="L").resize((cell_size, cell_size), Image.Resampling.NEAREST)
        overlay_array = np.asarray(overlay) > 0
        rgb = np.asarray(base).copy()
        rgb[overlay_array] = np.asarray([230, 120, 40], dtype=np.uint8)
        image = Image.fromarray(rgb)
        candidate = min(
            tracking_rows,
            key=lambda row: abs(int(row["series_index"]) - series_index),
            default=None,
        )
        if candidate is not None and abs(int(candidate["series_index"]) - series_index) <= 2:
            x = (float(candidate["x_px"]) - crop_x0) * cell_size / max(crop_x1 - crop_x0, 1)
            y = (float(candidate["y_px"]) - crop_y0) * cell_size / max(crop_y1 - crop_y0, 1)
            marker = ImageDraw.Draw(image)
            marker.ellipse((x - 7, y - 7, x + 7, y + 7), outline="lime", width=3)
            marker.line((x - 12, y, x + 12, y), fill="lime", width=1)
            marker.line((x, y - 12, x, y + 12), fill="lime", width=1)
        x0 = (cell % 3) * cell_size
        y0 = (cell // 3) * (cell_size + footer)
        sheet.paste(image, (x0, y0))
        draw.text((x0 + 4, y0 + cell_size + 5), f"series_index={series_index} z={records[series_index].position_mm} mm", fill="white")
    sheet.save(path)


def save_overlay(volume: np.ndarray, mask: np.ndarray, skeleton: np.ndarray, path: Path, crop_xy: list[int], stride: int) -> None:
    base = window_image(np.max(volume, axis=0), -100, 1200)
    rgb = np.stack([base, base, base], axis=-1)
    mask_mip = np.max(mask, axis=0)
    skeleton_mip = np.max(skeleton, axis=0)
    x0, y0 = crop_xy[:2]
    x0_lr = max(0, int(round(x0 / stride)))
    y0_lr = max(0, int(round(y0 / stride)))
    x1_lr = min(rgb.shape[1], x0_lr + mask_mip.shape[1])
    y1_lr = min(rgb.shape[0], y0_lr + mask_mip.shape[0])
    if x1_lr > x0_lr and y1_lr > y0_lr:
        local_mask = mask_mip[: y1_lr - y0_lr, : x1_lr - x0_lr]
        local_skeleton = skeleton_mip[: y1_lr - y0_lr, : x1_lr - x0_lr]
        target = rgb[y0_lr:y1_lr, x0_lr:x1_lr]
        target[local_mask] = np.asarray([230, 120, 40], dtype=np.uint8)
        target[local_skeleton] = np.asarray([40, 240, 120], dtype=np.uint8)
    Image.fromarray(rgb).save(path)


def build_tree(centerline: list[dict[str, Any]], profile: list[dict[str, Any]], source: dict[str, Any]) -> dict[str, Any]:
    endpoint_start = centerline[0] if centerline else None
    endpoint_end = centerline[-1] if centerline else None

    def coordinate(row: dict[str, Any] | None) -> dict[str, float] | None:
        if row is None:
            return None
        return {
            "x_mm": float(row["patient_x_mm"]),
            "y_mm": float(row["patient_y_mm"]),
            "z_mm": float(row["patient_z_mm"]),
        }

    nodes = [
        {
            "node_id": "root_candidate",
            "tree_role": "root",
            "anatomical_label": "NOT_EVALUABLE",
            "label_candidates": ["CCA", "aortic_origin_or_proximal_artery"],
            "source_centerline_sample": endpoint_start["sample_index"] if endpoint_start else None,
            "patient_coordinate_mm": coordinate(endpoint_start),
        },
        {
            "node_id": "bifurcation_candidate",
            "tree_role": "bifurcation",
            "anatomical_label": "NOT_EVALUABLE",
            "label_candidates": ["carotid_bifurcation"],
            "source_centerline_sample": None,
        },
        {
            "node_id": "ica_candidate",
            "tree_role": "branch",
            "anatomical_label": "NOT_EVALUABLE",
            "label_candidates": ["ICA"],
            "source_centerline_sample": endpoint_end["sample_index"] if endpoint_end else None,
            "patient_coordinate_mm": coordinate(endpoint_end),
        },
        {
            "node_id": "eca_candidate",
            "tree_role": "branch",
            "anatomical_label": "NOT_EVALUABLE",
            "label_candidates": ["ECA"],
            "source_centerline_sample": None,
        },
    ]
    edges = [
        {"edge_id": "candidate_root_to_bifurcation", "start_node": "root_candidate", "end_node": "bifurcation_candidate", "status": "NOT_EVALUABLE"},
        {"edge_id": "candidate_bifurcation_to_ica", "start_node": "bifurcation_candidate", "end_node": "ica_candidate", "status": "NOT_EVALUABLE"},
        {"edge_id": "candidate_bifurcation_to_eca", "start_node": "bifurcation_candidate", "end_node": "eca_candidate", "status": "NOT_EVALUABLE"},
    ]
    return {
        "version": VERSION,
        "status": STAGE_STATUS,
        "anatomical_identity_status": NOT_EVALUABLE,
        "source": source,
        "nodes": nodes,
        "edges": edges,
        "warnings": [
            "Topology is an explicit review scaffold; root/bifurcation/ICA/ECA are not anatomically assigned.",
            "The centerline was generated from a seed-guided candidate mask, not an expert lumen segmentation.",
        ],
    }


def build_final_measurement(profile: list[dict[str, Any]], source: dict[str, Any]) -> dict[str, Any]:
    values = [row["equivalent_diameter_mm"] for row in profile if row.get("equivalent_diameter_mm") is not None]
    minimum = min(values) if values else None
    minimum_row = min((row for row in profile if row.get("equivalent_diameter_mm") is not None), key=lambda row: row["equivalent_diameter_mm"], default=None)
    reference_proxy = float(np.percentile(values, 75)) if values else None
    proxy = (1.0 - minimum / reference_proxy) * 100.0 if minimum is not None and reference_proxy and reference_proxy > 0 else None
    edge_margin = min(10, max(1, len(profile) // 5))
    minimum_index = minimum_row.get("sample_index") if minimum_row else None
    interior_minimum = minimum_index is not None and edge_margin <= minimum_index < len(profile) - edge_margin
    return {
        "version": VERSION,
        "status": NOT_EVALUABLE,
        "clinical_measurement_ready": False,
        "minimum_lumen_diameter_mm": None,
        "reference_diameter_mm": None,
        "minimum_location_mm": None,
        "reference_segment_start_mm": None,
        "reference_segment_end_mm": None,
        "stenosis_percent": None,
        "candidate_proxy": {
            "minimum_equivalent_diameter_mm": round(float(minimum), 4) if minimum is not None else None,
            "minimum_sample_index": minimum_index,
            "candidate_reference_diameter_mm": round(reference_proxy, 4) if reference_proxy is not None else None,
            "candidate_proxy_percent": round(proxy, 2) if proxy is not None and interior_minimum else None,
            "status": "CANDIDATE_INTERIOR" if interior_minimum else "EDGE_ARTIFACT",
            "edge_margin_samples": edge_margin,
        },
        "source": source,
        "required_gates_missing": [
            "expert_confirmed_carotid_anatomy",
            "validated_lumen_boundary",
            "validated_normal_reference_segment",
        ],
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    output = Path(args.output_dir)
    stage_dirs = {name: output / name for name in ["00_source", "01_volume", "02_vessel_localization", "03_lumen", "04_centerline", "05_tree", "06_measurement", "07_final"]}
    for path in stage_dirs.values():
        path.mkdir(parents=True, exist_ok=True)

    records, counters = read_series_records(Path(args.cab_dir), args.series_uid)
    if any(record.position_mm is None for record in records):
        raise RuntimeError("All target slices must have patient-space positions")
    geometry = load_geometry(Path(records[0].path))
    volume, pixel_failures = build_volume(records, args.xy_stride)
    positions = np.asarray([float(record.position_mm) for record in records], dtype=np.float64)
    z_step = float(np.median(np.abs(np.diff(positions))))
    volume_index = {
        "version": VERSION,
        "status": "PASS" if pixel_failures == 0 else "WARN",
        "volume_shape_zyx": list(volume.shape),
        "source_matrix_yx": [records[0].rows, records[0].columns],
        "xy_stride": args.xy_stride,
        "spacing_zyx_mm": [z_step, geometry["pixel_spacing_row_mm"] * args.xy_stride, geometry["pixel_spacing_col_mm"] * args.xy_stride],
        "patient_coordinate_origin_mm": geometry["origin_patient_mm"].tolist(),
        "row_direction": geometry["row_direction"].tolist(),
        "column_direction": geometry["column_direction"].tolist(),
        "normal_direction": geometry["normal_direction"].tolist(),
        "source_slice_count": len(records),
        "pixel_read_failures": pixel_failures,
        "processing_scope": "complete_series_reconstructed_then_focus_localized",
    }
    np.savez_compressed(stage_dirs["01_volume"] / "volume.npz", volume=volume)
    (stage_dirs["01_volume"] / "volume_index.json").write_text(json.dumps(volume_index, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, array in {
        "axial_mip.png": np.max(volume, axis=0),
        "coronal_mip.png": np.max(volume, axis=1),
        "sagittal_mip.png": np.max(volume, axis=2),
    }.items():
        Image.fromarray(window_image(array, -100, 1200)).save(stage_dirs["01_volume"] / name)

    auto_candidates: dict[str, dict[str, Any]] = {}
    if args.seed_json is not None:
        seed = load_seed(Path(args.seed_json), records, args.series_uid)
        localization_method = "explicit_seed_comparison_mode"
    else:
        seed, auto_candidates = auto_find_seeds(records, args)
        localization_method = "automatic_3d_bounded_motion_track"
    source = {
        "case_id": args.case_id,
        "patient_id": records[0].patient_id,
        "series_uid": args.series_uid,
        "series_description": records[0].series_description,
        "cab_dir": str(args.cab_dir),
        "dicom_files_seen": counters["dicom_files_seen"],
        "ordered_series_slice_count": len(records),
        "seed_file": str(args.seed_json) if args.seed_json is not None else None,
        "localization_method": localization_method,
        "localization_input": "complete_reconstructed_3d_series",
    }
    manifest = {
        "version": VERSION,
        "status": "PASS",
        "source": source,
        "records": [
            {
                "series_index": index,
                "file_name": Path(record.path).name,
                "path": record.path,
                "sop_instance_uid": record.sop_instance_uid,
                "patient_id": record.patient_id,
                "position_mm": record.position_mm,
                "instance_number": record.instance_number,
                "pixel_spacing_row_mm": record.pixel_spacing_row_mm,
                "pixel_spacing_col_mm": record.pixel_spacing_col_mm,
                "slice_thickness_mm": record.slice_thickness_mm,
                "rows": record.rows,
                "columns": record.columns,
            }
            for index, record in enumerate(records)
        ],
    }
    (stage_dirs["00_source"] / "series_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    mask, tracking_rows, mask_info = build_candidate_mask(records, seed, geometry, args)
    np.savez_compressed(stage_dirs["02_vessel_localization"] / "vessel_candidate_mask.npz", mask=mask, z_index_min=mask_info["z_index_min"], crop_xy_px=mask_info["crop_xy_px"])
    (stage_dirs["02_vessel_localization"] / "localization.json").write_text(json.dumps({"version": VERSION, "status": STAGE_STATUS, "source": source, "mask_info": mask_info}, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(stage_dirs["02_vessel_localization"] / "tracking_points.csv", tracking_rows)
    save_review_contact_sheet(
        records,
        mask,
        tracking_rows,
        mask_info,
        stage_dirs["02_vessel_localization"] / "review_contact_sheet.png",
    )
    save_overlay(
        volume,
        mask[:, ::args.xy_stride, ::args.xy_stride],
        np.zeros_like(mask[:, ::args.xy_stride, ::args.xy_stride], dtype=bool),
        stage_dirs["02_vessel_localization"] / "localization_overlay.png",
        mask_info["crop_xy_px"],
        args.xy_stride,
    )

    skeleton, centerline, skeleton_info = choose_skeleton_centerline(mask, records, seed, geometry, mask_info, args.xy_stride)
    if len(centerline) < args.min_centerline_points and tracking_rows:
        centerline = build_tracking_centerline(tracking_rows, records, geometry)
        skeleton_info["centerline_method"] = "tracked_3d_mask_component_centroids_fallback"
        skeleton_info["skeleton_centerline_points"] = skeleton_info.get("centerline_points", 0)
        skeleton_info["centerline_points"] = len(centerline)
    else:
        skeleton_info["centerline_method"] = "3d_mask_skeleton_nearest_seed"
    np.savez_compressed(stage_dirs["03_lumen"] / "lumen_mask.npz", mask=mask, mask_status=np.asarray([STAGE_STATUS]), z_index_min=mask_info["z_index_min"], crop_xy_px=mask_info["crop_xy_px"])
    (stage_dirs["03_lumen"] / "lumen_review.json").write_text(json.dumps({"status": STAGE_STATUS, "review_required": True, "reason": "No expert-reviewed lumen boundary is present"}, ensure_ascii=False, indent=2), encoding="utf-8")
    save_review_contact_sheet(records, mask, tracking_rows, mask_info, stage_dirs["03_lumen"] / "lumen_review.png")
    write_csv(stage_dirs["04_centerline"] / "centerline_points.csv", centerline)
    save_overlay(volume, mask[::1, ::args.xy_stride, ::args.xy_stride], skeleton, stage_dirs["04_centerline"] / "centerline_overlay.png", mask_info["crop_xy_px"], args.xy_stride)

    profile = sample_orthogonal_profile(centerline, mask, records, geometry, mask_info, args.xy_stride, args.profile_radius_mm, args.profile_step_mm)
    write_csv(stage_dirs["06_measurement"] / "diameter_profile.csv", profile)
    save_overlay(
        volume,
        mask[:, ::args.xy_stride, ::args.xy_stride],
        skeleton,
        stage_dirs["06_measurement"] / "diameter_overlay.png",
        mask_info["crop_xy_px"],
        args.xy_stride,
    )
    tree_source = {**source, "centerline_points": len(centerline), "candidate_mask_voxels": int(mask.sum())}
    tree = build_tree(centerline, profile, tree_source)
    (stage_dirs["05_tree"] / "carotid_tree.json").write_text(json.dumps(tree, ensure_ascii=False, indent=2), encoding="utf-8")
    tree_nodes = tree["nodes"]
    tree_edges = tree["edges"]
    write_csv(stage_dirs["05_tree"] / "tree_nodes.csv", tree_nodes)
    write_csv(stage_dirs["05_tree"] / "tree_edges.csv", tree_edges)
    final = build_final_measurement(profile, source)
    (stage_dirs["07_final"] / "final_measurement.json").write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")

    stages = [
        {"stage": "T0_source_binding", "status": "PASS", "output": "00_source/series_manifest.json", "detail": f"{len(records)} slices from exact SeriesInstanceUID"},
        {"stage": "T1_3d_reconstruction", "status": "PASS" if pixel_failures == 0 else "WARN", "output": "01_volume/volume.npz", "detail": f"shape={list(volume.shape)}, pixel_failures={pixel_failures}"},
        {"stage": "T2_vessel_localization", "status": STAGE_STATUS, "output": "02_vessel_localization/vessel_candidate_mask.npz", "detail": "3D candidate mask generated from an automatically selected bounded-motion track"},
        {"stage": "T3_lumen_validation", "status": NOT_EVALUABLE, "output": "03_lumen/lumen_mask.npz", "detail": "mask exists but expert lumen review is still required"},
        {"stage": "T4_centerline_extraction", "status": STAGE_STATUS if centerline else "FAIL", "output": "04_centerline/centerline_points.csv", "detail": f"{len(centerline)} points from the 3D candidate mask skeleton"},
        {"stage": "T5_tree_topology", "status": NOT_EVALUABLE, "output": "05_tree/carotid_tree.json", "detail": "root/bifurcation/CCA/ICA/ECA labels remain unassigned"},
        {"stage": "T6_diameter_profile", "status": STAGE_STATUS if profile else "FAIL", "output": "06_measurement/diameter_profile.csv", "detail": f"{len(profile)} orthogonal candidate profiles"},
        {"stage": "T7_formal_measurement", "status": NOT_EVALUABLE, "output": "07_final/final_measurement.json", "detail": "formal percentage is null until anatomy, lumen, and reference segment are validated"},
    ]
    result = {
        "version": VERSION,
        "status": STAGE_STATUS,
        "medical_output_status": "research_engineering_candidate_only",
        "source": source,
        "seed": seed,
        "automatic_candidates": auto_candidates,
        "mask_info": mask_info,
        "skeleton_info": skeleton_info,
        "stages": stages,
        "final_measurement": final,
        "artifacts": {
            "series_manifest": str(stage_dirs["00_source"] / "series_manifest.json"),
            "volume_index": str(stage_dirs["01_volume"] / "volume_index.json"),
            "vessel_candidate_mask": str(stage_dirs["02_vessel_localization"] / "vessel_candidate_mask.npz"),
            "localization_overlay": str(stage_dirs["02_vessel_localization"] / "localization_overlay.png"),
            "review_contact_sheet": str(stage_dirs["02_vessel_localization"] / "review_contact_sheet.png"),
            "lumen_mask": str(stage_dirs["03_lumen"] / "lumen_mask.npz"),
            "lumen_review_image": str(stage_dirs["03_lumen"] / "lumen_review.png"),
            "centerline": str(stage_dirs["04_centerline"] / "centerline_points.csv"),
            "tree": str(stage_dirs["05_tree"] / "carotid_tree.json"),
            "diameter_profile": str(stage_dirs["06_measurement"] / "diameter_profile.csv"),
            "diameter_overlay": str(stage_dirs["06_measurement"] / "diameter_overlay.png"),
            "final_measurement": str(stage_dirs["07_final"] / "final_measurement.json"),
        },
        "acceptance": {
            "complete_series_reconstructed": pixel_failures == 0,
            "candidate_mask_from_3d_volume": bool(mask.any()),
            "validated_carotid_anatomy": False,
            "validated_lumen_boundary": False,
            "formal_stenosis_available": False,
        },
        "warnings": [
            "No manual landmark was used by the automatic acceptance route; the anchor is an algorithmic candidate only.",
            "The candidate mask may contain bone, adjacent enhanced tissue, another vessel, or venous structures.",
            "Do not report candidate proxy values as stenosis diagnosis or formal stenosis percentage.",
        ],
    }
    result_path = output / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--seed-json", type=Path, default=None, help="Optional comparison-only seed; omit for automatic localization")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--xy-stride", type=int, default=4)
    parser.add_argument("--focus-half-length-mm", type=float, default=100.0)
    parser.add_argument("--crop-radius-px", type=int, default=90)
    parser.add_argument("--search-radius-px", type=int, default=28)
    parser.add_argument("--low-hu", type=float, default=250.0)
    parser.add_argument("--high-hu", type=float, default=1200.0)
    parser.add_argument("--min-component-area", type=int, default=8)
    parser.add_argument("--max-component-area", type=int, default=2500)
    parser.add_argument("--auto-scan-stride-slices", type=int, default=5)
    parser.add_argument("--auto-persistence-window-slices", type=int, default=4)
    parser.add_argument("--auto-link-distance-px", type=float, default=18.0)
    parser.add_argument("--auto-target-area-px", type=float, default=80.0)
    parser.add_argument("--auto-target-hu", type=float, default=450.0)
    parser.add_argument("--auto-min-component-area", type=int, default=20)
    parser.add_argument("--auto-max-component-area", type=int, default=350)
    parser.add_argument("--auto-bone-hu", type=float, default=1400.0)
    parser.add_argument("--auto-bone-context-px", type=int, default=8)
    parser.add_argument("--max-bone-context-fraction", type=float, default=0.35)
    parser.add_argument("--auto-max-area-ratio", type=float, default=4.0)
    parser.add_argument("--auto-min-track-points", type=int, default=8)
    parser.add_argument("--auto-max-component-span-px", type=int, default=80)
    parser.add_argument("--auto-min-fill-ratio", type=float, default=0.30)
    parser.add_argument("--auto-max-aspect-ratio", type=float, default=2.5)
    parser.add_argument("--min-centerline-points", type=int, default=20)
    parser.add_argument("--profile-radius-mm", type=float, default=10.0)
    parser.add_argument("--profile-step-mm", type=float, default=0.5)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.xy_stride <= 0 or args.crop_radius_px <= 0 or args.search_radius_px <= 0 or args.min_centerline_points <= 0 or args.auto_scan_stride_slices <= 0:
        raise SystemExit("xy stride, crop radius, and search radius must be positive")
    if args.focus_half_length_mm <= 0 or args.profile_radius_mm <= 0 or args.profile_step_mm <= 0:
        raise SystemExit("focus and profile dimensions must be positive")
    run(args)


if __name__ == "__main__":
    main()
