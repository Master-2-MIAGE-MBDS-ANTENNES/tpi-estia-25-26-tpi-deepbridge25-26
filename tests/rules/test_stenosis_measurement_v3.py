from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from carotid_tree_v3 import TreeResult
from lumen_centerline_v3 import CenterlineResult
from stenosis_measurement_v3 import calculate_formal_stenosis, sample_orthogonal_profiles


def _line_centerline() -> CenterlineResult:
    points = [
        {
            "point_id": index,
            "voxel_zyx": [index + 8, 20, 20],
            "physical_zyx_mm": [float(index + 8), 20.0, 20.0],
            "degree": 2,
        }
        for index in range(20)
    ]
    return CenterlineResult(skeleton=np.zeros((40, 40, 40), dtype=bool), points=points, edges=[], component_count=1, status="PASS")


def _tree(status: str = "NOT_EVALUABLE", anatomy: str = "NOT_EVALUABLE") -> TreeResult:
    return TreeResult(
        status=status,
        anatomy_gate_status=anatomy,
        nodes=[
            {"anatomical_label": "CCA"},
            {"anatomical_label": "ICA"},
            {"anatomical_label": "ECA"},
        ],
        edges=[],
        gates={},
        warnings=[],
    )


def test_known_radius_tube_generates_physical_profile() -> None:
    mask = np.zeros((40, 40, 40), dtype=bool)
    yy, xx = np.ogrid[:40, :40]
    for z in range(8, 28):
        mask[z] = (xx - 20) ** 2 + (yy - 20) ** 2 <= 3**2
    result = sample_orthogonal_profiles(mask, _line_centerline(), (1.0, 1.0, 1.0), {"profile_radius_mm": 6.0, "profile_step_mm": 1.0})
    assert result.status == "PASS"
    assert result.rows
    assert all(row["lumen_area_mm2"] is not None for row in result.rows)


def test_formal_result_stays_nullable_without_anatomy_gate() -> None:
    mask = np.zeros((20, 20, 20), dtype=bool)
    profile = sample_orthogonal_profiles(mask, _line_centerline(), (1.0, 1.0, 1.0), {})
    final = calculate_formal_stenosis(profile, _tree(), {})
    assert final.status == "NOT_EVALUABLE"
    assert final.stenosis_percent is None
    assert "confirmed_carotid_anatomy" in final.required_gates_missing
