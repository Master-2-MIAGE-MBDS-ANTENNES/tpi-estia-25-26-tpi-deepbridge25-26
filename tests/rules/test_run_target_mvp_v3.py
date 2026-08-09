from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

import run_target_mvp_v3 as runner
from auto_carotid_locator_v3 import CandidateTrack, LocalizationResult
from volume_io_v3 import Geometry, VolumeIndex


def _records(count: int) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            patient_id="synthetic-patient",
            series_description="TSA",
            series_uid="series-1",
            sop_instance_uid=f"sop-{index}",
            path=f"slice-{index}.dcm",
            position_mm=float(index),
            rows=30,
            columns=30,
        )
        for index in range(count)
    ]


def test_v3_orchestrator_writes_stage_contract(tmp_path, monkeypatch) -> None:
    records = _records(20)
    volume = np.zeros((20, 30, 30), dtype=np.int16)
    yy, xx = np.ogrid[:30, :30]
    for z in range(20):
        volume[z, (xx - 15) ** 2 + (yy - 15) ** 2 <= 3**2] = 700
    geometry = Geometry(
        origin_patient_mm=np.zeros(3),
        row_direction=np.array([1.0, 0.0, 0.0]),
        column_direction=np.array([0.0, 1.0, 0.0]),
        normal_direction=np.array([0.0, 0.0, 1.0]),
        pixel_spacing_row_mm=1.0,
        pixel_spacing_col_mm=1.0,
    )
    index = VolumeIndex(
        volume_shape_zyx=volume.shape,
        spacing_zyx_mm=(1.0, 1.0, 1.0),
        xy_stride=1,
        source_matrix_yx=(30, 30),
        positions_mm=tuple(float(value) for value in range(20)),
        geometry=geometry,
        source_slice_count=20,
    )
    track_points = [
        {"series_index": value, "x_px": 15.0, "y_px": 15.0, "area_px": 28, "mean_hu": 700.0, "score": 0.9, "bone_context_fraction": 0.0}
        for value in range(20)
    ]
    localization = LocalizationResult(
        status="PASS",
        anatomy_gate_status="PASS",
        mask=volume > 0,
        left=CandidateTrack("image_left", track_points, 19.0, 0.9, "PASS"),
        right=CandidateTrack("image_right", track_points, 19.0, 0.9, "PASS"),
        rejected_confounds=[],
        gates={"bilateral_pair_geometry": {"status": "PASS"}},
    )
    monkeypatch.setattr(runner, "read_exact_series", lambda cab_dir, series_uid: (records, {"dicom_files_seen": 20}))
    monkeypatch.setattr(runner, "reconstruct_volume", lambda source_records, xy_stride: (volume, index))
    monkeypatch.setattr(runner, "locate_bilateral_candidates", lambda source_volume, spacing, config: localization)

    args = SimpleNamespace(case_id="synthetic-case", cab_dir="unused", series_uid="series-1", output_dir=str(tmp_path))
    config = {
        "xy_stride": 1,
        "minimum_lumen_component_voxels": 5,
        "maximum_lumen_component_voxels": 100000,
        "profile_radius_mm": 5.0,
        "profile_step_mm": 1.0,
        "formal_reference_window_mm": 5.0,
        "formal_min_reference_samples": 12,
    }
    result = runner.run(args, config)

    required = [
        "00_source/series_manifest.json",
        "01_volume/volume_index.json",
        "02_localization/candidate_tracks.json",
        "03_lumen/lumen_mask.npz",
        "04_centerline/centerline_points.csv",
        "05_tree/carotid_tree.json",
        "06_measurement/diameter_profile.csv",
        "07_final/final_measurement.json",
        "result.json",
    ]
    assert all((tmp_path / relative).exists() for relative in required)
    payload = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert payload["source"]["seed_file"] is None
    assert payload["source"]["localization_input"] == "complete_reconstructed_3d_series"
