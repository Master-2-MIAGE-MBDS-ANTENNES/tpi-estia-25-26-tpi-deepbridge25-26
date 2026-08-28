"""Build an auditable exclusion report for automatic carotid candidates.

This module does not assign medical anatomy. It inventories contrast-filled
components in the same 3D corridor used by the v3 search and records why
components were rejected or treated as competitors. The score is an
engineering evidence score, not a calibrated medical probability.
"""

from __future__ import annotations

from collections import Counter
import math
from dataclasses import replace
from typing import Any

import numpy as np

from four_vessel_search_v3 import (
    Component,
    _arterial_score,
    _global_frames,
    _single_transition,
    _slice_components,
    search_four_vessels_v3,
)


VERSION = "candidate_identity_audit_v1"
PASS = "PASS"
NOT_EVALUABLE = "NOT_EVALUABLE"


def _value(config: dict[str, Any], key: str, default: Any) -> Any:
    return config.get(key, default)


def _xy(point: Any) -> tuple[float, float]:
    if isinstance(point, Component):
        return float(point.x_px), float(point.y_px)
    return float(point["x_px"]), float(point["y_px"])


def _distance(first: Any, second: Any) -> float:
    first_x, first_y = _xy(first)
    second_x, second_y = _xy(second)
    return math.hypot(first_x - second_x, first_y - second_y)


def _point_distance(component: Any, point: Any) -> float:
    return _distance(component, point)


def _component_dict(component: Component, distance_from_selected_px: float | None = None) -> dict[str, Any]:
    payload = {
        "series_index": int(component.series_index),
        "x_px": round(float(component.x_px), 4),
        "y_px": round(float(component.y_px), 4),
        "area_px": int(component.area_px),
        "mean_hu": round(float(component.mean_hu), 4),
        "bone_context_fraction": round(float(component.bone_context_fraction), 6),
        "candidate_score": round(float(component.component_score), 6),
    }
    if distance_from_selected_px is not None:
        payload["distance_from_selected_px"] = round(float(distance_from_selected_px), 4)
    return payload


def _raw_and_accepted_components(
    volume: np.ndarray,
    config: dict[str, Any],
) -> tuple[dict[int, list[Component]], dict[str, Any], dict[int, float]]:
    stride = max(1, int(_value(config, "z_stride", 4)))
    frames = _global_frames(volume, stride, float(_value(config, "bone_hu", 1400.0)))
    low_hu = float(_value(config, "low_hu", 180.0))
    high_hu = float(_value(config, "high_hu", 1050.0))
    bone_hu = float(_value(config, "bone_hu", 1400.0))
    min_area = int(_value(config, "min_area_px", 3))
    max_area = int(_value(config, "max_area_px", 240))
    max_offset = float(_value(config, "arterial_max_offset_px", volume.shape[2] * 0.18))
    min_anterior = float(_value(config, "arterial_min_anterior_px", volume.shape[1] * 0.10))
    max_bone = float(_value(config, "arterial_bone_context_limit", 0.20))
    accepted_by_z: dict[int, list[Component]] = {}
    reasons = Counter()
    raw_count = 0
    accepted_count = 0
    for z, frame in frames.items():
        raw = _slice_components(volume[z], z, frame, low_hu, high_hu, bone_hu, min_area, max_area)
        raw_count += len(raw)
        accepted: list[Component] = []
        for component in raw:
            if abs(component.x_px - frame.x_px) > max_offset:
                reasons["outside_arterial_corridor"] += 1
                continue
            if frame.vertebra_y_px - component.y_px < min_anterior:
                reasons["not_anterior_to_vertebral_frame"] += 1
                continue
            if component.bone_context_fraction > max_bone:
                reasons["bone_adjacent"] += 1
                continue
            accepted.append(
                replace(
                    component,
                    component_score=_arterial_score(
                        component,
                        frame,
                        volume.shape[1],
                        volume.shape[2],
                        config,
                    ),
                )
            )
        accepted_by_z[z] = sorted(accepted, key=lambda item: item.component_score, reverse=True)
        accepted_count += len(accepted)
    for reason in (
        "outside_arterial_corridor",
        "not_anterior_to_vertebral_frame",
        "bone_adjacent",
    ):
        reasons.setdefault(reason, 0)
    scope = {
        "status": PASS,
        "slice_count_sampled": len(frames),
        "slice_stride": stride,
        "volume_shape_zyx": [int(value) for value in volume.shape],
        "hu_range": [low_hu, high_hu],
        "component_area_px": [min_area, max_area],
        "arterial_corridor_max_offset_px": max_offset,
        "arterial_corridor_min_anterior_px": min_anterior,
        "bone_context_limit": max_bone,
        "raw_component_count": raw_count,
        "accepted_component_count": accepted_count,
        "excluded_component_count": int(sum(reasons.values())),
        "exclusion_counts": dict(sorted(reasons.items())),
        "upstream_component_filters": [
            "HU range",
            "component area range",
            "image margin",
            "fill ratio and aspect ratio",
        ],
    }
    return accepted_by_z, scope, {z: frame.x_px for z, frame in frames.items()}


