"""Build a source-bound manual anatomy review template for one case."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _mpr_asset_hashes(result_dir: Path) -> dict[str, str]:
    manifest_path = result_dir / "05_review" / "cca_ica_mpr_review_v1" / "review_manifest.json"
    manifest = _read_json(manifest_path) if manifest_path.is_file() else {}
    files = ((manifest.get("asset_integrity") or {}).get("files") or {})
    return {
        str(name): str(item.get("sha256"))
        for name, item in files.items()
        if isinstance(name, str) and isinstance(item, dict) and isinstance(item.get("sha256"), str)
    }


def build(result_dir: Path, output_file: Path | None = None) -> Path:
    result_dir = result_dir.resolve()
    result = _read_json(result_dir / "result.json")
    source = result.get("source") or {}
    case_id = str(source.get("case_id") or "").strip()
    series_uid = str(source.get("series_uid") or "").strip()
    sop_uids = [str(value) for value in source.get("selected_sop_uids", []) if str(value).strip()]
    if not case_id or not series_uid or not sop_uids:
        raise ValueError("result.json lacks case_id, series_uid, or selected_sop_uids")

    output_file = (output_file or result_dir / "05_review" / "manual_anatomy_review.template.json").resolve()
    if output_file.exists():
        raise FileExistsError(f"refusing to overwrite existing template: {output_file}")

    payload = {
        "version": "manual_anatomy_review_v1",
        "case_id": case_id,
        "series_uid": series_uid,
        "review_status": "INCOMPLETE",
        "reviewer_ref": "PENDING_MANUAL_REVIEW",
        "reviewed_at": "PENDING_MANUAL_REVIEW",
        "reviewed_asset_hashes": _mpr_asset_hashes(result_dir),
        "confirmed_carotid_anatomy": False,
        "confirmed_cca_ica_labels": False,
        "confirmed_cca_ica_eca_labels": False,
        "validated_lumen_boundary": False,
        "validated_normal_reference_segment": False,
        "reviewed_sop_uids": sop_uids,
        "anatomy_labels": {
            "image_left": {"CCA": "PENDING_MANUAL_REVIEW", "ICA": "PENDING_MANUAL_REVIEW", "ECA": "PENDING_MANUAL_REVIEW"},
            "image_right": {"CCA": "PENDING_MANUAL_REVIEW", "ICA": "PENDING_MANUAL_REVIEW", "ECA": "PENDING_MANUAL_REVIEW"},
        },
        "selected_tracks": {
            "image_left": {"CCA": "PENDING_MANUAL_REVIEW", "ICA": "PENDING_MANUAL_REVIEW"},
            "image_right": {"CCA": "PENDING_MANUAL_REVIEW", "ICA": "PENDING_MANUAL_REVIEW"},
        },
        "review_details": {
            "image_left": {
                "cca_upstream_origin": "UNABLE",
                "cca_ica_bifurcation": "UNABLE",
                "ica_cranial_continuity": "UNABLE",
                "lumen_boundary": "UNABLE",
                "notes": "",
            },
            "image_right": {
                "cca_upstream_origin": "UNABLE",
                "cca_ica_bifurcation": "UNABLE",
                "ica_cranial_continuity": "UNABLE",
                "lumen_boundary": "UNABLE",
                "notes": "",
            },
        },
        "evidence_refs": [
            {"kind": "3d_candidate_viewer", "path": "05_review/candidate_3d_viewer_v3.html"},
            {"kind": "candidate_measurement", "path": "05_review/candidate_stenosis_measurement.json"},
            {"kind": "geometry_overview", "path": "05_review/candidate_geometry_overview.png"},
            {"kind": "label_identity_audit", "path": "03_graph/label_identity_audit_v1.json"},
            {"kind": "coordinate_transform_diagnostic", "path": "05_review/label_coordinate_transform_diagnostic_v1.json"},
            {"kind": "cca_ica_mpr_review_manifest", "path": "05_review/cca_ica_mpr_review_v1/review_manifest.json"},
            {"kind": "bifurcation_node_evidence", "path": "05_review/bifurcation_node_evidence.json"},
            {"kind": "identity_validation_protocol", "path": "05_review/cca_ica_identity_validation_protocol_v1.md"},
        ],
        "notes": (
            "onlymanual/reviewreview.Please reviewreviewimagereviewEnter reviewer_ref,CCA/ICA/ECA candidate,"
            "lumen boundaryandnormal reference segment;ECA onlyreviewToolsreview,incompletereviewmust notCandidate reviewstenosis percentage."
        ),
    }
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    path = build(args.result_dir, args.output)
    print(path)


if __name__ == "__main__":
    main()
