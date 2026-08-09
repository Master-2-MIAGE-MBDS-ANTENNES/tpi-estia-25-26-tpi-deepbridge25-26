from __future__ import annotations

import numpy as np

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from lumen_centerline_v3 import clean_lumen_candidate, extract_centerline, extract_track_centerline


def test_empty_mask_is_not_evaluable() -> None:
    result = clean_lumen_candidate(np.zeros((20, 20, 20), dtype=bool), (1.0, 1.0, 1.0), {"minimum_lumen_component_voxels": 5})
    assert result.status == "NOT_EVALUABLE"
    assert not result.mask.any()


def test_curved_tube_exports_physical_centerline() -> None:
    mask = np.zeros((40, 40, 40), dtype=bool)
    yy, xx = np.ogrid[:40, :40]
    for z in range(5, 35):
        center_x = 20 + round(3 * np.sin(z / 8.0))
        mask[z] = (xx - center_x) ** 2 + (yy - 20) ** 2 <= 3**2
    cleaned = clean_lumen_candidate(mask, (0.5, 0.5, 0.5), {"minimum_lumen_component_voxels": 20})
    centerline = extract_centerline(cleaned.mask, (0.5, 0.5, 0.5))
    assert cleaned.status == "PASS"
    assert centerline.status == "PASS"
    assert centerline.points
    assert all(len(point["physical_zyx_mm"]) == 3 for point in centerline.points)
    assert centerline.edges


def test_disconnected_components_are_not_joined() -> None:
    mask = np.zeros((30, 30, 30), dtype=bool)
    yy, xx = np.ogrid[:30, :30]
    for z in range(3, 12):
        mask[z] = (xx - 12) ** 2 + (yy - 12) ** 2 <= 2**2
    for z in range(18, 27):
        mask[z] |= (xx - 18) ** 2 + (yy - 18) ** 2 <= 2**2
    cleaned = clean_lumen_candidate(mask, (1.0, 1.0, 1.0), {"minimum_lumen_component_voxels": 20})
    centerline = extract_centerline(cleaned.mask, (1.0, 1.0, 1.0))
    assert centerline.component_count == 2
    assert not any(
        edge["start"] < len(centerline.points) // 2 < edge["end"]
        for edge in centerline.edges
    )


def test_automatic_track_centerline_preserves_two_components() -> None:
    track = type(
        "Track",
        (),
        {
            "side": "image_left",
            "points": [
                {"series_index": 2, "x_px": 10.0, "y_px": 12.0, "area_px": 20, "score": 0.8, "mean_hu": 500.0},
                {"series_index": 6, "x_px": 11.0, "y_px": 12.5, "area_px": 22, "score": 0.8, "mean_hu": 500.0},
            ],
        },
    )()
    result = extract_track_centerline([track], (1.0, 1.0, 1.0), (10, 30, 30))
    assert result.status == "PASS"
    assert result.component_count == 1
    assert len(result.points) == 2
    assert result.edges[0]["distance_mm"] > 0
    assert result.points[0]["physical_zyx_mm"] == [2.0, 12.0, 10.0]