def _track_audit(
    track: dict[str, Any],
    accepted_by_z: dict[int, list[Component]],
    frame_x_by_z: dict[int, float],
    spacing_z_mm: float,
    competitor_distance_px: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    points = track.get("points", [])
    competitor_rows: list[dict[str, Any]] = []
    margins: list[float] = []
    selected_matches = 0
    competitor_count = 0
    for point in points:
        series_index = int(point["series_index"])
        frame_x = frame_x_by_z.get(series_index, float(point["x_px"]))
        components = [
            component
            for component in accepted_by_z.get(series_index, [])
            if (component.x_px < frame_x) == (track.get("side") == "image_left")
        ]
        if not components:
            continue
        nearest = min(components, key=lambda item: _point_distance(item, point))
        nearest_distance = _point_distance(nearest, point)
        if nearest_distance <= competitor_distance_px:
            selected_matches += 1
        competitors = [
            component
            for component in components
            if _point_distance(component, point) > competitor_distance_px
        ]
        competitor_count += len(competitors)
        if competitors:
            strongest = max(competitors, key=lambda item: item.component_score)
            margins.append(float(point.get("candidate_score", 0.0)) - strongest.component_score)
            competitor_rows.append(
                _component_dict(
                    strongest,
                    _distance(strongest, nearest),
                )
            )
    series = [int(point["series_index"]) for point in points]
    gaps = [second - first for first, second in zip(series, series[1:])]
    max_gap = max(gaps, default=0)
    stride = min((gap for gap in gaps if gap > 0), default=1)
    expected_count = ((max(series) - min(series)) // stride) + 1 if series else 0
    coverage = len(points) / max(expected_count, 1)
    mean_margin = sum(margins) / len(margins) if margins else 1.0
    competition = _track_competition(
        track,
        accepted_by_z,
        frame_x_by_z,
        spacing_z_mm,
        {**config, "competitor_distance_px": competitor_distance_px},
    )
    return {
        "id": track.get("id"),
        "side": track.get("side"),
        "segment": track.get("segment"),
        "point_count": len(points),
        "series_range": [min(series), max(series)] if series else None,
        "max_gap_slices": max_gap,
        "max_gap_mm": round(max_gap * spacing_z_mm, 4),
        "point_coverage": round(coverage, 6),
        "selected_component_matches": selected_matches,
        "selected_component_match_rate": round(selected_matches / max(len(points), 1), 6),
        "competitor_component_count": competitor_count,
        "mean_selected_minus_competitor_score": round(mean_margin, 6),
        "top_competitors": sorted(competitor_rows, key=lambda item: item["candidate_score"], reverse=True)[:5],
        "track_competition": competition,
    }


def _point_sequence_stats(
    points: list[dict[str, Any]],
    spacing_z_mm: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Score a serialized trajectory without using its anatomical label."""

    if not points:
        return {
            "point_count": 0,
            "series_range": None,
            "coverage": 0.0,
            "mean_component_score": 0.0,
            "mean_transition_score": 0.0,
            "quality": 0.0,
        }
    stride = max(1, int(_value(config, "z_stride", 1)))
    series = [int(point["series_index"]) for point in points]
    expected = ((max(series) - min(series)) // stride) + 1
    transitions: list[float] = []
    for previous, current in zip(points, points[1:]):
        gap = max(1, round((int(current["series_index"]) - int(previous["series_index"])) / stride))
        distance = math.hypot(
            float(current["x_px"]) - float(previous["x_px"]),
            float(current["y_px"]) - float(previous["y_px"]),
        )
        max_step = float(_value(config, "single_max_step_px", 8.0)) + float(
            _value(config, "single_gap_step_px", 2.5)
        ) * max(0, gap - 1)
        if distance > max_step:
            continue
        previous_area = max(float(previous.get("area_px", 1)), 1.0)
        current_area = max(float(current.get("area_px", 1)), 1.0)
        area_ratio = max(previous_area, current_area) / min(previous_area, current_area)
        if area_ratio > float(_value(config, "single_max_area_ratio", 7.0)):
            continue
        transitions.append(math.exp(-distance / 8.0) * math.exp(-abs(math.log(area_ratio)) / 3.0))
    coverage = len(points) / max(expected, 1)
    mean_component = sum(float(point.get("candidate_score", 0.0)) for point in points) / len(points)
    mean_transition = sum(transitions) / len(transitions) if transitions else 0.0
    quality = 0.65 * mean_component + 0.25 * mean_transition + 0.10 * coverage
    return {
        "point_count": len(points),
        "series_range": [min(series), max(series)],
        "coverage": round(coverage, 6),
        "mean_component_score": round(mean_component, 6),
        "mean_transition_score": round(mean_transition, 6),
        "quality": round(quality, 6),
    }


def _component_path_stats(
    path: list[Component],
    spacing_z_mm: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    points = [
        {
            "series_index": component.series_index,
            "x_px": component.x_px,
            "y_px": component.y_px,
            "area_px": component.area_px,
            "candidate_score": component.component_score,
        }
        for component in path
    ]
    result = _point_sequence_stats(points, spacing_z_mm, config)
    result["span_mm"] = round(
        (path[-1].series_index - path[0].series_index) * spacing_z_mm,
        4,
    ) if path else 0.0
    return result


def _empty_competitor_path() -> dict[str, Any]:
    return {
        "point_count": 0,
        "series_range": None,
        "span_mm": 0.0,
        "coverage": 0.0,
        "mean_component_score": 0.0,
        "mean_transition_score": 0.0,
        "quality": 0.0,
    }


def _best_competitor_path(
    track: dict[str, Any],
    accepted_by_z: dict[int, list[Component]],
    frame_x_by_z: dict[int, float],
    spacing_z_mm: float,
    competitor_distance_px: float,
    config: dict[str, Any],
) -> list[Component]:
    """Link a strongest alternative across slices, excluding the target path."""

    target_points = {
        int(point["series_index"]): point
        for point in track.get("points", [])
    }
    if not target_points:
        return []
    start_z = min(target_points)
    end_z = max(target_points)
    side = track.get("side")
    stride = max(1, int(_value(config, "z_stride", 1)))
    max_gap = int(_value(config, "competitor_max_gap_steps", 4))
    beam_width = int(_value(config, "competitor_beam_width", 48))
    candidates_by_z: dict[int, list[Component]] = {}
    for z in sorted(accepted_by_z):
        if not start_z <= z <= end_z:
            continue
        frame_x = frame_x_by_z.get(z)
        if frame_x is None:
            continue
        target = target_points.get(z)
        candidates_by_z[z] = [
            component
            for component in accepted_by_z[z]
            if (component.x_px < frame_x) == (side == "image_left")
            and (
                target is None
                or _point_distance(component, target) > competitor_distance_px
            )
        ]
    states_by_z: dict[int, list[tuple[float, list[Component]]]] = {}
    z_values = sorted(candidates_by_z)
    for z in z_values:
        if not candidates_by_z[z]:
            continue
        states: list[tuple[float, list[Component]]] = []
        for component in candidates_by_z[z]:
            options: list[tuple[float, list[Component]]] = [
                (0.65 * component.component_score, [component])
            ]
            for previous_z in reversed(z_values):
                if previous_z >= z:
                    continue
                gap = round((z - previous_z) / stride)
                if gap > max_gap:
                    break
                for previous_score, previous_path in states_by_z.get(previous_z, []):
                    transition = _single_transition(previous_path[-1], component, gap, config)
                    if transition is None:
                        continue
                    options.append(
                        (
                            previous_score + 0.65 * component.component_score + 0.35 * transition,
                            previous_path + [component],
                        )
                    )
            states.append(max(options, key=lambda item: item[0]))
        states_by_z[z] = sorted(states, key=lambda item: item[0], reverse=True)[:beam_width]
    paths = [path for states in states_by_z.values() for _, path in states]
    min_points = int(_value(config, "competitor_min_points", 4))
    min_span_mm = float(_value(config, "competitor_min_span_mm", 1.5))
    eligible = [
        path
        for path in paths
        if len(path) >= min_points
        and (path[-1].series_index - path[0].series_index) * spacing_z_mm >= min_span_mm
    ]
    if not eligible:
        return []
    return max(
        eligible,
        key=lambda path: (
            _component_path_stats(path, spacing_z_mm, config)["quality"],
            (path[-1].series_index - path[0].series_index) * spacing_z_mm,
            len(path),
        ),
    )


def _track_competition(
    track: dict[str, Any],
    accepted_by_z: dict[int, list[Component]],
    frame_x_by_z: dict[int, float],
    spacing_z_mm: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Compare the selected trajectory with a whole competing trajectory."""

    selected_stats = _point_sequence_stats(track.get("points", []), spacing_z_mm, config)
    competitor = _best_competitor_path(
        track,
        accepted_by_z,
        frame_x_by_z,
        spacing_z_mm,
        float(_value(config, "competitor_distance_px", 6.0)),
        config,
    )
    if not competitor:
        return {
            "status": NOT_EVALUABLE,
            "criterion": "a cross-slice competitor must be found and have lower trajectory quality",
            "selected_path": selected_stats,
            "competitor_path": _empty_competitor_path(),
            "quality_margin": None,
        }
    competitor_stats = _component_path_stats(competitor, spacing_z_mm, config)
    margin = selected_stats["quality"] - competitor_stats["quality"]
    minimum_margin = float(_value(config, "minimum_track_competitor_margin", 0.02))
    return {
        "status": PASS if margin >= minimum_margin else NOT_EVALUABLE,
        "criterion": f"selected trajectory quality - competitor quality >= {minimum_margin:.3f}",
        "selected_path": selected_stats,
        "competitor_path": competitor_stats,
        "quality_margin": round(margin, 6),
    }


def _best_seeded_branch_path(
    root: Component,
    side: str,
    ica_points: dict[int, dict[str, Any]],
    accepted_by_z: dict[int, list[Component]],
    frame_x_by_z: dict[int, float],
    end_z: int,
    spacing_z_mm: float,
    config: dict[str, Any],
) -> list[Component]:
    """Find a branch continuation that stays separate from the ICA path."""

    stride = max(1, int(_value(config, "z_stride", 1)))
    max_gap = int(_value(config, "branch_max_gap_steps", 4))
    beam_width = int(_value(config, "branch_beam_width", 48))
    min_separation = float(_value(config, "branch_min_separation_px", 8.0))
    states_by_z: dict[int, list[tuple[float, list[Component]]]] = {
        root.series_index: [(0.65 * root.component_score, [root])]
    }
    z_values = [z for z in sorted(accepted_by_z) if root.series_index < z <= end_z]
    for z in z_values:
        frame_x = frame_x_by_z.get(z)
        if frame_x is None:
            continue
        ica_point = ica_points.get(z)
        candidates = [
            component
            for component in accepted_by_z[z]
            if (component.x_px < frame_x) == (side == "image_left")
            and (
                ica_point is None
                or _point_distance(component, ica_point) >= min_separation
            )
        ]
        states: list[tuple[float, list[Component]]] = []
        for component in candidates:
            options: list[tuple[float, list[Component]]] = []
            for previous_z in reversed(sorted(states_by_z)):
                if previous_z >= z:
                    continue
                gap = round((z - previous_z) / stride)
                if gap > max_gap:
                    break
                for previous_score, previous_path in states_by_z[previous_z]:
                    transition = _single_transition(previous_path[-1], component, gap, config)
                    if transition is None:
                        continue
                    options.append(
                        (
                            previous_score + 0.65 * component.component_score + 0.35 * transition,
                            previous_path + [component],
                        )
                    )
            if options:
                states.append(max(options, key=lambda item: item[0]))
        if states:
            states_by_z[z] = sorted(states, key=lambda item: item[0], reverse=True)[:beam_width]
    paths = [path for states in states_by_z.values() for _, path in states if len(path) > 1]
    min_points = int(_value(config, "branch_min_points", 8))
    min_span_mm = float(_value(config, "branch_min_span_mm", 8.0))
    eligible = [
        path
        for path in paths
        if len(path) >= min_points
        and (path[-1].series_index - path[0].series_index) * spacing_z_mm >= min_span_mm
    ]
    if not eligible:
        return []
    return max(
        eligible,
        key=lambda path: (
            _component_path_stats(path, spacing_z_mm, config)["quality"],
            (path[-1].series_index - path[0].series_index) * spacing_z_mm,
            len(path),
        ),
    )


def _branch_topology_audit(
    base_result: dict[str, Any],
    accepted_by_z: dict[int, list[Component]],
    frame_x_by_z: dict[int, float],
    spacing_z_mm: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Verify parent continuation plus an independent child trajectory per side."""

    tracks = {track.get("id"): track for track in base_result.get("tracks", [])}
    fork_z = base_result.get("branch_evidence", {}).get("fork_series_index")
    if fork_z is None:
        return {"status": NOT_EVALUABLE, "sides": {}, "criterion": "missing fork index"}
    fork_z = int(fork_z)
    sides: dict[str, Any] = {}
    bifurcations = base_result.get("bifurcations", {})
    branch_end = max(
        int(track.get("end_series_index") or fork_z)
        for track in tracks.values()
        if track.get("segment") == "ICA"
    )
    for side, label in (("image_left", "left"), ("image_right", "right")):
        cca = tracks.get(f"{label}_cca_candidate", {})
        ica = tracks.get(f"{label}_ica_candidate", {})
        cca_points = cca.get("points", [])
        ica_points = ica.get("points", [])
        parent = cca_points[-1] if cca_points else None
        ica_root = ica_points[0] if ica_points else None
        source = bifurcations.get(side, {}).get("source_components", [])
        alternative = source[0] if source else None
        parent_join_distance = (
            _point_distance(parent, ica_root)
            if parent is not None and ica_root is not None
            else math.inf
        )
        fork_support_distance = (
            _point_distance(parent, alternative)
            if parent is not None and alternative is not None
            else math.inf
        )
        branch_path = []
        if alternative is not None:
            component = Component(
                series_index=int(alternative["series_index"]),
                x_px=float(alternative["x_px"]),
                y_px=float(alternative["y_px"]),
                area_px=int(alternative.get("area_px", 1)),
                mean_hu=float(alternative.get("mean_hu", 0.0)),
                max_hu=float(alternative.get("max_hu", 0.0)),
                fill_ratio=float(alternative.get("fill_ratio", 0.0)),
                aspect_ratio=float(alternative.get("aspect_ratio", 1.0)),
                bone_context_fraction=float(alternative.get("bone_context_fraction", 0.0)),
                component_score=float(alternative.get("candidate_score", 0.0)),
            )
            branch_path = _best_seeded_branch_path(
                component,
                side,
                {int(point["series_index"]): point for point in ica_points},
                accepted_by_z,
                frame_x_by_z,
                branch_end,
                spacing_z_mm,
                config,
            )
        branch_stats = _component_path_stats(branch_path, spacing_z_mm, config) if branch_path else _empty_competitor_path()
        parent_ok = parent_join_distance <= float(_value(config, "parent_ica_join_tolerance_px", 4.0))
        fork_ok = float(_value(config, "fork_min_distance_px", 8.0)) <= fork_support_distance <= float(
            _value(config, "fork_max_distance_px", 32.0)
        )
        branch_ok = bool(branch_path)
        sides[side] = {
            "status": PASS if parent_ok and fork_ok and branch_ok else NOT_EVALUABLE,
            "fork_series_index": fork_z,
            "parent_ica_join_distance_px": round(parent_join_distance, 4) if math.isfinite(parent_join_distance) else None,
            "fork_support_distance_px": round(fork_support_distance, 4) if math.isfinite(fork_support_distance) else None,
            "parent_continuation": parent_ok,
            "fork_support": fork_ok,
            "independent_branch_path": branch_stats,
        }
    return {
        "status": PASS if sides and all(item["status"] == PASS for item in sides.values()) else NOT_EVALUABLE,
        "criterion": "both sides require CCA-to-ICA continuity, supported fork distance, and an independent child path",
        "sides": sides,
    }


def _evidence_item(
    status: str,
    strength: str,
    basis: str,
    limitation: str,
) -> dict[str, str]:
    return {
        "status": status,
        "strength": strength,
        "basis": basis,
        "limitation": limitation,
    }


def _anatomy_evidence_matrix(
    base_result: dict[str, Any],
    track_audits: list[dict[str, Any]],
    scope: dict[str, Any],
    topology: dict[str, Any],
) -> dict[str, Any]:
    """Translate algorithm outputs into explicit anatomy-review evidence."""

    target_tracks = [track for track in base_result.get("tracks", []) if track.get("role") == "target"]
    audit_by_id = {audit.get("id"): audit for audit in track_audits}
    bilateral = base_result.get("gates", {}).get("arterial_corridor_pair", {}).get("status") == PASS
    continuity = bool(track_audits) and all(
        audit.get("selected_component_match_rate", 0.0) >= 0.80
        and audit.get("max_gap_slices", math.inf) <= 16
        for audit in track_audits
    )
    spatial = scope.get("accepted_component_count", 0) > 0 and all(
        audit.get("selected_component_match_rate", 0.0) >= 0.80
        for audit in track_audits
    )
    topology_status = topology.get("status", NOT_EVALUABLE)
    criteria = {
        "cca_origin_continuity": _evidence_item(
            NOT_EVALUABLE,
            "strong",
            "current review CCA review,hasaortaorbrachiocephalic trunkstart",
            "cannotisaortareview CCA",
        ),
        "cca_bifurcation_topology": _evidence_item(
            topology_status,
            "strong",
            "review CCA review,bifurcationcandidateandreview",
            "reviewone sidereviewindependent review,reviewbifurcationreviewfailed",
        ),
        "ica_cranial_continuation": _evidence_item(
            PASS if any(track.get("segment") == "ICA" for track in target_tracks) and continuity else NOT_EVALUABLE,
            "strong",
            "ICA candidate reviewbifurcationreviewcranialcontinuousreview",
            "continuityreviewmedical identityconfirm",
        ),
        "ica_no_cervical_branch": _evidence_item(
            NOT_EVALUABLE,
            "strong",
            "current reviewhasindependent review ICA reviewnonereview",
            "cannothasreview",
        ),
        "eca_bifurcation_and_branch": _evidence_item(
            NOT_EVALUABLE,
            "strong",
            "Current ECA hasreferencecandidate,reviewbilateralreview",
            "cannotreviewreferencelinereview ECA",
        ),
        "arterial_enhancement": _evidence_item(
            PASS if scope.get("accepted_component_count", 0) > 0 else NOT_EVALUABLE,
            "supporting",
            "candidatecomponentreview CTA enhanced HU review",
            "review HU reviewenhancedorreview",
        ),
        "centerline_continuity": _evidence_item(
            PASS if continuity else NOT_EVALUABLE,
            "supporting",
            "candidatepointsreviewslicereviewpassedreview/review",
            "continuousreviewErrorreview",
        ),
        "bilateral_symmetry": _evidence_item(
            PASS if bilateral else NOT_EVALUABLE,
            "supporting",
            "leftrightcandidate review",
            "andhasleftrightreview",
        ),
        "spatial_corridor": _evidence_item(
            PASS if spatial else NOT_EVALUABLE,
            "supporting",
            "candidate reviewpassedreview",
            "locationcannotreviewcompletereviewidentityreview",
        ),
        "ijv_exclusion": _evidence_item(
            NOT_EVALUABLE,
            "strong",
            "current reviewhasCandidate review,orreview",
            "cannotonlyreview IJV orreview",
        ),
        "diameter_proxy": _evidence_item(
            PASS if target_tracks else NOT_EVALUABLE,
            "weak",
            "reviewoutputreviewcomponentreviewdiameterreview",
            "notreviewlumen boundaryvalidationreviewdiameter",
        ),
        "validated_lumen_diameter": _evidence_item(
            NOT_EVALUABLE,
            "strong",
            "current reviewhasreviewvalidationreview lumen mask andreview",
            "cannotreviewformal stenosis percentage",
        ),
        "geometric_intersection": _evidence_item(
            NOT_EVALUABLE,
            "weak",
            "review 3D baselinereviewnotreviewbifurcationreview",
            "reviewvalidationreviewbifurcation nodereview 3D review",
        ),
        "external_ground_truth": _evidence_item(
            NOT_EVALUABLE,
            "strong",
            "current reviewhasorindependent review",
            "cannotreview",
        ),
    }
    structure_reviews: dict[str, Any] = {}
    for track in target_tracks:
        track_id = str(track.get("id"))
        side = str(track.get("side"))
        topology_side = topology.get("sides", {}).get(side, {})
        track_audit = audit_by_id.get(track_id, {})
        structure_reviews[track_id] = {
            "label": f"{side}:{track.get('segment')}",
            "status": NOT_EVALUABLE,
            "strong_identity_confirmed": False,
            "evidence": {
                "centerline_continuity": PASS if continuity else NOT_EVALUABLE,
                "bilateral_symmetry": PASS if bilateral else NOT_EVALUABLE,
                "spatial_corridor": PASS if spatial else NOT_EVALUABLE,
                "competitor_exclusion": track_audit.get("track_competition", {}).get("status", NOT_EVALUABLE),
                "bifurcation_topology": topology_side.get("status", NOT_EVALUABLE),
                "origin_continuity": NOT_EVALUABLE,
                "validated_lumen": NOT_EVALUABLE,
            },
            "reason": "current reviewCandidate trackreview,reviewidentityreviewmissing",
        }
    for side in ("image_left", "image_right"):
        structure_reviews[f"{side}_eca_reference"] = {
            "label": f"{side}:ECA",
            "status": NOT_EVALUABLE,
            "strong_identity_confirmed": False,
            "evidence": {
                "bifurcation_and_branch": topology.get("sides", {}).get(side, {}).get("status", NOT_EVALUABLE),
                "validated_lumen": NOT_EVALUABLE,
            },
            "reason": "ECA isreferencecandidate,notmedical confirmationreview",
        }
    hard_requirements = (
        "cca_origin_continuity",
        "cca_bifurcation_topology",
        "ica_no_cervical_branch",
        "eca_bifurcation_and_branch",
        "ijv_exclusion",
    )
    hard_gate = PASS if all(criteria[name]["status"] == PASS for name in hard_requirements) else NOT_EVALUABLE
    return {
        "status": NOT_EVALUABLE if hard_gate != PASS else PASS,
        "hard_identity_gate": {
            "status": hard_gate,
            "required_criteria": list(hard_requirements),
            "reason": "hasreviewidentityreviewpassedreview,must notreviewCandidate trackreviewmedical confirmation",
        },
        "criteria": criteria,
        "structure_reviews": structure_reviews,
    }


def _track_alignment(
    baseline: dict[str, Any],
    variant: dict[str, Any],
    spacing_xy_mm: float,
) -> dict[str, Any]:
    baseline_points = baseline.get("points", [])
    variant_by_z = {int(point["series_index"]): point for point in variant.get("points", [])}
    distances_mm = []
    for point in baseline_points:
        other = variant_by_z.get(int(point["series_index"]))
        if other is None:
            continue
        distances_mm.append(
            math.hypot(
                float(point["x_px"]) - float(other["x_px"]),
                float(point["y_px"]) - float(other["y_px"]),
            )
            * spacing_xy_mm
        )
    coverage = len(distances_mm) / max(len(baseline_points), 1)
    mean_distance = sum(distances_mm) / len(distances_mm) if distances_mm else math.inf
    max_distance = max(distances_mm, default=math.inf)
    return {
        "baseline_point_count": len(baseline_points),
        "overlap_point_count": len(distances_mm),
        "overlap_rate": round(coverage, 6),
        "mean_position_spread_mm": None if not math.isfinite(mean_distance) else round(mean_distance, 4),
        "max_position_spread_mm": None if not math.isfinite(max_distance) else round(max_distance, 4),
        "status": PASS if coverage >= 0.80 and mean_distance <= 5.0 else NOT_EVALUABLE,
    }


def _parameter_stability(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    baseline_result: dict[str, Any],
    base_config: dict[str, Any],
) -> dict[str, Any]:
    """Re-run the locator under small perturbations and compare positions."""

    params = baseline_result.get("parameters", {})
    baseline_config = dict(base_config)
    baseline_config.update(
        {
            "z_stride": int(params.get("z_stride", baseline_config.get("z_stride", 4))),
            "low_hu": float(params.get("hu_range", [180.0, 1050.0])[0]),
            "high_hu": float(params.get("hu_range", [180.0, 1050.0])[1]),
            "bone_hu": float(params.get("bone_hu", baseline_config.get("bone_hu", 1400.0))),
            "cca_z_ratio": params.get("cca_z_ratio", baseline_config.get("cca_z_ratio", [0.28, 0.58])),
            "branch_z_ratio": params.get("branch_z_ratio", baseline_config.get("branch_z_ratio", [0.50, 0.70])),
        }
    )
    low_hu = float(baseline_config["low_hu"])
    high_hu = float(baseline_config["high_hu"])
    stride = int(baseline_config["z_stride"])
    variants = [
        ("hu_lower_window", {"low_hu": max(100.0, low_hu - 30.0)}),
        ("hu_upper_window", {"low_hu": low_hu + 40.0, "high_hu": high_hu + 100.0}),
        ("twice_slice_density", {"z_stride": max(1, stride // 2)}),
    ]
    target_by_id = {
        track.get("id"): track
        for track in baseline_result.get("tracks", [])
        if track.get("role") == "target"
    }
    variant_reports: list[dict[str, Any]] = []
    for name, changes in variants:
        config = {**baseline_config, **changes}
        result = search_four_vessels_v3(volume, spacing_zyx_mm, config)
        variant_tracks = {track.get("id"): track for track in result.get("tracks", []) if track.get("role") == "target"}
        alignments = {
            track_id: _track_alignment(track, variant_tracks[track_id], float(spacing_zyx_mm[1]))
            for track_id, track in target_by_id.items()
            if track_id in variant_tracks
        }
        complete = len(alignments) == len(target_by_id) and all(item["status"] == PASS for item in alignments.values())
        variant_reports.append(
            {
                "name": name,
                "changes": changes,
                "locator_status": result.get("status", NOT_EVALUABLE),
                "track_alignment": alignments,
                "status": PASS if complete else NOT_EVALUABLE,
            }
        )
    overall = PASS if variant_reports and all(item["status"] == PASS for item in variant_reports) else NOT_EVALUABLE
    return {
        "status": overall,
        "criterion": "overlap >= 80% and mean position spread <= 5 mm for every target track",
        "variants": variant_reports,
    }


def _engineering_evidence(
    base_result: dict[str, Any],
    track_audits: list[dict[str, Any]],
    scope: dict[str, Any],
    stability: dict[str, Any] | None = None,
    topology: dict[str, Any] | None = None,
) -> dict[str, Any]:
    targets = [track for track in base_result.get("tracks", []) if track.get("role") == "target"]
    four_tracks = len(targets) == 4 and all(track.get("status") == "CANDIDATE_FOUND" for track in targets)
    bilateral = base_result.get("gates", {}).get("arterial_corridor_pair", {}).get("status") == PASS
    bone_ok = all(
        float(point.get("bone_context_fraction", 0.0)) <= 0.20
        for track in targets
        for point in track.get("points", [])
    )
    continuity_ok = all(audit["max_gap_slices"] <= 16 for audit in track_audits)
    competitor_ok = all(
        audit.get("track_competition", {}).get("status") == PASS
        for audit in track_audits
    ) and bool(track_audits)
    stability_ok = stability is not None and stability.get("status") == PASS
    topology_status = topology.get("status", NOT_EVALUABLE) if topology else NOT_EVALUABLE
    external_status = NOT_EVALUABLE
    evidence = {
        "four_target_tracks": {"status": PASS if four_tracks else NOT_EVALUABLE, "points": 2.0 if four_tracks else 0.0},
        "bilateral_spatial_pair": {"status": PASS if bilateral else NOT_EVALUABLE, "points": 1.5 if bilateral else 0.0},
        "HU_and_component_scope": {"status": PASS if scope["accepted_component_count"] > 0 else NOT_EVALUABLE, "points": 1.0 if scope["accepted_component_count"] > 0 else 0.0},
        "bone_exclusion": {"status": PASS if bone_ok else NOT_EVALUABLE, "points": 1.0 if bone_ok else 0.0},
        "track_continuity": {"status": PASS if continuity_ok else NOT_EVALUABLE, "points": 1.5 if continuity_ok else 0.0},
        "competitor_exclusion": {"status": PASS if competitor_ok else NOT_EVALUABLE, "points": 1.0 if competitor_ok else 0.0},
        "parameter_stability": {"status": PASS if stability_ok else NOT_EVALUABLE, "points": 1.5 if stability_ok else 0.0},
        "independent_branch_topology": {"status": topology_status, "points": 0.5 if topology_status == PASS else 0.0},
        "external_ground_truth": {"status": external_status, "points": 0.0},
    }
    score = round(sum(item["points"] for item in evidence.values()), 2)
    return {
        "score": score,
        "maximum": 10.0,
        "unit": "engineering evidence points, not medical probability",
        "threshold_for_candidate_identity_review": 8.0,
        "evidence": evidence,
        "status": "CANDIDATE_ONLY" if score < 8.0 else "READY_FOR_ANATOMY_REVIEW",
        "medical_identity_confirmation": NOT_EVALUABLE,
    }


def build_candidate_identity_audit(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    base_result: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a deterministic exclusion audit for a v3 candidate result."""

    if volume.ndim != 3:
        raise ValueError("volume must be a z/y/x array")
    config = dict(config or {})
    accepted_by_z, scope, frame_x_by_z = _raw_and_accepted_components(volume, config)
    target_tracks = [track for track in base_result.get("tracks", []) if track.get("role") == "target"]
    audits = [
        _track_audit(
            track,
            accepted_by_z,
            frame_x_by_z,
            float(spacing_zyx_mm[0]),
            float(_value(config, "competitor_distance_px", 6.0)),
            config,
        )
        for track in target_tracks
    ]
    stability = _parameter_stability(volume, spacing_zyx_mm, base_result, config)
    topology = _branch_topology_audit(
        base_result,
        accepted_by_z,
        frame_x_by_z,
        float(spacing_zyx_mm[0]),
        config,
    )
    anatomy_evidence_matrix = _anatomy_evidence_matrix(
        base_result,
        audits,
        scope,
        topology,
    )
    return {
        "version": VERSION,
        "status": "AUDIT_COMPLETE" if target_tracks else NOT_EVALUABLE,
        "scope": scope,
        "candidate_tracks": audits,
        "parameter_stability": stability,
        "independent_branch_topology": topology,
        "anatomy_evidence_matrix": anatomy_evidence_matrix,
        "engineering_evidence": _engineering_evidence(base_result, audits, scope, stability, topology),
        "warnings": [
            "High HU is an enhancement signal, not an anatomical identity label.",
            "Excluded components are only audited within the configured HU, area, and sampled-slice scope.",
            "Anatomical CCA/ICA/ECA confirmation still requires independent branch evidence or expert ground truth.",
        ],
    }
