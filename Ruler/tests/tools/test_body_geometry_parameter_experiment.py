import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_body_geometry_parameter_experiment import apply_label_morphology, geometry_validation


def surface(points):
    return {
        "points": np.asarray(points, dtype=float).reshape(-1).tolist(),
        "triangles": [0, 1, 2],
    }


def test_geometry_validation_fails_for_identical_body():
    baseline = surface([[0, 0, 0], [1, 0, 0], [0, 1, 0]])

    result = geometry_validation(baseline, baseline, sample_limit=3)

    assert result["status"] == "FAIL"
    assert result["differentFromBaseline"] is False


def test_geometry_validation_passes_for_real_body_change():
    baseline = surface([[0, 0, 0], [1, 0, 0], [0, 1, 0]])
    changed = surface([[0, 0, 0], [1.2, 0, 0], [0, 1, 0]])

    result = geometry_validation(changed, baseline, sample_limit=3)

    assert result["status"] == "PASS"
    assert result["differentFromBaseline"] is True
    assert result["symmetricNearestP95Mm"] > 0.02


def test_label_morphology_changes_only_carotid_candidate_masks():
    shape = (9, 9, 9)
    labels = {
        "aorta": np.zeros(shape, dtype=bool),
        "brachiocephalic_trunk": np.zeros(shape, dtype=bool),
        "common_carotid_artery_left": np.zeros(shape, dtype=bool),
        "common_carotid_artery_right": np.zeros(shape, dtype=bool),
        "internal_carotid_artery_left": np.zeros(shape, dtype=bool),
        "internal_carotid_artery_right": np.zeros(shape, dtype=bool),
    }
    labels["aorta"][4, 4, 4] = True
    labels["common_carotid_artery_left"][4, 4, 2] = True

    result = apply_label_morphology(
        labels,
        (0.5, 0.5, 0.5),
        {"RULER_CCA_EXPANSION_MM": "1.0"},
    )

    assert result[4, 4, 4]
    assert int(result.sum()) > 2
