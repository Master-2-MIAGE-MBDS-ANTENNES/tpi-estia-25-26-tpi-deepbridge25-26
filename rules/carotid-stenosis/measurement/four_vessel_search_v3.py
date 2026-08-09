"""Automatic arterial-pair tracking for bilateral CCA and ICA candidates.

This route is deliberately separate from v2.  v2 scores generic enhanced
components and can promote the larger lateral jugular structures.  v3 adds
an image-derived arterial corridor, a small-lumen prior, bilateral pairing,
and a physical-motion gate for the cranial continuation.  It still produces
research candidates rather than a clinical anatomical annotation.
"""

from __future__ import annotations

from dataclasses import replace
import math
from typing import Any

import numpy as np

from four_vessel_search_v2 import (
    Component,
    Frame,
    PairState,
    _component_distance,
    _relative_z_range,
    _slice_components,
    _smooth_frames,
    _vertebra_frame,
)


VERSION = "four_vessel_search_v3"
FOUND = "CANDIDATE_FOUND"
NOT_EVALUABLE = "NOT_EVALUABLE"


def _value(config: dict[str, Any], key: str, default: Any) -> Any:
    return config.get(key, default)


def _global_frames(volume: np.ndarray, stride: int, bone_hu: float) -> dict[int, Frame]:
    z_values = list(range(0, volume.shape[0], stride))
    raw = [_vertebra_frame(volume[z], bone_hu, volume.shape[2] / 2.0) for z in z_values]
    smooth = _smooth_frames(raw)
    # Skull and mandible slices can move the bone-component detector.  A
    # robust global frame prevents that unrelated motion from moving the
    # vascular corridor.
    center_x = float(np.median([frame.x_px for frame in smooth]))
    posterior_y = float(np.median([frame.vertebra_y_px for frame in smooth]))
    return {z: Frame(center_x, posterior_y) for z in z_values}


def _arterial_score(
    component: Component,
    frame: Frame,
    height: int,
    width: int,
    config: dict[str, Any],
) -> float:
    """Score a compact, medial, contrast-filled component."""

    dx = abs(component.x_px - frame.x_px)
    anterior = frame.vertebra_y_px - component.y_px
    target_dx = float(_value(config, "arterial_target_offset_px", width * 0.075))
    target_anterior = float(_value(config, "arterial_target_anterior_px", height * 0.23))
    offset_score = math.exp(-abs(dx - target_dx) / max(width * 0.065, 1.0))
    anterior_score = math.exp(-abs(anterior - target_anterior) / max(height * 0.16, 1.0))
    intensity_score = math.exp(
        -abs(component.mean_hu - float(_value(config, "arterial_target_hu", 400.0)))
        / float(_value(config, "arterial_hu_scale", 350.0))
    )
    target_area = float(_value(config, "arterial_target_area_px", 22.0))
    area_score = math.exp(-abs(math.log(max(component.area_px, 1) / target_area)) / 1.55)
    if component.area_px > float(_value(config, "arterial_large_area_px", 70.0)):
        area_score *= math.exp(
            -(component.area_px - float(_value(config, "arterial_large_area_px", 70.0)))
            / float(_value(config, "arterial_large_area_scale", 90.0))
        )
    shape_score = min(1.0, component.fill_ratio / 0.50) * math.exp(
        -max(0.0, component.aspect_ratio - 2.2) / 1.5
    )
    bone_limit = float(_value(config, "arterial_bone_context_limit", 0.20))
    bone_score = max(0.0, 1.0 - component.bone_context_fraction / max(bone_limit, 1e-6))
    return float(
        0.34 * offset_score
        + 0.20 * anterior_score
        + 0.20 * intensity_score
        + 0.18 * area_score
        + 0.06 * shape_score
        + 0.02 * bone_score
    )


