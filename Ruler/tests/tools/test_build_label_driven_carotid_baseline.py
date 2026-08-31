from pathlib import Path
import sys

import numpy as np


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from build_label_driven_carotid_baseline import _baseline_track, _candidate_comparison, _largest_component  # noqa: E402


def test_component_baseline_keeps_targets_separate():
    mask = np.zeros((8, 12, 12), dtype=bool)
    mask[1:5, 2:4, 2:4] = True
    mask[6:8, 9:11, 9:11] = True

    selected, metadata = _largest_component(mask)

    assert int(selected.sum()) == 16
    assert metadata["component_count"] == 2


def test_ica_baseline_keeps_native_slice_indices():
    mask = np.zeros((6, 10, 10), dtype=bool)
    mask[1, 2:4, 3:5] = True
    mask[2, 2:5, 4:6] = True
    mask[3, 3:5, 5:7] = True

    track, selected = _baseline_track(
        mask,
        "right",
        "ICA",
        "internal_carotid_artery_right",
        2,
        (0.3, 1.0, 1.0),
        1,
    )

    assert track["id"] == "right_ica_label_baseline"
    assert track["segment"] == "ICA"
    assert [point["series_index"] for point in track["points"]] == [1, 2, 3]
    assert int(selected.sum()) == 4 + 6 + 4


def test_candidate_comparison_reports_both_endpoint_distances():
    mask = np.zeros((5, 10, 10), dtype=bool)
    mask[0, 4, 4] = True
    baseline = {"segment": "CCA", "start_series_index": 0, "end_series_index": 0}
    candidate = {
        "id": "candidate",
        "points": [
            {"series_index": 0, "x_px": 2.0, "y_px": 2.0},
            {"series_index": 4, "x_px": 2.0, "y_px": 2.0},
        ],
    }

    comparison = _candidate_comparison(candidate, mask, baseline, 2, (0.5, 1.0, 1.0))

    assert comparison["endpoint_distances_mm"] == {
        "first_point": 0.0,
        "last_point": 2.0,
        "minimum": 0.0,
        "maximum": 2.0,
    }
    assert comparison["max_endpoint_distance_mm"] == 2.0
