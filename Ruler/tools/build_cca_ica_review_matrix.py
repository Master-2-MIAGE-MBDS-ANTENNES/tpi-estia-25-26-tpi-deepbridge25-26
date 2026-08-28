"""Aggregate the CCA/ICA engineering checks into a reviewable matrix.

This artifact is intentionally a summary, not a second anatomy model. Every
row points back to an existing check and keeps the human-review gate separate
from automatic evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


VERSION = "cca_ica_review_matrix_v1"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _rate_ok(value: Any, threshold: float = 0.8) -> bool:
    try:
        return float(value) >= threshold
    except (TypeError, ValueError):
        return False


def _anchor_side(anchor: dict[str, Any], side: str) -> dict[str, Any]:
    return (anchor.get("sides") or {}).get(side, {})


def _mpr_asset_check(
    mpr_node: dict[str, Any] | None,
    *,
    review_dir: Path | None = None,
    asset_integrity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify that the per-side source-image packet is actually available."""

    if not isinstance(mpr_node, dict):
        return {
            "status": "NOT_EVALUABLE",
            "required_images": ["origin", "bifurcation", "upstream_coverage"],
            "missing_images": ["origin", "bifurcation", "upstream_coverage"],
            "source": "cca_ica_mpr_review_v1/review_manifest.json",
        }
    images = mpr_node.get("images") if isinstance(mpr_node.get("images"), dict) else {}
    required = ("origin", "bifurcation", "upstream_coverage")
    missing: list[str] = []
    integrity_errors: list[str] = []
    resolved: dict[str, str | None] = {}
    integrity_files = asset_integrity.get("files") if isinstance(asset_integrity, dict) else {}
    for key in required:
        value = images.get(key)
        if not isinstance(value, str) or not value.strip():
            missing.append(key)
            resolved[key] = None
            continue
        resolved[key] = value
        if review_dir is not None:
            asset_path = review_dir / value
            if not asset_path.is_file():
                missing.append(key)
            else:
                expected = integrity_files.get(value) if isinstance(integrity_files, dict) else None
                expected_hash = expected.get("sha256") if isinstance(expected, dict) else None
                if not isinstance(expected_hash, str) or len(expected_hash) != 64:
                    integrity_errors.append(f"missing_hash:{value}")
                else:
                    digest = hashlib.sha256(asset_path.read_bytes()).hexdigest()
                    if digest != expected_hash:
                        integrity_errors.append(f"hash_mismatch:{value}")
    return {
        "status": "PASS" if not missing and not integrity_errors else "BLOCKED",
        "required_images": list(required),
        "resolved_images": resolved,
        "missing_images": missing,
        "integrity_errors": integrity_errors,
        "integrity_algorithm": asset_integrity.get("algorithm") if isinstance(asset_integrity, dict) else None,
        "source": "cca_ica_mpr_review_v1/review_manifest.json",
        "meaning": "onlyreviewreviewassets complete,review CCA/ICA identity.",
    }