def _arterial_components(
    image: np.ndarray,
    z: int,
    frame: Frame,
    config: dict[str, Any],
) -> list[Component]:
    raw = _slice_components(
        image,
        z,
        frame,
        float(_value(config, "low_hu", 180.0)),
        float(_value(config, "high_hu", 1050.0)),
        float(_value(config, "bone_hu", 1400.0)),
        int(_value(config, "min_area_px", 3)),
        int(_value(config, "max_area_px", 240)),
    )
    height, width = image.shape
    max_offset = float(_value(config, "arterial_max_offset_px", width * 0.18))
    min_anterior = float(_value(config, "arterial_min_anterior_px", height * 0.10))
    max_bone = float(_value(config, "arterial_bone_context_limit", 0.20))
    scored: list[Component] = []
    for component in raw:
        if abs(component.x_px - frame.x_px) > max_offset:
            continue
        if frame.vertebra_y_px - component.y_px < min_anterior:
            continue
        if component.bone_context_fraction > max_bone:
            continue
        scored.append(replace(component, component_score=_arterial_score(component, frame, height, width, config)))
    return sorted(scored, key=lambda item: item.component_score, reverse=True)[
        : int(_value(config, "components_per_slice", 30))
    ]


def _pair_states(components: list[Component], frame: Frame, width: int, config: dict[str, Any]) -> list[PairState]:
    left = [item for item in components if item.x_px < frame.x_px]
    right = [item for item in components if item.x_px > frame.x_px]
    states: list[PairState] = []
    min_separation = float(_value(config, "pair_min_separation_px", 24.0))
    max_separation = float(_value(config, "pair_max_separation_px", 62.0))
    max_y_delta = float(_value(config, "pair_max_y_delta_px", 25.0))
    for first in left:
        for second in right:
            separation = second.x_px - first.x_px
            if not min_separation <= separation <= max_separation:
                continue
            y_delta = abs(first.y_px - second.y_px)
            if y_delta > max_y_delta:
                continue
            left_offset = frame.x_px - first.x_px
            right_offset = second.x_px - frame.x_px
            if min(left_offset, right_offset) < float(_value(config, "pair_min_offset_px", 7.0)):
                continue
            symmetry = math.exp(-abs(left_offset - right_offset) / max(width * 0.12, 1.0))
            y_symmetry = math.exp(-y_delta / 15.0)
            size_symmetry = math.exp(
                -abs(math.log(max(first.area_px, 1) / max(second.area_px, 1))) / 1.8
            )
            inner = math.exp(
                -abs((left_offset + right_offset) / 2.0 - width * 0.07)
                / max(width * 0.07, 1.0)
            )
            score = (
                0.35 * (first.component_score + second.component_score) / 2.0
                + 0.22 * symmetry
                + 0.16 * y_symmetry
                + 0.17 * inner
                + 0.10 * size_symmetry
            )
            states.append(PairState(first, second, float(score)))
    return sorted(states, key=lambda item: item.score, reverse=True)[: int(_value(config, "pair_states_per_slice", 80))]


def _pair_transition(previous: PairState, current: PairState, gap_steps: int, config: dict[str, Any]) -> float | None:
    max_step = float(_value(config, "pair_max_step_px", 8.0)) + float(_value(config, "pair_gap_step_px", 3.0)) * max(0, gap_steps - 1)
    left_step = _component_distance(previous.left, current.left)
    right_step = _component_distance(previous.right, current.right)
    if max(left_step, right_step) > max_step:
        return None
    max_ratio = float(_value(config, "pair_max_area_ratio", 8.0))
    left_ratio = max(previous.left.area_px, current.left.area_px) / max(min(previous.left.area_px, current.left.area_px), 1)
    right_ratio = max(previous.right.area_px, current.right.area_px) / max(min(previous.right.area_px, current.right.area_px), 1)
    if max(left_ratio, right_ratio) > max_ratio:
        return None
    separation_delta = abs(
        (current.right.x_px - current.left.x_px)
        - (previous.right.x_px - previous.left.x_px)
    )
    if separation_delta > float(_value(config, "pair_max_separation_delta_px", 12.0)) + 4.0 * max(0, gap_steps - 1):
        return None
    distance_score = math.exp(-max(left_step, right_step) / 8.0)
    area_score = math.exp(-(abs(math.log(left_ratio)) + abs(math.log(right_ratio))) / 3.0)
    return 0.72 * distance_score + 0.18 * area_score + 0.10 * (gap_steps == 1)


