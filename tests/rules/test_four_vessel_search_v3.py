from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from four_vessel_search_v3 import search_four_vessels_v3


def _synthetic_neck_with_lateral_veins() -> tuple[np.ndarray, dict[str, object]]:
    volume = np.full((180, 128, 128), -900, dtype=np.int16)
    yy, xx = np.ogrid[:128, :128]
    for z in range(20, 170):
        volume[z][(xx - 64) ** 2 + (yy - 91) ** 2 <= 100] = 1500
    for z in range(25, 165):
        for x in (55, 73):
            volume[z, 66:71, x - 2 : x + 3] = 450
        # Larger lateral structures are deliberately brighter candidates.
        for x in (43, 85):
            volume[z, 63:74, x - 5 : x + 6] = 300
    for z in range(100, 150):
        for x in (55, 73):
            volume[z, 76:81, x - 2 : x + 3] = 470
    config: dict[str, object] = {
        "z_stride": 2,
        "low_hu": 180.0,
        "high_hu": 1050.0,
        "bone_hu": 1400.0,
        "min_area_px": 3,
        "max_area_px": 240,
        "components_per_slice": 30,
        "cca_z_ratio": [0.20, 0.70],
        "branch_z_ratio": [0.40, 0.90],
        "fork_search_ratio": [0.40, 0.75],
        "arterial_target_offset_px": 9.0,
        "arterial_target_anterior_px": 25.0,
        "arterial_max_offset_px": 25.0,
        "arterial_min_anterior_px": 10.0,
        "pair_min_separation_px": 14.0,
        "pair_max_separation_px": 30.0,
        "minimum_cca_points": 15,
        "minimum_cca_span_mm": 15.0,
        "minimum_ica_points": 15,
        "minimum_ica_span_mm": 10.0,
        "single_max_step_px": 6.0,
        "single_motion_gate_px": 7.0,
        "single_max_gap_steps": 4,
        "pair_motion_gate_px": 7.0,
    }
    return volume, config


def test_v3_prefers_medial_arterial_pair_over_larger_lateral_confounds() -> None:
    volume, config = _synthetic_neck_with_lateral_veins()
    result = search_four_vessels_v3(volume, (0.3, 1.0, 1.0), config)

    assert result["status"] == "CANDIDATE_FOUND"
    assert result["gates"]["four_target_segments"]["count"] == 4
    targets = {track["id"]: track for track in result["tracks"] if track["role"] == "target"}
    for track_id in ("left_cca_candidate", "left_ica_candidate"):
        assert all(point["x_px"] == 55.0 for point in targets[track_id]["points"])
        assert all(point["area_px"] == 25 for point in targets[track_id]["points"])
    for track_id in ("right_cca_candidate", "right_ica_candidate"):
        assert all(point["x_px"] == 73.0 for point in targets[track_id]["points"])
        assert all(point["area_px"] == 25 for point in targets[track_id]["points"])


def test_v3_records_physical_motion_evidence() -> None:
    volume, config = _synthetic_neck_with_lateral_veins()
    result = search_four_vessels_v3(volume, (0.3, 1.0, 1.0), config)

    assert result["gates"]["physical_motion_gate"]["status"] == "PASS"
    assert result["gates"]["physical_motion_gate"]["maximum_motion_px"] == 0.0
