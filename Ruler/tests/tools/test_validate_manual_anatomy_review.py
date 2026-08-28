from __future__ import annotations

import json
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from validate_manual_anatomy_review import run


def _package(root: Path, graph_type: str = "candidate_forest", reviewed_tree: bool = False) -> None:
    (root / "03_graph").mkdir(parents=True)
    (root / "05_review").mkdir(parents=True)
    (root / "05_review" / "evidence.png").write_bytes(b"evidence")
    (root / "05_review" / "cca_ica_mpr_review_v1").mkdir()
    asset_files = {}
    for name in (
        "left_origin_mpr.png",
        "left_bifurcation_mpr.png",
        "left_upstream_coverage_mpr.png",
        "right_origin_mpr.png",
        "right_bifurcation_mpr.png",
        "right_upstream_coverage_mpr.png",
    ):
        path = root / "05_review" / "cca_ica_mpr_review_v1" / name
        path.write_bytes(name.encode("utf-8"))
        asset_files[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    (root / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json").write_text(
        json.dumps({"case_id": "case-1", "status": "PENDING_SOURCE_IMAGE_REVIEW", "asset_integrity": {"algorithm": "sha256", "files": asset_files}}),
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
    (root / "03_graph" / "candidate_tree.json").write_text(
        json.dumps({"status": "PASS", "graph_type": graph_type, "anatomy_gate_status": "CANDIDATE_ONLY"}),
        encoding="utf-8",
    )
    if reviewed_tree:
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
                        "reviewer_ref": "expert-review-1",
                        "review_status": "CONFIRMED",
                    },
                }
            ),
            encoding="utf-8",
        )
    (root / "result.json").write_text(
        json.dumps(
            {
                "source": {
                    "case_id": "case-1",
                    "series_uid": "series-1",
                    "selected_sop_uids": ["sop-1", "sop-2"],
                },
                "release_level": "L1.5_candidate_tree_review",
            }
        ),
        encoding="utf-8",
    )


def _review(root: Path, series_uid: str = "series-1") -> Path:
    path = root / "05_review" / "manual_anatomy_review.json"
    manifest = json.loads((root / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json").read_text(encoding="utf-8"))
    reviewed_asset_hashes = {
        name: item["sha256"] for name, item in manifest["asset_integrity"]["files"].items()
    }
    path.write_text(
        json.dumps(
            {
                "version": "manual_anatomy_review_v1",
                "case_id": "case-1",
                "series_uid": series_uid,
                "review_status": "CONFIRMED",
                "reviewer_ref": "expert-review-1",
                "reviewed_at": "2026-08-25T12:00",
                "reviewed_asset_hashes": reviewed_asset_hashes,
                "confirmed_carotid_anatomy": True,
                "confirmed_cca_ica_labels": True,
                "confirmed_cca_ica_eca_labels": True,
                "validated_lumen_boundary": True,
                "validated_normal_reference_segment": True,
                "reviewed_sop_uids": ["sop-1", "sop-2"],
                "anatomy_labels": {
                    "image_left": {"CCA": "candidate-left-cca", "ICA": "candidate-left-ica", "ECA": "candidate-left-eca"},
                    "image_right": {"CCA": "candidate-right-cca", "ICA": "candidate-right-ica", "ECA": "candidate-right-eca"},
                },
                "selected_tracks": {
                    "image_left": {"CCA": "left_cca_candidate", "ICA": "left_ica_candidate"},
                    "image_right": {"CCA": "right_cca_candidate", "ICA": "right_ica_candidate"},
                },
                "review_details": {
                    "image_left": {
                        "cca_upstream_origin": "PASS",
                        "cca_ica_bifurcation": "PASS",
                        "ica_cranial_continuity": "PASS",
                        "lumen_boundary": "PASS",
                    },
                    "image_right": {
                        "cca_upstream_origin": "PASS",
                        "cca_ica_bifurcation": "PASS",
                        "ica_cranial_continuity": "PASS",
                        "lumen_boundary": "PASS",
                    },
                },
                "evidence_refs": [
                    {"kind": "review_image", "path": "05_review/evidence.png"},
                    {"kind": "cca_ica_mpr_review_manifest", "path": "05_review/cca_ica_mpr_review_v1/review_manifest.json"},
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_confirmed_review_is_blocked_until_candidate_tree_is_ready(tmp_path: Path) -> None:
    _package(tmp_path)
    payload = run(tmp_path, _review(tmp_path))
    assert payload["status"] == "BLOCKED"
    assert payload["formal_gate_eligible"] is False
    assert (tmp_path / "05_review" / "manual_anatomy_review.validation.json").exists()


def test_confirmed_review_can_be_formally_eligible_only_after_tree_gate(tmp_path: Path) -> None:
    _package(tmp_path, graph_type="tree_candidate", reviewed_tree=True)
    payload = run(tmp_path, _review(tmp_path))
    assert payload["status"] == "PASS"
    assert payload["formal_gate_eligible"] is True


def test_review_must_match_source_series(tmp_path: Path) -> None:
    _package(tmp_path)
    with pytest.raises(SystemExit):
        run(tmp_path, _review(tmp_path, series_uid="other-series"))


def test_evidence_ref_cannot_escape_result_dir(tmp_path: Path) -> None:
    _package(tmp_path)
    review = _review(tmp_path)
    payload = json.loads(review.read_text(encoding="utf-8"))
    payload["evidence_refs"] = [{"kind": "review_image", "path": "../outside.png"}]
    review.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SystemExit):
        run(tmp_path, review)


def test_reviewed_sop_uids_must_be_unique(tmp_path: Path) -> None:
    _package(tmp_path)
    review = _review(tmp_path)
    payload = json.loads(review.read_text(encoding="utf-8"))
    payload["reviewed_sop_uids"] = ["sop-1", "sop-1"]
    review.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SystemExit):
        run(tmp_path, review)


def test_confirmed_review_rejects_pending_track_or_label(tmp_path: Path) -> None:
    _package(tmp_path, graph_type="tree_candidate", reviewed_tree=True)
    review = _review(tmp_path)
    payload = json.loads(review.read_text(encoding="utf-8"))
    payload["anatomy_labels"]["image_left"]["CCA"] = "PENDING_MANUAL_REVIEW"
    payload["selected_tracks"]["image_right"]["ICA"] = "PENDING_MANUAL_REVIEW"
    review.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SystemExit):
        run(tmp_path, review)


def test_confirmed_review_requires_case_mpr_manifest(tmp_path: Path) -> None:
    _package(tmp_path, graph_type="tree_candidate", reviewed_tree=True)
    review = _review(tmp_path)
    payload = json.loads(review.read_text(encoding="utf-8"))
    payload["evidence_refs"] = [{"kind": "review_image", "path": "05_review/evidence.png"}]
    review.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SystemExit):
        run(tmp_path, review)


def test_confirmed_review_rejects_changed_mpr_asset(tmp_path: Path) -> None:
    _package(tmp_path, graph_type="tree_candidate", reviewed_tree=True)
    review = _review(tmp_path)
    manifest_path = tmp_path / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["asset_integrity"]["files"]["left_origin_mpr.png"]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(SystemExit):
        run(tmp_path, review)
