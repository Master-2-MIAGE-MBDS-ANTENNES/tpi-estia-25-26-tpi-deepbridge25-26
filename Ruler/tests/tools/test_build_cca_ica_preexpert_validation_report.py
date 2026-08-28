from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_cca_ica_preexpert_validation_report import build_report


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_report_is_supporting_only_until_manual_confirmation(tmp_path: Path) -> None:
    review = tmp_path / "05_review"
    _write(
        tmp_path / "result.json",
        {"source": {"case_id": "case-1", "series_uid": "series-1", "selected_sop_uids": ["sop-1"]}},
    )
    _write(
        tmp_path / "03_graph" / "label_identity_audit_v1.json",
        {
            "status": "NOT_EVALUABLE",
            "best_score": 0.5,
            "assignment_margin": 0.1,
            "label_chain_hypothesis": "engineering_only",
            "cta_continuity": {
                "status": "SUPPORTING_CTA_CONTINUITY",
                "sides": {
                    "image_left": {
                        "status": "SUPPORTING_CTA_CONTINUITY",
                        "cca": {"support_rate": 1.0},
                        "ica": {"support_rate": 1.0},
                        "junction": {"endpoint_distance_mm": 0.0},
                    },
                    "image_right": {
                        "status": "SUPPORTING_CTA_CONTINUITY",
                        "cca": {"support_rate": 1.0},
                        "ica": {"support_rate": 1.0},
                        "junction": {"endpoint_distance_mm": 0.0},
                    },
                },
            },
            "origin_continuity": {
                "status": "NOT_EVALUABLE",
                "sides": {
                    "image_left": {"status": "NOT_EVALUABLE", "label_chain": {"status": "NOT_EVALUABLE", "candidate_to_cca_label_gap_slices": 20}},
                    "image_right": {"status": "NOT_EVALUABLE", "label_chain": {"status": "NOT_EVALUABLE", "candidate_to_cca_label_gap_slices": 21}},
                },
            },
        },
    )
    _write(
        review / "evaluation_metrics.json",
        {
            "gates": {
                "bodyContinuity": {"passed": False},
                "candidateBodyContinuity": {"passed": True},
            }
        },
    )
    _write(
        review / "manual_anatomy_review.validation.json",
        {
            "status": "BLOCKED",
            "formal_gate_eligible": False,
            "review_status": "INCOMPLETE",
            "required_gate_values": {"confirmed_cca_ica_labels": False},
        },
    )

    payload = build_report(tmp_path)

    assert payload["status"] == "SUPPORTING_ONLY"
    assert payload["medical_identity_confirmed"] is False
    assert payload["formal_stenosis_allowed"] is False
    assert payload["evidence_layers"][3]["status"] == "SUPPORTING_CTA_CONTINUITY"
    assert payload["evidence_layers"][4]["status"] == "NOT_EVALUABLE"
    assert payload["evidence_layers"][5]["id"] == "native_label_origin_chain"
    assert payload["evidence_layers"][5]["status"] == "NOT_EVALUABLE"
    assert payload["evidence_layers"][-3]["id"] == "engineering_candidate_identity"
    assert payload["evidence_layers"][-2]["id"] == "independent_component_audit"
    assert payload["evidence_layers"][-1]["id"] == "bifurcation_crosscheck"
    assert payload["engineering_candidate_validation"]["status"] == "NOT_EVALUABLE"
    assert payload["engineering_candidate_validation"]["independent_component_audit"]["status"] == "NOT_EVALUABLE"
    assert payload["automatic_validation_decision"]["automatic_engineering_status"] == "BLOCKED"
    assert payload["automatic_validation_decision"]["identity_decision"] == "NOT_CONFIRMED"
    assert payload["automatic_validation_decision"]["medical_identity_confirmed"] is False
    assert payload["bifurcation_crosscheck"]["status"] == "NOT_EVALUABLE"
    assert payload["label_origin_chain"] == {}
    assert payload["side_summary"]["image_left"]["cca_ica_endpoint_distance_mm"] == 0.0
    assert payload["label_baseline"]["status"] == "NOT_GENERATED"
    assert payload["label_baseline"]["artifact"] is None
    assert payload["label_ct_evidence"]["status"] == "NOT_GENERATED"
    assert payload["label_guided_candidate"]["status"] == "NOT_GENERATED"
    assert (review / "cca_ica_preexpert_validation_report_v1.json").is_file()
    assert payload["artifacts"]["review_matrix"] == "05_review/cca_ica_review_matrix_v1.json"
    assert payload["artifacts"]["identity_review_page"] == "05_review/cca_ica_mpr_review_v1/identity_review.html"