def _best_pair_path(
    states_by_z: dict[int, list[PairState]],
    start_z: int,
    end_z: int,
    stride: int,
    config: dict[str, Any],
) -> list[PairState]:
    z_values = [z for z in sorted(states_by_z) if start_z <= z <= end_z and states_by_z[z]]
    best: dict[tuple[int, int], tuple[float, list[PairState]]] = {}
    max_gap = int(_value(config, "pair_max_gap_steps", 4))
    for z in z_values:
        for index, state in enumerate(states_by_z[z]):
            current_best = (0.80 * state.score, [state])
            for previous_z in reversed(z_values):
                if previous_z >= z:
                    continue
                gap = round((z - previous_z) / max(stride, 1))
                if gap > max_gap:
                    break
                for previous_index, previous_state in enumerate(states_by_z[previous_z]):
                    previous = best.get((previous_z, previous_index))
                    if previous is None:
                        continue
                    transition = _pair_transition(previous_state, state, gap, config)
                    if transition is None:
                        continue
                    candidate = (
                        previous[0] + 0.80 * state.score + transition,
                        previous[1] + [state],
                    )
                    if candidate[0] > current_best[0]:
                        current_best = candidate
            best[(z, index)] = current_best
    if not best:
        return []
    _, path = max(
        best.values(),
        key=lambda item: (
            len(item[1]),
            (item[1][-1].left.series_index - item[1][0].left.series_index) * 0.3,
            item[0] / max(len(item[1]), 1),
        ),
    )
    return path


def _longest_stable_pair_run(path: list[PairState], config: dict[str, Any]) -> list[PairState]:
    """Remove component switches that imply an implausible slice jump."""

    if len(path) < 2:
        return path
    threshold = float(_value(config, "pair_motion_gate_px", 9.0))
    runs: list[list[PairState]] = []
    start = 0
    for index in range(1, len(path)):
        motion = max(
            _component_distance(path[index - 1].left, path[index].left),
            _component_distance(path[index - 1].right, path[index].right),
        )
        if motion > threshold:
            runs.append(path[start:index])
            start = index
    runs.append(path[start:])
    spacing_z = float(_value(config, "spacing_z_mm", 0.3))
    return max(
        runs,
        key=lambda item: (
            (item[-1].left.series_index - item[0].left.series_index) * spacing_z,
            len(item),
            sum(item_state.score for item_state in item) / max(len(item), 1),
        ),
    )


def _branch_support(
    pair_state: PairState,
    components: list[Component],
    frame: Frame,
    config: dict[str, Any],
) -> tuple[float, list[Component]]:
    """Find side alternatives near a parent pair without selecting them."""

    alternatives: list[Component] = []
    max_distance = float(_value(config, "fork_max_distance_px", 32.0))
    min_distance = float(_value(config, "fork_min_distance_px", 8.0))
    for root in (pair_state.left, pair_state.right):
        side_candidates = [item for item in components if (item.x_px < frame.x_px) == (root.x_px < frame.x_px)]
        nearby = [
            item
            for item in side_candidates
            if min_distance <= _component_distance(root, item) <= max_distance
        ]
        if nearby:
            alternatives.append(max(nearby, key=lambda item: item.component_score))
    if len(alternatives) != 2:
        return -math.inf, alternatives
    separation_score = np.mean([_component_distance(root, alt) for root, alt in zip((pair_state.left, pair_state.right), alternatives)])
    return float(sum(item.component_score for item in alternatives) / 2.0 + min(separation_score / 24.0, 1.0)), alternatives


