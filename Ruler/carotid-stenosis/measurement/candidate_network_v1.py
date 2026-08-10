"""Extract a review-only candidate vessel network from a reconstructed volume.

The network is intentionally broader than the four-vessel search. It keeps
enhanced, compact components that can be linked through patient-space slices,
so the reviewer can see competing vascular paths instead of only the selected
CCA/ICA hypotheses. It is not an anatomical segmentation or a diagnosis.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from four_vessel_search_v2 import (
    Component,
    _component_distance,
    _slice_components,
    _smooth_frames,
    _vertebra_frame,
)
from four_vessel_search_v3 import _arterial_score


VERSION = "candidate_network_v1"
FOUND = "CANDIDATE_FOUND"
NOT_EVALUABLE = "NOT_EVALUABLE"


def _value(config: dict[str, Any], key: str, default: Any) -> Any:
    return config.get(key, default)


def _serialize_component(component: Component, node_id: str) -> dict[str, Any]:
    return {
        "node_id": node_id,
        "series_index": int(component.series_index),
        "x_px": round(float(component.x_px), 4),
        "y_px": round(float(component.y_px), 4),
        "area_px": int(component.area_px),
        "mean_hu": round(float(component.mean_hu), 4),
        "max_hu": round(float(component.max_hu), 4),
        "fill_ratio": round(float(component.fill_ratio), 6),
        "aspect_ratio": round(float(component.aspect_ratio), 6),
        "bone_context_fraction": round(float(component.bone_context_fraction), 6),
        "candidate_score": round(float(component.component_score), 6),
    }


def _component_buckets(
    volume: np.ndarray,
    config: dict[str, Any],
) -> tuple[list[int], dict[int, list[Component]]]:
    stride = max(1, int(_value(config, "z_stride", 2)))
    start = max(0, int(_value(config, "network_z_start", 0)))
    end = min(volume.shape[0] - 1, int(_value(config, "network_z_end", volume.shape[0] - 1)))
    if end < start:
        return [], {}
    z_values = list(range(start, end + 1, stride))
    raw_frames = [
        _vertebra_frame(volume[z], float(_value(config, "bone_hu", 1400.0)), volume.shape[2] / 2.0)
        for z in z_values
    ]
    frames = _smooth_frames(raw_frames)
    buckets: dict[int, list[Component]] = {}
    minimum_score = float(_value(config, "network_min_component_score", 0.15))
    maximum_bone_context = float(_value(config, "network_max_bone_context_fraction", 0.35))
    maximum_components = int(_value(config, "network_max_components_per_slice", 24))
    maximum_component_area = int(
        _value(
            config,
            "network_max_area_px",
            max(240, int(volume.shape[1] * volume.shape[2] * 0.25)),
        )
    )
    for z, frame in zip(z_values, frames):
        components = _slice_components(
            volume[z],
            z,
            frame,
            float(_value(config, "low_hu", 180.0)),
            float(_value(config, "high_hu", 1200.0)),
            float(_value(config, "bone_hu", 1400.0)),
            int(_value(config, "min_area_px", 3)),
            maximum_component_area,
        )
        buckets[z] = sorted(
            (
                component
                for component in components
                if component.component_score >= minimum_score
                and component.bone_context_fraction <= maximum_bone_context
            ),
            key=lambda component: component.component_score,
            reverse=True,
        )[:maximum_components]
    return z_values, buckets


def _link_components(
    z_values: list[int],
    buckets: dict[int, list[Component]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    node_records: list[dict[str, Any]] = []
    node_components: dict[str, Component] = {}
    for z in z_values:
        for index, component in enumerate(buckets.get(z, [])):
            node_id = f"z{z:04d}_n{index:03d}"
            node_components[node_id] = component
            node_records.append(_serialize_component(component, node_id))

    node_by_z: dict[int, list[str]] = {}
    for node_id, component in node_components.items():
        node_by_z.setdefault(component.series_index, []).append(node_id)

    maximum_motion = float(_value(config, "network_max_motion_px", 12.0))
    gap_tolerance = float(_value(config, "network_gap_motion_px", 3.0))
    maximum_area_ratio = float(_value(config, "network_max_area_ratio", 8.0))
    maximum_gap_steps = max(1, int(_value(config, "network_max_gap_steps", 2)))
    maximum_neighbors = max(1, int(_value(config, "network_max_neighbors_per_node", 2)))
    edges: dict[tuple[str, str], dict[str, Any]] = {}

    for z_index, z in enumerate(z_values):
        for current_id in node_by_z.get(z, []):
            current = node_components[current_id]
            candidates: list[tuple[float, str, int]] = []
            for previous_z in reversed(z_values[max(0, z_index - maximum_gap_steps) : z_index]):
                gap_steps = max(1, round((z - previous_z) / max(z_values[1] - z_values[0], 1))) if z_index else 1
                if gap_steps > maximum_gap_steps:
                    continue
                for previous_id in node_by_z.get(previous_z, []):
                    previous = node_components[previous_id]
                    distance = _component_distance(previous, current)
                    if distance > maximum_motion + gap_tolerance * max(0, gap_steps - 1):
                        continue
                    area_ratio = max(previous.area_px, current.area_px) / max(min(previous.area_px, current.area_px), 1)
                    if area_ratio > maximum_area_ratio:
                        continue
                    cost = distance + 2.0 * abs(math.log(area_ratio)) - 2.0 * current.component_score
                    candidates.append((cost, previous_id, gap_steps))
            for cost, previous_id, gap_steps in sorted(candidates)[:maximum_neighbors]:
                key = tuple(sorted((previous_id, current_id)))
                if key in edges:
                    continue
                previous = node_components[previous_id]
                edges[key] = {
                    "source": previous_id,
                    "target": current_id,
                    "source_series_index": int(previous.series_index),
                    "target_series_index": int(current.series_index),
                    "gap_steps": int(gap_steps),
                    "distance_px": round(_component_distance(previous, current), 4),
                    "link_cost": round(float(cost), 4),
                }
    return node_records, list(edges.values())


class _UnionFind:
    def __init__(self, values: list[str]) -> None:
        self.parent = {value: value for value in values}

    def find(self, value: str) -> str:
        parent = self.parent[value]
        if parent != value:
            self.parent[value] = self.find(parent)
        return self.parent[value]

    def union(self, first: str, second: str) -> None:
        left, right = self.find(first), self.find(second)
        if left != right:
            self.parent[right] = left


def _build_tracks(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    spacing_z_mm: float,
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    node_map = {node["node_id"]: node for node in nodes}
    union_find = _UnionFind(list(node_map))
    for edge in edges:
        union_find.union(edge["source"], edge["target"])

    groups: dict[str, list[str]] = {}
    for node_id in node_map:
        groups.setdefault(union_find.find(node_id), []).append(node_id)
    minimum_nodes = int(_value(config, "network_min_track_nodes", 8))
    minimum_span = float(_value(config, "network_min_span_mm", 10.0))
    retained_groups: set[str] = set()
    tracks: list[dict[str, Any]] = []
    for component_index, (root, node_ids) in enumerate(sorted(groups.items())):
        ordered = sorted(node_ids, key=lambda node_id: node_map[node_id]["series_index"])
        series = [int(node_map[node_id]["series_index"]) for node_id in ordered]
        span_mm = (max(series) - min(series)) * spacing_z_mm if series else 0.0
        if len(node_ids) < minimum_nodes or span_mm < minimum_span:
            continue
        retained_groups.add(root)
        by_slice: dict[int, dict[str, Any]] = {}
        for node_id in ordered:
            node = node_map[node_id]
            previous = by_slice.get(node["series_index"])
            if previous is None or node["candidate_score"] > previous["candidate_score"]:
                by_slice[node["series_index"]] = node
        representative_points = [by_slice[index] for index in sorted(by_slice)]
        tracks.append(
            {
                "id": f"network_component_{component_index:03d}",
                "role": "unverified_network",
                "status": "CANDIDATE_ONLY",
                "node_ids": sorted(node_ids),
                "component_node_count": len(node_ids),
                "point_count": len(representative_points),
                "start_series_index": min(series),
                "end_series_index": max(series),
                "span_mm_proxy": round(span_mm, 4),
                "points": representative_points,
            }
        )

    retained_nodes = {
        node_id
        for root, node_ids in groups.items()
        if root in retained_groups
        for node_id in node_ids
    }
    retained_edges = [
        edge
        for edge in edges
        if edge["source"] in retained_nodes and edge["target"] in retained_nodes
    ]
    return tracks, retained_edges


def _node_component(node: dict[str, Any]) -> Component:
    return Component(
        series_index=int(node["series_index"]),
        x_px=float(node["x_px"]),
        y_px=float(node["y_px"]),
        area_px=int(node["area_px"]),
        mean_hu=float(node["mean_hu"]),
        max_hu=float(node["max_hu"]),
        fill_ratio=float(node["fill_ratio"]),
        aspect_ratio=float(node["aspect_ratio"]),
        bone_context_fraction=float(node["bone_context_fraction"]),
        component_score=float(node["candidate_score"]),
    )


def _anchor_distance(
    node: dict[str, Any],
    anchors_by_series: dict[int, list[dict[str, Any]]],
    maximum_slice_gap: int,
) -> float:
    series_index = int(node["series_index"])
    distances = [
        math.hypot(float(node["x_px"]) - float(anchor["x_px"]), float(node["y_px"]) - float(anchor["y_px"]))
        for series in range(series_index - maximum_slice_gap, series_index + maximum_slice_gap + 1)
        for anchor in anchors_by_series.get(series, [])
    ]
    return min(distances, default=math.inf)


def filter_arterial_candidate_network(
    network: dict[str, Any],
    volume: np.ndarray,
    arterial_anchors: list[dict[str, Any]],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Retain only network components that are plausible arterial candidates.

    This is a display filter, not an artery-versus-vein classifier.  It reuses
    the v3 arterial corridor score and requires either a stable arterial score
    or support near an already selected CCA/ICA candidate.  The original broad
    network remains available as a separate audit artifact.
    """

    config = dict(config or {})
    if volume.ndim != 3 or not arterial_anchors:
        return {
            **network,
            "version": "arterial_candidate_network_v1",
            "status": NOT_EVALUABLE,
            "anatomy_status": "ARTERIAL_CANDIDATE_ONLY",
            "filter_status": "NO_ANCHORS",
            "tracks": [],
            "nodes": [],
            "edges": [],
            "node_count": 0,
            "edge_count": 0,
            "component_count": 0,
            "warnings": [
                "No automatic CCA/ICA anchors were available for arterial candidate filtering.",
                "The broad enhanced-structure network is retained separately for audit only.",
            ],
        }

    bone_hu = float(_value(config, "bone_hu", 1400.0))
    score_threshold = float(_value(config, "arterial_network_min_score", 0.55))
    anchored_score_threshold = float(_value(config, "arterial_network_anchored_min_score", 0.40))
    maximum_anchor_distance = float(_value(config, "arterial_network_max_anchor_distance_px", 28.0))
    maximum_slice_gap = max(0, int(_value(config, "arterial_network_anchor_slice_gap", 12)))
    minimum_anchor_hits = max(1, int(_value(config, "arterial_network_min_anchor_hits", 2)))
    anchors_by_series: dict[int, list[dict[str, Any]]] = {}
    for anchor in arterial_anchors:
        anchors_by_series.setdefault(int(anchor["series_index"]), []).append(anchor)

    node_map = {str(node["node_id"]): node for node in network.get("nodes", [])}
    frames = {
        series_index: _vertebra_frame(volume[series_index], bone_hu, volume.shape[2] / 2.0)
        for series_index in {int(node["series_index"]) for node in node_map.values()}
        if 0 <= series_index < volume.shape[0]
    }
    retained_tracks: list[dict[str, Any]] = []
    retained_node_ids: set[str] = set()
    for track in network.get("tracks", []):
        node_ids = [str(node_id) for node_id in track.get("node_ids", []) if str(node_id) in node_map]
        if not node_ids:
            continue
        scores: list[float] = []
        anchor_distances: list[float] = []
        for node_id in node_ids:
            node = node_map[node_id]
            component = _node_component(node)
            frame = frames.get(component.series_index)
            if frame is None:
                continue
            scores.append(_arterial_score(component, frame, volume.shape[1], volume.shape[2], config))
            anchor_distances.append(_anchor_distance(node, anchors_by_series, maximum_slice_gap))
        if not scores:
            continue
        median_score = float(np.median(scores))
        anchor_hits = sum(distance <= maximum_anchor_distance for distance in anchor_distances)
        is_arterial_candidate = median_score >= score_threshold or (
            median_score >= anchored_score_threshold and anchor_hits >= minimum_anchor_hits
        )
        if not is_arterial_candidate:
            continue
        retained_node_ids.update(node_ids)
        retained_tracks.append(
            {
                **track,
                "role": "arterial_candidate_network",
                "status": "ARTERIAL_CANDIDATE_ONLY",
                "arterial_candidate_score": round(median_score, 6),
                "anchor_distance_min_px": round(min(anchor_distances), 4),
                "anchor_hit_count": int(anchor_hits),
                "filter_reason": "v3 arterial corridor score or anchored continuity",
            }
        )

    retained_nodes = [node for node in network.get("nodes", []) if str(node["node_id"]) in retained_node_ids]
    retained_edges = [
        edge
        for edge in network.get("edges", [])
        if str(edge["source"]) in retained_node_ids and str(edge["target"]) in retained_node_ids
    ]
    return {
        **network,
        "version": "arterial_candidate_network_v1",
        "source_network_version": network.get("version", VERSION),
        "status": FOUND if retained_tracks else NOT_EVALUABLE,
        "anatomy_status": "ARTERIAL_CANDIDATE_ONLY",
        "filter_status": "CANDIDATE_FILTER_APPLIED",
        "search_method": "v3_arterial_score_plus_cca_ica_anchor_proximity",
        "node_count": len(retained_nodes),
        "edge_count": len(retained_edges),
        "component_count": len(retained_tracks),
        "nodes": retained_nodes,
        "edges": retained_edges,
        "tracks": retained_tracks,
        "filter_parameters": {
            "arterial_network_min_score": score_threshold,
            "arterial_network_anchored_min_score": anchored_score_threshold,
            "arterial_network_max_anchor_distance_px": maximum_anchor_distance,
            "arterial_network_anchor_slice_gap": maximum_slice_gap,
            "arterial_network_min_anchor_hits": minimum_anchor_hits,
        },
        "warnings": [
            "These are arterial-like candidates selected for review, not confirmed arteries.",
            "The filter is not a validated artery-versus-vein classifier.",
            "A candidate network does not establish a lumen boundary or formal stenosis measurement.",
        ],
    }


