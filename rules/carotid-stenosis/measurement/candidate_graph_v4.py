"""Build an auditable candidate graph without forcing anatomical labels."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from typing import Any

from lumen_centerline_v3 import CenterlineResult


NOT_EVALUABLE = "NOT_EVALUABLE"
UNVERIFIED = "UNVERIFIED"


@dataclass
class CandidateGraphResult:
    status: str
    graph_type: str
    anatomy_gate_status: str
    hypotheses: list[dict[str, Any]]
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    candidate_branch_evidence: list[dict[str, Any]]
    gates: dict[str, dict[str, Any]]
    warnings: list[str]


def _adjacency(centerline: CenterlineResult) -> dict[int, list[tuple[int, float]]]:
    adjacency: dict[int, list[tuple[int, float]]] = {int(point["point_id"]): [] for point in centerline.points}
    for edge in centerline.edges:
        start = int(edge["start"])
        end = int(edge["end"])
        distance = float(edge["distance_mm"])
        adjacency.setdefault(start, []).append((end, distance))
        adjacency.setdefault(end, []).append((start, distance))
    return adjacency


def _components(adjacency: dict[int, list[tuple[int, float]]]) -> list[set[int]]:
    remaining = set(adjacency)
    components: list[set[int]] = []
    while remaining:
        start = min(remaining)
        queue: deque[int] = deque([start])
        component: set[int] = set()
        while queue:
            point_id = queue.popleft()
            if point_id in component:
                continue
            component.add(point_id)
            remaining.discard(point_id)
            queue.extend(neighbor for neighbor, _ in adjacency.get(point_id, []))
        components.append(component)
    return components


def _track_hypotheses(candidate_track_sets: dict[str, list[Any]] | None) -> list[dict[str, Any]]:
    hypotheses: list[dict[str, Any]] = []
    for side, tracks in (candidate_track_sets or {}).items():
        for index, track in enumerate(tracks):
            if track is None:
                continue
            points = list(getattr(track, "points", []) or [])
            hypotheses.append(
                {
                    "hypothesis_id": f"{side}_{'primary' if index == 0 else f'alternative_{index}'}",
                    "side": side,
                    "track_role": "primary" if index == 0 else "alternative",
                    "point_count": len(points),
                    "track_span_mm": float(getattr(track, "track_span_mm", 0.0)),
                    "mean_score": float(getattr(track, "mean_score", 0.0)),
                    "status": "CANDIDATE_ONLY",
                    "anatomical_label": UNVERIFIED,
                    "points": points,
                }
            )
    return hypotheses


def _branch_evidence(
    candidate_track_sets: dict[str, list[Any]] | None,
    slice_spacing_mm: float,
    minimum_overlap_mm: float,
) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    for side, tracks in (candidate_track_sets or {}).items():
        primary = tracks[0] if tracks else None
        if primary is None:
            continue
        primary_points = {int(point["series_index"]): point for point in getattr(primary, "points", [])}
        for index, alternative in enumerate(tracks[1:], start=1):
            alternative_id = f"{side}_alternative_{index}"
            common = sorted(
                set(primary_points)
                & {int(point["series_index"]) for point in getattr(alternative, "points", [])}
            )
            if not common:
                evidence.append(
                    {
                        "hypothesis_id": alternative_id,
                        "primary_hypothesis_id": f"{side}_primary",
                        "side": side,
                        "status": NOT_EVALUABLE,
                        "reason": "no_overlapping_slices",
                    }
                )
                continue
            alternative_points = {int(point["series_index"]): point for point in getattr(alternative, "points", [])}
            separations = []
            for series_index in common:
                primary_point = primary_points[series_index]
                alternative_point = alternative_points[series_index]
                dx = float(alternative_point["x_px"]) - float(primary_point["x_px"])
                dy = float(alternative_point["y_px"]) - float(primary_point["y_px"])
                separations.append(float((dx * dx + dy * dy) ** 0.5))
            overlap_mm = float((common[-1] - common[0]) * slice_spacing_mm)
            evidence.append(
                {
                    "hypothesis_id": alternative_id,
                    "primary_hypothesis_id": f"{side}_primary",
                    "side": side,
                    "status": "BRANCH_CANDIDATE" if overlap_mm >= minimum_overlap_mm else NOT_EVALUABLE,
                    "reason": "persistent_near_primary_track",
                    "overlap_start_series_index": common[0],
                    "overlap_end_series_index": common[-1],
                    "overlap_mm": overlap_mm,
                    "median_separation_px": float(sorted(separations)[len(separations) // 2]),
                    "minimum_separation_px": float(min(separations)),
                    "maximum_separation_px": float(max(separations)),
                    "alternative_track_span_mm": float(getattr(alternative, "track_span_mm", 0.0)),
                    "anatomical_label": UNVERIFIED,
                }
            )
    return evidence


def build_candidate_graph(
    centerline: CenterlineResult,
    candidate_track_sets: dict[str, list[Any]] | None = None,
    slice_spacing_mm: float = 1.0,
    minimum_branch_overlap_mm: float = 20.0,
) -> CandidateGraphResult:
    """Return a graph or forest while preserving every automatic hypothesis.

    The graph is deliberately anatomical-label agnostic. A geometrically valid
    Y shape is a `tree_candidate`, while disconnected or incomplete geometry is
    a `candidate_forest`; neither state confirms CCA, ICA, or ECA.
    """

    point_map = {int(point["point_id"]): point for point in centerline.points}
    adjacency = _adjacency(centerline)
    degree = {point_id: len(neighbors) for point_id, neighbors in adjacency.items()}
    components = _components(adjacency) if adjacency else []
    bifurcations = [point_id for point_id, value in degree.items() if value >= 3]
    endpoints = [point_id for point_id, value in degree.items() if value == 1]
    hypotheses = _track_hypotheses(candidate_track_sets)
    branch_evidence = _branch_evidence(candidate_track_sets, slice_spacing_mm, minimum_branch_overlap_mm)

    nodes: list[dict[str, Any]] = []
    for point_id, point in sorted(point_map.items()):
        role = "bifurcation_candidate" if degree.get(point_id, 0) >= 3 else (
            "endpoint_candidate" if degree.get(point_id, 0) == 1 else "centerline_point"
        )
        nodes.append(
            {
                "node_id": f"point_{point_id}",
                "source_centerline_sample": point_id,
                "candidate_role": role,
                "anatomical_label": UNVERIFIED,
                "track_side": point.get("track_side"),
                "component_id": point.get("component_id"),
                "patient_coordinates_mm": point.get("physical_zyx_mm"),
                "source_sop_uid": point.get("source_sop_uid"),
            }
        )

    edges: list[dict[str, Any]] = []
    for edge in centerline.edges:
        start = int(edge["start"])
        end = int(edge["end"])
        edges.append(
            {
                "edge_id": f"point_{start}_to_point_{end}",
                "start_node": f"point_{start}",
                "end_node": f"point_{end}",
                "distance_mm": float(edge["distance_mm"]),
                "status": "CANDIDATE_ONLY",
                "anatomical_label": UNVERIFIED,
            }
        )

    gates = {
        "centerline_available": {"status": "PASS" if point_map else NOT_EVALUABLE, "count": len(point_map)},
        "candidate_hypotheses_available": {"status": "PASS" if hypotheses else NOT_EVALUABLE, "count": len(hypotheses)},
        "single_connected_component": {"status": "PASS" if len(components) == 1 else NOT_EVALUABLE, "count": len(components)},
        "single_bifurcation_candidate": {"status": "PASS" if len(bifurcations) == 1 else NOT_EVALUABLE, "count": len(bifurcations)},
        "three_endpoint_candidates": {"status": "PASS" if len(endpoints) == 3 else NOT_EVALUABLE, "count": len(endpoints)},
    }
    is_tree_geometry = all(
        gates[name]["status"] == "PASS"
        for name in ("centerline_available", "single_connected_component", "single_bifurcation_candidate", "three_endpoint_candidates")
    )
    graph_type = "tree_candidate" if is_tree_geometry else "candidate_forest"
    status = "PASS" if point_map and hypotheses else NOT_EVALUABLE
    warnings = [
        "This graph preserves automatic hypotheses and is not an anatomical diagnosis.",
        "CCA, ICA, and ECA labels remain UNVERIFIED until an explicit anatomy gate passes.",
    ]
    if graph_type == "candidate_forest":
        warnings.append("The automatic graph is incomplete or disconnected; no single-root tree was forced.")
    return CandidateGraphResult(
        status=status,
        graph_type=graph_type,
        anatomy_gate_status="CANDIDATE_ONLY" if status == "PASS" else NOT_EVALUABLE,
        hypotheses=hypotheses,
        nodes=nodes,
        edges=edges,
        candidate_branch_evidence=branch_evidence,
        gates=gates,
        warnings=warnings,
    )


def candidate_graph_dict(result: CandidateGraphResult) -> dict[str, Any]:
    """Serialize the dataclass without turning unverified labels into claims."""

    return {"version": "candidate_graph_v4", **asdict(result)}