def _choose_fork(
    pair_path: list[PairState],
    components_by_z: dict[int, list[Component]],
    frame_by_z: dict[int, Frame],
    config: dict[str, Any],
) -> tuple[int | None, list[Component]]:
    if not pair_path:
        return None, []
    start_ratio, end_ratio = _value(config, "fork_search_ratio", (0.48, 0.60))
    volume_length = max(1, int(_value(config, "volume_length", 1)))
    start_z = round(volume_length * float(start_ratio))
    end_z = round(volume_length * float(end_ratio))
    ranked: list[tuple[float, int, list[Component]]] = []
    for state in pair_path:
        z = state.left.series_index
        if not start_z <= z <= end_z:
            continue
        support, alternatives = _branch_support(state, components_by_z.get(z, []), frame_by_z[z], config)
        if np.isfinite(support):
            ranked.append((support, z, alternatives))
    if not ranked:
        state = pair_path[len(pair_path) // 2]
        return state.left.series_index, []
    _, z, alternatives = max(ranked, key=lambda item: item[0])
    return z, alternatives


def _single_transition(previous: Component, current: Component, gap_steps: int, config: dict[str, Any]) -> float | None:
    max_step = float(_value(config, "single_max_step_px", 8.0)) + float(_value(config, "single_gap_step_px", 2.5)) * max(0, gap_steps - 1)
    distance = _component_distance(previous, current)
    if distance > max_step:
        return None
    area_ratio = max(previous.area_px, current.area_px) / max(min(previous.area_px, current.area_px), 1)
    if area_ratio > float(_value(config, "single_max_area_ratio", 7.0)):
        return None
    return math.exp(-distance / 8.0) * math.exp(-abs(math.log(area_ratio)) / 3.0)


def _best_single_path(
    root: Component,
    components_by_z: dict[int, list[Component]],
    frame: Frame,
    side: str,
    end_z: int,
    stride: int,
    config: dict[str, Any],
) -> list[Component]:
    paths: list[tuple[float, list[Component]]] = [(root.component_score, [root])]
    max_gap = int(_value(config, "single_max_gap_steps", 4))
    beam_width = int(_value(config, "single_beam_width", 120))
    for z in sorted(value for value in components_by_z if root.series_index < value <= end_z):
        next_paths: list[tuple[float, list[Component]]] = []
        for score, path in paths:
            previous = path[-1]
            gap = round((z - previous.series_index) / max(stride, 1))
            if gap > max_gap:
                continue
            for component in components_by_z[z]:
                if (component.x_px < frame.x_px) != (side == "image_left"):
                    continue
                transition = _single_transition(previous, component, gap, config)
                if transition is None:
                    continue
                next_paths.append((score + 0.95 * component.component_score + transition, path + [component]))
        if not next_paths:
            continue
        buckets: dict[tuple[int, int, int], tuple[float, list[Component]]] = {}
        for item in next_paths:
            last = item[1][-1]
            key = (last.series_index, round(last.x_px / 3.0), round(last.y_px / 3.0))
            if key not in buckets or item[0] > buckets[key][0]:
                buckets[key] = item
        paths = sorted(buckets.values(), key=lambda item: item[0], reverse=True)[:beam_width]
    if not paths:
        return []
    spacing_z = float(_value(config, "spacing_z_mm", 0.3))
    return max(
        paths,
        key=lambda item: (
            (item[1][-1].series_index - item[1][0].series_index) * spacing_z,
            len(item[1]),
            item[0] / max(len(item[1]), 1),
        ),
    )[1]


def _longest_stable_component_run(
    path: list[Component],
    config: dict[str, Any],
    minimum_span_key: str = "minimum_ica_span_mm",
) -> list[Component]:
    """Keep the longest physically continuous part of a cranial track."""

    if len(path) < 2:
        return path
    threshold = float(_value(config, "single_motion_gate_px", 9.0))
    runs: list[list[Component]] = []
    start = 0
    for index in range(1, len(path)):
        if _component_distance(path[index - 1], path[index]) > threshold:
            runs.append(path[start:index])
            start = index
    runs.append(path[start:])
    spacing_z = float(_value(config, "spacing_z_mm", 0.3))
    minimum_span = float(_value(config, minimum_span_key, 25.0))
    containing_root = runs[0] if runs else []
    if containing_root and (containing_root[-1].series_index - containing_root[0].series_index) * spacing_z >= minimum_span:
        return containing_root
    return max(
        runs,
        key=lambda item: (
            (item[-1].series_index - item[0].series_index) * spacing_z,
            len(item),
            sum(item.component_score for item in item) / max(len(item), 1),
        ),
    )


def _path_direction(
    path: list[Component],
    spacing_xy_mm: float,
    spacing_z_mm: float,
    window: int = 4,
    from_end: bool = False,
) -> np.ndarray | None:
    """Return a physical direction vector from the start or end of a path."""

    if len(path) < 2:
        return None
    span = min(len(path) - 1, max(1, window))
    if from_end:
        start = path[-1 - span]
        endpoint = path[-1]
    else:
        start = path[0]
        endpoint = path[span]
    vector = np.asarray(
        [
            (endpoint.x_px - start.x_px) * spacing_xy_mm,
            (endpoint.y_px - start.y_px) * spacing_xy_mm,
            (endpoint.series_index - start.series_index) * spacing_z_mm,
        ],
        dtype=float,
    )
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm > 1e-6 else None


def _branch_angle_degrees(
    ica: list[Component],
    eca: list[Component],
    spacing_xy_mm: float,
    spacing_z_mm: float,
) -> float | None:
    """Measure the angle between the two branch directions in physical space."""

    first = _path_direction(ica, spacing_xy_mm, spacing_z_mm)
    second = _path_direction(eca, spacing_xy_mm, spacing_z_mm)
    if first is None or second is None:
        return None
    cosine = float(np.clip(np.dot(first, second), -1.0, 1.0))
    return round(float(np.degrees(np.arccos(cosine))), 2)


def _branch_turn_angles(
    cca: list[Component],
    ica: list[Component],
    eca: list[Component],
    spacing_xy_mm: float,
    spacing_z_mm: float,
) -> tuple[float | None, float | None, float | None]:
    """Compare each branch turn against the incoming CCA direction."""

    parent = _path_direction(cca, spacing_xy_mm, spacing_z_mm, from_end=True)
    ica_direction = _path_direction(ica, spacing_xy_mm, spacing_z_mm)
    eca_direction = _path_direction(eca, spacing_xy_mm, spacing_z_mm)
    if parent is None:
        return None, None, None

    def angle(direction: np.ndarray | None) -> float | None:
        if direction is None:
            return None
        cosine = float(np.clip(np.dot(parent, direction), -1.0, 1.0))
        return round(float(np.degrees(np.arccos(cosine))), 2)

    ica_turn = angle(ica_direction)
    eca_turn = angle(eca_direction)
    delta = round(abs(ica_turn - eca_turn), 2) if ica_turn is not None and eca_turn is not None else None
    return ica_turn, eca_turn, delta


def _path_overlap_px(first: list[Component], second: list[Component]) -> float | None:
    """Return the closest same-slice separation for two branch candidates."""

    second_by_z = {item.series_index: item for item in second}
    separations = [
        _component_distance(item, second_by_z[item.series_index])
        for item in first
        if item.series_index in second_by_z
    ]
    return round(min(separations), 4) if separations else None


def _serialize_point(component: Component, spacing_xy: float, segment: str, role: str, motion_px: float | None) -> dict[str, Any]:
    diameter = 2.0 * math.sqrt(max(component.area_px, 1) / math.pi) * spacing_xy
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
        "arterial_score": round(component.component_score, 6),
        "candidate_score": round(component.component_score, 6),
        "diameter_proxy_mm": round(diameter, 4),
        "motion_px_from_previous": None if motion_px is None else round(motion_px, 4),
        "segment": segment,
        "role": role,
    }


