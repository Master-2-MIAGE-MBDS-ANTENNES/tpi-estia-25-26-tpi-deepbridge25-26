from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from candidate_graph_v4 import build_candidate_graph
from lumen_centerline_v3 import CenterlineResult


def _centerline(edges: list[dict[str, float | int]], count: int) -> CenterlineResult:
    points = [
        {
            "point_id": index,
            "component_id": 1,
            "voxel_zyx": [float(index), 0.0, 0.0],
            "physical_zyx_mm": [float(index), 0.0, 0.0],
            "track_side": "image_right",
            "source_sop_uid": f"sop-{index}",
        }
        for index in range(count)
    ]
    return CenterlineResult(skeleton=None, points=points, edges=edges, component_count=1, status="PASS")


def _track(side: str, role: str = "primary") -> SimpleNamespace:
    return SimpleNamespace(
        side=side,
        points=[{"series_index": 0, "x_px": 1.0, "y_px": 2.0}],
        track_span_mm=30.0,
        mean_score=0.8,
    )


def _track_with_points(side: str, points: list[dict]) -> SimpleNamespace:
    return SimpleNamespace(side=side, points=points, track_span_mm=30.0, mean_score=0.8)


def test_y_geometry_is_kept_as_tree_candidate_with_unverified_labels() -> None:
    edges = [
        *[{"start": index, "end": index + 1, "distance_mm": 1.0} for index in range(6)],
        {"start": 6, "end": 7, "distance_mm": 1.0},
        {"start": 7, "end": 8, "distance_mm": 1.0},
        {"start": 6, "end": 9, "distance_mm": 1.0},
        {"start": 9, "end": 10, "distance_mm": 1.0},
    ]
    result = build_candidate_graph(_centerline(edges, 11), {"image_right": [_track("image_right")]})
    assert result.status == "PASS"
    assert result.graph_type == "tree_candidate"
    assert result.anatomy_gate_status == "CANDIDATE_ONLY"
    assert all(node["anatomical_label"] == "UNVERIFIED" for node in result.nodes)


def test_disconnected_geometry_is_retained_as_candidate_forest() -> None:
    edges = [{"start": 0, "end": 1, "distance_mm": 1.0}, {"start": 2, "end": 3, "distance_mm": 1.0}]
    result = build_candidate_graph(
        _centerline(edges, 4),
        {"image_left": [_track("image_left")], "image_right": [_track("image_right"), _track("image_right", "alternative")]},
    )
    assert result.status == "PASS"
    assert result.graph_type == "candidate_forest"
    assert len(result.hypotheses) == 3
    assert any("single-root tree" in warning for warning in result.warnings)


def test_persistent_near_track_is_branch_evidence_not_anatomical_label() -> None:
    primary = _track_with_points(
        "image_right",
        [{"series_index": index, "x_px": 10.0, "y_px": 10.0} for index in range(10)],
    )
    alternative = _track_with_points(
        "image_right",
        [{"series_index": index, "x_px": 22.0, "y_px": 10.0} for index in range(2, 9)],
    )
    result = build_candidate_graph(
        _centerline([{"start": 0, "end": 1, "distance_mm": 1.0}], 2),
        {"image_right": [primary, alternative]},
        slice_spacing_mm=1.0,
        minimum_branch_overlap_mm=5.0,
    )
    assert result.candidate_branch_evidence[0]["status"] == "BRANCH_CANDIDATE"
    assert result.candidate_branch_evidence[0]["anatomical_label"] == "UNVERIFIED"


def test_empty_geometry_is_not_evaluable() -> None:
    result = build_candidate_graph(_centerline([], 0), {})
    assert result.status == "NOT_EVALUABLE"
    assert result.graph_type == "candidate_forest"
