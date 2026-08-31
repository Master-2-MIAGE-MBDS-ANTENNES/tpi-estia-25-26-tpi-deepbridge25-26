"""Validate the registered CCA/ICA review-matrix contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


REQUIRED_CHECKS = {
    "coordinate_transform",
    "native_label_chain",
    "candidate_cca_boundary",
    "cta_hu_continuity",
    "candidate_join",
    "independent_component_audit",
    "mpr_asset_audit",
    "manual_mpr_review",
}


def validate_matrix(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if payload.get("version") != "cca_ica_review_matrix_v1":
        errors.append("version must be cca_ica_review_matrix_v1")
    if payload.get("status") not in {"BLOCKED", "SUPPORTING_ONLY"}:
        errors.append("status must be BLOCKED or SUPPORTING_ONLY")
    rows = payload.get("side_matrix")
    if not isinstance(rows, list) or len(rows) != 2:
        errors.append("side_matrix must contain exactly two rows")
        rows = rows if isinstance(rows, list) else []
    sides = {row.get("image_side") for row in rows if isinstance(row, dict)}
    if sides != {"image_left", "image_right"}:
        errors.append("side_matrix must contain image_left and image_right")
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"side_matrix[{index}] must be an object")
            continue
        if row.get("identity") != "NOT_CONFIRMED":
            errors.append(f"side_matrix[{index}].identity must remain NOT_CONFIRMED")
        if row.get("formal_stenosis_allowed") is not False:
            errors.append(f"side_matrix[{index}].formal_stenosis_allowed must be false")
        checks = row.get("checks")
        if not isinstance(checks, dict) or not REQUIRED_CHECKS.issubset(checks):
            errors.append(f"side_matrix[{index}] is missing one or more required checks")
        elif checks.get("manual_mpr_review", {}).get("status") != "PENDING":
            errors.append(f"side_matrix[{index}].manual_mpr_review must remain PENDING")
        if isinstance(checks, dict) and checks.get("mpr_asset_audit", {}).get("status") != "PASS":
            errors.append(f"side_matrix[{index}].mpr_asset_audit must be PASS")
    gates = payload.get("global_gates")
    if not isinstance(gates, dict):
        errors.append("global_gates must be an object")
    else:
        if gates.get("automatic_identity") != "NOT_CONFIRMED":
            errors.append("global_gates.automatic_identity must remain NOT_CONFIRMED")
        if gates.get("manual_mpr_review") != "PENDING":
            errors.append("global_gates.manual_mpr_review must remain PENDING")
        if gates.get("formal_stenosis_allowed") is not False:
            errors.append("global_gates.formal_stenosis_allowed must be false")
    limitations = payload.get("limitations")
    if not isinstance(limitations, list) or len(limitations) < 3:
        errors.append("limitations must contain at least three entries")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.matrix.read_text(encoding="utf-8"))
    errors = validate_matrix(payload)
    if errors:
        raise SystemExit("REVIEW_MATRIX_CONTRACT_FAILED: " + "; ".join(errors))
    print(json.dumps({"status": "PASS", "matrix": str(args.matrix.resolve())}, ensure_ascii=False))


if __name__ == "__main__":
    main()
