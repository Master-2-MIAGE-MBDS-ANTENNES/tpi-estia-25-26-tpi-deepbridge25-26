from __future__ import annotations

import json
from pathlib import Path

import pytest

import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_reviewed_tree_candidate import build


def _package(root: Path) -> Path:
    (root / "03_graph").mkdir(parents=True)
    result = {
        "source": {
            "case_id": "case-1",
            "series_uid": "series-1",
            "selected_sop_uids": ["sop-1", "sop-2"],
        }
    }
    (root / "result.json").write_text(json.dumps(result), encoding="utf-8")
    tracks = []
    for side in ("image_left", "image_right"):
        for segment in ("CCA", "ICA"):
            start_index = 1 if segment == "CCA" else 2
            tracks.append(
                {
                    "id": f"{side}_{segment.lower()}_candidate",
                    "side": side,
                    "segment": segment,
                    "role": "target",
                    "span_mm_proxy": 10.0,
                    "points": [
                        {"series_index": start_index, "x_px": 1.0, "y_px": 2.0, "diameter_proxy_mm": 5.0},
                        {"series_index": start_index + 1, "x_px": 1.5, "y_px": 2.5, "diameter_proxy_mm": 5.0},
                    ],
                }
            )
    (root / "03_graph" / "four_vessel_candidates_v3.json").write_text(
        json.dumps({"tracks": tracks}), encoding="utf-8"
    )
    review = {
        "case_id": "case-1",
        "series_uid": "series-1",
        "review_status": "CONFIRMED",
        "reviewer_ref": "expert-1",
        "confirmed_carotid_anatomy": True,
        "confirmed_cca_ica_labels": True,
        "validated_lumen_boundary": True,
        "validated_normal_reference_segment": True,
        "selected_tracks": {
            "image_left": {"CCA": "image_left_cca_candidate", "ICA": "image_left_ica_candidate"},
            "image_right": {"CCA": "image_right_cca_candidate", "ICA": "image_right_ica_candidate"},
        },
    }
    review_path = root / "05_review" / "manual_anatomy_review.json"
    review_path.parent.mkdir()
    review_path.write_text(json.dumps(review), encoding="utf-8")
    return review_path


def test_builds_source_bound_bilateral_tree(tmp_path: Path) -> None:
    review_path = _package(tmp_path)
    output = build(tmp_path, review_path)
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "PASS"
    assert payload["graph_type"] == "tree_candidate"
    assert payload["anatomy_gate_status"] == "PASS"
    assert len(payload["selected_tracks"]) == 4
    assert {node["anatomical_label"] for node in payload["nodes"]} >= {"CCA", "ICA"}


def test_rejects_track_side_or_segment_mismatch(tmp_path: Path) -> None:
    review_path = _package(tmp_path)
    review = json.loads(review_path.read_text(encoding="utf-8"))
    review["selected_tracks"]["image_left"]["ICA"] = "image_right_ica_candidate"
    review_path.write_text(json.dumps(review), encoding="utf-8")
    with pytest.raises(ValueError, match="metadata mismatch"):
        build(tmp_path, review_path)


def test_does_not_promote_incomplete_review(tmp_path: Path) -> None:
    review_path = _package(tmp_path)
    review = json.loads(review_path.read_text(encoding="utf-8"))
    review["review_status"] = "INCOMPLETE"
    review_path.write_text(json.dumps(review), encoding="utf-8")
    with pytest.raises(ValueError, match="review_status"):
        build(tmp_path, review_path)
