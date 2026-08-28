from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from validate_target_mvp_v4 import run


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_package(root: Path, stenosis_percent: float | None = None) -> None:
    for relative in (
        "01_volume/volume.npz",
        "02_candidates/candidate_mask.npz",
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic")
    _write_json(root / "00_source/series_manifest.json", {"source": {"series_uid": "series-1"}, "records": [{"sop_instance_uid": "sop-1"}]})
    _write_json(root / "01_volume/volume_index.json", {"volume_shape_zyx": [1, 1, 1]})
    _write_json(root / "02_candidates/candidate_hypotheses.json", {"hypotheses": [{"hypothesis_id": "h1", "status": "CANDIDATE_ONLY"}]})
    _write_json(root / "03_graph/candidate_tree.json", {"nodes": [], "edges": [], "status": "candidate_forest"})
    _write_json(root / "05_review/review_manifest.json", {"images": []})
    (root / "05_review/candidate_3d_viewer_v3.html").write_text("<!doctype html>", encoding="utf-8")
    cohort_html = root.parent / "reports" / "final-review" / "cohort_final_result_v1.html"
    cohort_html.parent.mkdir(parents=True, exist_ok=True)
    cohort_html.write_text("<!doctype html>", encoding="utf-8")
    _write_json(
        root / "06_final/final_measurement.json",
        {
            "status": "NOT_EVALUABLE",
            "stenosis_percent": stenosis_percent,
            "minimum_lumen_diameter_mm": None,
            "reference_diameter_mm": None,
            "minimum_location": None,
            "reference_location": None,
            "candidate_minimum_diameter_mm": 4.8,
            "candidate_minimum_location": {"profile_index": 1},
            "required_gates_missing": ["confirmed_carotid_anatomy"],
        },
    )
    for relative in ("04_measurement/centerline_points.csv", "04_measurement/diameter_profile.csv"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["source_sop_uid"])
            writer.writeheader()
            writer.writerow({"source_sop_uid": "sop-1"})
    _write_json(
        root / "result.json",
        {
            "release_level": "L1.5_candidate_tree_review",
            "formal_status": "NOT_EVALUABLE",
            "source": {
                "case_id": "synthetic-case",
                "series_uid": "series-1",
                "ordered_series_slice_count": 1,
                "selected_sop_uids": ["sop-1"],
                "seed_file": None,
                "manual_carotid_coordinate": None,
                "localization_input": "complete_reconstructed_3d_series",
                "legacy_curve_csv": None,
            },
            "version": "target_mvp_v4",
            "status": "NOT_EVALUABLE",
            "candidate_status": "PASS",
            "anatomy_status": "CANDIDATE_ONLY",
            "stages": [],
            "required_gates_missing": ["confirmed_carotid_anatomy"],
            "artifacts": {},
            "warnings": [],
        },
    )


def test_v4_accepts_candidate_review_with_nullable_formal_result(tmp_path: Path) -> None:
    _write_package(tmp_path)
    report = run(tmp_path)
    assert report["overall_status"] == "PASS"
    assert report["technical_status"] == "PASS"
    assert report["medical_status"] == "PASS"


def test_v4_rejects_formal_percentage_without_formal_status(tmp_path: Path) -> None:
    _write_package(tmp_path, stenosis_percent=42.0)
    with pytest.raises(SystemExit):
        run(tmp_path)
