from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from validate_manual_anatomy_review import run


def _package(root: Path, graph_type: str = "candidate_forest") -> None:
    (root / "03_graph").mkdir(parents=True)
    (root / "05_review").mkdir(parents=True)
    (root / "05_review" / "evidence.png").write_bytes(b"evidence")
    (root / "03_graph" / "candidate_tree.json").write_text(
        json.dumps({"status": "PASS", "graph_type": graph_type, "anatomy_gate_status": "CANDIDATE_ONLY"}),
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
    path.write_text(
        json.dumps(
            {
                "version": "manual_anatomy_review_v1",
                "case_id": "case-1",
                "series_uid": series_uid,
                "review_status": "CONFIRMED",
                "reviewer_ref": "expert-review-1",
                "confirmed_carotid_anatomy": True,
                "confirmed_cca_ica_eca_labels": True,
                "validated_lumen_boundary": True,
                "validated_normal_reference_segment": True,
                "reviewed_sop_uids": ["sop-1", "sop-2"],
                "anatomy_labels": {
                    "image_left": {"CCA": "candidate-left-cca", "ICA": "candidate-left-ica", "ECA": "candidate-left-eca"},
                    "image_right": {"CCA": "candidate-right-cca", "ICA": "candidate-right-ica", "ECA": "candidate-right-eca"},
                },
                "evidence_refs": [{"kind": "review_image", "path": "05_review/evidence.png"}],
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
    _package(tmp_path, graph_type="tree_candidate")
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
