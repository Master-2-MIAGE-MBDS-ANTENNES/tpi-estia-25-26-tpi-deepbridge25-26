from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "carotid-stenosis" / "measurement"))

from candidate_network_v1 import (  # noqa: E402
    extract_candidate_network,
    filter_arterial_candidate_network,
)


def _synthetic_vascular_volume() -> np.ndarray:
    volume = np.full((64, 64, 64), -900, dtype=np.int16)
    yy, xx = np.ogrid[:64, :64]
    for z in range(8, 56):
        for center_x in (22, 42):
            volume[z][(xx - center_x) ** 2 + (yy - 32) ** 2 <= 4] = 450
    return volume


def test_extract_candidate_network_links_full_volume_components() -> None:
    result = extract_candidate_network(
        _synthetic_vascular_volume(),
        (0.5, 1.0, 1.0),
        {
            "z_stride": 1,
            "low_hu": 180.0,
            "high_hu": 1050.0,
            "bone_hu": 1400.0,
            "min_area_px": 3,
            "max_area_px": 80,
            "network_min_component_score": 0.1,
            "network_max_components_per_slice": 12,
            "network_max_motion_px": 4.0,
            "network_max_gap_steps": 1,
            "network_min_track_nodes": 10,
            "network_min_span_mm": 10.0,
        },
    )

    assert result["status"] == "CANDIDATE_FOUND"
    assert result["node_count"] >= 80
    assert result["edge_count"] >= 70
    assert len(result["tracks"]) >= 2
    for track in result["tracks"]:
        assert track["role"] == "unverified_network"
        assert track["points"]
        assert {"series_index", "x_px", "y_px", "area_px", "mean_hu"} <= set(track["points"][0])


def test_extract_candidate_network_stays_empty_without_enhanced_components() -> None:
    result = extract_candidate_network(
        np.full((24, 32, 32), -900, dtype=np.int16),
        (0.5, 1.0, 1.0),
        {"z_stride": 1, "low_hu": 180.0, "high_hu": 1050.0, "bone_hu": 1400.0},
    )

    assert result["status"] == "NOT_EVALUABLE"
    assert result["node_count"] == 0
    assert result["edge_count"] == 0
    assert result["tracks"] == []


def test_extract_candidate_network_keeps_large_vessel_components_when_network_limit_is_wider() -> None:
    volume = np.full((24, 64, 64), -900, dtype=np.int16)
    volume[:, 12:57, 12:52] = 450

    result = extract_candidate_network(
        volume,
        (0.5, 1.0, 1.0),
        {
            "z_stride": 1,
            "low_hu": 180.0,
            "high_hu": 1050.0,
            "bone_hu": 1400.0,
            "min_area_px": 3,
            "max_area_px": 80,
            "network_max_area_px": 3000,
            "network_z_start": 0,
            "network_z_end": 23,
            "network_min_component_score": 0.1,
            "network_max_components_per_slice": 12,
            "network_max_motion_px": 4.0,
            "network_max_gap_steps": 1,
            "network_min_track_nodes": 10,
            "network_min_span_mm": 10.0,
        },
    )

    assert result["status"] == "CANDIDATE_FOUND"
    assert result["z_range"] == [0, 23]
    assert any(track["point_count"] >= 20 for track in result["tracks"])
    assert max(point["area_px"] for track in result["tracks"] for point in track["points"]) > 1600


def test_filter_arterial_candidate_network_keeps_anchored_vessel_candidates() -> None:
    volume = _synthetic_vascular_volume()
    config = {
        "z_stride": 1,
        "low_hu": 180.0,
        "high_hu": 1050.0,
        "bone_hu": 1400.0,
        "min_area_px": 3,
        "max_area_px": 80,
        "network_min_component_score": 0.1,
        "network_max_components_per_slice": 12,
        "network_max_motion_px": 4.0,
        "network_max_gap_steps": 1,
        "network_min_track_nodes": 10,
        "network_min_span_mm": 10.0,
        "arterial_target_offset_px": 22.0,
        "arterial_target_anterior_px": 59.0,
        "arterial_network_min_score": 0.3,
    }
    network = extract_candidate_network(volume, (0.5, 1.0, 1.0), config)
    anchors = [
        {"series_index": z, "x_px": float(x), "y_px": 32.0}
        for z in range(8, 56)
        for x in (22, 42)
    ]

    filtered = filter_arterial_candidate_network(network, volume, anchors, config)

    assert filtered["status"] == "CANDIDATE_FOUND"
    assert filtered["component_count"] == 2
    assert all(track["role"] == "arterial_candidate_network" for track in filtered["tracks"])

    without_anchors = filter_arterial_candidate_network(network, volume, [], config)
    assert without_anchors["status"] == "NOT_EVALUABLE"
    assert without_anchors["tracks"] == []
