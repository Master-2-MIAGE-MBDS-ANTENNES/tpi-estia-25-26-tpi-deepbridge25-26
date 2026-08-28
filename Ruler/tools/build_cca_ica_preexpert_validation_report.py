"""Build a case-local, non-diagnostic CCA/ICA pre-expert validation report.

The report consolidates independent engineering evidence before a human or
expert review. It deliberately cannot promote CCA/ICA identity or release a
formal stenosis result.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


VERSION = "cca_ica_preexpert_validation_report_v1"
SUPPORTING_CTA_STATUS = "SUPPORTING_CTA_CONTINUITY"
ENGINEERING_VALIDATION_VERSION = "cca_ica_engineering_candidate_validation_v1"
BIFURCATION_CROSSCHECK_VERSION = "cca_ica_bifurcation_crosscheck_v1"
ENGINEERING_THRESHOLDS = {
    "max_endpoint_distance_mm": 5.0,
    "min_label_track_support_rate": 0.6,
    "min_cta_hu_support_rate": 0.8,
    "max_cca_ica_junction_distance_mm": 5.0,
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _side_value(payload: Any, side: str, key: str, default: Any = None) -> Any:
    if not isinstance(payload, dict):
        return default
    side_payload = payload.get(side)
    if not isinstance(side_payload, dict):
        return default
    return side_payload.get(key, default)


def _build_layer_summary(
    *,
    source: dict[str, Any],
    audit: dict[str, Any],
    evaluation: dict[str, Any],
    manual_validation: dict[str, Any],
    coordinate_diagnostic: dict[str, Any],
    engineering_candidate_validation: dict[str, Any],
    bifurcation_crosscheck: dict[str, Any],
    label_origin_chain: dict[str, Any],
) -> list[dict[str, Any]]:
    source_count = len(source.get("selected_sop_uids", [])) if isinstance(source.get("selected_sop_uids"), list) else 0
    layer_statuses = evaluation.get("gates") if isinstance(evaluation.get("gates"), dict) else {}
    cta_status = audit.get("cta_continuity", {}).get("status") if isinstance(audit.get("cta_continuity"), dict) else None
    origin_status = audit.get("origin_continuity", {}).get("status") if isinstance(audit.get("origin_continuity"), dict) else None
    audit_status = audit.get("status")
    body_continuity = layer_statuses.get("bodyContinuity", {})
    candidate_body_continuity = layer_statuses.get("candidateBodyContinuity", {})
    topology_status = (
        "PASS"
        if isinstance(body_continuity, dict)
        and isinstance(candidate_body_continuity, dict)
        and body_continuity.get("passed")
        and candidate_body_continuity.get("passed")
        else "SUPPORTING_ONLY"
        if isinstance(candidate_body_continuity, dict) and candidate_body_continuity.get("passed")
        else "NOT_EVALUABLE"
    )
    return [
        {
            "id": "source_ct",
            "name": "case CT sourcereview",
            "status": "PASS" if source_count > 0 else "NOT_EVALUABLE",
            "detail": {"selected_sop_count": source_count, "case_id": source.get("case_id"), "series_uid": source.get("series_uid")},
        },
        {
            "id": "label_space_relation",
            "name": "TotalSegmentator label review",
            "status": audit_status or "NOT_EVALUABLE",
            "detail": {
                "best_score": audit.get("best_score"),
                "assignment_margin": audit.get("assignment_margin"),
                "medical_identity_confirmed": False,
            },
        },
        {
            "id": "coordinate_transform_diagnostic",
            "name": "coordinatesreview",
            "status": coordinate_diagnostic.get("status", "NOT_EVALUABLE"),
            "detail": {
                "best_score": coordinate_diagnostic.get("best_score"),
                "assignment_margin": coordinate_diagnostic.get("assignment_margin"),
                "selected_engineering_transform": coordinate_diagnostic.get("selected_engineering_transform"),
                "selected_engineering_assignment": coordinate_diagnostic.get("selected_engineering_assignment"),
                "selection_is_medical_confirmation": False,
            },
        },
        {
            "id": "cta_hu_continuity",
            "name": "CTA/HU lumencontinuity",
            "status": cta_status or "NOT_EVALUABLE",
            "detail": {
                "source": "same_case_cta_volume",
                "medical_identity_confirmed": False,
            },
        },
        {
            "id": "origin_chain",
            "name": "CCA upstreamoriginreview",
            "status": origin_status or "NOT_EVALUABLE",
            "detail": {
                "label_chain_hypothesis": audit.get("label_chain_hypothesis"),
                "requires_source_mpr_review": True,
                "medical_identity_confirmed": False,
            },
        },
        {
            "id": "native_label_origin_chain",
            "name": "labelupstreamoriginreview",
            "status": label_origin_chain.get("status", "NOT_EVALUABLE"),
            "detail": label_origin_chain,
        },
        {
            "id": "topology_and_geometry",
            "name": "bifurcationwithreview",
            "status": topology_status,
            "detail": {
                "body_continuity": layer_statuses.get("bodyContinuity", {}),
                "candidate_body_continuity": layer_statuses.get("candidateBodyContinuity", {}),
                "medical_identity_confirmed": False,
            },
        },
        {
            "id": "manual_gate",
            "name": "manual/reviewreviewgate",
            "status": manual_validation.get("status", "BLOCKED"),
            "detail": {
                "formal_gate_eligible": bool(manual_validation.get("formal_gate_eligible")),
                "review_status": manual_validation.get("review_status"),
                "required_gate_values": manual_validation.get("required_gate_values", {}),
            },
        },
        {
            "id": "engineering_candidate_identity",
            "name": "Candidate review verification",
            "status": engineering_candidate_validation.get("status", "NOT_EVALUABLE"),
            "detail": {
                "method": engineering_candidate_validation.get("method"),
                "sides": engineering_candidate_validation.get("sides", {}),
                "medical_identity_confirmed": False,
            },
        },
        {
            "id": "independent_component_audit",
            "name": "independentcandidatecomponentaudit",
            "status": (engineering_candidate_validation.get("independent_component_audit") or {}).get(
                "status", "NOT_EVALUABLE"
            ),
            "detail": engineering_candidate_validation.get("independent_component_audit", {}),
        },
        {
            "id": "bifurcation_crosscheck",
            "name": "CCA->ICA localbifurcationreviewverification",
            "status": bifurcation_crosscheck.get("status", "NOT_EVALUABLE"),
            "detail": bifurcation_crosscheck,
        },
    ]


def _build_side_summary(audit: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cta = audit.get("cta_continuity", {}).get("sides", {}) if isinstance(audit.get("cta_continuity"), dict) else {}
    origin = audit.get("origin_continuity", {}).get("sides", {}) if isinstance(audit.get("origin_continuity"), dict) else {}
    summary: dict[str, dict[str, Any]] = {}
    for side in ("image_left", "image_right"):
        cta_side = cta.get(side) if isinstance(cta, dict) else {}
        origin_side = origin.get(side) if isinstance(origin, dict) else {}
        cca = cta_side.get("cca", {}) if isinstance(cta_side, dict) else {}
        ica = cta_side.get("ica", {}) if isinstance(cta_side, dict) else {}
        junction = cta_side.get("junction", {}) if isinstance(cta_side, dict) else {}
        chain = origin_side.get("label_chain", {}) if isinstance(origin_side, dict) else {}
        summary[side] = {
            "cta_hu_status": cta_side.get("status") if isinstance(cta_side, dict) else None,
            "cca_support_rate": cca.get("support_rate") if isinstance(cca, dict) else None,
            "ica_support_rate": ica.get("support_rate") if isinstance(ica, dict) else None,
            "cca_ica_endpoint_distance_mm": junction.get("endpoint_distance_mm") if isinstance(junction, dict) else None,
            "origin_status": origin_side.get("status") if isinstance(origin_side, dict) else None,
            "label_chain_status": chain.get("status") if isinstance(chain, dict) else None,
            "label_chain_gap_slices": chain.get("candidate_to_cca_label_gap_slices") if isinstance(chain, dict) else None,
            "medical_identity_confirmed": False,
        }
    return summary


def _best_label_assignment(label_baseline: dict[str, Any]) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Return the selected engineering mapping and its comparison rows."""
    comparison = label_baseline.get("candidate_comparison")
    if not isinstance(comparison, dict):
        return {}, []
    assignment = comparison.get("best_engineering_assignment")
    if not isinstance(assignment, dict):
        return {}, []
    for candidate in comparison.get("assignments", []):
        if not isinstance(candidate, dict):
            continue
        if candidate.get("assignment") == assignment and isinstance(candidate.get("rows"), list):
            return assignment, [row for row in candidate["rows"] if isinstance(row, dict)]
    return assignment, []


