from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from carotid_tree_v3 import build_carotid_tree
from lumen_centerline_v3 import CenterlineResult


def _y_centerline() -> CenterlineResult:
    points = []
    for point_id, coordinate in enumerate(
        [
            (0, 0, 0),
            (1, 0, 0),
            (2, 0, 0),
            (3, 0, 0),
            (4, 0, 0),
            (5, 0, 0),
            (6, 0, 0),
            (7, -1, 0),
            (8, -2, 0),
            (7, 1, 0),
            (8, 2, 0),
        ]
    ):
        points.append({"point_id": point_id, "physical_zyx_mm": list(coordinate), "voxel_zyx": list(coordinate), "degree": 0, "component_id": 1})
    edges = []
    for start in range(0, 6):
        edges.append({"start": start, "end": start + 1, "distance_mm": 1.0})
    edges.extend(
        [
            {"start": 6, "end": 7, "distance_mm": 1.0},
            {"start": 7, "end": 8, "distance_mm": 1.0},
            {"start": 6, "end": 9, "distance_mm": 1.0},
            {"start": 9, "end": 10, "distance_mm": 1.0},
        ]
    )
    return CenterlineResult(skeleton=None, points=points, edges=edges, component_count=1, status="PASS")


def test_y_graph_gets_candidate_tree() -> None:
    result = build_carotid_tree(_y_centerline(), None, {"maximum_branch_length_ratio": 8.0})
    assert result.status == "PASS"
    assert result.anatomy_gate_status == "CANDIDATE_REVIEW_ONLY"
    assert {node["node_id"] for node in result.nodes} == {"root", "bifurcation", "cca", "ica", "eca"}


def test_line_without_bifurcation_is_not_evaluable() -> None:
    centerline = _y_centerline()
    centerline.edges = centerline.edges[:5]
    result = build_carotid_tree(centerline, None, {})
    assert result.status == "NOT_EVALUABLE"
    assert all(node["anatomical_label"] == "NOT_EVALUABLE" for node in result.nodes)
