from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from run_reviewed_stenosis_measurement import run


def _package(root: Path, complete: bool = True) -> Path:
    for relative in ("03_graph", "04_measurement", "05_review"):
        (root / relative).mkdir(parents=True)
    source = {"case_id": "case-1", "series_uid": "series-1", "selected_sop_uids": ["sop-1"]}
    (root / "result.json").write_text(json.dumps({"source": source}), encoding="utf-8")
    (root / "03_graph" / "candidate_tree.json").write_text(
        json.dumps({"status": "PASS", "graph_type": "candidate_forest", "anatomy_gate_status": "CANDIDATE_ONLY"}),
        encoding="utf-8",
    )
    (root / "03_graph" / "four_vessel_candidates_v3.json").write_text(
        json.dumps(
            {
                "tracks": [
                    {"id": "left_cca_candidate", "side": "image_left", "segment": "CCA", "role": "target"},
                    {"id": "left_ica_candidate", "side": "image_left", "segment": "ICA", "role": "target"},
                    {"id": "right_cca_candidate", "side": "image_right", "segment": "CCA", "role": "target"},
                    {"id": "right_ica_candidate", "side": "image_right", "segment": "ICA", "role": "target"},
                ]
            }
        ),
        encoding="utf-8",
    )
    (root / "05_review" / "cca_ica_mpr_review_v1").mkdir()
    asset_integrity = {}
    for name in (
        "left_origin_mpr.png",
        "left_bifurcation_mpr.png",
        "left_upstream_coverage_mpr.png",
        "right_origin_mpr.png",
        "right_bifurcation_mpr.png",
        "right_upstream_coverage_mpr.png",
    ):
        asset_path = root / "05_review" / "cca_ica_mpr_review_v1" / name
        asset_path.write_bytes(name.encode("utf-8"))
        asset_integrity[name] = {"sha256": hashlib.sha256(asset_path.read_bytes()).hexdigest(), "bytes": asset_path.stat().st_size}
    (root / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json").write_text(
        json.dumps({"case_id": "case-1", "series_uid": "series-1", "status": "PENDING_SOURCE_IMAGE_REVIEW", "asset_integrity": {"algorithm": "sha256", "files": asset_integrity}}),
        encoding="utf-8",
    )
    review = {
        "version": "manual_anatomy_review_v1",
        "case_id": "case-1",
        "series_uid": "series-1",
        "review_status": "CONFIRMED" if complete else "INCOMPLETE",
        "reviewer_ref": "expert-1",
        "reviewed_at": "2026-08-25T12:00" if complete else "PENDING_MANUAL_REVIEW",
        "reviewed_asset_hashes": {name: item["sha256"] for name, item in asset_integrity.items()},
        "confirmed_carotid_anatomy": complete,
        "confirmed_cca_ica_labels": complete,
        "validated_lumen_boundary": complete,
        "validated_normal_reference_segment": complete,
        "reviewed_sop_uids": ["sop-1"],
        "anatomy_labels": {
            "image_left": {"CCA": "left-cca", "ICA": "left-ica", "ECA": "left-eca"},
            "image_right": {"CCA": "right-cca", "ICA": "right-ica", "ECA": "right-eca"},
        },
        "selected_tracks": {
            "image_left": {"CCA": "left_cca_candidate", "ICA": "left_ica_candidate"},
            "image_right": {"CCA": "right_cca_candidate", "ICA": "right_ica_candidate"},
        },
        "review_details": {
            "image_left": {
                "cca_upstream_origin": "PASS" if complete else "UNABLE",
                "cca_ica_bifurcation": "PASS" if complete else "UNABLE",
                "ica_cranial_continuity": "PASS" if complete else "UNABLE",
                "lumen_boundary": "PASS" if complete else "UNABLE",
            },
            "image_right": {
                "cca_upstream_origin": "PASS" if complete else "UNABLE",
                "cca_ica_bifurcation": "PASS" if complete else "UNABLE",
                "ica_cranial_continuity": "PASS" if complete else "UNABLE",
                "lumen_boundary": "PASS" if complete else "UNABLE",
            },
        },
        "evidence_refs": [
            {"kind": "review_image", "path": "05_review/evidence.png"},
            {
                "kind": "cca_ica_mpr_review_manifest",
                "path": "05_review/cca_ica_mpr_review_v1/review_manifest.json",
            },
        ],
    }
    review_path = root / "05_review" / "manual_anatomy_review.json"
    review_path.write_text(json.dumps(review), encoding="utf-8")
    (root / "05_review" / "evidence.png").write_bytes(b"evidence")
    (root / "03_graph" / "reviewed_tree_candidate.json").write_text(
        json.dumps(
            {
                "version": "reviewed_tree_candidate_v1",
                "status": "PASS",
                "graph_type": "tree_candidate",
                "anatomy_gate_status": "PASS",
                "source_binding": {"case_id": "case-1", "series_uid": "series-1"},
                "review_provenance": {
                    "review_file": "05_review/manual_anatomy_review.json",
                    "reviewer_ref": "expert-1",
                    "review_status": "CONFIRMED" if complete else "INCOMPLETE",
                },
                "nodes": [{"anatomical_label": "CCA"}, {"anatomical_label": "ICA"}],
                "edges": [],
                "gates": {},
                "warnings": [],
            }
        ),
        encoding="utf-8",
    )
    fieldnames = [
        "profile_index",
        "centerline_point_id",
        "component_id",
        "source_series_index",
        "distance_along_centerline_mm",
        "equivalent_diameter_mm",
        "sampling_quality",
        "branch_label",
        "track_side",
    ]
    with (root / "04_measurement" / "diameter_profile.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for index in range(30):
            diameter = 4.0 if index == 12 else 8.0
            writer.writerow(
                {
                    "profile_index": index,
                    "centerline_point_id": index,
                    "component_id": 0,
                    "source_series_index": index,
                    "distance_along_centerline_mm": index * 5,
                    "equivalent_diameter_mm": diameter,
                    "sampling_quality": "PASS",
                    "branch_label": "ICA" if index < 3 else "CCA",
                    "track_side": "image_left" if index % 2 == 0 else "image_right",
                }
            )
    (root / "04_measurement" / "profile_summary.json").write_text(
        json.dumps({"status": "PASS", "gates": {}, "warnings": []}), encoding="utf-8"
    )
    return review_path


def test_reviewed_measurement_is_written_separately(tmp_path: Path) -> None:
    review_path = _package(tmp_path)
    payload = run(tmp_path, review_path)
    assert payload["status"] == "PASS"
    assert payload["release_status"] == "PENDING_RELEASE_PROMOTION"
    assert set(payload["stenosis_percent_by_side"]) == {"image_left", "image_right"}
    assert all(value is not None for value in payload["stenosis_percent_by_side"].values())
    assert (tmp_path / "05_review" / "reviewed_stenosis_measurement.json").exists()
    assert not (tmp_path / "06_final" / "final_measurement.json").exists()


def test_incomplete_review_cannot_measure(tmp_path: Path) -> None:
    review_path = _package(tmp_path, complete=False)
    with pytest.raises(ValueError, match="not eligible"):
        run(tmp_path, review_path)