def extract_candidate_network(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a broad, review-only network from the complete reconstructed volume."""

    if volume.ndim != 3:
        raise ValueError("volume must be a z/y/x array")
    config = dict(config or {})
    z_values, buckets = _component_buckets(volume, config)
    nodes, edges = _link_components(z_values, buckets, config)
    tracks, retained_edges = _build_tracks(nodes, edges, float(spacing_zyx_mm[0]), config)
    retained_node_ids = {node_id for edge in retained_edges for node_id in (edge["source"], edge["target"])}
    retained_nodes = [node for node in nodes if node["node_id"] in retained_node_ids]
    return {
        "version": VERSION,
        "status": FOUND if tracks else NOT_EVALUABLE,
        "anatomy_status": "CANDIDATE_ONLY",
        "search_method": "complete_3d_slice_component_graph",
        "source": "complete_reconstructed_3d_volume",
        "volume_shape_zyx": [int(value) for value in volume.shape],
        "z_range": [z_values[0], z_values[-1]] if z_values else [None, None],
        "node_count": len(retained_nodes),
        "edge_count": len(retained_edges),
        "component_count": len(tracks),
        "parameters": {
            "z_stride": int(_value(config, "z_stride", 2)),
            "hu_range": [float(_value(config, "low_hu", 180.0)), float(_value(config, "high_hu", 1200.0))],
            "network_max_motion_px": float(_value(config, "network_max_motion_px", 12.0)),
            "network_max_gap_steps": int(_value(config, "network_max_gap_steps", 2)),
            "network_min_span_mm": float(_value(config, "network_min_span_mm", 10.0)),
        },
        "nodes": retained_nodes,
        "edges": retained_edges,
        "tracks": tracks,
        "warnings": [
            "This network contains enhanced vascular candidates in the automatically bounded review corridor.",
            "Gray network paths are not confirmed CCA, ICA, ECA, IJV, or another anatomical identity.",
            "A candidate network does not establish a lumen boundary or formal stenosis measurement.",
        ],
    }


def build_network_mask(shape: tuple[int, int, int], network: dict[str, Any], radius_px: int = 3) -> np.ndarray:
    """Rasterize retained network nodes for the viewer's candidate-HU layer."""

    mask = np.zeros(shape, dtype=bool)
    radius = max(1, int(radius_px))
    yy, xx = np.ogrid[-radius : radius + 1, -radius : radius + 1]
    disk = (xx * xx + yy * yy) <= radius * radius
    for point in network.get("nodes", []):
        z = int(point["series_index"])
        y = int(round(point["y_px"]))
        x = int(round(point["x_px"]))
        if not (0 <= z < shape[0]):
            continue
        y0, y1 = max(0, y - radius), min(shape[1], y + radius + 1)
        x0, x1 = max(0, x - radius), min(shape[2], x + radius + 1)
        mask[z, y0:y1, x0:x1] |= disk[: y1 - y0, : x1 - x0]
    return mask