def _build_side_row(
    image_side: str,
    anchor_side: dict[str, Any],
    engineering_side: dict[str, Any],
    bifurcation_side: dict[str, Any],
    mpr_asset_check: dict[str, Any] | None = None,
) -> dict[str, Any]:
    boundary = anchor_side.get("candidate_boundary_check") or {}
    transition = anchor_side.get("native_label_transition") or {}
    cca_hu = anchor_side.get("candidate_cca_cta_hu_support") or {}
    ica_hu = anchor_side.get("candidate_ica_cta_hu_support") or {}
    checks = {
        "coordinate_transform": {
            "status": "SUPPORTING_ONLY",
            "source": "label_coordinate_transform_diagnostic_v1.json",
            "meaning": "reviewcoordinatesreview,confirmreviewidentity.",
        },
        "native_label_chain": {
            "status": transition.get("status", "NOT_EVALUABLE"),
            "gap_slices": transition.get("gap_slices"),
            "gap_mm": transition.get("gap_mm"),
            "source": "cca_ica_label_anchor_validation_v1.json",
        },
        "candidate_cca_boundary": {
            "status": boundary.get("status", "NOT_EVALUABLE"),
            "overshoot_slices": boundary.get("candidate_cca_overshoot_slices"),
            "source": "cca_ica_label_anchor_validation_v1.json",
        },
        "cta_hu_continuity": {
            "status": "PASS" if _rate_ok(cca_hu.get("support_rate")) and _rate_ok(ica_hu.get("support_rate")) else "NOT_EVALUABLE",
            "cca_support_rate": cca_hu.get("support_rate"),
            "ica_support_rate": ica_hu.get("support_rate"),
            "source": "cca_ica_label_anchor_validation_v1.json",
        },
        "candidate_join": {
            "status": bifurcation_side.get("ccaIcaJoin", "NOT_EVALUABLE"),
            "endpoint_distance_px": bifurcation_side.get("ccaToIcaEndpointDistancePx"),
            "source": "bifurcation_route_comparison.json",
        },
        "independent_component_audit": {
            "status": engineering_side.get("hard_gate_status", "NOT_EVALUABLE"),
            "source": "cca_ica_engineering_candidate_validation_v1.json",
        },
        "mpr_asset_audit": mpr_asset_check or {
            "status": "NOT_EVALUABLE",
            "source": "cca_ica_mpr_review_v1/review_manifest.json",
        },
        "manual_mpr_review": {
            "status": "PENDING",
            "source": "cca_ica_mpr_review_v1/review_manifest.json",
            "required": True,
        },
    }
    automatic_status = "PASS" if all(
        item.get("status") in {"PASS", "SUPPORTING_ONLY"}
        for key, item in checks.items()
        if key != "manual_mpr_review"
    ) else "BLOCKED"
    return {
        "image_side": image_side,
        "checks": checks,
        "automatic_engineering_status": automatic_status,
        "identity": "NOT_CONFIRMED",
        "formal_stenosis_allowed": False,
    }


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    review_dir = result_dir / "05_review"
    preexpert = _read_json(review_dir / "cca_ica_preexpert_validation_report_v1.json")
    anchor = _read_json(review_dir / "cca_ica_label_anchor_validation_v1.json")
    engineering = preexpert.get("engineering_candidate_validation") or {}
    engineering_sides = engineering.get("sides") or {}
    bifurcation = _read_json(review_dir / "bifurcation_route_comparison.json")
    bifurcation_sides = {
        f"image_{str(row.get('side'))}": row
        for row in ((bifurcation.get("routes") or {}).get("route1_centerline") or {}).get("sides", [])
        if isinstance(row, dict)
    }
    mpr_manifest = _read_json(review_dir / "cca_ica_mpr_review_v1" / "review_manifest.json")
    mpr_nodes = {
        f"image_{str(node.get('side'))}": node
        for node in (mpr_manifest.get("nodes") or [])
        if isinstance(node, dict)
    }
    mpr_asset_dir = review_dir / "cca_ica_mpr_review_v1"
    asset_integrity = mpr_manifest.get("asset_integrity") if isinstance(mpr_manifest.get("asset_integrity"), dict) else None
    rows = []
    for image_side in ("image_left", "image_right"):
        rows.append(
            _build_side_row(
                image_side,
                _anchor_side(anchor, image_side),
                engineering_sides.get(image_side, {}),
                bifurcation_sides.get(image_side, {}),
                _mpr_asset_check(mpr_nodes.get(image_side), review_dir=mpr_asset_dir, asset_integrity=asset_integrity),
            )
        )
    payload = {
        "version": VERSION,
        "status": "BLOCKED" if any(row["automatic_engineering_status"] == "BLOCKED" for row in rows) else "SUPPORTING_ONLY",
        "case_id": result_dir.name,
        "purpose": "hasreview,reviewslicesreview,formanual/MPR review;review.",
        "source_artifacts": {
            "preexpert_report": "05_review/cca_ica_preexpert_validation_report_v1.json",
            "label_anchor": "05_review/cca_ica_label_anchor_validation_v1.json",
            "engineering_validation": "05_review/cca_ica_engineering_candidate_validation_v1.json",
            "bifurcation_crosscheck": "05_review/bifurcation_route_comparison.json",
            "mpr_manifest": "05_review/cca_ica_mpr_review_v1/review_manifest.json",
        },
        "side_matrix": rows,
        "global_gates": {
            "automatic_identity": "NOT_CONFIRMED",
            "manual_mpr_review": "PENDING",
            "formal_stenosis_allowed": False,
            "required_human_action": "review CCA origin,CCA-to-ICA bifurcation,ICA cranial continuityandreviewlumen boundary,reviewreviewreview.",
        },
        "limitations": [
            "labelcannotreviewbifurcation point.",
            "CTA/HU continuityreviewimagereview,cannotreview CCA/ICA identity.",
            "hasmanualorreviewreviewreview,must notoutputmedical confirmationorformal stenosis percentage.",
        ],
    }
    output = (output or review_dir / "cca_ica_review_matrix_v1.json").resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
