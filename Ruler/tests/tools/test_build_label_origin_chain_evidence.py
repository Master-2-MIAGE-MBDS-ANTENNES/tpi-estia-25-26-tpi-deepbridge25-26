from __future__ import annotations

import numpy as np
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_label_origin_chain_evidence import _candidate_point_xyz


def test_candidate_point_is_converted_from_lps_to_ras() -> None:
    index = {
        "patient_coordinate_origin_mm": [-129.5, -118.6, -231.75],
        "spacing_zyx_mm": [0.3, 1.011718, 1.011718],
    }
    point = {"x_px": 103.950, "y_px": 132.4, "series_index": 436}

    result = _candidate_point_xyz(point, index)

    expected_lps = np.asarray([-24.3319139, 15.3514632, -100.95])
    expected_ras = expected_lps * np.asarray([-1.0, -1.0, 1.0])
    np.testing.assert_allclose(result, expected_ras, atol=1e-4)
