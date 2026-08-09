"""Automatic bilateral CCA/ICA candidate search from a complete CTA volume.

The previous four-vessel search promoted an existing pair of heuristic tracks
and selected a branch from one slice.  This module builds its own slice
components, links a bilateral common-carotid pair with a dynamic program, and
then links two cranial branch hypotheses from the same fork neighborhood.

The output is an auditable *candidate* geometry.  It is not a clinical
anatomical annotation: a final release still needs a validated lumen boundary
and an explicit anatomy review gate.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable

import numpy as np
from scipy import ndimage


VERSION = "four_vessel_search_v2"
FOUND = "CANDIDATE_FOUND"
NOT_EVALUABLE = "NOT_EVALUABLE"


@dataclass(frozen=True)
class Frame:
    x_px: float
    vertebra_y_px: float


@dataclass(frozen=True)
class Component:
    series_index: int
    x_px: float
    y_px: float
    area_px: int
    mean_hu: float
    max_hu: float
    fill_ratio: float
    aspect_ratio: float
    bone_context_fraction: float
    component_score: float


@dataclass(frozen=True)
class PairState:
    left: Component
    right: Component
    score: float


def _config_value(config: dict[str, Any], key: str, default: Any) -> Any:
    value = config.get(key, default)
    return value


def _relative_z_range(volume_length: int, config: dict[str, Any], key: str, default: tuple[float, float]) -> tuple[int, int]:
    raw = _config_value(config, key, default)
    start = max(0, min(volume_length - 1, round(volume_length * float(raw[0]))))
    end = max(start, min(volume_length - 1, round(volume_length * float(raw[1]))))
    return start, end


def _vertebra_frame(image: np.ndarray, bone_hu: float, fallback_x: float) -> Frame:
    """Estimate the posterior vertebral center without a vessel coordinate."""

    height, width = image.shape
    mask = image >= bone_hu
    mask[: round(height * 0.42), :] = False
    mask[round(height * 0.92) :, :] = False
    mask[:, : round(width * 0.22)] = False
    mask[:, round(width * 0.78) :] = False
    labels, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    if count == 0:
        return Frame(fallback_x, height * 0.70)
    sizes = np.bincount(labels.ravel())
    candidates: list[tuple[float, float, float]] = []
    for label_id in range(1, count + 1):
        area = int(sizes[label_id])
        if area < max(12, round(height * width * 0.002)):
            continue
        yy, xx = np.where(labels == label_id)
        if len(xx) == 0:
            continue
        center_x = float(xx.mean())
        center_y = float(yy.mean())
        centrality = math.exp(-abs(center_x - fallback_x) / max(width * 0.12, 1.0))
        posteriority = min(1.0, max(0.0, (center_y / height - 0.42) / 0.45))
        score = area * (0.55 + 0.45 * centrality) * (0.55 + 0.45 * posteriority)
        candidates.append((score, center_x, center_y))
    if not candidates:
        return Frame(fallback_x, height * 0.70)
    _, center_x, center_y = max(candidates, key=lambda item: item[0])
    return Frame(center_x, center_y)


def _smooth_frames(frames: list[Frame], window: int = 9) -> list[Frame]:
    """Smooth occasional bone-component switches while preserving slice order."""

    if not frames:
        return []
    x = ndimage.median_filter(np.asarray([frame.x_px for frame in frames]), size=window, mode="nearest")
    y = ndimage.median_filter(np.asarray([frame.vertebra_y_px for frame in frames]), size=window, mode="nearest")
    return [Frame(float(a), float(b)) for a, b in zip(x, y)]


def _component_score(
    x_px: float,
    y_px: float,
    area_px: int,
    mean_hu: float,
    fill_ratio: float,
    aspect_ratio: float,
    bone_context_fraction: float,
    frame: Frame,
    height: int,
    width: int,
) -> float:
    """Score a compact contrast-filled candidate in the neck corridor."""

    dx = abs(x_px - frame.x_px)
    dy = frame.vertebra_y_px - y_px
    position_score = math.exp(-abs(dx - width * 0.14) / max(width * 0.13, 1.0))
    position_score *= math.exp(-abs(dy - height * 0.10) / max(height * 0.18, 1.0))
    signal_score = math.exp(-abs(mean_hu - 430.0) / 420.0)
    area_score = math.exp(-abs(math.log(max(area_px, 1) / 45.0)) / 2.0)
    compact_score = min(1.0, fill_ratio / 0.50) * math.exp(-max(0.0, aspect_ratio - 2.5) / 2.0)
    bone_penalty = max(0.0, 1.0 - bone_context_fraction / 0.45)
    return float(
        0.30 * position_score
        + 0.28 * signal_score
        + 0.20 * area_score
        + 0.14 * compact_score
        + 0.08 * bone_penalty
    )


def _slice_components(
    image: np.ndarray,
    series_index: int,
    frame: Frame,
    low_hu: float,
    high_hu: float,
    bone_hu: float,
    min_area_px: int,
    max_area_px: int,
) -> list[Component]:
    height, width = image.shape
    mask = (image >= low_hu) & (image <= high_hu)
    margin_y = max(3, round(height * 0.08))
    margin_x = max(3, round(width * 0.08))
    mask[:margin_y, :] = False
    mask[height - margin_y :, :] = False
    mask[:, :margin_x] = False
    mask[:, width - margin_x :] = False
    labels, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    sizes = np.bincount(labels.ravel())
    objects = ndimage.find_objects(labels)
    components: list[Component] = []
    for label_id in range(1, count + 1):
        area = int(sizes[label_id])
        if area < min_area_px or area > max_area_px:
            continue
        region = objects[label_id - 1]
        if region is None:
            continue
        yy, xx = np.where(labels == label_id)
        if len(xx) == 0:
            continue
        center_x = float(xx.mean())
        center_y = float(yy.mean())
        if not 0.18 * width <= center_x <= 0.82 * width:
            continue
        if not 0.18 * height <= center_y <= 0.82 * height:
            continue
        ys, xs = region
        box_height = ys.stop - ys.start
        box_width = xs.stop - xs.start
        fill_ratio = area / max(box_height * box_width, 1)
        aspect_ratio = max(box_height / max(box_width, 1), box_width / max(box_height, 1))
        if fill_ratio < 0.12 or aspect_ratio > 7.0:
            continue
        radius = 6
        x0 = max(0, round(center_x) - radius)
        x1 = min(width, round(center_x) + radius + 1)
        y0 = max(0, round(center_y) - radius)
        y1 = min(height, round(center_y) + radius + 1)
        bone_context = float((image[y0:y1, x0:x1] >= bone_hu).mean())
        pixels = image[labels == label_id]
        mean_hu = float(pixels.mean())
        score = _component_score(
            center_x,
            center_y,
            area,
            mean_hu,
            fill_ratio,
            aspect_ratio,
            bone_context,
            frame,
            height,
            width,
        )
        components.append(
            Component(
                series_index=series_index,
                x_px=center_x,
                y_px=center_y,
                area_px=area,
                mean_hu=mean_hu,
                max_hu=float(pixels.max()),
                fill_ratio=float(fill_ratio),
                aspect_ratio=float(aspect_ratio),
                bone_context_fraction=bone_context,
                component_score=score,
            )
        )
    return components


def _side_components(components: Iterable[Component], frame: Frame, side: str) -> list[Component]:
    if side == "image_left":
        return [component for component in components if component.x_px < frame.x_px - 5.0]
    return [component for component in components if component.x_px > frame.x_px + 5.0]


def _pair_states(components: list[Component], frame: Frame, width: int) -> list[PairState]:
    left = _side_components(components, frame, "image_left")
    right = _side_components(components, frame, "image_right")
    states: list[PairState] = []
    for left_component in left:
        for right_component in right:
            separation = right_component.x_px - left_component.x_px
            if not 24.0 <= separation <= width * 0.60:
                continue
            if abs(left_component.y_px - right_component.y_px) > 35.0:
                continue
            left_offset = frame.x_px - left_component.x_px
            right_offset = right_component.x_px - frame.x_px
            if min(left_offset, right_offset) < width * 0.055:
                continue
            symmetry = math.exp(-abs(left_offset - right_offset) / max(width * 0.18, 1.0))
            y_symmetry = math.exp(-abs(left_component.y_px - right_component.y_px) / 24.0)
            score = (
                0.36 * (left_component.component_score + right_component.component_score) / 2.0
                + 0.28 * symmetry
                + 0.18 * y_symmetry
                + 0.18 * math.exp(-abs(separation - width * 0.23) / max(width * 0.25, 1.0))
            )
            states.append(PairState(left_component, right_component, float(score)))
    return sorted(states, key=lambda state: state.score, reverse=True)[:80]


def _component_distance(first: Component, second: Component) -> float:
    return math.hypot(first.x_px - second.x_px, first.y_px - second.y_px)


def _pair_transition(previous: PairState, current: PairState, gap: int) -> float | None:
    left_step = _component_distance(previous.left, current.left)
    right_step = _component_distance(previous.right, current.right)
    max_step = 13.0 + 5.0 * max(0, gap - 1)
    if max(left_step, right_step) > max_step:
        return None
    left_ratio = max(previous.left.area_px, current.left.area_px) / max(min(previous.left.area_px, current.left.area_px), 1)
    right_ratio = max(previous.right.area_px, current.right.area_px) / max(min(previous.right.area_px, current.right.area_px), 1)
    if max(left_ratio, right_ratio) > 10.0:
        return None
    separation_delta = abs(
        (current.right.x_px - current.left.x_px)
        - (previous.right.x_px - previous.left.x_px)
    )
    if separation_delta > 20.0 + 10.0 * max(0, gap - 1):
        return None
    smoothness = math.exp(-max(left_step, right_step) / 12.0)
    area_stability = math.exp(-(abs(math.log(left_ratio)) + abs(math.log(right_ratio))) / 3.0)
    return 0.75 * smoothness + 0.25 * area_stability


def _best_pair_path(
    states_by_z: dict[int, list[PairState]],
    start_z: int,
    end_z: int,
    z_stride: int,
    max_gap_steps: int,
) -> list[PairState]:
    z_values = [z for z in sorted(states_by_z) if start_z <= z <= end_z and states_by_z[z]]
    best: dict[tuple[int, int], tuple[float, list[PairState]]] = {}
    for z in z_values:
        for state_index, state in enumerate(states_by_z[z]):
            score = 0.85 * state.score + 0.55
            path = [state]
            for previous_z in reversed(z_values):
                if previous_z >= z:
                    continue
                gap_steps = round((z - previous_z) / max(z_stride, 1))
                if gap_steps > max_gap_steps:
                    break
                for previous_index, previous_state in enumerate(states_by_z[previous_z]):
                    transition = _pair_transition(previous_state, state, gap_steps)
                    if transition is None:
                        continue
                    previous = best.get((previous_z, previous_index))
                    if previous is None:
                        continue
                    candidate_score = previous[0] + 0.85 * state.score + transition + 0.25 * (gap_steps == 1)
                    if candidate_score > score:
                        score = candidate_score
                        path = previous[1] + [state]
            best[(z, state_index)] = (score, path)
    if not best:
        return []
    _, path = max(best.values(), key=lambda item: (len(item[1]), item[0]))
    return path


def _single_transition(previous: Component, current: Component, gap: int, first_step: bool = False) -> float | None:
    distance = _component_distance(previous, current)
    max_step = 28.0 if first_step else 14.0 + 5.0 * max(0, gap - 1)
    if distance > max_step:
        return None
    area_ratio = max(previous.area_px, current.area_px) / max(min(previous.area_px, current.area_px), 1)
    if area_ratio > (14.0 if first_step else 10.0):
        return None
    return math.exp(-distance / (15.0 if first_step else 11.0)) * math.exp(-abs(math.log(area_ratio)) / 3.0)


def _beam_path(
    start: Component,
    candidates_by_z: dict[int, list[Component]],
    end_z: int,
    z_stride: int,
    beam_width: int = 32,
    max_gap_steps: int = 8,
) -> list[Component]:
    """Link a cranial branch while retaining a bounded set of alternatives."""

    paths: list[tuple[float, list[Component], int]] = [(0.75 + start.component_score, [start], 0)]
    for z in sorted(z for z in candidates_by_z if start.series_index < z <= end_z):
        next_paths: list[tuple[float, list[Component], int]] = []
        for score, path, gap in paths:
            previous = path[-1]
            next_gap_steps = round((z - previous.series_index) / max(z_stride, 1))
            if next_gap_steps <= max_gap_steps:
                next_paths.append((score - 0.08 * next_gap_steps, path, next_gap_steps))
            for component in candidates_by_z[z]:
                transition = _single_transition(previous, component, next_gap_steps, first_step=len(path) == 1)
                if transition is None:
                    continue
                next_paths.append(
                    (
                        score + 0.90 * component.component_score + transition + 0.50,
                        path + [component],
                        0,
                    )
                )
        if not next_paths:
            break
        # Keep only the best path per coarse endpoint bucket, then cap the beam.
        buckets: dict[tuple[int, int], tuple[float, list[Component], int]] = {}
        for item in next_paths:
            last = item[1][-1]
            key = (round(last.x_px / 4), round(last.y_px / 4))
            if key not in buckets or item[0] > buckets[key][0]:
                buckets[key] = item
        paths = sorted(buckets.values(), key=lambda item: item[0], reverse=True)[:beam_width]
    if not paths:
        return []
    return max(paths, key=lambda item: (len(item[1]), item[0]))[1]


def _branch_pair_states(
    components: list[Component],
    frame: Frame,
    side: str,
    root: Component,
    min_start_distance: float,
    max_start_distance: float,
    min_start_hu: float,
    min_start_separation: float,
) -> list[PairState]:
    """Build two separated branch starts that are distinct from the CCA root."""

    candidates = [
        component
        for component in _side_components(components, frame, side)
        if min_start_distance <= _component_distance(component, root) <= max_start_distance
        and component.mean_hu >= min_start_hu
    ]
    candidates = sorted(candidates, key=lambda item: item.component_score, reverse=True)[:16]
    states: list[PairState] = []
    for index, first in enumerate(candidates):
        for second in candidates[index + 1 :]:
            ordered = sorted((first, second), key=lambda item: item.x_px)
            separation = _component_distance(ordered[0], ordered[1])
            if not min_start_separation <= separation <= 75.0:
                continue
            root_distance = (_component_distance(first, root) + _component_distance(second, root)) / 2.0
            separation_score = math.exp(-abs(separation - 20.0) / 24.0)
            score = (
                0.48 * (ordered[0].component_score + ordered[1].component_score) / 2.0
                + 0.30 * separation_score
                + 0.22 * math.exp(-root_distance / 24.0)
            )
            states.append(PairState(ordered[0], ordered[1], float(score)))
    return sorted(states, key=lambda state: state.score, reverse=True)[:80]


def _same_side_pair_transition(previous: PairState, current: PairState, gap: int) -> float | None:
    """Link a pair without allowing the two branches to collapse into one."""

    left_step = _component_distance(previous.left, current.left)
    right_step = _component_distance(previous.right, current.right)
    max_step = 30.0 + 7.0 * max(0, gap - 1)
    if max(left_step, right_step) > max_step:
        return None
    left_ratio = max(previous.left.area_px, current.left.area_px) / max(min(previous.left.area_px, current.left.area_px), 1)
    right_ratio = max(previous.right.area_px, current.right.area_px) / max(min(previous.right.area_px, current.right.area_px), 1)
    if max(left_ratio, right_ratio) > 14.0:
        return None
    previous_separation = _component_distance(previous.left, previous.right)
    current_separation = _component_distance(current.left, current.right)
    if current_separation < 12.0:
        return None
    if abs(current_separation - previous_separation) > 24.0 + 10.0 * max(0, gap - 1):
        return None
    smoothness = math.exp(-max(left_step, right_step) / 15.0)
    area_stability = math.exp(-(abs(math.log(left_ratio)) + abs(math.log(right_ratio))) / 3.5)
    separation_stability = math.exp(-abs(current_separation - previous_separation) / 18.0)
    return 0.55 * smoothness + 0.25 * area_stability + 0.20 * separation_stability


def _same_side_pair_path(
    start_states: list[PairState],
    components_by_z: dict[int, list[Component]],
    frame_by_z: dict[int, Frame],
    side: str,
    start_z: int,
    end_z: int,
    z_stride: int,
    max_gap_steps: int,
) -> tuple[list[Component], list[Component], float] | None:
    """Find a persistent, separated branch pair from one fork slice."""

    if not start_states:
        return None
    states_by_z: dict[int, list[PairState]] = {start_z: start_states}
    for z in sorted(value for value in components_by_z if start_z < value <= end_z):
        candidates = _side_components(components_by_z[z], frame_by_z[z], side)
        pairs: list[PairState] = []
        candidates = sorted(candidates, key=lambda item: item.component_score, reverse=True)[:18]
        for index, first in enumerate(candidates):
            for second in candidates[index + 1 :]:
                ordered = sorted((first, second), key=lambda item: item.x_px)
                separation = _component_distance(ordered[0], ordered[1])
                if not 6.0 <= separation <= 90.0:
                    continue
                score = (
                    0.62 * (ordered[0].component_score + ordered[1].component_score) / 2.0
                    + 0.38 * math.exp(-abs(separation - 20.0) / 28.0)
                )
                pairs.append(PairState(ordered[0], ordered[1], float(score)))
        states_by_z[z] = sorted(pairs, key=lambda state: state.score, reverse=True)[:80]

    z_values = sorted(z for z in states_by_z if states_by_z[z])
    best: dict[tuple[int, int], tuple[float, list[PairState]]] = {}
    for state_index, state in enumerate(states_by_z[start_z]):
        best[(start_z, state_index)] = (0.9 * state.score + 0.85, [state])
    for z in z_values:
        if z <= start_z:
            continue
        for state_index, state in enumerate(states_by_z[z]):
            current_best: tuple[float, list[PairState]] | None = None
            for previous_z in reversed(z_values):
                if previous_z >= z:
                    continue
                gap = round((z - previous_z) / max(z_stride, 1))
                if gap > max_gap_steps:
                    break
                for previous_index, previous_state in enumerate(states_by_z[previous_z]):
                    previous = best.get((previous_z, previous_index))
                    if previous is None:
                        continue
                    transition = _same_side_pair_transition(previous_state, state, gap)
                    if transition is None:
                        continue
                    candidate = (
                        previous[0] + 0.9 * state.score + transition + 0.28 * (gap == 1),
                        previous[1] + [state],
                    )
                    if current_best is None or candidate[0] > current_best[0]:
                        current_best = candidate
            if current_best is not None:
                best[(z, state_index)] = current_best
    if not best:
        return None
    score, path = max(best.values(), key=lambda item: (len(item[1]), item[0]))
    first = [state.left for state in path]
    second = [state.right for state in path]
    return first, second, score


def _select_ica_path(paths: list[list[Component]], frame: Frame) -> tuple[list[Component], list[Component]]:
    """Prefer the cranial, posterior branch as the ICA hypothesis."""

    if len(paths) < 2:
        return (paths[0], []) if paths else ([], [])
    def identity_score(path: list[Component]) -> float:
        if not path:
            return -math.inf
        median_y = float(np.median([item.y_px for item in path]))
        span = (path[-1].series_index - path[0].series_index) * 0.3
        signal = float(np.mean([item.component_score for item in path]))
        posterior = math.exp(-abs((frame.vertebra_y_px - median_y) - 15.0) / 45.0)
        return 0.45 * span / 45.0 + 0.30 * posterior + 0.25 * signal
    ordered = sorted(paths, key=identity_score, reverse=True)
    return ordered[0], ordered[1]


def _branch_pair_score(
    first: list[Component],
    second: list[Component],
    fork_component_distance: float,
    spacing_z_mm: float,
) -> float:
    if not first or not second:
        return -math.inf
    first_span = (first[-1].series_index - first[0].series_index) * spacing_z_mm
    second_span = (second[-1].series_index - second[0].series_index) * spacing_z_mm
    first_mean = sum(item.component_score for item in first) / len(first)
    second_mean = sum(item.component_score for item in second) / len(second)
    common = {item.series_index: item for item in first}
    separations: list[float] = []
    for item in second:
        other = common.get(item.series_index)
        if other is not None:
            separations.append(_component_distance(other, item))
    median_separation = float(np.median(separations)) if separations else 0.0
    if median_separation < 12.0:
        return -math.inf
    return (
        0.42 * min(first_span, second_span) / 45.0
        + 0.16 * (first_mean + second_mean)
        + 0.20 * min(len(first), len(second)) / 20.0
        + 0.12 * min(median_separation / 20.0, 1.0)
        - 0.10 * min(fork_component_distance / 25.0, 2.0)
    )


def _serialize_component(component: Component, spacing_xy_mm: float, segment: str, role: str) -> dict[str, Any]:
    diameter_proxy = 2.0 * math.sqrt(max(component.area_px, 1) / math.pi) * spacing_xy_mm
    return {
        "series_index": component.series_index,
        "x_px": round(component.x_px, 4),
        "y_px": round(component.y_px, 4),
        "area_px": component.area_px,
        "mean_hu": round(component.mean_hu, 4),
        "max_hu": round(component.max_hu, 4),
        "fill_ratio": round(component.fill_ratio, 6),
        "aspect_ratio": round(component.aspect_ratio, 6),
        "bone_context_fraction": round(component.bone_context_fraction, 6),
        "candidate_score": round(component.component_score, 6),
        "diameter_proxy_mm": round(diameter_proxy, 4),
        "segment": segment,
        "role": role,
    }


def _serialize_track(
    points: list[Component],
    spacing_xy_mm: float,
    spacing_z_mm: float,
    segment: str,
    role: str,
    status: str = FOUND,
) -> dict[str, Any]:
    return {
        "segment": segment,
        "role": role,
        "status": status if points else NOT_EVALUABLE,
        "point_count": len(points),
        "start_series_index": points[0].series_index if points else None,
        "end_series_index": points[-1].series_index if points else None,
        "span_mm_proxy": round((points[-1].series_index - points[0].series_index) * spacing_z_mm, 4) if points else 0.0,
        "points": [_serialize_component(point, spacing_xy_mm, segment, role) for point in points],
    }


def _nearest_component(points: list[Component], series_index: int) -> Component | None:
    return min(points, key=lambda point: abs(point.series_index - series_index)) if points else None


def search_four_vessels_v2(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return bilateral CCA and ICA candidate tracks from the complete volume."""

    if volume.ndim != 3:
        raise ValueError("volume must be a z/y/x array")
    config = config or {}
    z_stride = max(1, int(_config_value(config, "z_stride", 2)))
    low_hu = float(_config_value(config, "low_hu", 200.0))
    high_hu = float(_config_value(config, "high_hu", 1300.0))
    bone_hu = float(_config_value(config, "bone_hu", 1400.0))
    min_area = int(_config_value(config, "min_area_px", 5))
    max_area = int(_config_value(config, "max_area_px", 350))
    spacing_z, spacing_y, spacing_x = [float(value) for value in spacing_zyx_mm]
    height, width = volume.shape[1:]
    fallback_x = width / 2.0

    frames = [
        _vertebra_frame(volume[z], bone_hu, fallback_x)
        for z in range(0, volume.shape[0], z_stride)
    ]
    frames = _smooth_frames(frames)
    frame_by_z = {z: frames[index] for index, z in enumerate(range(0, volume.shape[0], z_stride))}

    components_by_z: dict[int, list[Component]] = {}
    pair_states_by_z: dict[int, list[PairState]] = {}
    for z in range(0, volume.shape[0], z_stride):
        components = _slice_components(
            volume[z],
            z,
            frame_by_z[z],
            low_hu,
            high_hu,
            bone_hu,
            min_area,
            max_area,
        )
        components_by_z[z] = components
        pair_states_by_z[z] = _pair_states(components, frame_by_z[z], width)

    cca_start, cca_end = _relative_z_range(volume.shape[0], config, "cca_z_ratio", (0.22, 0.58))
    branch_start, branch_end = _relative_z_range(volume.shape[0], config, "branch_z_ratio", (0.48, 0.70))
    cca_path = _best_pair_path(pair_states_by_z, cca_start, cca_end, z_stride, int(_config_value(config, "max_gap_steps", 8)))
    left_cca = [state.left for state in cca_path]
    right_cca = [state.right for state in cca_path]

    # Enumerate fork slices and retain the best *separated* pair of cranial paths
    # on each side. A branch start that is the CCA root is explicitly rejected.
    side_branch_results: dict[str, dict[str, Any]] = {}
    fork_min = max(branch_start, cca_start)
    fork_max = min(branch_end, cca_end + round(volume.shape[0] * 0.16))
    for side, cca_points in (("image_left", left_cca), ("image_right", right_cca)):
        best_side: tuple[float, int, list[Component], list[Component]] | None = None
        for fork_z in range(fork_min, fork_max + 1, z_stride):
            root = _nearest_component(cca_points, fork_z)
            if root is None:
                continue
            start_states = _branch_pair_states(
                components_by_z.get(fork_z, []),
                frame_by_z[fork_z],
                side,
                root,
                float(_config_value(config, "minimum_branch_start_distance_px", 7.0)),
                float(_config_value(config, "maximum_branch_start_distance_px", 34.0)),
                float(_config_value(config, "minimum_branch_start_hu", 420.0)),
                float(_config_value(config, "minimum_branch_start_separation_px", 12.0)),
            )
            paired = _same_side_pair_path(
                start_states,
                components_by_z,
                frame_by_z,
                side,
                fork_z,
                branch_end,
                z_stride,
                int(_config_value(config, "branch_max_gap_steps", 8)),
            )
            if paired is None:
                continue
            first_path, second_path, path_score = paired
            score = path_score + _branch_pair_score(
                first_path,
                second_path,
                min(_component_distance(first_path[0], root), _component_distance(second_path[0], root)),
                spacing_z,
            )
            if best_side is None or score > best_side[0]:
                best_side = (score, fork_z, first_path, second_path)
        if best_side is None:
            side_branch_results[side] = {"status": NOT_EVALUABLE, "fork_series_index": None, "paths": []}
        else:
            _, fork_z, first_path, second_path = best_side
            paths = [first_path, second_path]
            common_indices = sorted(set(point.series_index for point in first_path) & set(point.series_index for point in second_path))
            first_by_z = {point.series_index: point for point in first_path}
            second_by_z = {point.series_index: point for point in second_path}
            separations = [
                _component_distance(first_by_z[index], second_by_z[index])
                for index in common_indices
            ]
            min_separation = min(separations) if separations else 0.0
            pair_gate = len(common_indices) >= int(_config_value(config, "minimum_branch_common_points", 8)) and min_separation >= float(_config_value(config, "minimum_branch_separation_px", 12.0))
            side_branch_results[side] = {
                "status": FOUND if all(len(path) >= int(_config_value(config, "minimum_branch_points", 8)) for path in paths) else NOT_EVALUABLE,
                "fork_series_index": fork_z,
                "paths": paths,
                "pair_gate_status": "PASS" if pair_gate else NOT_EVALUABLE,
                "common_point_count": len(common_indices),
                "minimum_separation_px": round(min_separation, 4),
            }

    tracks: list[dict[str, Any]] = []
    bifurcations: dict[str, Any] = {}
    target_count = 0
    for side, side_label, cca_points in (("image_left", "left", left_cca), ("image_right", "right", right_cca)):
        branch = side_branch_results[side]
        branch_paths = branch.get("paths", [])
        selected, reference = _select_ica_path(branch_paths, frame_by_z.get(branch.get("fork_series_index"), Frame(width / 2.0, height * 0.7)))
        fork_z = branch.get("fork_series_index")
        clipped_cca = [point for point in cca_points if fork_z is None or point.series_index <= fork_z]
        cca_status = FOUND if len(clipped_cca) >= int(_config_value(config, "minimum_cca_points", 20)) else NOT_EVALUABLE
        ica_status = FOUND if len(selected) >= int(_config_value(config, "minimum_branch_points", 8)) and branch.get("pair_gate_status") == "PASS" else NOT_EVALUABLE
        tracks.append({"id": f"{side_label}_cca_candidate", "side": side, **_serialize_track(clipped_cca, spacing_x, spacing_z, "CCA", "target", cca_status)})
        tracks.append({"id": f"{side_label}_ica_candidate", "side": side, **_serialize_track(selected, spacing_x, spacing_z, "ICA", "target", ica_status)})
        tracks.append({"id": f"{side_label}_eca_reference", "side": side, **_serialize_track(reference, spacing_x, spacing_z, "ECA", "reference", "REFERENCE_ONLY")})
        target_count += int(cca_status == FOUND) + int(ica_status == FOUND)
        fork_z = branch.get("fork_series_index")
        if fork_z is not None:
            pair = [path[0] for path in branch_paths if path]
            bifurcations[side_label] = {
                "series_index": fork_z,
                "source_components": [_serialize_component(point, spacing_x, "bifurcation_candidate", "fork") for point in pair],
            }

    four_found = target_count == 4
    gates = {
        "bilateral_cca_candidates": {
            "status": "PASS"
            if all(track["status"] == FOUND for track in tracks if track["role"] == "target" and track["segment"] == "CCA")
            and sum(track["status"] == FOUND for track in tracks if track["role"] == "target" and track["segment"] == "CCA") == 2
            else NOT_EVALUABLE,
        },
        "bilateral_ica_candidates": {
            "status": "PASS"
            if all(track["status"] == FOUND for track in tracks if track["role"] == "target" and track["segment"] == "ICA")
            and sum(track["status"] == FOUND for track in tracks if track["role"] == "target" and track["segment"] == "ICA") == 2
            else NOT_EVALUABLE,
        },
        "four_target_segments": {"status": "PASS" if four_found else NOT_EVALUABLE, "count": target_count},
        "medical_anatomy_confirmation": {"status": NOT_EVALUABLE},
    }
    return {
        "version": VERSION,
        "status": FOUND if four_found else NOT_EVALUABLE,
        "anatomy_status": "CANDIDATE_ONLY",
        "search_method": "full_volume_component_dynamic_program_and_bilateral_fork_beam_search",
        "parameters": {
            "z_stride": z_stride,
            "hu_range": [low_hu, high_hu],
            "bone_hu": bone_hu,
            "cca_z_ratio": list(_config_value(config, "cca_z_ratio", (0.22, 0.58))),
            "branch_z_ratio": list(_config_value(config, "branch_z_ratio", (0.48, 0.70))),
        },
        "cca_path_evidence": {
            "point_count": len(cca_path),
            "start_series_index": cca_path[0].left.series_index if cca_path else None,
            "end_series_index": cca_path[-1].left.series_index if cca_path else None,
            "left_right_pair_count": len(cca_path),
        },
        "tracks": tracks,
        "bifurcations": bifurcations,
        "branch_evidence": {
            side: {
                "fork_series_index": value.get("fork_series_index"),
                "pair_gate_status": value.get("pair_gate_status", NOT_EVALUABLE),
                "common_point_count": value.get("common_point_count", 0),
                "minimum_separation_px": value.get("minimum_separation_px", 0.0),
            }
            for side, value in side_branch_results.items()
        },
        "gates": gates,
        "warnings": [
            "CCA and ICA labels are automatic structural candidates, not medical confirmation.",
            "Four target segments are accepted only when both bilateral CCA and ICA paths pass continuity gates.",
            "Diameter values are equivalent-area proxies until orthogonal lumen profiles are validated.",
            "ECA paths are retained as gray references and are not counted in the four target segments.",
        ],
    }
