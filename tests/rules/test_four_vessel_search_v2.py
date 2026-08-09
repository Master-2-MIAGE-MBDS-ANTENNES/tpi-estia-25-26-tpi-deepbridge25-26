from __future__ import annotations

import numpy as np

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from four_vessel_search_v2 import search_four_vessels_v2


def test_full_volume_search_returns_four_targets_for_synthetic_bilateral_tree() -> None:
    volume = np.full((120, 96, 96), -900, dtype=np.int16)
    for z in range(20, 105):
        for x in (34, 62):
            y = 48
            volume[z, y - 3 : y + 4, x - 3 : x + 4] = 550
    for z in range(60, 105):
        branch_offset = (z - 60) // 12
        for x, direction in ((34, -1), (62, 1)):
            # Start outside the CCA lumen so the fork gate sees two distinct
            # components rather than one merged synthetic blob.
            for y, dx in ((36, direction * branch_offset), (60, -direction * branch_offset)):
                xx = x + dx
                volume[z, y - 2 : y + 3, xx - 2 : xx + 3] = 650
    result = search_four_vessels_v2(
        volume,
        (0.3, 1.0, 1.0),
        {
            "z_stride": 2,
            "bone_hu": 1400,
            "cca_z_ratio": (0.15, 0.60),
            "branch_z_ratio": (0.45, 0.90),
            "minimum_cca_points": 10,
            "minimum_branch_points": 5,
        },
    )
    assert result["gates"]["four_target_segments"]["count"] == 4
    assert result["status"] == "CANDIDATE_FOUND"
