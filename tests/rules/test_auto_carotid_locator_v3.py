from __future__ import annotations

import numpy as np

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from auto_carotid_locator_v3 import _track_candidates, locate_bilateral_candidates


def _synthetic_volume() -> np.ndarray:
    volume = np.zeros((64, 64, 64), dtype=np.int16)
    yy, xx = np.ogrid[:64, :64]
    for z in range(8, 56):
        for center_x in (18, 46):
            tube = (xx - center_x) ** 2 + (yy - 32) ** 2 <= 3**2
            volume[z, tube] = 700
    for z in range(12, 52):
        bone_context = (xx - 27) ** 2 + (yy - 14) ** 2 <= 7**2
        bone_candidate = (xx - 30) ** 2 + (yy - 14) ** 2 <= 3**2
        volume[z, bone_context] = 1800
        volume[z, bone_candidate] = 700
    return volume


def test_locator_prefers_bilateral_smooth_tracks_over_bone_confuser() -> None:
    config = {
        "low_hu": 250.0,
        "high_hu": 1200.0,
        "bone_hu": 1400.0,
        "candidate_scan_stride_slices": 4,
        "candidate_min_area_px": 20,
        "candidate_max_area_px": 100,
        "max_track_gap_slices": 16,
        "max_track_motion_px": 8.0,
        "minimum_track_span_mm": 20.0,
        "minimum_pair_distance_px": 20.0,
        "maximum_pair_distance_px": 40.0,
        "min_track_points": 6,
        "bone_context_px": 6,
        "max_bone_context_fraction": 0.35,
    }
    result = locate_bilateral_candidates(_synthetic_volume(), (1.0, 1.0, 1.0), config)
    assert result.status == "PASS"
    assert result.left is not None and result.left.track_span_mm >= 20.0
    assert result.right is not None and result.right.track_span_mm >= 20.0
    assert any(item["reason"] == "bone_context_gate" for item in result.rejected_confounds)
    assert result.mask.any()


def test_track_selection_prefers_longer_continuous_path() -> None:
    candidates = []
    for series_index in range(0, 40, 4):
        candidates.append(
            {
                "series_index": series_index,
                "center_x_px": 10.0,
                "center_y_px": 10.0,
                "area_px": 40,
                "mean_hu": 500.0,
                "score": 0.55,
                "bone_context_fraction": 0.0,
            }
        )
    for series_index in range(0, 24, 4):
        candidates.append(
            {
                "series_index": series_index,
                "center_x_px": 30.0,
                "center_y_px": 30.0,
                "area_px": 40,
                "mean_hu": 500.0,
                "score": 0.99,
                "bone_context_fraction": 0.0,
            }
        )
    result = _track_candidates(
        candidates,
        "image_left",
        1.0,
        {
            "candidate_scan_stride_slices": 4,
            "max_track_gap_slices": 16,
            "max_track_motion_px": 5.0,
            "max_area_ratio": 4.0,
            "minimum_track_span_mm": 20.0,
            "min_track_points": 6,
        },
    )
    assert result is not None
    assert result.track_span_mm == 36.0
    assert result.points[0]["x_px"] == 10.0
