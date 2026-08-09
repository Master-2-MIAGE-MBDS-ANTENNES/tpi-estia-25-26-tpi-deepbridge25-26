"""Infer a conservative carotid-tree graph from an automatic centerline."""

from __future__ import annotations

from dataclasses import dataclass, field
from collections import deque
from typing import Any

import numpy as np

from lumen_centerline_v3 import CenterlineResult


NOT_EVALUABLE = "NOT_EVALUABLE"


@dataclass
class TreeResult:
    status: str
    anatomy_gate_status: str
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    gates: dict[str, dict[str, Any]]
    warnings: list[str]
    candidate_branch_evidence: list[dict[str, Any]] = field(default_factory=list)


def _adjacency(centerline: CenterlineResult) -> dict[int, list[tuple[int, float]]]:
    adjacency: dict[int, list[tuple[int, float]]] = {int(point["point_id"]): [] for point in centerline.points}
    for edge in centerline.edges:
        start = int(edge["start"])
        end = int(edge["end"])
        distance = float(edge["distance_mm"])
        adjacency.setdefault(start, []).append((end, distance))
        adjacency.setdefault(end, []).append((start, distance))
    return adjacency


def _path_to_bifurcation(
    adjacency: dict[int, list[tuple[int, float]]],
    start: int,
    bifurcation: int,
) -> tuple[list[int], float]:
    queue: deque[tuple[int, list[int], float]] = deque([(start, [start], 0.0)])
    visited = {start}
    while queue:
        current, path, distance = queue.popleft()
        if current == bifurcation:
            return path, distance
        for neighbor, step_distance in adjacency.get(current, []):
            if neighbor in visited:
                continue
            visited.add(neighbor)
            queue.append((neighbor, path + [neighbor], distance + step_distance))
    return [], 0.0


def _point_map(centerline: CenterlineResult) -> dict[int, dict[str, Any]]:
    return {int(point["point_id"]): point for point in centerline.points}


def _unavailable_nodes(reason: str, point_map: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "node_id": name,
            "tree_role": role,
            "anatomical_label": NOT_EVALUABLE,
            "reason": reason,
            "source_centerline_sample": None,
            "patient_coordinates_mm": None,
        }
        for name, role in (
            ("root", "root"),
            ("bifurcation", "bifurcation"),
            ("cca", "branch"),
            ("ica", "branch"),
            ("eca", "branch"),
        )
    ]


def _branch_evidence(
    candidate_track_sets: dict[str, list[Any]] | None,
    spacing_z_mm: float,
    config: dict[str, float | int],
) -> list[dict[str, Any]]:
    """Describe alternative tracks without promoting them to anatomy labels."""

    if not candidate_track_sets:
        return []
    evidence: list[dict[str, Any]] = []
    minimum_overlap = float(config.get("minimum_branch_track_span_mm", 20.0))
    for side, tracks in candidate_track_sets.items():
        if not tracks:
            continue
        primary = tracks[0]
        primary_by_z = {int(point["series_index"]): point for point in primary.points}
        for candidate_index, alternative in enumerate(tracks[1:], start=1):
            alternative_by_z = {int(point["series_index"]): point for point in alternative.points}
            common = sorted(set(primary_by_z) & set(alternative_by_z))
            if not common:
                evidence.append(
                    {
                        "side": side,
                        "candidate_index": candidate_index,
                        "status": NOT_EVALUABLE,
                        "reason": "no_overlapping_slices",
                    }
                )
                continue
            separations = [
                float(
                    np.hypot(
                        float(primary_by_z[z]["x_px"]) - float(alternative_by_z[z]["x_px"]),
                        float(primary_by_z[z]["y_px"]) - float(alternative_by_z[z]["y_px"]),
                    )
                )
                for z in common
            ]
            overlap_mm = (common[-1] - common[0]) * spacing_z_mm
            evidence.append(
                {
                    "side": side,
                    "candidate_index": candidate_index,
                    "status": "BRANCH_CANDIDATE" if overlap_mm >= minimum_overlap else NOT_EVALUABLE,
                    "reason": "persistent_near_primary_track",
                    "overlap_start_series_index": common[0],
                    "overlap_end_series_index": common[-1],
                    "overlap_mm": float(overlap_mm),
                    "median_separation_px": float(np.median(separations)),
                    "minimum_separation_px": float(min(separations)),
                    "maximum_separation_px": float(max(separations)),
                    "alternative_track_span_mm": float(alternative.track_span_mm),
                }
            )
    return evidence


