from pathlib import Path
import sys

import numpy as np


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from build_cca_ica_label_anchor_validation import (  # noqa: E402
    _candidate_label_distances,
    _label_profile,
)


def test_label_profile_exposes_native_gap_boundaries():
    mask = np.zeros((8, 10, 10), dtype=bool)
    mask[1:3, 4, 4] = True
    mask[5:7, 5, 5] = True

    profile = _label_profile(mask, (0.3, 1.0, 1.0))

    assert profile["series_range"] == [1, 6]
    assert profile["voxel_slice_count"] == 4
    assert profile["span_mm"] == 1.5


def test_candidate_distance_checks_last_endpoint_instead_of_hiding_overshoot():
    mask = np.zeros((6, 10, 10), dtype=bool)
    mask[0:3, 4, 4] = True
    candidate = {
        "points": [
            {"series_index": 0, "x_px": 2.0, "y_px": 2.0},
            {"series_index": 5, "x_px": 2.0, "y_px": 2.0},
        ]
    }

    distances = _candidate_label_distances(candidate, mask, (0.3, 1.0, 1.0), 2)

    assert distances["first_point_mm"] == 0.0
    assert distances["last_point_mm"] == 0.9
    assert distances["maximum_endpoint_distance_mm"] == 0.9
