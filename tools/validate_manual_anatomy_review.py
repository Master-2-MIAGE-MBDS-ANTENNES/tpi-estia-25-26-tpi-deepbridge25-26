"""Validate a structured manual anatomy review without promoting candidates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


DEFAULT_SCHEMA = Path(__file__).resolve().parents[1] / "rules" / "carotid-stenosis" / "config" / "manual_anatomy_review.schema.json"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _schema_errors(review: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    properties = set(schema.get("properties", {}))
    for field in schema.get("required", []):
        if field not in review:
            errors.append(f"missing:{field}")
    for field in sorted(set(review) - properties):
        errors.append(f"unexpected:{field}")
    if review.get("version") != "manual_anatomy_review_v1":
        errors.append("invalid:version")
    if review.get("review_status") not in {"CONFIRMED", "REJECTED", "INCOMPLETE"}:
        errors.append("invalid:review_status")
    if not isinstance(review.get("reviewer_ref"), str) or not review.get("reviewer_ref", "").strip():
        errors.append("invalid:reviewer_ref")
    for field in (
        "confirmed_carotid_anatomy",
        "confirmed_cca_ica_eca_labels",
        "validated_lumen_boundary",
        "validated_normal_reference_segment",
    ):
        if not isinstance(review.get(field), bool):
            errors.append(f"invalid:{field}")
    sop_uids = review.get("reviewed_sop_uids")
    if not isinstance(sop_uids, list) or not sop_uids or any(not isinstance(value, str) or not value for value in sop_uids):
        errors.append("invalid:reviewed_sop_uids")
    elif len(set(sop_uids)) != len(sop_uids):
        errors.append("invalid:reviewed_sop_uids_not_unique")
    labels = review.get("anatomy_labels")
    if not isinstance(labels, dict):
        errors.append("invalid:anatomy_labels")
    else:
        for side in ("image_left", "image_right"):
            branch = labels.get(side)
            if not isinstance(branch, dict):
                errors.append(f"invalid:anatomy_labels.{side}")
                continue
            for vessel in ("CCA", "ICA", "ECA"):
                if not isinstance(branch.get(vessel), str) or not branch.get(vessel, "").strip() or branch[vessel] == "UNVERIFIED":
                    errors.append(f"invalid:anatomy_labels.{side}.{vessel}")
    evidence_refs = review.get("evidence_refs")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        errors.append("invalid:evidence_refs")
    else:
        for index, item in enumerate(evidence_refs):
            if not isinstance(item, dict) or not isinstance(item.get("kind"), str) or not item.get("kind") or not isinstance(item.get("path"), str) or not item.get("path"):
                errors.append(f"invalid:evidence_refs[{index}]")
    return errors


def run(result_dir: Path, review_file: Path, output_file: Path | None = None, schema_path: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    review_file = review_file.resolve()
    output_file = (output_file or result_dir / "05_review" / "manual_anatomy_review.validation.json").resolve()
    schema = _read_json((schema_path or DEFAULT_SCHEMA).resolve())
    result = _read_json(result_dir / "result.json")
    tree = _read_json(result_dir / "03_graph" / "candidate_tree.json")
    review = _read_json(review_file)
    errors = _schema_errors(review, schema)
    source = result.get("source", {})
    if review.get("case_id") != source.get("case_id"):
        errors.append("source_mismatch:case_id")
    if review.get("series_uid") != source.get("series_uid"):
        errors.append("source_mismatch:series_uid")
    selected_sops = set(source.get("selected_sop_uids", []))
    reviewed_sops = set(review.get("reviewed_sop_uids", [])) if isinstance(review.get("reviewed_sop_uids"), list) else set()
    if selected_sops and not reviewed_sops.issubset(selected_sops):
        errors.append("source_mismatch:reviewed_sop_uids")
    for item in review.get("evidence_refs", []) if isinstance(review.get("evidence_refs"), list) else []:
        path_value = item.get("path") if isinstance(item, dict) else None
        if not isinstance(path_value, str):
            continue
        evidence_path = Path(path_value)
        if evidence_path.is_absolute() or evidence_path.drive:
            errors.append(f"invalid:absolute_evidence_ref:{path_value}")
            continue
        resolved_evidence_path = (result_dir / evidence_path).resolve()
        try:
            resolved_evidence_path.relative_to(result_dir)
        except ValueError:
            errors.append(f"invalid:evidence_ref_outside_result_dir:{path_value}")
            continue
        if not resolved_evidence_path.is_file():
            errors.append(f"missing:evidence_ref:{path_value}")

    gates = {
        field: review.get(field) is True
        for field in (
            "confirmed_carotid_anatomy",
            "confirmed_cca_ica_eca_labels",
            "validated_lumen_boundary",
            "validated_normal_reference_segment",
        )
    }
    review_confirmed = review.get("review_status") == "CONFIRMED" and all(gates.values())
    tree_ready = tree.get("status") == "PASS" and tree.get("graph_type") == "tree_candidate"
    eligible = not errors and review_confirmed and tree_ready
    warnings: list[str] = []
    if not review_confirmed:
        warnings.append("Manual review is not a complete positive anatomy confirmation.")
    if not tree_ready:
        warnings.append("The automatic candidate graph is not a single tree_candidate; formal promotion remains blocked.")
    payload = {
        "version": "manual_anatomy_review_validation_v1",
        "status": "PASS" if eligible else ("FAIL" if errors else "BLOCKED"),
        "formal_gate_eligible": eligible,
        "source_binding": {
            "case_id": source.get("case_id"),
            "series_uid": source.get("series_uid"),
            "reviewed_sop_count": len(reviewed_sops),
        },
        "review_status": review.get("review_status"),
        "required_gate_values": gates,
        "candidate_graph": {
            "status": tree.get("status"),
            "graph_type": tree.get("graph_type"),
            "anatomy_gate_status": tree.get("anatomy_gate_status"),
        },
        "errors": errors,
        "warnings": warnings,
    }
    _write_json(output_file, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if payload["status"] == "FAIL":
        raise SystemExit(1)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--review-file", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    args = parser.parse_args()
    run(args.result_dir, args.review_file, args.output, args.schema)


if __name__ == "__main__":
    main()
