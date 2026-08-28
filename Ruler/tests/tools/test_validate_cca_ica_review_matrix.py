from pathlib import Path
import sys


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from validate_cca_ica_review_matrix import validate_matrix  # noqa: E402


def _matrix():
    checks = {
        name: {"status": "SUPPORTING_ONLY"}
        for name in (
            "coordinate_transform",
            "native_label_chain",
            "candidate_cca_boundary",
            "cta_hu_continuity",
            "candidate_join",
            "independent_component_audit",
            "mpr_asset_audit",
        )
    }
    checks["manual_mpr_review"] = {"status": "PENDING"}
    checks["mpr_asset_audit"] = {"status": "PASS"}
    row = {
        "image_side": "image_left",
        "checks": checks,
        "automatic_engineering_status": "BLOCKED",
        "identity": "NOT_CONFIRMED",
        "formal_stenosis_allowed": False,
    }
    right = {**row, "image_side": "image_right"}
    return {
        "version": "cca_ica_review_matrix_v1",
        "status": "BLOCKED",
        "case_id": "test",
        "side_matrix": [row, right],
        "global_gates": {
            "automatic_identity": "NOT_CONFIRMED",
            "manual_mpr_review": "PENDING",
            "formal_stenosis_allowed": False,
        },
        "limitations": ["a", "b", "c"],
    }


def test_review_matrix_contract_accepts_blocked_candidate_review():
    assert validate_matrix(_matrix()) == []


def test_review_matrix_contract_rejects_manual_shortcut():
    payload = _matrix()
    payload["global_gates"]["manual_mpr_review"] = "PASS"

    errors = validate_matrix(payload)

    assert "global_gates.manual_mpr_review must remain PENDING" in errors
