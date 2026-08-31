from pathlib import Path
import sys


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from build_cca_ica_review_matrix import _build_side_row  # noqa: E402


def test_review_matrix_blocks_when_boundary_is_not_supported():
    row = _build_side_row(
        "image_left",
        {
            "native_label_transition": {"status": "INCOMPLETE_LABEL_CHAIN", "gap_slices": 13},
            "candidate_boundary_check": {"status": "PARTIAL_SUPPORT", "candidate_cca_overshoot_slices": 122},
            "candidate_cca_cta_hu_support": {"support_rate": 1.0},
            "candidate_ica_cta_hu_support": {"support_rate": 1.0},
        },
        {"hard_gate_status": "PARTIAL_SUPPORT"},
        {"ccaIcaJoin": "PASS", "ccaToIcaEndpointDistancePx": 0.0},
        {"status": "PASS"},
    )

    assert row["automatic_engineering_status"] == "BLOCKED"
    assert row["identity"] == "NOT_CONFIRMED"
    assert row["formal_stenosis_allowed"] is False


def test_review_matrix_keeps_human_review_pending_even_when_engineering_checks_pass():
    row = _build_side_row(
        "image_right",
        {
            "native_label_transition": {"status": "SUPPORTING_ONLY", "gap_slices": 0},
            "candidate_boundary_check": {"status": "PASS", "candidate_cca_overshoot_slices": 0},
            "candidate_cca_cta_hu_support": {"support_rate": 1.0},
            "candidate_ica_cta_hu_support": {"support_rate": 1.0},
        },
        {"hard_gate_status": "PASS"},
        {"ccaIcaJoin": "PASS", "ccaToIcaEndpointDistancePx": 0.0},
        {"status": "PASS"},
    )

    assert row["automatic_engineering_status"] == "PASS"
    assert row["checks"]["manual_mpr_review"]["status"] == "PENDING"
    assert row["identity"] == "NOT_CONFIRMED"
