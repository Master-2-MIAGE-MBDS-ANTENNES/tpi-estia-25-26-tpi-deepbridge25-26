"""Validate a structured manual anatomy review without promoting candidates."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


DEFAULT_SCHEMA = Path(__file__).resolve().parents[1] / "carotid-stenosis" / "config" / "manual_anatomy_review.schema.json"
PENDING_VALUES = {"", "UNVERIFIED", "PENDING_MANUAL_REVIEW"}
REQUIRED_CONFIRMED_EVIDENCE_KIND = "cca_ica_mpr_review_manifest"
REQUIRED_MPR_ASSET_FILES = (
    "left_origin_mpr.png",
    "left_bifurcation_mpr.png",
    "left_upstream_coverage_mpr.png",
    "right_origin_mpr.png",
    "right_bifurcation_mpr.png",
    "right_upstream_coverage_mpr.png",
)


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
    if "reviewed_at" in review and (not isinstance(review.get("reviewed_at"), str) or not review.get("reviewed_at", "").strip()):
        errors.append("invalid:reviewed_at")
    for field in (
        "confirmed_carotid_anatomy",
        "confirmed_cca_ica_labels",
        "validated_lumen_boundary",
        "validated_normal_reference_segment",
    ):
        if not isinstance(review.get(field), bool):
            errors.append(f"invalid:{field}")
    if "confirmed_cca_ica_eca_labels" in review and not isinstance(review.get("confirmed_cca_ica_eca_labels"), bool):
        errors.append("invalid:confirmed_cca_ica_eca_labels")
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
    selected_tracks = review.get("selected_tracks")
    if not isinstance(selected_tracks, dict):
        errors.append("invalid:selected_tracks")
    else:
        for side in ("image_left", "image_right"):
            side_selection = selected_tracks.get(side)
            if not isinstance(side_selection, dict):
                errors.append(f"invalid:selected_tracks.{side}")
                continue
            for vessel in ("CCA", "ICA"):
                value = side_selection.get(vessel)
                if not isinstance(value, str) or not value.strip():
                    errors.append(f"invalid:selected_tracks.{side}.{vessel}")
    review_details = review.get("review_details")
    required_review_items = (
        "cca_upstream_origin",
        "cca_ica_bifurcation",
        "ica_cranial_continuity",
        "lumen_boundary",
    )
    if not isinstance(review_details, dict):
        errors.append("invalid:review_details")
    else:
        for side in ("image_left", "image_right"):
            side_review = review_details.get(side)
            if not isinstance(side_review, dict):
                errors.append(f"invalid:review_details.{side}")
                continue
            for item in required_review_items:
                if side_review.get(item) not in {"PASS", "FAIL", "UNABLE"}:
                    errors.append(f"invalid:review_details.{side}.{item}")
            if "notes" in side_review and not isinstance(side_review.get("notes"), str):
                errors.append(f"invalid:review_details.{side}.notes")
    evidence_refs = review.get("evidence_refs")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        errors.append("invalid:evidence_refs")
    else:
        for index, item in enumerate(evidence_refs):
            if not isinstance(item, dict) or not isinstance(item.get("kind"), str) or not item.get("kind") or not isinstance(item.get("path"), str) or not item.get("path"):
                errors.append(f"invalid:evidence_refs[{index}]")
    return errors


def _confirmed_identity_errors(review: dict[str, Any], result_dir: Path) -> list[str]:
    """Require concrete, case-local evidence before a review can be positive."""

    if review.get("review_status") != "CONFIRMED":
        return []

    errors: list[str] = []
    reviewed_at = review.get("reviewed_at")
    if not isinstance(reviewed_at, str) or not reviewed_at.strip() or reviewed_at in PENDING_VALUES:
        errors.append("confirmed_review_missing_reviewed_at")
    manifest_path = result_dir / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json"
    manifest = _read_json(manifest_path) if manifest_path.is_file() else {}
    manifest_files = ((manifest.get("asset_integrity") or {}).get("files") or {})
    reviewed_hashes = review.get("reviewed_asset_hashes") if isinstance(review.get("reviewed_asset_hashes"), dict) else {}
    if not manifest_files:
        errors.append("confirmed_review_missing_mpr_asset_integrity")
    for name in REQUIRED_MPR_ASSET_FILES:
        expected = manifest_files.get(name) if isinstance(manifest_files, dict) else None
        expected_hash = expected.get("sha256") if isinstance(expected, dict) else None
        supplied_hash = reviewed_hashes.get(name)
        if not isinstance(expected_hash, str) or len(expected_hash) != 64:
            errors.append(f"confirmed_review_missing_manifest_hash:{name}")
            continue
        if not isinstance(supplied_hash, str) or len(supplied_hash) != 64:
            errors.append(f"confirmed_review_missing_reviewed_hash:{name}")
            continue
        if supplied_hash.lower() != expected_hash.lower():
            errors.append(f"confirmed_review_asset_hash_mismatch:{name}")
        asset_path = manifest_path.parent / name
        if not asset_path.is_file():
            errors.append(f"confirmed_review_missing_mpr_asset:{name}")
        else:
            current_hash = hashlib.sha256(asset_path.read_bytes()).hexdigest()
            if current_hash != expected_hash.lower():
                errors.append(f"confirmed_review_current_asset_hash_mismatch:{name}")
    labels = review.get("anatomy_labels") if isinstance(review.get("anatomy_labels"), dict) else {}
    selected = review.get("selected_tracks") if isinstance(review.get("selected_tracks"), dict) else {}
    graph_path = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    graph = _read_json(graph_path) if graph_path.is_file() else {}
    track_index = {
        str(track.get("id")): track
        for track in graph.get("tracks", [])
        if isinstance(track, dict) and isinstance(track.get("id"), str)
    }

    for side in ("image_left", "image_right"):
        branch_labels = labels.get(side) if isinstance(labels.get(side), dict) else {}
        selections = selected.get(side) if isinstance(selected.get(side), dict) else {}
        for segment in ("CCA", "ICA"):
            if str(branch_labels.get(segment, "")).strip() in PENDING_VALUES:
                errors.append(f"confirmed_review_requires_label:{side}.{segment}")
            track_id = str(selections.get(segment, "")).strip()
            if track_id in PENDING_VALUES:
                errors.append(f"confirmed_review_requires_track:{side}.{segment}")
                continue
            track = track_index.get(track_id)
            if track is None:
                errors.append(f"confirmed_review_track_not_found:{side}.{segment}:{track_id}")
            elif track.get("side") != side or track.get("segment") != segment or track.get("role") != "target":
                errors.append(f"confirmed_review_track_mismatch:{side}.{segment}:{track_id}")

    review_details = review.get("review_details") if isinstance(review.get("review_details"), dict) else {}
    required_review_items = (
        "cca_upstream_origin",
        "cca_ica_bifurcation",
        "ica_cranial_continuity",
        "lumen_boundary",
    )
    for side in ("image_left", "image_right"):
        side_review = review_details.get(side) if isinstance(review_details.get(side), dict) else {}
        for item in required_review_items:
            if side_review.get(item) != "PASS":
                errors.append(f"confirmed_review_requires_side_evidence:{side}.{item}")

    evidence_kinds = {
        str(item.get("kind"))
        for item in review.get("evidence_refs", [])
        if isinstance(item, dict) and isinstance(item.get("kind"), str)
    }
    if REQUIRED_CONFIRMED_EVIDENCE_KIND not in evidence_kinds:
        errors.append(f"confirmed_review_missing_evidence:{REQUIRED_CONFIRMED_EVIDENCE_KIND}")
    return errors


def run(result_dir: Path, review_file: Path, output_file: Path | None = None, schema_path: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    review_file = review_file.resolve()
    output_file = (output_file or result_dir / "05_review" / "manual_anatomy_review.validation.json").resolve()
    schema = _read_json((schema_path or DEFAULT_SCHEMA).resolve())
    result = _read_json(result_dir / "result.json")
    candidate_tree = _read_json(result_dir / "03_graph" / "candidate_tree.json")
    reviewed_tree_path = result_dir / "03_graph" / "reviewed_tree_candidate.json"
    tree = _read_json(reviewed_tree_path) if reviewed_tree_path.exists() else candidate_tree
    review = _read_json(review_file)
    errors = _schema_errors(review, schema)
    errors.extend(_confirmed_identity_errors(review, result_dir))
    source = result.get("source", {})
    if review.get("case_id") != source.get("case_id"):
        errors.append("source_mismatch:case_id")
    if review.get("series_uid") != source.get("series_uid"):
        errors.append("source_mismatch:series_uid")
    if reviewed_tree_path.exists():
        tree_source = tree.get("source_binding")
        if not isinstance(tree_source, dict):
            errors.append("invalid:reviewed_tree_source_binding")
        else:
            if tree_source.get("case_id") != source.get("case_id"):
                errors.append("source_mismatch:reviewed_tree_case_id")
            if tree_source.get("series_uid") != source.get("series_uid"):
                errors.append("source_mismatch:reviewed_tree_series_uid")
        provenance = tree.get("review_provenance")
        try:
            review_ref = review_file.relative_to(result_dir).as_posix()
        except ValueError:
            review_ref = ""
        if (
            tree.get("version") != "reviewed_tree_candidate_v1"
            or not isinstance(provenance, dict)
            or provenance.get("review_file") != review_ref
            or provenance.get("reviewer_ref") != review.get("reviewer_ref")
            or provenance.get("review_status") != review.get("review_status")
        ):
            errors.append("invalid:reviewed_tree_review_provenance")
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
            "confirmed_cca_ica_labels",
            "validated_lumen_boundary",
            "validated_normal_reference_segment",
        )
    }
    review_confirmed = review.get("review_status") == "CONFIRMED" and all(gates.values())
    tree_ready = (
        tree.get("status") == "PASS"
        and tree.get("graph_type") == "tree_candidate"
        and tree.get("anatomy_gate_status") == "PASS"
        and reviewed_tree_path.exists()
    )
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
            "source": "reviewed_tree_candidate" if reviewed_tree_path.exists() else "automatic_candidate_tree",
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
