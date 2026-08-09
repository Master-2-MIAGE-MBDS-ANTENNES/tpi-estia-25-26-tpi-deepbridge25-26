from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))
sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

import run_target_mvp_v4 as runner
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


def _config() -> dict[str, float | int]:
    return {
        "xy_stride": 1,
        "minimum_lumen_component_voxels": 5,
        "maximum_lumen_component_voxels": 100000,
        "profile_radius_mm": 5.0,
        "profile_step_mm": 1.0,
        "formal_reference_window_mm": 5.0,
        "formal_min_reference_samples": 12,
    }


def test_v4_orchestrator_writes_candidate_review_package(tmp_path, monkeypatch) -> None:
    records = _records(20)
    volume = np.zeros((20, 30, 30), dtype=np.int16)
    yy, xx = np.ogrid[:30, :30]
    for z in range(20):
        volume[z, (xx - 10) ** 2 + (yy - 15) ** 2 <= 3**2] = 700
        volume[z, (xx - 20) ** 2 + (yy - 15) ** 2 <= 3**2] = 700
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
    left_points = [
        {"series_index": value, "x_px": 10.0, "y_px": 15.0, "area_px": 28, "mean_hu": 700.0, "score": 0.9, "bone_context_fraction": 0.0}
        for value in range(20)
    ]
    right_points = [
        {"series_index": value, "x_px": 20.0, "y_px": 15.0, "area_px": 28, "mean_hu": 700.0, "score": 0.9, "bone_context_fraction": 0.0}
        for value in range(20)
    ]
    localization = LocalizationResult(
        status="PASS",
        anatomy_gate_status="PASS",
        mask=volume > 0,
        left=CandidateTrack("image_left", left_points, 19.0, 0.9, "PASS"),
        right=CandidateTrack("image_right", right_points, 19.0, 0.9, "PASS"),
        rejected_confounds=[],
        gates={"bilateral_pair_geometry": {"status": "PASS"}},
    )
    monkeypatch.setattr(
        runner,
        "resolve",
        lambda scan_dir, minimum_slices, minimum_score_margin: {
            "status": "PASS",
            "selected": {"series_uid": "series-1"},
            "series": [],
        },
    )
    monkeypatch.setattr(runner, "read_exact_series", lambda scan_dir, series_uid: (records, {"dicom_files_seen": 20}))
    monkeypatch.setattr(runner, "reconstruct_volume", lambda source_records, xy_stride: (volume, index))
    monkeypatch.setattr(runner, "locate_bilateral_candidates", lambda source_volume, spacing, config: localization)

    args = SimpleNamespace(
        case_id="synthetic-case",
        scan_dir="unused",
        output_dir=str(tmp_path),
        minimum_slices=100,
        minimum_score_margin=5.0,
    )
    result = runner.run(args, _config())

    required = [
        "00_source/series_manifest.json",
        "00_source/series_resolution.json",
        "01_volume/volume_index.json",
        "02_candidates/candidate_hypotheses.json",
        "02_candidates/candidate_mask.npz",
        "03_graph/candidate_tree.json",
        "04_measurement/centerline_points.csv",
        "04_measurement/diameter_profile.csv",
        "05_review/review_manifest.json",
        "05_review/candidate_geometry_overview.png",
        "05_review/axial_coverage.png",
        "06_final/final_measurement.json",
        "result.json",
    ]
    assert all((tmp_path / relative).exists() for relative in required)
    assert result["release_level"] == "L1.5_candidate_tree_review"
    assert result["source"]["seed_file"] is None
    assert result["source"]["manual_carotid_coordinate"] is None
    final = json.loads((tmp_path / "06_final/final_measurement.json").read_text(encoding="utf-8"))
    assert final["stenosis_percent"] is None
    assert final["candidate_minimum_diameter_mm"] is not None
    rendered = np.asarray(Image.open(tmp_path / "05_review" / "candidate_geometry_overview.png"))
    green_or_blue = (
        (((rendered[..., 1] > 110) & (rendered[..., 0] < 100) & (rendered[..., 2] < 150)))
        | ((rendered[..., 2] > 110) & (rendered[..., 0] < 100) & (rendered[..., 1] < 180))
    )
    assert int(green_or_blue.sum()) > 0


def test_v4_stops_on_ambiguous_series(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        runner,
        "resolve",
        lambda scan_dir, minimum_slices, minimum_score_margin: {"status": "AMBIGUOUS", "selected": None},
    )
    args = SimpleNamespace(
        case_id="ambiguous-case",
        scan_dir="unused",
        output_dir=str(tmp_path),
        minimum_slices=100,
        minimum_score_margin=5.0,
    )
    result = runner.run(args, _config())
    assert result["release_level"] == "L0_source_ready"
    assert result["required_gates_missing"] == ["unique_target_series"]
    assert not (tmp_path / "01_volume" / "volume.npz").exists()
