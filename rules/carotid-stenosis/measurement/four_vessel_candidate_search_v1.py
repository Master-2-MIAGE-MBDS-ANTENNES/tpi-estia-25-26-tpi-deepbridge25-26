"""Automatic four-segment carotid candidate search for the rule MVP.

This module promotes existing bilateral candidate tracks into an explicit
review hypothesis: CCA trunks, a detected fork level, and the most persistent
cranial branch on each side as ICA candidates. The result is still a research
candidate and never a clinical anatomy confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np
from scipy import ndimage


VERSION = "four_vessel_candidate_search_v1"
NOT_EVALUABLE = "NOT_EVALUABLE"
FOUND = "CANDIDATE_FOUND"


@dataclass(frozen=True)
class SliceComponent:
    series_index: int
    x_px: float
    y_px: float
    area_px: int
    mean_hu: float
    max_hu: float
    bone_context_fraction: float


def _component_candidates(
    image: np.ndarray,
    series_index: int,
    side: str,
    low_hu: float,
    high_hu: float,
    bone_hu: float,
) -> list[SliceComponent]:
    """Return compact enhanced components inside the neck search window."""

    height, width = image.shape
    binary = (image >= low_hu) & (image <= high_hu)
    binary[: max(1, round(height * 0.12)), :] = False
    binary[round(height * 0.86) :, :] = False
    binary[:, : max(1, round(width * 0.12))] = False
    binary[:, round(width * 0.88) :] = False
    labels, count = ndimage.label(binary, structure=np.ones((3, 3), dtype=np.uint8))
    sizes = np.bincount(labels.ravel())
    objects = ndimage.find_objects(labels)
    bone = image >= bone_hu
    components: list[SliceComponent] = []

    for label_id in range(1, count + 1):
        area = int(sizes[label_id])
        if area < 10 or area > 450:
            continue
        region = objects[label_id - 1]
        if region is None:
            continue
        yy, xx = np.where(labels == label_id)
        center_x = float(xx.mean())
        center_y = float(yy.mean())
        if side == "image_left" and not 0.33 * width <= center_x < 0.50 * width:
            continue
        if side == "image_right" and not 0.50 * width < center_x <= 0.67 * width:
            continue
        if not 0.24 * height <= center_y <= 0.70 * height:
            continue
        ys, xs = region
        box_height = ys.stop - ys.start
        box_width = xs.stop - xs.start
        fill_ratio = area / max(box_height * box_width, 1)
        aspect_ratio = max(box_height / max(box_width, 1), box_width / max(box_height, 1))
        if fill_ratio < 0.12 or aspect_ratio > 5.0:
            continue
        radius = 6
        x0 = max(0, int(round(center_x)) - radius)
        x1 = min(width, int(round(center_x)) + radius + 1)
        y0 = max(0, int(round(center_y)) - radius)
        y1 = min(height, int(round(center_y)) + radius + 1)
        bone_fraction = float(bone[y0:y1, x0:x1].mean())
        if bone_fraction > 0.35:
            continue
        pixels = image[labels == label_id]
        components.append(
            SliceComponent(
                series_index=series_index,
                x_px=center_x,
                y_px=center_y,
                area_px=area,
                mean_hu=float(pixels.mean()),
                max_hu=float(pixels.max()),
                bone_context_fraction=bone_fraction,
            )
        )
    return components


def _build_component_index(
    volume: np.ndarray,
    z_stride: int,
    low_hu: float,
    high_hu: float,
    bone_hu: float,
) -> dict[int, dict[str, list[SliceComponent]]]:
    index: dict[int, dict[str, list[SliceComponent]]] = {}
    for series_index in range(0, volume.shape[0], z_stride):
        index[series_index] = {
            side: _component_candidates(volume[series_index], series_index, side, low_hu, high_hu, bone_hu)
            for side in ("image_left", "image_right")
        }
    return index


def _as_component(point: dict[str, Any]) -> SliceComponent:
    return SliceComponent(
        series_index=int(point["series_index"]),
        x_px=float(point.get("x_px", point.get("x", 0.0))),
        y_px=float(point.get("y_px", point.get("y", 0.0))),
        area_px=int(round(float(point.get("area_px", 20.0)))),
        mean_hu=float(point.get("mean_hu", 300.0)),
        max_hu=float(point.get("max_hu", point.get("mean_hu", 300.0))),
        bone_context_fraction=float(point.get("bone_context_fraction", 0.0)),
    )


def _serialize_point(component: SliceComponent, spacing_xy_mm: float, segment: str) -> dict[str, Any]:
    diameter_proxy = 2.0 * math.sqrt(max(component.area_px, 1) / math.pi) * spacing_xy_mm
    return {
        "series_index": component.series_index,
        "x_px": round(component.x_px, 4),
        "y_px": round(component.y_px, 4),
        "area_px": component.area_px,
        "mean_hu": round(component.mean_hu, 4),
        "max_hu": round(component.max_hu, 4),
        "bone_context_fraction": round(component.bone_context_fraction, 6),
        "diameter_proxy_mm": round(diameter_proxy, 4),
        "segment": segment,
    }


def _distance(first: SliceComponent, second: SliceComponent) -> float:
    return math.hypot(first.x_px - second.x_px, first.y_px - second.y_px)


def _nearest_root_component(
    components: list[SliceComponent],
    previous: SliceComponent,
    central_min_x: float,
    central_max_x: float,
    image_height: int,
) -> SliceComponent | None:
    eligible = [
        component
        for component in components
        if central_min_x <= component.x_px <= central_max_x
        and 0.36 * image_height <= component.y_px <= 0.68 * image_height
    ]
    scored: list[tuple[float, SliceComponent]] = []
    for component in eligible:
        distance = _distance(component, previous)
        area_ratio = max(component.area_px, previous.area_px) / max(min(component.area_px, previous.area_px), 1)
        if distance > 18.0 or area_ratio > 10.0:
            continue
        score = (
            distance
            + 0.004 * abs(component.mean_hu - previous.mean_hu)
            + 0.22 * abs(math.log(area_ratio))
            - 0.0015 * component.mean_hu
        )
        scored.append((score, component))
    return min(scored, key=lambda item: item[0])[1] if scored else None


def _extend_cca(
    primary_points: list[dict[str, Any]],
    component_index: dict[int, dict[str, list[SliceComponent]]],
    side: str,
    fork_search_end: int,
    z_stride: int,
    image_shape_yx: tuple[int, int],
) -> list[SliceComponent]:
    """Keep the automatic primary track central and extend it toward the fork."""

    points = [_as_component(point) for point in primary_points]
    if not points:
        return []
    previous = points[-1]
    height, width = [float(value) for value in image_shape_yx]
    central_min_x, central_max_x = (0.34 * width, 0.50 * width) if side == "image_left" else (0.50 * width, 0.66 * width)
    for series_index in range(previous.series_index + z_stride, fork_search_end + 1, z_stride):
        candidates = component_index.get(series_index, {}).get(side, [])
        next_component = _nearest_root_component(
            candidates,
            previous,
            central_min_x,
            central_max_x,
            int(height),
        )
        if next_component is not None:
            points.append(next_component)
            previous = next_component
    return points


def _fork_pair(
    components: list[SliceComponent],
    root: SliceComponent,
    side: str,
) -> tuple[tuple[SliceComponent, SliceComponent], float] | None:
    candidates = [
        component
        for component in components
        if component.mean_hu >= 450.0
        and 15 <= component.area_px <= 400
        and _distance(component, root) <= 62.0
    ]
    pairs: list[tuple[float, tuple[SliceComponent, SliceComponent]]] = []
    for index, first in enumerate(candidates):
        for second in candidates[index + 1 :]:
            separation = _distance(first, second)
            if not 12.0 <= separation <= 58.0:
                continue
            root_distance = _distance(first, root) + _distance(second, root)
            score = (
                first.mean_hu
                + second.mean_hu
                + 1.8 * math.sqrt(first.area_px * second.area_px)
                - 3.0 * root_distance
                + 12.0 * min(first.bone_context_fraction, second.bone_context_fraction)
            )
            pairs.append((score, (first, second)))
    if not pairs:
        return None
    return max(pairs, key=lambda item: item[0])


def _branch_path(
    start: SliceComponent,
    component_index: dict[int, dict[str, list[SliceComponent]]],
    side: str,
    max_series_index: int,
    z_stride: int,
) -> list[SliceComponent]:
    path = [start]
    previous = start
    for series_index in range(start.series_index + z_stride, max_series_index + 1, z_stride):
        candidates = [
            component
            for component in component_index.get(series_index, {}).get(side, [])
            if component.mean_hu >= 300.0
        ]
        scored: list[tuple[float, SliceComponent]] = []
        for component in candidates:
            distance = _distance(component, previous)
            area_ratio = max(component.area_px, previous.area_px) / max(min(component.area_px, previous.area_px), 1)
            if distance > 35.0 or area_ratio > 12.0:
                continue
            score = (
                distance
                + 0.006 * abs(component.mean_hu - previous.mean_hu)
                + 0.24 * abs(math.log(area_ratio))
                - 0.002 * component.mean_hu
            )
            scored.append((score, component))
        if scored:
            previous = min(scored, key=lambda item: item[0])[1]
            path.append(previous)
    return path


def _branch_quality(path: list[SliceComponent], spacing_z_mm: float) -> float:
    if len(path) < 2:
        return 0.0
    span = (path[-1].series_index - path[0].series_index) * spacing_z_mm
    mean_hu = sum(point.mean_hu for point in path) / len(path)
    return span * (0.4 + mean_hu / 1000.0) + 0.5 * len(path)


def _root_at(root: list[SliceComponent], series_index: int) -> SliceComponent:
    return min(root, key=lambda point: abs(point.series_index - series_index))


def search_four_vessel_candidates(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    primary_tracks: dict[str, list[dict[str, Any]]],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Find bilateral CCA trunks and the strongest cranial branch per side."""

    config = config or {}
    z_stride = int(config.get("four_vessel_z_stride", 4))
    low_hu = float(config.get("four_vessel_low_hu", 150.0))
    high_hu = float(config.get("four_vessel_high_hu", 1300.0))
    bone_hu = float(config.get("bone_hu", 1400.0))
    spacing_z_mm, spacing_y_mm, spacing_x_mm = [float(value) for value in spacing_zyx_mm]
    component_index = _build_component_index(volume, z_stride, low_hu, high_hu, bone_hu)
    search_end = min(volume.shape[0] - z_stride, int(config.get("four_vessel_fork_search_end", 760)))
    branch_end = min(volume.shape[0] - z_stride, int(config.get("four_vessel_branch_search_end", 900)))

    roots: dict[str, list[SliceComponent]] = {}
    for side in ("image_left", "image_right"):
        roots[side] = _extend_cca(
            primary_tracks.get(side, []),
            component_index,
            side,
            search_end,
            z_stride,
            (volume.shape[1], volume.shape[2]),
        )

    fork_candidates: list[tuple[float, int, dict[str, Any]]] = []
    for series_index in range(max(0, search_end - 160), search_end + 1, z_stride):
        side_pairs: dict[str, tuple[SliceComponent, SliceComponent]] = {}
        pair_score = 0.0
        for side in ("image_left", "image_right"):
            root = _root_at(roots[side], series_index) if roots[side] else None
            if root is None:
                break
            pair = _fork_pair(component_index.get(series_index, {}).get(side, []), root, side)
            if pair is None:
                break
            pair_score += pair[0]
            side_pairs[side] = pair[1]
        if len(side_pairs) == 2:
            fork_candidates.append((pair_score, series_index, side_pairs))

    if not fork_candidates:
        return {
            "version": VERSION,
            "status": NOT_EVALUABLE,
            "anatomy_status": "UNVERIFIED",
            "tracks": [],
            "bifurcations": {},
            "gates": {"bilateral_fork_candidate": {"status": NOT_EVALUABLE}},
            "warnings": ["No paired fork candidate passed the geometric search gates."],
        }

    _, fork_series_index, side_pairs = max(fork_candidates, key=lambda item: item[0])
    tracks: list[dict[str, Any]] = []
    bifurcations: dict[str, dict[str, Any]] = {}
    branch_evidence: dict[str, Any] = {}
    for side in ("image_left", "image_right"):
        pair = side_pairs[side]
        root = roots[side]
        root_points = [point for point in root if point.series_index <= fork_series_index]
        branch_paths = [_branch_path(start, component_index, side, branch_end, z_stride) for start in pair]
        branch_paths = sorted(branch_paths, key=lambda path: _branch_quality(path, spacing_z_mm), reverse=True)
        selected_branch = branch_paths[0]
        reference_branch = branch_paths[1] if len(branch_paths) > 1 else []
        side_label = "left" if side == "image_left" else "right"
        bifurcations[side_label] = {
            "series_index": fork_series_index,
            "x_px": round(sum(point.x_px for point in pair) / 2.0, 4),
            "y_px": round(sum(point.y_px for point in pair) / 2.0, 4),
            "pair_separation_px": round(_distance(pair[0], pair[1]), 4),
            "source_components": [_serialize_point(point, spacing_x_mm, "bifurcation_candidate") for point in pair],
        }
        tracks.extend(
            [
                {
                    "id": f"{side_label}_cca_candidate",
                    "side": side,
                    "segment": "CCA",
                    "role": "target",
                    "status": FOUND if len(root_points) >= 12 else NOT_EVALUABLE,
                    "points": [_serialize_point(point, spacing_x_mm, "CCA") for point in root_points],
                },
                {
                    "id": f"{side_label}_ica_candidate",
                    "side": side,
                    "segment": "ICA",
                    "role": "target",
                    "status": FOUND if len(selected_branch) >= 8 else NOT_EVALUABLE,
                    "points": [_serialize_point(point, spacing_x_mm, "ICA") for point in selected_branch],
                },
            ]
        )
        if reference_branch:
            tracks.append(
                {
                    "id": f"{side_label}_eca_reference",
                    "side": side,
                    "segment": "ECA",
                    "role": "reference",
                    "status": "REFERENCE_ONLY",
                    "points": [_serialize_point(point, spacing_x_mm, "ECA") for point in reference_branch],
                }
            )
        branch_evidence[side_label] = {
            "candidate_branch_count": len(branch_paths),
            "selected_ica_span_mm": round((selected_branch[-1].series_index - selected_branch[0].series_index) * spacing_z_mm, 4) if selected_branch else 0.0,
            "selected_ica_mean_hu": round(sum(point.mean_hu for point in selected_branch) / len(selected_branch), 4) if selected_branch else None,
            "reference_eca_span_mm": round((reference_branch[-1].series_index - reference_branch[0].series_index) * spacing_z_mm, 4) if reference_branch else 0.0,
        }

    target_tracks = [track for track in tracks if track["role"] == "target"]
    four_found = len(target_tracks) == 4 and all(track["status"] == FOUND for track in target_tracks)
    return {
        "version": VERSION,
        "status": FOUND if four_found else NOT_EVALUABLE,
        "anatomy_status": "CANDIDATE_ONLY",
        "fork_series_index": fork_series_index,
        "tracks": tracks,
        "bifurcations": bifurcations,
        "branch_evidence": branch_evidence,
        "gates": {
            "bilateral_cca_candidates": {"status": "PASS" if all(any(t["id"] == f"{side}_cca_candidate" and t["status"] == FOUND for t in tracks) for side in ("left", "right")) else NOT_EVALUABLE},
            "bilateral_ica_candidates": {"status": "PASS" if all(any(t["id"] == f"{side}_ica_candidate" and t["status"] == FOUND for t in tracks) for side in ("left", "right")) else NOT_EVALUABLE},
            "bilateral_fork_candidate": {"status": "PASS"},
            "four_target_segments": {"status": "PASS" if four_found else NOT_EVALUABLE, "count": len(target_tracks)},
            "medical_anatomy_confirmation": {"status": NOT_EVALUABLE},
        },
        "warnings": [
            "CCA and ICA labels are automatic structural candidates, not medical confirmation.",
            "The diameter value is an equivalent-area proxy until a validated lumen boundary and orthogonal profile pass.",
            "ECA tracks are retained as gray topology references and are not counted in the four target segments.",
        ],
    }
