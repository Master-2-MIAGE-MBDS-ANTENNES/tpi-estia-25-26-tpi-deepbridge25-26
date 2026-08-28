from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

import build_cca_ica_mpr_review as review


def _track(track_id: str, segment: str, x: float, y: float) -> dict[str, object]:
    return {
        "id": track_id,
        "segment": segment,
        "role": "target",
        "points": [
            {"series_index": z, "x_px": x, "y_px": y}
            for z in range(4, 12, 2)
        ],
    }


def test_manifest_emits_origin_and_bifurcation_mpr_windows() -> None:
    graph = {
        "tracks": [
            _track("left_cca_candidate", "CCA", 10.0, 12.0),
            _track("left_ica_candidate", "ICA", 10.0, 12.0),
            _track("right_cca_candidate", "CCA", 22.0, 12.0),
            _track("right_ica_candidate", "ICA", 22.0, 12.0),
        ]
    }
    audit = {"medical_identity_confirmed": False}

    packet = review.build_review_manifest(
        graph,
        audit,
        volume_shape_zyx=(16, 64, 64),
        spacing_zyx_mm=(0.5, 1.0, 1.0),
        xy_stride=1.0,
        case_id="0350623919",
    )

    assert packet["status"] == "PENDING_SOURCE_IMAGE_REVIEW"
    assert packet["medical_identity_confirmed"] is False
    assert packet["case_id"] == "0350623919"
    assert {node["side"] for node in packet["nodes"]} == {"left", "right"}
    node = packet["nodes"][0]
    assert node["origin"]["source_zyx"] == [4, 12, 10]
    assert node["origin"]["role"] == "candidate_lower_anchor"
    assert node["origin"]["is_true_anatomical_origin"] is False
    assert node["coverage"]["upstream_origin_status"] == "NOT_EVALUABLE"
    assert node["bifurcation"]["source_zyx"] == [10, 12, 10]
    assert node["mpr"]["planes"] == ["axial", "coronal", "sagittal"]
    assert {item["key"] for item in node["review_requirements"]} == {
        "cca_upstream_origin",
        "cca_ica_bifurcation",
        "ica_cranial_continuity",
        "lumen_boundary",
    }
    assert all(item["status"] == "PENDING" for item in node["review_requirements"])


def test_manifest_never_promotes_missing_manual_review() -> None:
    packet = review.build_review_manifest(
        {"tracks": []},
        {"medical_identity_confirmed": True},
        volume_shape_zyx=(16, 64, 64),
        spacing_zyx_mm=(1.0, 1.0, 1.0),
    )

    assert packet["status"] == "NOT_EVALUABLE"
    assert packet["medical_identity_confirmed"] is False
