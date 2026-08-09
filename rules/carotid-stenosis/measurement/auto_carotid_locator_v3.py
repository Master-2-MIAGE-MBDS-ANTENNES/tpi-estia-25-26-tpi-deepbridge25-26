"""Automatic bilateral 3D candidate localization for the rule MVP."""

from __future__ import annotations

from dataclasses import dataclass, field
import copy
import math
from typing import Any

import numpy as np
from scipy import ndimage


VERSION = "auto_carotid_locator_v3"
NOT_EVALUABLE = "NOT_EVALUABLE"


@dataclass
class CandidateTrack:
    side: str
    points: list[dict[str, float | int]]
    track_span_mm: float
    mean_score: float
    status: str
    trimmed_prefix_points: int = 0


@dataclass
class LocalizationResult:
    status: str
    anatomy_gate_status: str
    mask: np.ndarray
    left: CandidateTrack | None
    right: CandidateTrack | None
    rejected_confounds: list[dict[str, Any]]
    gates: dict[str, dict[str, Any]]
    identity_gate_status: str = NOT_EVALUABLE
    alternatives: dict[str, list[CandidateTrack]] = field(default_factory=dict)


def _component_candidates(
    slice_image: np.ndarray,
    z_index: int,
    side: str,
    config: dict[str, float | int],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    height, width = slice_image.shape
    low_hu = float(config["low_hu"])
    high_hu = float(config["high_hu"])
    binary = (slice_image >= low_hu) & (slice_image <= high_hu)
    binary[: max(1, round(height * 0.08)), :] = False
    binary[round(height * 0.92) :, :] = False
    binary[:, : max(1, round(width * 0.10))] = False
    binary[:, round(width * 0.90) :] = False
    labels, count = ndimage.label(binary, structure=np.ones((3, 3), dtype=np.uint8))
    sizes = np.bincount(labels.ravel())
    objects = ndimage.find_objects(labels)
    bone = slice_image >= float(config["bone_hu"])
    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    min_area = int(config["candidate_min_area_px"])
    max_area = int(config["candidate_max_area_px"])
    max_bone_fraction = float(config.get("max_bone_context_fraction", 0.35))
    for label_id in range(1, count + 1):
        area = int(sizes[label_id])
        if area < min_area or area > max_area:
            continue
        region = objects[label_id - 1]
        if region is None:
            continue
        points = np.argwhere(labels == label_id)
        center_y, center_x = points.mean(axis=0)
        if side == "image_left" and not width * 0.15 <= center_x < width * 0.50:
            continue
        if side == "image_right" and not width * 0.50 < center_x <= width * 0.85:
            continue
        ys, xs = region
        box_height = ys.stop - ys.start
        box_width = xs.stop - xs.start
        fill_ratio = area / max(box_height * box_width, 1)
        aspect_ratio = max(box_height / max(box_width, 1), box_width / max(box_height, 1))
        if fill_ratio < float(config.get("min_fill_ratio", 0.30)) or aspect_ratio > float(config.get("max_aspect_ratio", 2.5)):
            continue
        context_radius = int(config.get("bone_context_px", 6))
        x0 = max(0, int(round(center_x)) - context_radius)
        x1 = min(width, int(round(center_x)) + context_radius + 1)
        y0 = max(0, int(round(center_y)) - context_radius)
        y1 = min(height, int(round(center_y)) + context_radius + 1)
        bone_fraction = float(bone[y0:y1, x0:x1].mean())
        if bone_fraction > max_bone_fraction:
            rejected.append(
                {
                    "series_index": z_index,
                    "side": side,
                    "reason": "bone_context_gate",
                    "area_px": area,
                    "bone_context_fraction": round(bone_fraction, 6),
                }
            )
            continue
        mean_hu = float(slice_image[region][labels[region] == label_id].mean())
        area_score = math.exp(-abs(math.log(max(area, 1) / float(config.get("target_area_px", 80.0)))) / 1.8)
        shape_score = min(1.0, fill_ratio / 0.55) * math.exp(-max(0.0, aspect_ratio - 1.0) / 2.0)
        enhancement_score = math.exp(-abs(mean_hu - float(config.get("target_hu", 450.0))) / 450.0)
        bone_score = math.exp(-4.0 * bone_fraction)
        score = 0.30 * area_score + 0.28 * shape_score + 0.24 * enhancement_score + 0.18 * bone_score
        candidates.append(
            {
                "series_index": z_index,
                "center_x_px": float(center_x),
                "center_y_px": float(center_y),
                "area_px": area,
                "mean_hu": mean_hu,
                "score": float(score),
                "bone_context_fraction": bone_fraction,
            }
        )
    return candidates, rejected


def _track_candidates(
    candidates: list[dict[str, Any]],
    side: str,
    spacing_z_mm: float,
    config: dict[str, float | int],
) -> CandidateTrack | None:
    if not candidates:
        return None
    by_z: dict[int, list[dict[str, Any]]] = {}
    for candidate in candidates:
        by_z.setdefault(int(candidate["series_index"]), []).append(candidate)
    scan_stride = max(1, int(config["candidate_scan_stride_slices"]))
    max_gap_steps = max(1, math.ceil(int(config["max_track_gap_slices"]) / scan_stride))
    max_motion = float(config["max_track_motion_px"])
    max_area_ratio = float(config.get("max_area_ratio", 4.0))
    z_indices = sorted(by_z)
    for z_index in z_indices:
        for candidate in by_z[z_index]:
            candidate["dp_score"] = float(candidate["score"])
            candidate["dp_length"] = 1
            candidate["previous"] = None
            for previous_z in reversed(z_indices):
                gap = z_index - previous_z
                if gap <= 0:
                    continue
                if gap > max_gap_steps * scan_stride:
                    break
                for previous in by_z[previous_z]:
                    gap_scale = gap / scan_stride
                    distance = math.hypot(
                        candidate["center_x_px"] - previous["center_x_px"],
                        candidate["center_y_px"] - previous["center_y_px"],
                    )
                    area_ratio = max(candidate["area_px"], previous["area_px"]) / max(
                        min(candidate["area_px"], previous["area_px"]), 1
                    )
                    if distance > max_motion * max(1.0, math.sqrt(gap_scale)) or area_ratio > max_area_ratio:
                        continue
                    score = previous["dp_score"] + candidate["score"] - 0.03 * max(0.0, gap_scale - 1.0)
                    if score > candidate["dp_score"]:
                        candidate["dp_score"] = score
                        candidate["dp_length"] = previous["dp_length"] + 1
                        candidate["previous"] = previous
    min_points = max(2, int(config.get("min_track_points", 8)))
    terminal = max(
        (candidate for group in by_z.values() for candidate in group),
        key=lambda item: (
            # Do not saturate length at min_points: a short high-scoring
            # fragment must not beat a longer continuous physical track.
            item["dp_length"],
            item["dp_score"] / max(item["dp_length"], 1),
        ),
    )
    path: list[dict[str, Any]] = []
    cursor: dict[str, Any] | None = terminal
    while cursor is not None:
        path.append(cursor)
        cursor = cursor.get("previous")
    path.reverse()
    raw_path = path
    pixel_spacing_mm = float(config.get("candidate_pixel_spacing_mm", 1.0))
    maximum_diameter_mm = float(config.get("maximum_candidate_diameter_mm", 12.0))
    minimum_run = max(3, min(min_points, int(config.get("minimum_neck_run_points", 8))))
    trim_start = 0
    for candidate_start in range(max(1, len(raw_path) - minimum_run + 1)):
        window = raw_path[candidate_start : candidate_start + minimum_run]
        diameters = [
            2.0 * math.sqrt(max(float(item["area_px"]), 1.0) / math.pi) * pixel_spacing_mm
            for item in window
        ]
        if len(window) == minimum_run and max(diameters) <= maximum_diameter_mm:
            trim_start = candidate_start
            break
    path = raw_path[trim_start:] if trim_start else raw_path
    span_mm = (path[-1]["series_index"] - path[0]["series_index"]) * spacing_z_mm if len(path) > 1 else 0.0
    mean_score = float(terminal["dp_score"] / max(terminal["dp_length"], 1))
    status = "PASS" if len(path) >= min_points and span_mm >= float(config["minimum_track_span_mm"]) else NOT_EVALUABLE
    points = [
        {
            "series_index": int(point["series_index"]),
            "x_px": round(float(point["center_x_px"]), 4),
            "y_px": round(float(point["center_y_px"]), 4),
            "area_px": int(point["area_px"]),
            "mean_hu": round(float(point["mean_hu"]), 4),
            "score": round(float(point["score"]), 6),
            "bone_context_fraction": round(float(point["bone_context_fraction"]), 6),
        }
        for point in path
    ]
    return CandidateTrack(
        side=side,
        points=points,
        track_span_mm=float(span_mm),
        mean_score=mean_score,
        status=status,
        trimmed_prefix_points=trim_start,
    )


def _clip_track_to_window(
    track: CandidateTrack,
    start_index: int,
    end_index: int,
    spacing_z_mm: float,
    minimum_span_mm: float,
) -> CandidateTrack | None:
    """Keep only points inside the shared bilateral scan window."""
    points = [
        point
        for point in track.points
        if start_index <= int(point["series_index"]) <= end_index
    ]
    if len(points) < 2:
        return None
    span_mm = (int(points[-1]["series_index"]) - int(points[0]["series_index"])) * spacing_z_mm
    if span_mm < minimum_span_mm:
        return None
    return CandidateTrack(
        side=track.side,
        points=points,
        track_span_mm=float(span_mm),
        mean_score=track.mean_score,
        status="PASS",
        trimmed_prefix_points=track.trimmed_prefix_points
        + max(0, len(track.points) - len(points)),
    )


def _rasterize_tracks(
    volume_shape: tuple[int, int, int],
    tracks: list[CandidateTrack],
) -> np.ndarray:
    mask = np.zeros(volume_shape, dtype=bool)
    for track in tracks:
        for first, second in zip(track.points, track.points[1:]):
            z0, z1 = int(first["series_index"]), int(second["series_index"])
            steps = max(1, abs(z1 - z0))
            for offset in range(steps + 1):
                fraction = offset / steps
                z = round(z0 + fraction * (z1 - z0))
                x = float(first["x_px"] + fraction * (second["x_px"] - first["x_px"]))
                y = float(first["y_px"] + fraction * (second["y_px"] - first["y_px"]))
                area = float(first["area_px"] + fraction * (second["area_px"] - first["area_px"]))
                radius = max(1.0, math.sqrt(area / math.pi))
                yy, xx = np.ogrid[:volume_shape[1], :volume_shape[2]]
                disk = ((xx - x) / radius) ** 2 + ((yy - y) / radius) ** 2 <= 1.0
                mask[z] |= disk
        if len(track.points) == 1:
            point = track.points[0]
            radius = max(1.0, math.sqrt(float(point["area_px"]) / math.pi))
            yy, xx = np.ogrid[:volume_shape[1], :volume_shape[2]]
            mask[int(point["series_index"])] |= ((xx - point["x_px"]) / radius) ** 2 + ((yy - point["y_px"]) / radius) ** 2 <= 1.0
    return mask


def _automatic_identity_gate(
    left: CandidateTrack | None,
    right: CandidateTrack | None,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, float | int],
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Check whether paired tracks look like neck-carotid candidates.

    This gate is geometric. Passing it promotes a candidate region for
    downstream graph work, not a clinical anatomical diagnosis.
    """

    gates: dict[str, dict[str, Any]] = {}
    gates["paired_track_available"] = {"status": "PASS" if left and right else NOT_EVALUABLE}
    if not left or not right:
        return NOT_EVALUABLE, gates
    overlap_start = max(int(left.points[0]["series_index"]), int(right.points[0]["series_index"]))
    overlap_end = min(int(left.points[-1]["series_index"]), int(right.points[-1]["series_index"]))
    overlap_mm = max(0.0, (overlap_end - overlap_start) * float(spacing_zyx_mm[0]))
    minimum_overlap = float(config.get("minimum_bilateral_track_span_mm", 30.0))
    gates["bilateral_neck_overlap"] = {
        "status": "PASS" if overlap_mm >= minimum_overlap else NOT_EVALUABLE,
        "overlap_mm": overlap_mm,
        "required_mm": minimum_overlap,
    }
    pixel_spacing_mm = float(config.get("candidate_pixel_spacing_mm", spacing_zyx_mm[1]))
    maximum_diameter_mm = float(config.get("maximum_candidate_diameter_mm", 12.0))
    calibre_values = [
        2.0 * math.sqrt(max(float(point["area_px"]), 1.0) / math.pi) * pixel_spacing_mm
        for track in (left, right)
        for point in track.points
    ]
    calibre_ok = bool(calibre_values) and max(calibre_values) <= maximum_diameter_mm
    gates["neck_calibre_gate"] = {
        "status": "PASS" if calibre_ok else NOT_EVALUABLE,
        "maximum_candidate_diameter_mm": max(calibre_values) if calibre_values else None,
        "limit_mm": maximum_diameter_mm,
    }
    bone_limit = float(config.get("max_bone_context_fraction", 0.35))
    max_bone = max(
        float(point.get("bone_context_fraction", 0.0))
        for track in (left, right)
        for point in track.points
    )
    gates["bone_context_gate"] = {
        "status": "PASS" if max_bone <= bone_limit else NOT_EVALUABLE,
        "maximum_fraction": max_bone,
    }
    gates["proximal_large_vessel_trim"] = {
        "status": "PASS",
        "left_trimmed_points": left.trimmed_prefix_points,
        "right_trimmed_points": right.trimmed_prefix_points,
    }
    identity_status = "PASS" if all(gate["status"] == "PASS" for gate in gates.values()) else NOT_EVALUABLE
    return identity_status, gates


def _find_alternative_tracks(
    candidates: list[dict[str, Any]],
    side: str,
    spacing_z_mm: float,
    config: dict[str, float | int],
    primary: CandidateTrack | None,
) -> list[CandidateTrack]:
    """Retain persistent near-primary tracks as branch review candidates."""

    if primary is None:
        return []
    working = copy.deepcopy(candidates)
    alternatives: list[CandidateTrack] = []
    exclusion_px = float(config.get("alternative_track_exclusion_px", 6.0))
    z_tolerance = max(1, int(config.get("candidate_scan_stride_slices", 4)))
    minimum_span = float(config.get("minimum_branch_track_span_mm", 20.0))
    selected_paths = [primary.points]
    for _ in range(int(config.get("maximum_alternative_tracks", 3))):
        retained: list[dict[str, Any]] = []
        for candidate in working:
            near_selected = any(
                abs(int(candidate["series_index"]) - int(point["series_index"])) <= z_tolerance
                and math.hypot(
                    float(candidate["center_x_px"]) - float(point["x_px"]),
                    float(candidate["center_y_px"]) - float(point["y_px"]),
                )
                <= exclusion_px
                for path in selected_paths
                for point in path
            )
            if not near_selected:
                retained.append(candidate)
        working = retained
        if not working:
            break
        candidate_track = _track_candidates(working, side, spacing_z_mm, config)
        if candidate_track is None or candidate_track.track_span_mm < minimum_span:
            break
        alternatives.append(candidate_track)
        selected_paths.append(candidate_track.points)
    return alternatives


def locate_bilateral_candidates(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, float | int],
) -> LocalizationResult:
    """Search the complete volume and return bilateral candidate tracks."""

    if volume.ndim != 3:
        raise ValueError("volume must be a z/y/x array")
    stride = max(1, int(config["candidate_scan_stride_slices"]))
    candidates = {"image_left": [], "image_right": []}
    rejected: list[dict[str, Any]] = []
    for z_index in range(0, volume.shape[0], stride):
        for side in candidates:
            found, rejected_slice = _component_candidates(volume[z_index], z_index, side, config)
            candidates[side].extend(found)
            rejected.extend(rejected_slice)
    left = _track_candidates(candidates["image_left"], "image_left", float(spacing_zyx_mm[0]), config)
    right = _track_candidates(candidates["image_right"], "image_right", float(spacing_zyx_mm[0]), config)
    raw_left, raw_right = left, right
    common_start: int | None = None
    common_end: int | None = None
    common_span_mm = 0.0
    minimum_common_span_mm = float(config.get("minimum_bilateral_track_span_mm", 30.0))
    if raw_left and raw_right:
        common_start = max(int(raw_left.points[0]["series_index"]), int(raw_right.points[0]["series_index"]))
        common_end = min(int(raw_left.points[-1]["series_index"]), int(raw_right.points[-1]["series_index"]))
        common_span_mm = max(0.0, (common_end - common_start) * float(spacing_zyx_mm[0]))
        if common_start <= common_end:
            left = _clip_track_to_window(
                raw_left,
                common_start,
                common_end,
                float(spacing_zyx_mm[0]),
                minimum_common_span_mm,
            )
            right = _clip_track_to_window(
                raw_right,
                common_start,
                common_end,
                float(spacing_zyx_mm[0]),
                minimum_common_span_mm,
            )
    if left is not None and left.status != "PASS":
        rejected.append({"side": "image_left", "reason": "track_span_gate", "track_span_mm": left.track_span_mm})
    if right is not None and right.status != "PASS":
        rejected.append({"side": "image_right", "reason": "track_span_gate", "track_span_mm": right.track_span_mm})

    gates: dict[str, dict[str, Any]] = {
        "bilateral_tracks": {"status": "PASS" if left and right else NOT_EVALUABLE},
        "track_span": {
            "status": "PASS" if left and right and left.status == "PASS" and right.status == "PASS" else NOT_EVALUABLE,
            "left_mm": left.track_span_mm if left else None,
            "right_mm": right.track_span_mm if right else None,
        },
        "bilateral_common_scan_window": {
            "status": "PASS" if left and right and common_span_mm >= minimum_common_span_mm else NOT_EVALUABLE,
            "mode": "primary_track_overlap",
            "start_series_index": common_start,
            "end_series_index": common_end,
            "span_mm": common_span_mm,
            "required_mm": minimum_common_span_mm,
        },
    }
    separation_values: list[float] = []
    if left and right:
        left_by_z = {point["series_index"]: point for point in left.points}
        right_by_z = {point["series_index"]: point for point in right.points}
        for z_index in sorted(set(left_by_z) & set(right_by_z)):
            separation_values.append(
                math.hypot(
                    float(left_by_z[z_index]["x_px"]) - float(right_by_z[z_index]["x_px"]),
                    float(left_by_z[z_index]["y_px"]) - float(right_by_z[z_index]["y_px"]),
                )
            )
    median_separation = float(np.median(separation_values)) if separation_values else None
    separation_status = median_separation is not None and float(config["minimum_pair_distance_px"]) <= median_separation <= float(config["maximum_pair_distance_px"])
    gates["bilateral_pair_geometry"] = {
        "status": "PASS" if separation_status else NOT_EVALUABLE,
        "median_image_distance_px": median_separation,
        "overlap_samples": len(separation_values),
    }
    identity_status, identity_gates = _automatic_identity_gate(left, right, spacing_zyx_mm, config)
    gates.update({f"identity_{name}": value for name, value in identity_gates.items()})
    gates["automatic_carotid_identity"] = {"status": identity_status}
    anatomy_status = "PASS" if all(gate["status"] == "PASS" for gate in gates.values()) else NOT_EVALUABLE
    alternatives = {
        "image_left": _find_alternative_tracks(
            candidates["image_left"], "image_left", float(spacing_zyx_mm[0]), config, left
        ),
        "image_right": _find_alternative_tracks(
            candidates["image_right"], "image_right", float(spacing_zyx_mm[0]), config, right
        ),
    }
    if common_start is not None and common_end is not None:
        clipped_alternatives: dict[str, list[CandidateTrack]] = {"image_left": [], "image_right": []}
        for side, tracks in alternatives.items():
            for track in tracks:
                clipped = _clip_track_to_window(
                    track,
                    common_start,
                    common_end,
                    float(spacing_zyx_mm[0]),
                    float(config.get("minimum_branch_track_span_mm", 20.0)),
                )
                if clipped is not None:
                    clipped_alternatives[side].append(clipped)
        alternatives = clipped_alternatives
    accepted_tracks = [track for track in (left, right) if track is not None]
    mask = _rasterize_tracks(volume.shape, accepted_tracks)
    return LocalizationResult(
        status=anatomy_status,
        anatomy_gate_status=anatomy_status,
        mask=mask,
        left=left,
        right=right,
        rejected_confounds=rejected,
        gates=gates,
        identity_gate_status=identity_status,
        alternatives=alternatives,
    )