def _serialize_track(
    points: list[Component],
    spacing_xy: float,
    spacing_z: float,
    segment: str,
    role: str,
    min_points: int,
    min_span_mm: float,
    status_override: str | None = None,
) -> dict[str, Any]:
    span = (points[-1].series_index - points[0].series_index) * spacing_z if points else 0.0
    serialized = []
    previous: Component | None = None
    for point in points:
        serialized.append(_serialize_point(point, spacing_xy, segment, role, None if previous is None else _component_distance(previous, point)))
        previous = point
    return {
        "segment": segment,
        "role": role,
        "status": (
            status_override
            if points and status_override is not None
            else FOUND if len(points) >= min_points and span >= min_span_mm else NOT_EVALUABLE
        ),
        "point_count": len(points),
        "start_series_index": points[0].series_index if points else None,
        "end_series_index": points[-1].series_index if points else None,
        "span_mm_proxy": round(span, 4),
        "max_motion_px": round(max((item.get("motion_px_from_previous") or 0.0) for item in serialized), 4) if serialized else 0.0,
        "points": serialized,
    }


def search_four_vessels_v3(volume: np.ndarray, spacing_zyx_mm: tuple[float, float, float], config: dict[str, Any] | None = None) -> dict[str, Any]:
    if volume.ndim != 3:
        raise ValueError("volume must be a z/y/x array")
    config = dict(config or {})
    stride = max(1, int(_value(config, "z_stride", 4)))
    config["volume_length"] = volume.shape[0]
    config["spacing_z_mm"] = spacing_zyx_mm[0]
    frames = _global_frames(volume, stride, float(_value(config, "bone_hu", 1400.0)))
    components_by_z = {z: _arterial_components(volume[z], z, frames[z], config) for z in frames}
    pair_states_by_z = {z: _pair_states(components_by_z[z], frames[z], volume.shape[2], config) for z in frames}
    cca_start, cca_end = _relative_z_range(volume.shape[0], config, "cca_z_ratio", (0.28, 0.58))
    pair_path = _best_pair_path(pair_states_by_z, cca_start, cca_end, stride, config)
    pair_path = _longest_stable_pair_run(pair_path, config)
    fork_z, fork_alternatives = _choose_fork(pair_path, components_by_z, frames, config)
    if fork_z is None and pair_path:
        fork_z = pair_path[-1].left.series_index
    if fork_z is None:
        return {"version": VERSION, "status": NOT_EVALUABLE, "anatomy_status": "CANDIDATE_ONLY", "tracks": [], "gates": {"four_target_segments": {"status": NOT_EVALUABLE, "count": 0}}}

    cca_points = [state for state in pair_path if state.left.series_index <= fork_z]
    left_cca = [state.left for state in cca_points]
    right_cca = [state.right for state in cca_points]
    roots = {"image_left": left_cca[-1] if left_cca else None, "image_right": right_cca[-1] if right_cca else None}
    branch_start, branch_end = _relative_z_range(volume.shape[0], config, "branch_z_ratio", (0.50, 0.70))
    branch_end = max(branch_end, min(volume.shape[0] - 1, fork_z + round(volume.shape[0] * 0.18)))
    tracks: list[dict[str, Any]] = []
    branch_evidence: dict[str, Any] = {}
    for side, label, cca in (("image_left", "left", left_cca), ("image_right", "right", right_cca)):
        root = roots[side]
        if root is None:
            ica = []
        else:
            ica = _best_single_path(root, components_by_z, frames[fork_z], side, branch_end, stride, config)
            ica = _longest_stable_component_run(ica, config)
        alternative_index = 0 if side == "image_left" else 1
        eca_seed = fork_alternatives[alternative_index] if len(fork_alternatives) > alternative_index else None
        eca = []
        if eca_seed is not None:
            eca = _best_single_path(eca_seed, components_by_z, frames[fork_z], side, branch_end, stride, config)
            eca = _longest_stable_component_run(eca, config, "minimum_eca_span_mm")
        overlap = _path_overlap_px(ica, eca) if ica and eca else None
        branch_angle = _branch_angle_degrees(ica, eca, spacing_zyx_mm[2], spacing_zyx_mm[0])
        ica_turn, eca_turn, turn_delta = _branch_turn_angles(
            cca,
            ica,
            eca,
            spacing_zyx_mm[2],
            spacing_zyx_mm[0],
        )
        eca_min_points = int(_value(config, "minimum_eca_points", 8))
        eca_min_span = float(_value(config, "minimum_eca_span_mm", 8.0))
        turn_symmetry_pass = bool(
            turn_delta is not None
            and turn_delta <= float(_value(config, "maximum_branch_turn_difference_degrees", 30.0))
        )
        eca_geometry_pass = bool(
            eca
            and len(eca) >= eca_min_points
            and (eca[-1].series_index - eca[0].series_index) * spacing_zyx_mm[0] >= eca_min_span
            and (overlap is None or overlap >= float(_value(config, "minimum_branch_separation_px", 8.0)))
            and (branch_angle is None or branch_angle <= float(_value(config, "maximum_branch_angle_degrees", 75.0)))
            and turn_symmetry_pass
        )
        tracks.append({"id": f"{label}_cca_candidate", "side": side, **_serialize_track(cca, spacing_zyx_mm[2], spacing_zyx_mm[0], "CCA", "target", int(_value(config, "minimum_cca_points", 20)), float(_value(config, "minimum_cca_span_mm", 40.0)))})
        tracks.append({"id": f"{label}_ica_candidate", "side": side, **_serialize_track(ica, spacing_zyx_mm[2], spacing_zyx_mm[0], "ICA", "target", int(_value(config, "minimum_ica_points", 20)), float(_value(config, "minimum_ica_span_mm", 25.0)))})
        if eca:
            tracks.append({
                "id": f"{label}_eca_reference",
                "side": side,
                **_serialize_track(
                    eca,
                    spacing_zyx_mm[2],
                    spacing_zyx_mm[0],
                    "ECA",
                    "reference",
                    eca_min_points,
                    eca_min_span,
                    "REFERENCE_ONLY",
                ),
            })
        branch_evidence[label] = {
            "fork_series_index": fork_z,
            "eca_seed_series_index": eca_seed.series_index if eca_seed is not None else None,
            "eca_point_count": len(eca),
            "eca_span_mm_proxy": round((eca[-1].series_index - eca[0].series_index) * spacing_zyx_mm[0], 4) if eca else 0.0,
            "eca_min_same_slice_separation_px": overlap,
            "ica_eca_angle_degrees": branch_angle,
            "ica_turn_angle_degrees": ica_turn,
            "eca_turn_angle_degrees": eca_turn,
            "branch_turn_difference_degrees": turn_delta,
            "branch_turn_symmetry_status": "PASS" if turn_symmetry_pass else "CANDIDATE_ONLY",
            "eca_geometry_status": "PASS" if eca_geometry_pass else "CANDIDATE_ONLY",
            "reason": None if eca_geometry_pass else "ECA branch is too short, overlaps ICA, or its turn differs from ICA beyond the geometry gate.",
        }

    target_tracks = [track for track in tracks if track["role"] == "target"]
    four_found = len(target_tracks) == 4 and all(track["status"] == FOUND for track in target_tracks)
    max_motion = max((track.get("max_motion_px", 0.0) for track in target_tracks), default=0.0)
    gates = {
        "arterial_corridor_pair": {"status": "PASS" if len(pair_path) >= int(_value(config, "minimum_cca_points", 20)) else NOT_EVALUABLE, "point_count": len(pair_path)},
        "automatic_fork_support": {"status": "PASS" if fork_alternatives else "CANDIDATE_ONLY", "fork_series_index": fork_z, "alternative_count": len(fork_alternatives)},
        "four_target_segments": {"status": "PASS" if four_found else NOT_EVALUABLE, "count": sum(track["status"] == FOUND for track in target_tracks)},
        "physical_motion_gate": {"status": "PASS" if max_motion <= float(_value(config, "single_motion_gate_px", 9.0)) else "CANDIDATE_ONLY", "maximum_motion_px": round(max_motion, 4)},
        "eca_reference_geometry": {
            "status": "PASS" if all(item.get("eca_geometry_status") == "PASS" for item in branch_evidence.values()) else "CANDIDATE_ONLY",
            "angles_degrees": {side: item.get("ica_eca_angle_degrees") for side, item in branch_evidence.items()},
            "turn_angles_degrees": {
                side: {
                    "ica": item.get("ica_turn_angle_degrees"),
                    "eca": item.get("eca_turn_angle_degrees"),
                    "difference": item.get("branch_turn_difference_degrees"),
                }
                for side, item in branch_evidence.items()
            },
        },
        "medical_anatomy_confirmation": {"status": NOT_EVALUABLE},
    }
    return {
        "version": VERSION,
        "status": FOUND if four_found else NOT_EVALUABLE,
        "anatomy_status": "CANDIDATE_ONLY",
        "search_method": "automatic_medial_arterial_pair_and_parent_continuation_search",
        "parameters": {
            "z_stride": stride,
            "hu_range": [float(_value(config, "low_hu", 180.0)), float(_value(config, "high_hu", 1050.0))],
            "bone_hu": float(_value(config, "bone_hu", 1400.0)),
            "cca_z_ratio": list(_value(config, "cca_z_ratio", (0.28, 0.58))),
            "branch_z_ratio": list(_value(config, "branch_z_ratio", (0.50, 0.70))),
            "arterial_corridor": "medial compact contrast component relative to automatically estimated vertebral frame",
        },
        "cca_path_evidence": {
            "point_count": len(pair_path),
            "start_series_index": pair_path[0].left.series_index if pair_path else None,
            "end_series_index": pair_path[-1].left.series_index if pair_path else None,
            "fork_series_index": fork_z,
            "left_right_pair_count": len(cca_points),
        },
        "tracks": tracks,
        "bifurcations": {
            "image_left": {"series_index": fork_z, "source_components": [_serialize_point(item, spacing_zyx_mm[2], "fork_candidate", "fork", None) for item in ([fork_alternatives[0]] if len(fork_alternatives) > 0 else [])]},
            "image_right": {"series_index": fork_z, "source_components": [_serialize_point(item, spacing_zyx_mm[2], "fork_candidate", "fork", None) for item in ([fork_alternatives[1]] if len(fork_alternatives) > 1 else [])]},
        },
        "branch_evidence": branch_evidence,
        "gates": gates,
        "warnings": [
            "The v3 tracks are automatically localized arterial candidates, not medical confirmation.",
            "The CCA/ICA split is an automatic parent-continuation hypothesis and requires anatomy review.",
            "Diameter values are equivalent-area proxies until orthogonal lumen profiles are validated.",
            "No manual seed or manual carotid coordinate was used.",
        ],
    }