def build_carotid_tree(
    centerline: CenterlineResult,
    profile: Any,
    config: dict[str, float | int],
    candidate_track_sets: dict[str, list[Any]] | None = None,
) -> TreeResult:
    """Return explicit labels only for a graph with one root and two branches."""

    point_map = _point_map(centerline)
    adjacency = _adjacency(centerline)
    branch_evidence = _branch_evidence(candidate_track_sets, float(config.get("slice_spacing_mm", 1.0)), config)
    if not point_map:
        return TreeResult(
            status=NOT_EVALUABLE,
            anatomy_gate_status=NOT_EVALUABLE,
            nodes=_unavailable_nodes("centerline_empty", point_map),
            edges=[],
            gates={"centerline_available": {"status": NOT_EVALUABLE}},
            warnings=["No centerline points are available for topology inference."],
            candidate_branch_evidence=branch_evidence,
        )
    degree = {point_id: len(neighbors) for point_id, neighbors in adjacency.items()}
    bifurcations = [point_id for point_id, value in degree.items() if value >= 3]
    endpoints = [point_id for point_id, value in degree.items() if value == 1]
    gates: dict[str, dict[str, Any]] = {
        "centerline_available": {"status": "PASS"},
        "single_bifurcation": {"status": "PASS" if len(bifurcations) == 1 else NOT_EVALUABLE, "count": len(bifurcations)},
        "three_endpoints": {"status": "PASS" if len(endpoints) == 3 else NOT_EVALUABLE, "count": len(endpoints)},
    }
    if len(bifurcations) != 1 or len(endpoints) != 3:
        reason = "branch_identity_gate_failed"
        return TreeResult(
            status=NOT_EVALUABLE,
            anatomy_gate_status=NOT_EVALUABLE,
            nodes=_unavailable_nodes(reason, point_map),
            edges=[],
            gates=gates,
            warnings=["The automatic centerline graph does not contain one root and two branches."],
            candidate_branch_evidence=branch_evidence,
        )

    bifurcation = bifurcations[0]
    paths = []
    for endpoint in endpoints:
        path, distance = _path_to_bifurcation(adjacency, endpoint, bifurcation)
        if path:
            paths.append({"endpoint": endpoint, "path": path, "distance_mm": distance})
    if len(paths) != 3:
        gates["endpoint_paths"] = {"status": NOT_EVALUABLE, "count": len(paths)}
        return TreeResult(
            status=NOT_EVALUABLE,
            anatomy_gate_status=NOT_EVALUABLE,
            nodes=_unavailable_nodes("endpoint_path_failed", point_map),
            edges=[],
            gates=gates,
            warnings=["Not every branch endpoint can be connected to the candidate bifurcation."],
            candidate_branch_evidence=branch_evidence,
        )
    paths.sort(key=lambda item: float(item["distance_mm"]), reverse=True)
    trunk, branch_a, branch_b = paths
    branch_ratio = float(branch_a["distance_mm"]) / max(float(branch_b["distance_mm"]), 1e-6)
    # Equal-length daughter branches are valid graph geometry; anatomy labels
    # remain candidates until a later gate confirms their direction/calibre.
    branch_ratio_ok = 1.0 <= branch_ratio <= float(config.get("maximum_branch_length_ratio", 8.0))
    gates["branch_length_geometry"] = {"status": "PASS" if branch_ratio_ok else NOT_EVALUABLE, "long_short_ratio": branch_ratio}
    if not branch_ratio_ok:
        return TreeResult(
            status=NOT_EVALUABLE,
            anatomy_gate_status=NOT_EVALUABLE,
            nodes=_unavailable_nodes("branch_length_gate_failed", point_map),
            edges=[],
            gates=gates,
            warnings=["The two automatic daughter branches do not have a plausible length relationship."],
            candidate_branch_evidence=branch_evidence,
        )

    def coords(point_id: int) -> list[float] | None:
        point = point_map.get(point_id)
        return point.get("physical_zyx_mm") if point else None

    nodes = [
        {
            "node_id": "root",
            "tree_role": "root",
            "anatomical_label": "CCA",
            "source_centerline_sample": trunk["endpoint"],
            "patient_coordinates_mm": coords(trunk["endpoint"]),
        },
        {
            "node_id": "bifurcation",
            "tree_role": "bifurcation",
            "anatomical_label": "carotid_bifurcation_candidate",
            "source_centerline_sample": bifurcation,
            "patient_coordinates_mm": coords(bifurcation),
        },
        {
            "node_id": "cca",
            "tree_role": "branch",
            "anatomical_label": "CCA",
            "source_centerline_sample": trunk["endpoint"],
            "patient_coordinates_mm": coords(trunk["endpoint"]),
        },
        {
            "node_id": "ica",
            "tree_role": "branch",
            "anatomical_label": "ICA_candidate",
            "source_centerline_sample": branch_a["endpoint"],
            "patient_coordinates_mm": coords(branch_a["endpoint"]),
        },
        {
            "node_id": "eca",
            "tree_role": "branch",
            "anatomical_label": "ECA_candidate",
            "source_centerline_sample": branch_b["endpoint"],
            "patient_coordinates_mm": coords(branch_b["endpoint"]),
        },
    ]
    edges = [
        {"edge_id": "cca_to_bifurcation", "start_node": "root", "end_node": "bifurcation", "length_mm": trunk["distance_mm"], "status": "CANDIDATE"},
        {"edge_id": "bifurcation_to_ica", "start_node": "bifurcation", "end_node": "ica", "length_mm": branch_a["distance_mm"], "status": "CANDIDATE"},
        {"edge_id": "bifurcation_to_eca", "start_node": "bifurcation", "end_node": "eca", "length_mm": branch_b["distance_mm"], "status": "CANDIDATE"},
    ]
    return TreeResult(
        status="PASS",
        anatomy_gate_status="CANDIDATE_REVIEW_ONLY",
        nodes=nodes,
        edges=edges,
        gates=gates,
        warnings=[
            "ICA/ECA labels are geometric candidates until an automatic anatomy classifier or expert reference confirms them.",
            "Tree topology does not by itself establish a medical stenosis finding.",
        ],
        candidate_branch_evidence=branch_evidence,
    )
