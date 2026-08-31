from pathlib import Path
import sys

import numpy as np


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from build_label_driven_cca_baseline import _baseline_track, _largest_component  # noqa: E402


def test_largest_component_does_not_merge_separate_objects():
    mask = np.zeros((8, 12, 12), dtype=bool)
    mask[1:5, 2:4, 2:4] = True
    mask[6:8, 9:11, 9:11] = True

    selected, metadata = _largest_component(mask)

    assert int(selected.sum()) == 16
    assert metadata["component_count"] == 2


def test_baseline_uses_native_slice_centroids_without_interpolation():
    mask = np.zeros((6, 10, 10), dtype=bool)
    mask[1, 2:4, 3:5] = True
    mask[2, 2:5, 4:6] = True
    mask[3, 3:5, 5:7] = True

    track, selected, _ = _baseline_track(mask, "left", 2, (0.3, 1.0, 1.0), 1)

    assert track["point_count"] == 3
    assert [point["series_index"] for point in track["points"]] == [1, 2, 3]
    assert int(selected.sum()) == 4 + 6 + 4
