from __future__ import annotations

import numpy as np

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

from volume_io_v3 import Geometry, patient_to_voxel, voxel_to_patient


def test_patient_coordinate_round_trip() -> None:
    geometry = Geometry(
        origin_patient_mm=np.array([10.0, 20.0, 30.0]),
        row_direction=np.array([1.0, 0.0, 0.0]),
        column_direction=np.array([0.0, 1.0, 0.0]),
        normal_direction=np.array([0.0, 0.0, 1.0]),
        pixel_spacing_row_mm=0.5,
        pixel_spacing_col_mm=0.5,
    )
    positions = [0.0, 0.3, 0.6]
    point = voxel_to_patient(2, 4.0, 6.0, positions, geometry)
    assert np.allclose(point, [13.0, 22.0, 30.6])

    index, y_px, x_px = patient_to_voxel(point, [type("Record", (), {"position_mm": value})() for value in positions], geometry)
    assert index == 2
    assert np.allclose([y_px, x_px], [4.0, 6.0])