def _find_row(rows: list[dict[str, Any]], side: str, segment: str) -> dict[str, Any]:
    for row in rows:
        if row.get("candidate_side") == side and row.get("segment") == segment:
            return row
    return {}


def _numeric(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _check_threshold(value: Any, threshold: float, *, minimum: bool = False) -> dict[str, Any]:
    numeric = _numeric(value)
    if numeric is None:
        return {"status": "NOT_EVALUABLE", "value": None, "threshold": threshold}
    passed = numeric >= threshold if minimum else numeric <= threshold
    return {"status": "PASS" if passed else "FAIL", "value": numeric, "threshold": threshold}


def _build_engineering_candidate_validation(
    *,
    label_baseline: dict[str, Any],
    audit: dict[str, Any],
    candidate_identity_audit: dict[str, Any],
    label_origin_chain: dict[str, Any],
) -> dict[str, Any]:
    """Score engineering support without asserting medical anatomy.

    This is intentionally a rule gate, not a probability or a diagnosis. A side
    can only be fully supported when both label and CTA evidence pass. Missing
    CCA label support therefore remains visible instead of being repaired by an
    inferred line or by the graph endpoint join.
    """
    assignment, rows = _best_label_assignment(label_baseline)
    cta_sides = audit.get("cta_continuity", {}).get("sides", {}) if isinstance(audit.get("cta_continuity"), dict) else {}
    side_results: dict[str, dict[str, Any]] = {}
    for side in ("image_left", "image_right"):
        cca_row = _find_row(rows, side, "CCA")
        ica_row = _find_row(rows, side, "ICA")
        cta_side = cta_sides.get(side, {}) if isinstance(cta_sides, dict) else {}
        cca_cta = cta_side.get("cca", {}) if isinstance(cta_side, dict) else {}
        ica_cta = cta_side.get("ica", {}) if isinstance(cta_side, dict) else {}
        junction = cta_side.get("junction", {}) if isinstance(cta_side, dict) else {}
        origin_side = (label_origin_chain.get("sides", {}) or {}).get(side, {})
        origin_anchor = (origin_side.get("candidate_anchor_alignment", {}) or {}).get("candidate_to_native_cca", {})
        checks = {
            "engineering_side_mapping": {
                "status": "PASS" if assignment.get(side) in {"left", "right"} else "NOT_EVALUABLE",
                "candidate_side": side,
                "anatomical_side_hypothesis": assignment.get(side),
            },
            "cca_label_track_support": _check_threshold(
                ((cca_row.get("track_label_support") or {}).get("support_rate")),
                ENGINEERING_THRESHOLDS["min_label_track_support_rate"],
                minimum=True,
            ),
            "ica_label_track_support": _check_threshold(
                ((ica_row.get("track_label_support") or {}).get("support_rate")),
                ENGINEERING_THRESHOLDS["min_label_track_support_rate"],
                minimum=True,
            ),
            "cca_endpoint_to_label": _check_threshold(
                cca_row.get("max_endpoint_distance_mm"),
                ENGINEERING_THRESHOLDS["max_endpoint_distance_mm"],
            ),
            "cca_label_origin_anchor": _check_threshold(
                origin_anchor.get("distance_mm"),
                ENGINEERING_THRESHOLDS["max_endpoint_distance_mm"],
            ),
            "ica_endpoint_to_label": _check_threshold(
                ica_row.get("max_endpoint_distance_mm"),
                ENGINEERING_THRESHOLDS["max_endpoint_distance_mm"],
            ),
            "cca_cta_hu_support": _check_threshold(
                cca_cta.get("support_rate"),
                ENGINEERING_THRESHOLDS["min_cta_hu_support_rate"],
                minimum=True,
            ),
            "ica_cta_hu_support": _check_threshold(
                ica_cta.get("support_rate"),
                ENGINEERING_THRESHOLDS["min_cta_hu_support_rate"],
                minimum=True,
            ),
            "cca_ica_candidate_join": _check_threshold(
                junction.get("endpoint_distance_mm"),
                ENGINEERING_THRESHOLDS["max_cca_ica_junction_distance_mm"],
            ),
        }
        passed = [check for check in checks.values() if check.get("status") == "PASS"]
        failed = [name for name, check in checks.items() if check.get("status") == "FAIL"]
        missing = [name for name, check in checks.items() if check.get("status") == "NOT_EVALUABLE"]
        hard_check_names = [name for name in checks if name != "cca_label_track_support"]
        hard_failed = [name for name in hard_check_names if checks[name].get("status") == "FAIL"]
        hard_missing = [name for name in hard_check_names if checks[name].get("status") == "NOT_EVALUABLE"]
        hard_gate_status = (
            "ENGINEERING_SUPPORT"
            if not hard_failed and not hard_missing
            else "PARTIAL_SUPPORT"
            if any(checks[name].get("status") == "PASS" for name in hard_check_names)
            else "NOT_EVALUABLE"
        )
        if len(passed) == len(checks):
            status = "ENGINEERING_SUPPORT"
        elif passed and not missing:
            status = "PARTIAL_SUPPORT"
        else:
            status = "NOT_EVALUABLE"
        side_results[side] = {
            "status": status,
            "passed_check_count": len(passed),
            "check_count": len(checks),
            "checks": checks,
            "failed_checks": failed,
            "missing_checks": missing,
            "hard_gate_status": hard_gate_status,
            "hard_gate_failed_checks": hard_failed,
            "hard_gate_missing_checks": hard_missing,
            "label_coverage_status": checks["cca_label_track_support"].get("status", "NOT_EVALUABLE"),
            "label_coverage_note": "CCA labelcandidateupper segmentreview;coveragecannotorreview/CTA review.",
            "medical_identity_confirmed": False,
        }
    engineering_evidence = candidate_identity_audit.get("engineering_evidence")
    if isinstance(engineering_evidence, dict):
        evidence_score = _numeric(engineering_evidence.get("score"))
        evidence_maximum = _numeric(engineering_evidence.get("maximum"))
        evidence_threshold = _numeric(engineering_evidence.get("threshold_for_candidate_identity_review"))
        independent_audit_status = (
            "PASS"
            if evidence_score is not None and evidence_threshold is not None and evidence_score >= evidence_threshold
            else "PARTIAL_SUPPORT"
            if evidence_score is not None and evidence_score > 0
            else "NOT_EVALUABLE"
        )
        independent_component_audit = {
            "status": independent_audit_status,
            "score": evidence_score,
            "maximum": evidence_maximum,
            "threshold": evidence_threshold,
            "evidence": engineering_evidence.get("evidence", {}),
            "medical_identity_confirmed": False,
        }
    else:
        independent_component_audit = {
            "status": "NOT_EVALUABLE",
            "score": None,
            "maximum": None,
            "threshold": None,
            "evidence": {},
            "medical_identity_confirmed": False,
        }
    statuses = [item["status"] for item in side_results.values()]
    independent_status = independent_component_audit["status"]
    if statuses == ["ENGINEERING_SUPPORT", "ENGINEERING_SUPPORT"] and independent_status == "PASS":
        overall_status = "ENGINEERING_SUPPORT"
    elif (
        any(status in {"ENGINEERING_SUPPORT", "PARTIAL_SUPPORT"} for status in statuses)
        or independent_status == "PARTIAL_SUPPORT"
    ):
        overall_status = "PARTIAL_SUPPORT"
    else:
        overall_status = "NOT_EVALUABLE"
    return {
        "version": ENGINEERING_VALIDATION_VERSION,
        "status": overall_status,
        "medical_identity_confirmed": False,
        "formal_stenosis_allowed": False,
        "method": "independentengineering rules:review + review CCA start-point anchoring + label reviewcoverage + pointslabeldistance + CTA/HU review + CCA->ICA candidatejoindistance",
        "interpretation": "ENGINEERING_SUPPORT onlycandidatewithcurrent casedatareview;review CCA/ICA confirm.",
        "thresholds": ENGINEERING_THRESHOLDS,
        "selected_engineering_assignment": assignment,
        "independent_component_audit": independent_component_audit,
        "sides": side_results,
    }


def _build_bifurcation_crosscheck(route_comparison: dict[str, Any]) -> dict[str, Any]:
    """Cross-check two independent candidate paths without naming the branches."""

    routes = route_comparison.get("routes") if isinstance(route_comparison, dict) else None
    route1 = routes.get("route1_centerline") if isinstance(routes, dict) else None
    route2 = routes.get("route2_label_hu_geometry") if isinstance(routes, dict) else None
    route1_sides = {
        item.get("side"): item
        for item in (route1.get("sides", []) if isinstance(route1, dict) else [])
        if isinstance(item, dict) and item.get("side")
    }
    route2_sides = {
        item.get("side"): item
        for item in (route2.get("sides", []) if isinstance(route2, dict) else [])
        if isinstance(item, dict) and item.get("side")
    }
    sides: dict[str, dict[str, Any]] = {}
    for side in ("left", "right"):
        centerline = route1_sides.get(side, {})
        label_hu = route2_sides.get(side, {})
        tracks_at_fork = centerline.get("tracksAtFork", [])
        split = label_hu.get("splitEvidence", {}) if isinstance(label_hu, dict) else {}
        branch_counts = split.get("branchVoxelCounts", []) if isinstance(split, dict) else []
        centerline_join = (
            centerline.get("ccaIcaJoin") == "PASS"
            and "{}_cca_candidate".format(side) in tracks_at_fork
            and "{}_ica_candidate".format(side) in tracks_at_fork
        )
        paired_hu_branches = (
            len(branch_counts) == 2
            and all(_numeric(value) is not None and _numeric(value) > 0 for value in branch_counts)
            and "paired upper branch candidates" in str(split.get("classification", ""))
        )
        if centerline_join and paired_hu_branches:
            status = "SUPPORTING_ONLY"
        elif centerline_join or paired_hu_branches:
            status = "PARTIAL_SUPPORT"
        else:
            status = "NOT_EVALUABLE"
        sides[side] = {
            "status": status,
            "centerline_join": {
                "status": "PASS" if centerline_join else "NOT_EVALUABLE",
                "fork_series_index": centerline.get("forkSeriesIndex"),
                "tracks_at_fork": tracks_at_fork,
            },
            "label_hu_two_branch_search": {
                "status": "PASS" if paired_hu_branches else "NOT_EVALUABLE",
                "classification": split.get("classification"),
                "branch_voxel_counts": branch_counts,
            },
            "branch_identity_confirmed": False,
        }
    if not sides:
        overall = "NOT_EVALUABLE"
    elif all(item["status"] == "SUPPORTING_ONLY" for item in sides.values()):
        overall = "SUPPORTING_ONLY"
    elif any(item["status"] in {"SUPPORTING_ONLY", "PARTIAL_SUPPORT"} for item in sides.values()):
        overall = "PARTIAL_SUPPORT"
    else:
        overall = "NOT_EVALUABLE"
    return {
        "version": BIFURCATION_CROSSCHECK_VERSION,
        "status": overall,
        "method": "Centerlinesjoin + independentlabel/HU Candidate review verification",
        "sides": sides,
        "branch_identity_confirmed": False,
        "medical_identity_confirmed": False,
        "limitation": "iscandidate,cannotconfirm ICA/ECA orreviewbifurcation.",
    }


def _build_validation_decision(
    *,
    engineering_candidate_validation: dict[str, Any],
    label_origin_chain: dict[str, Any],
    bifurcation_crosscheck: dict[str, Any],
    manual_validation: dict[str, Any],
) -> dict[str, Any]:
    """Separate automatic compatibility from medical identity confirmation."""
    sides = engineering_candidate_validation.get("sides", {})
    side_decisions: dict[str, dict[str, Any]] = {}
    for side in ("image_left", "image_right"):
        item = sides.get(side, {}) if isinstance(sides, dict) else {}
        checks = item.get("checks", {}) if isinstance(item, dict) else {}
        hard_gate = item.get("hard_gate_status") == "ENGINEERING_SUPPORT"
        label_coverage = item.get("label_coverage_status") == "PASS"
        side_decisions[side] = {
            "engineering_status": "SUPPORTING_ONLY" if hard_gate else "BLOCKED",
            "hard_gate_status": item.get("hard_gate_status", "NOT_EVALUABLE"),
            "label_coverage_status": item.get("label_coverage_status", "NOT_EVALUABLE"),
            "hard_gate_checks": {
                name: checks.get(name, {}).get("status", "NOT_EVALUABLE")
                for name in (
                    "engineering_side_mapping",
                    "cca_endpoint_to_label",
                    "cca_label_origin_anchor",
                    "ica_endpoint_to_label",
                    "cca_cta_hu_support",
                    "ica_cta_hu_support",
                    "cca_ica_candidate_join",
                )
            },
            "label_coverage_is_complete": label_coverage,
            "medical_identity_confirmed": False,
        }

    all_hard_gates = bool(side_decisions) and all(
        item["hard_gate_status"] == "ENGINEERING_SUPPORT" for item in side_decisions.values()
    )
    anchor_passed = label_origin_chain.get("candidate_anchor_alignment_passed") is True
    all_label_coverage = bool(side_decisions) and all(
        item["label_coverage_is_complete"] for item in side_decisions.values()
    )
    independent_status = (
        engineering_candidate_validation.get("independent_component_audit", {}) or {}
    ).get("status", "NOT_EVALUABLE")
    manual_status = manual_validation.get("status", "BLOCKED")
    engineering_status = (
        "BILATERAL_ENGINEERING_SUPPORT_WITH_GAPS"
        if all_hard_gates and anchor_passed
        else "PARTIAL_ENGINEERING_SUPPORT"
        if any(item["engineering_status"] == "SUPPORTING_ONLY" for item in side_decisions.values())
        else "BLOCKED"
    )
    return {
        "version": "cca_ica_automatic_validation_decision_v1",
        "method": "reviewcasesourcereview + coordinatesreview + review CCA start-point anchoring + CTA/HU review + CCA->ICA join + independent component audit + localbifurcationreviewverification",
        "automatic_engineering_status": engineering_status,
        "automatic_engineering_scope": "candidateiswithcasedatareview,Candidate review medical identity",
        "layers": {
            "per_side_hard_gate": "PASS" if all_hard_gates else "PARTIAL_SUPPORT",
            "candidate_anchor_alignment": "PASS" if anchor_passed else "FAIL",
            "label_coverage": "PASS" if all_label_coverage else "INCOMPLETE",
            "independent_component_audit": independent_status,
            "bifurcation_crosscheck": bifurcation_crosscheck.get("status", "NOT_EVALUABLE"),
            "manual_or_expert_identity_review": manual_status,
        },
        "side_decisions": side_decisions,
        "identity_decision": "NOT_CONFIRMED",
        "medical_identity_confirmed": False,
        "formal_stenosis_allowed": False,
        "why_not_confirmed": [
            "review CCA label coveragereview,cannotreviewcoveragereview ICA/CCA identityreview",
            "independent component auditcandidatereviewreview",
            "hasmanual/native CTA MPR confirm",
        ],
        "required_next_review": [
            "reviewreview CCA upstreamorigin MPR",
            "reviewreview CCA-to-ICA bifurcation MPR",
            "review reviewer_ref,Candidate trackandreviewreviewreviewgate",
        ],
        "medical_identity_confirmation": "onlymanual/reviewimagereviewcomplete;review",
    }


def build_report(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    review_dir = result_dir / "05_review"
    result = _read_json(result_dir / "result.json")
    audit = _read_json(result_dir / "03_graph" / "label_identity_audit_v1.json")
    candidate_identity_audit_path = result_dir / "03_graph" / "candidate_identity_audit_v1.json"
    candidate_identity_audit = _read_json(candidate_identity_audit_path) if candidate_identity_audit_path.is_file() else {}
    evaluation = _read_json(review_dir / "evaluation_metrics.json")
    manual_validation_path = review_dir / "manual_anatomy_review.validation.json"
    manual_validation = _read_json(manual_validation_path) if manual_validation_path.is_file() else {}
    coordinate_diagnostic_path = review_dir / "label_coordinate_transform_diagnostic_v1.json"
    coordinate_diagnostic = _read_json(coordinate_diagnostic_path) if coordinate_diagnostic_path.is_file() else {}
    label_baseline_v2_path = review_dir / "label_carotid_baseline_v2.json"
    label_baseline_v1_path = review_dir / "label_cca_baseline_v1.json"
    label_baseline_path = label_baseline_v2_path if label_baseline_v2_path.is_file() else label_baseline_v1_path
    label_baseline = _read_json(label_baseline_path) if label_baseline_path.is_file() else {}
    label_ct_evidence_path = review_dir / "label_carotid_ct_evidence_v1.json"
    label_ct_evidence = _read_json(label_ct_evidence_path) if label_ct_evidence_path.is_file() else {}
    label_guided_v2_path = review_dir / "label_guided_carotid_candidate_v2.json"
    label_guided_v1_path = review_dir / "label_guided_carotid_candidate_v1.json"
    label_guided_candidate_path = label_guided_v2_path if label_guided_v2_path.is_file() else label_guided_v1_path
    label_guided_candidate = _read_json(label_guided_candidate_path) if label_guided_candidate_path.is_file() else {}
    label_anchor_path = review_dir / "cca_ica_label_anchor_validation_v1.json"
    label_anchor_validation = _read_json(label_anchor_path) if label_anchor_path.is_file() else {}
    bifurcation_crosscheck_path = review_dir / "bifurcation_route_comparison.json"
    bifurcation_crosscheck_source = _read_json(bifurcation_crosscheck_path) if bifurcation_crosscheck_path.is_file() else {}
    label_origin_chain_path = review_dir / "label_origin_chain_evidence_v1.json"
    label_origin_chain = _read_json(label_origin_chain_path) if label_origin_chain_path.is_file() else {}
    source = result.get("source") if isinstance(result.get("source"), dict) else {}
    engineering_candidate_validation = _build_engineering_candidate_validation(
        label_baseline=label_baseline,
        audit=audit,
        candidate_identity_audit=candidate_identity_audit,
        label_origin_chain=label_origin_chain,
    )
    bifurcation_crosscheck = _build_bifurcation_crosscheck(bifurcation_crosscheck_source)
    validation_decision = _build_validation_decision(
        engineering_candidate_validation=engineering_candidate_validation,
        label_origin_chain=label_origin_chain,
        bifurcation_crosscheck=bifurcation_crosscheck,
        manual_validation=manual_validation,
    )
    layers = _build_layer_summary(
        source=source,
        audit=audit,
        evaluation=evaluation,
        manual_validation=manual_validation,
        coordinate_diagnostic=coordinate_diagnostic,
        engineering_candidate_validation=engineering_candidate_validation,
        bifurcation_crosscheck=bifurcation_crosscheck,
        label_origin_chain=label_origin_chain,
    )
    blockers = [
        "CCA/ICA manualorconfirm",
        "CCA upstreamoriginnative CTA MPR review",
        "Currentcandidateidentityreview,cannotreviewformal stenosis percentage",
    ]
    if engineering_candidate_validation.get("status") != "ENGINEERING_SUPPORT":
        hard_gate_statuses = {
            side: item.get("hard_gate_status")
            for side, item in validation_decision.get("side_decisions", {}).items()
        }
        if validation_decision.get("automatic_engineering_status") != "BILATERAL_ENGINEERING_SUPPORT_WITH_GAPS":
            blockers.append(f"reviewgatereviewbilateralreview:{hard_gate_statuses}")
        if validation_decision.get("layers", {}).get("label_coverage") != "PASS":
            blockers.append("review CCA label coveragereview,cannotlabel coveragereviewidentity confirmation")
        if validation_decision.get("layers", {}).get("independent_component_audit") != "PASS":
            blockers.append("independent component auditreview,candidateidentityreviewreview")
    if label_origin_chain.get("candidate_anchor_alignment_passed") is False:
        blockers.append("candidate CCA startreview CCA label,reviewstartandUpstream coverage")
    if label_anchor_validation.get("status") == "BLOCKED":
        blockers.append("CCA/ICA Label chain revieworcandidate review,cannotlabel reviewbifurcation point")
    if manual_validation.get("formal_gate_eligible"):
        blockers = []
    engineering_artifact = review_dir / "cca_ica_engineering_candidate_validation_v1.json"
    _write_json(engineering_artifact, engineering_candidate_validation)
    automatic_decision_artifact = review_dir / "cca_ica_automatic_validation_decision_v1.json"
    _write_json(automatic_decision_artifact, validation_decision)
    payload = {
        "version": VERSION,
        "status": "SUPPORTING_ONLY" if blockers else "READY_FOR_FORMAL_GATE_REVIEW",
        "medical_identity_confirmed": False,
        "formal_stenosis_allowed": False,
        "purpose": "reviewcasereviewindependentengineering evidence,formanual/reviewreview,reviewmedical confirmationorreview.",
        "source_binding": {
            "case_id": source.get("case_id"),
            "series_uid": source.get("series_uid"),
            "selected_sop_count": len(source.get("selected_sop_uids", [])) if isinstance(source.get("selected_sop_uids"), list) else 0,
        },
        "target_segments": ["CCA", "ICA"],
        "evidence_layers": layers,
        "side_summary": _build_side_summary(audit),
        "engineering_candidate_validation": engineering_candidate_validation,
        "automatic_validation_decision": validation_decision,
        "independent_component_audit": {
            "artifact": "03_graph/candidate_identity_audit_v1.json" if candidate_identity_audit_path.is_file() else None,
            **engineering_candidate_validation.get("independent_component_audit", {}),
        },
        "bifurcation_crosscheck": bifurcation_crosscheck,
        "label_origin_chain": label_origin_chain,
        "coordinate_transform_diagnostic": coordinate_diagnostic,
        "label_baseline": {
            "artifact": str(label_baseline_path.relative_to(result_dir)).replace("\\", "/") if label_baseline_path.is_file() else None,
            "status": label_baseline.get("status", "NOT_GENERATED"),
            "version": label_baseline.get("version"),
            "best_engineering_assignment": (label_baseline.get("candidate_comparison") or {}).get("best_engineering_assignment"),
            "best_score": (label_baseline.get("candidate_comparison") or {}).get("best_score"),
            "assignment_margin": (label_baseline.get("candidate_comparison") or {}).get("assignment_margin"),
            "independent_support_status": (label_baseline.get("candidate_comparison") or {}).get("independent_support_status", "NOT_GENERATED"),
            "baseline_track_ranges": [
                {
                    "id": track.get("id"),
                    "series_range": [track.get("start_series_index"), track.get("end_series_index")],
                    "point_count": track.get("point_count"),
                }
                for track in label_baseline.get("baseline_tracks", [])
                if isinstance(track, dict)
            ],
            "medical_identity_confirmed": False,
        },
        "label_ct_evidence": {
            "artifact": str(label_ct_evidence_path.relative_to(result_dir)).replace("\\", "/") if label_ct_evidence_path.is_file() else None,
            "status": label_ct_evidence.get("status", "NOT_GENERATED"),
            "supporting_label_count": sum(
                1 for item in label_ct_evidence.get("evidence", [])
                if isinstance(item, dict) and item.get("status") == "SUPPORTING_CTA_HU_LABEL"
            ),
            "label_count": len(label_ct_evidence.get("evidence", [])) if isinstance(label_ct_evidence.get("evidence"), list) else 0,
            "medical_identity_confirmed": False,
        },
        "label_guided_candidate": {
            "artifact": str(label_guided_candidate_path.relative_to(result_dir)).replace("\\", "/") if label_guided_candidate_path.is_file() else None,
            "status": label_guided_candidate.get("status", "NOT_GENERATED"),
            "track_count": len(label_guided_candidate.get("tracks", [])) if isinstance(label_guided_candidate.get("tracks"), list) else 0,
            "method": label_guided_candidate.get("method", {}),
            "track_summaries": [
                {
                    "id": track.get("id"),
                    "segment": track.get("segment"),
                    "label_series_range": track.get("label_series_range"),
                    "candidate_series_range": track.get("candidate_series_range"),
                    "point_count": track.get("point_count"),
                    "missing_candidate_frames": track.get("missing_candidate_frames"),
                }
                for track in label_guided_candidate.get("tracks", [])
                if isinstance(track, dict)
            ],
            "primary_candidate_replaced": False,
            "medical_identity_confirmed": False,
        },
        "label_anchor_validation": {
            "artifact": str(label_anchor_path.relative_to(result_dir)).replace("\\", "/") if label_anchor_path.is_file() else None,
            "status": label_anchor_validation.get("status", "NOT_GENERATED"),
            "automatic_decision": label_anchor_validation.get("automatic_decision", {}),
            "selected_engineering_assignment": label_anchor_validation.get("selected_engineering_assignment"),
            "medical_identity_confirmed": False,
        },
        "blockers": blockers,
        "required_next_action": "reviewreview origin MPR with bifurcation MPR,Enter manual_anatomy_review.json;reviewall PASS review BLOCKED.",
        "artifacts": {
            "protocol": "05_review/cca_ica_identity_validation_protocol_v1.md",
            "mpr_manifest": "05_review/cca_ica_mpr_review_v1/review_manifest.json",
            "manual_review_template": "05_review/manual_anatomy_review.template.json",
            "manual_validation": "05_review/manual_anatomy_review.validation.json",
            "coordinate_transform_diagnostic": "05_review/label_coordinate_transform_diagnostic_v1.json",
            "label_cca_baseline": "05_review/label_cca_baseline_v1.json",
            "label_carotid_baseline": "05_review/label_carotid_baseline_v2.json",
            "label_carotid_ct_evidence": "05_review/label_carotid_ct_evidence_v1.json",
            "label_guided_carotid_candidate": "05_review/label_guided_carotid_candidate_v2.json",
            "label_guided_carotid_candidate_v2": "05_review/label_guided_carotid_candidate_v2.json",
            "engineering_candidate_validation": "05_review/cca_ica_engineering_candidate_validation_v1.json",
            "automatic_validation_decision": "05_review/cca_ica_automatic_validation_decision_v1.json",
            "candidate_identity_audit": "03_graph/candidate_identity_audit_v1.json",
            "bifurcation_crosscheck": "05_review/bifurcation_route_comparison.json",
            "label_origin_chain": "05_review/label_origin_chain_evidence_v1.json",
            "label_anchor_validation": "05_review/cca_ica_label_anchor_validation_v1.json",
            "review_matrix": "05_review/cca_ica_review_matrix_v1.json",
            "identity_review_page": "05_review/cca_ica_mpr_review_v1/identity_review.html",
        },
    }
    output = (output or review_dir / "cca_ica_preexpert_validation_report_v1.json").resolve()
    _write_json(output, payload)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build_report(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
