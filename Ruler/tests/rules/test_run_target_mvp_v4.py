from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[2] / "carotid-stenosis" / "measurement"))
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


def test_label_contract_stops_when_required_source_has_no_producer(tmp_path) -> None:
    settings = {
        "required_label_sources": {
            "external_carotid_artery_left": "08_totalsegmentator/output/carotid_labels/external_carotid_artery_left.nii.gz",
        },
        "label_tasks": [],
    }
    with pytest.raises(RuntimeError, match="LABEL_GEOMETRY_PRODUCER_MISSING"):
        runner._run_label_contract(tmp_path, np.zeros((1, 1, 1), dtype=np.int16), None, "test", settings)


def test_label_contract_reuses_legacy_cache_when_only_runtime_limits_change(tmp_path) -> None:
    records = _records(3)
    base_settings = {
        "required_label_sources": {
            "aorta": "08_totalsegmentator/output/full_total/aorta.nii.gz",
        },
        "label_tasks": [],
        "device": "cpu",
    }
    old_settings = dict(base_settings)
    current_settings = {
        **base_settings,
        "resource_limits": {
            "cpu_rate_percent": 30,
            "nr_thr_resamp": 1,
            "nr_thr_saving": 1,
            "process_priority": "below_normal",
            "environment": {"OMP_NUM_THREADS": "1"},
        },
    }
    expected = tmp_path / "08_totalsegmentator" / "output" / "full_total" / "aorta.nii.gz"
    expected.parent.mkdir(parents=True)
    expected.write_bytes(b"cached-label")
    manifest = {
        "schema_version": 2,
        "status": "PASS",
        "input_fingerprint": runner._raw_input_fingerprint("series-1", records, old_settings),
        "settings": old_settings,
    }
    manifest_path = tmp_path / "08_totalsegmentator" / "run_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = runner._run_label_contract(
        tmp_path,
        np.zeros((1, 1, 1), dtype=np.int16),
        None,
        runner._input_fingerprint("series-1", records, current_settings),
        current_settings,
        series_uid="series-1",
        records=records,
    )

    assert result["cache_status"] == "reused"
    assert result["cache_reuse_reason"] == "same_input_and_segmentation_semantics"
    assert "resource_limits" not in result["cache_settings"]


def test_label_contract_does_not_reuse_when_segmentation_semantics_change(tmp_path, monkeypatch) -> None:
    settings = {
        "required_label_sources": {
            "aorta": "08_totalsegmentator/output/full_total/aorta.nii.gz",
        },
        "label_tasks": [],
        "device": "cpu",
    }
    expected = tmp_path / "08_totalsegmentator" / "output" / "full_total" / "aorta.nii.gz"
    expected.parent.mkdir(parents=True)
    expected.write_bytes(b"cached-label")
    manifest_path = tmp_path / "08_totalsegmentator" / "run_manifest.json"
    manifest_path.write_text(json.dumps({
        "schema_version": 2,
        "status": "PASS",
        "input_fingerprint": "old-fingerprint",
        "settings": settings,
    }), encoding="utf-8")
    monkeypatch.setattr(runner.shutil, "which", lambda _: None)

    changed = {**settings, "higher_order_resampling": True}
    with pytest.raises(RuntimeError, match="TotalSegmentator executable is not available"):
        runner._run_label_contract(
            tmp_path,
            np.zeros((1, 1, 1), dtype=np.int16),
            None,
            "new-fingerprint",
            changed,
        )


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
    monkeypatch.setattr(
        runner,
        "_run_totalsegmentator",
        lambda output, fullres_volume, fullres_index, fingerprint, config, **kwargs: {
            "status": "PASS",
            "cache_status": "reused",
        },
    )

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
        "04_measurement/branch_labeled_diameter_profile.csv",
        "04_measurement/branch_labeled_diameter_profile.audit.json",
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
