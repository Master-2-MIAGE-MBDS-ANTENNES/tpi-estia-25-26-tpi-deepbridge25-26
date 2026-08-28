from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_cca_ica_identity_review_page import build  # noqa: E402


def test_identity_review_page_is_pending_and_source_bound(tmp_path: Path) -> None:
    result_dir = tmp_path / "case-1"
    review_dir = result_dir / "05_review" / "cca_ica_mpr_review_v1"
    review_dir.mkdir(parents=True)
    (result_dir / "result.json").write_text(
        json.dumps({"source": {"case_id": "case-1", "series_uid": "series-1"}}),
        encoding="utf-8",
    )
    manifest = {
        "status": "PENDING_SOURCE_IMAGE_REVIEW",
        "nodes": [
            {
                "side": side,
                "origin": {"candidate_track": f"{side}_cca_candidate"},
                "bifurcation": {"child_track": f"{side}_ica_candidate"},
                "images": {
                    "origin": f"{side}_origin_mpr.png",
                    "bifurcation": f"{side}_bifurcation_mpr.png",
                    "upstream_coverage": f"{side}_upstream_coverage_mpr.png",
                },
            }
            for side in ("left", "right")
        ],
    }
    (review_dir / "review_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    template = {
        "version": "manual_anatomy_review_v1",
        "case_id": "case-1",
        "series_uid": "series-1",
        "review_status": "INCOMPLETE",
        "reviewer_ref": "PENDING_MANUAL_REVIEW",
        "confirmed_carotid_anatomy": False,
        "confirmed_cca_ica_labels": False,
        "confirmed_cca_ica_eca_labels": False,
        "validated_lumen_boundary": False,
        "validated_normal_reference_segment": False,
        "reviewed_sop_uids": ["sop-1"],
        "anatomy_labels": {"image_left": {}, "image_right": {}},
        "selected_tracks": {"image_left": {}, "image_right": {}},
        "review_details": {"image_left": {}, "image_right": {}},
        "evidence_refs": [],
    }
    (result_dir / "05_review" / "manual_anatomy_review.template.json").write_text(
        json.dumps(template),
        encoding="utf-8",
    )

    output = build(result_dir)

    html = output.read_text(encoding="utf-8")
    assert output.name == "identity_review.html"
    assert "PENDING_MANUAL_REVIEW" in html
    assert "left_origin_mpr.png" in html
    assert "right_bifurcation_mpr.png" in html
    assert "formal stenosis percentage" in html
    assert "Import manual review JSON" in html
    assert "applyreview" in html
    assert "Case ID mismatch" in html
    assert not re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", html)
    assert 'id="reviewed-at"' in html
    assert "reviewed_at" in html
