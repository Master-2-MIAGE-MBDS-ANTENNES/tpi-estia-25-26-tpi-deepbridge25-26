from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from four_vessel_candidate_search_v1 import search_four_vessel_candidates


def _paint_square(volume: np.ndarray, z: int, x: int, y: int, value: int = 700) -> None:
    volume[z, y - 2 : y + 3, x - 2 : x + 3] = value


def test_search_uses_actual_slice_height_and_finds_four_target_segments() -> None:
    volume = np.zeros((100, 80, 80), dtype=np.int16)
    for z in range(16, 100, 4):
        _paint_square(volume, z, 33, 35)
        _paint_square(volume, z, 47, 35)
    for z in range(60, 100, 4):
        _paint_square(volume, z, 33, 25)
        _paint_square(volume, z, 33, 45)
        _paint_square(volume, z, 47, 25)
        _paint_square(volume, z, 47, 45)

    primary_tracks = {
        "image_left": [{"series_index": 16, "x_px": 33, "y_px": 35, "area_px": 25, "mean_hu": 700}],
        "image_right": [{"series_index": 16, "x_px": 47, "y_px": 35, "area_px": 25, "mean_hu": 700}],
    }
    result = search_four_vessel_candidates(
        volume,
        (0.3, 1.0, 1.0),
        primary_tracks,
        {"four_vessel_fork_search_end": 96, "four_vessel_branch_search_end": 96},
    )

    assert result["status"] == "CANDIDATE_FOUND"
    target_tracks = [track for track in result["tracks"] if track["role"] == "target"]
    assert len(target_tracks) == 4
    assert {track["segment"] for track in target_tracks} == {"CCA", "ICA"}
    assert result["gates"]["medical_anatomy_confirmation"]["status"] == "NOT_EVALUABLE"
