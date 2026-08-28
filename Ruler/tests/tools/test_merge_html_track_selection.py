import json
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from merge_html_track_selection import merge


def _template(path: Path) -> Path:
    payload = {
        "version": "manual_anatomy_review_v1",
        "case_id": "case-1",
        "series_uid": "series-1",
        "review_status": "INCOMPLETE",
        "reviewer_ref": "PENDING_MANUAL_REVIEW",
        "confirmed_carotid_anatomy": False,
        "confirmed_cca_ica_labels": False,
        "validated_lumen_boundary": False,
        "validated_normal_reference_segment": False,
        "reviewed_sop_uids": ["sop-1"],
        "anatomy_labels": {
            "image_left": {"CCA": "PENDING", "ICA": "PENDING", "ECA": "PENDING"},
            "image_right": {"CCA": "PENDING", "ICA": "PENDING", "ECA": "PENDING"},
        },
        "selected_tracks": {
            "image_left": {"CCA": "PENDING_MANUAL_REVIEW", "ICA": "PENDING_MANUAL_REVIEW"},
            "image_right": {"CCA": "PENDING_MANUAL_REVIEW", "ICA": "PENDING_MANUAL_REVIEW"},
        },
        "evidence_refs": [],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _selection(path: Path) -> Path:
    payload = {
        "schemaVersion": "html-track-selection-v1",
        "caseId": "case-1",
        "status": "PENDING_MANUAL_REVIEW",
        "selected_tracks": {
            "image_left": {"CCA": "left_cca_candidate", "ICA": "left_ica_candidate"},
            "image_right": {"CCA": "right_cca_candidate", "ICA": "right_ica_candidate"},
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_merge_creates_new_file_and_preserves_gate_status(tmp_path: Path):
    template = _template(tmp_path / "manual_anatomy_review.template.json")
    selection = _selection(tmp_path / "selected_tracks.json")

    output = merge(template, selection)

    assert output.name == "manual_anatomy_review.selected.json"
    result = json.loads(output.read_text(encoding="utf-8"))
    original = json.loads(template.read_text(encoding="utf-8"))
    assert result["selected_tracks"]["image_left"]["ICA"] == "left_ica_candidate"
    assert result["review_status"] == "INCOMPLETE"
    assert result["confirmed_cca_ica_labels"] is False
    assert original["selected_tracks"]["image_left"]["CCA"] == "PENDING_MANUAL_REVIEW"
    assert {"kind": "html_track_selection", "path": "selected_tracks.json"} in result["evidence_refs"]


def test_merge_rejects_pending_selection(tmp_path: Path):
    template = _template(tmp_path / "template.json")
    selection = _selection(tmp_path / "selection.json")
    payload = json.loads(selection.read_text(encoding="utf-8"))
    payload["selected_tracks"]["image_right"]["ICA"] = "PENDING_MANUAL_REVIEW"
    selection.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="not a concrete track ID"):
        merge(template, selection)


def test_merge_rejects_case_mismatch(tmp_path: Path):
    template = _template(tmp_path / "template.json")
    selection = _selection(tmp_path / "selection.json")
    payload = json.loads(selection.read_text(encoding="utf-8"))
    payload["caseId"] = "other-case"
    selection.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="case_id mismatch"):
        merge(template, selection)
