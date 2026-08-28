from pathlib import Path
import sys


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

import numpy as np

from build_label_guided_carotid_candidate import _nearest_component, _nearest_component_to_label_mask  # noqa: E402


class Component:
    def __init__(self, y_px, x_px, score):
        self.y_px = y_px
        self.x_px = x_px
        self.component_score = score


def test_nearest_component_prefers_label_anchor_over_global_score():
    near = Component(10, 10, 0.4)
    far = Component(18, 18, 0.99)

    selected, distance = _nearest_component([far, near], 10, 10, 18)

    assert selected is near
    assert distance == 0.0


def test_nearest_component_keeps_large_gap_missing():
    selected, distance = _nearest_component([Component(30, 30, 0.99)], 10, 10, 5)

    assert selected is None
    assert distance is None


def test_nearest_component_uses_label_voxels_not_only_centroid():
    label_yx = np.asarray([[10.0, 10.0], [10.0, 18.0]])
    near_edge = Component(10, 18, 0.4)
    far = Component(14, 14, 0.99)

    selected, distance = _nearest_component_to_label_mask([far, near_edge], label_yx, 1.0)

    assert selected is near_edge
    assert distance == 0.0
