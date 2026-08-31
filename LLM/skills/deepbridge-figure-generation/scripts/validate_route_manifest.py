"""Validate the project-level figure route contract without project-specific paths."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any


EXPECTED_ROUTE_IDS = {"complex-flowchart"}
EXPECTED_DELEGATES = {
    "complex-flowchart": "flow-block-workflow",
}
EXPECTED_AVAILABILITIES = {"local_skill", "external_candidate_skill", "registered_external_skill"}
EXPECTED_OWNERSHIP_SCOPE = "figure_generation_only"
EXPECTED_WRITE_SCOPE = "candidate_local"
EXPECTED_RESERVED_WRITE_ROOTS = {
    "LLM/skills/deepbridge-paper-orchestrator",
    "LLM/skills/deepbridge-figure-generation",
    "Doc/3_DAG-block-DeepBridge-complex-flowchart",
    "LLM/reports",
    "Overleaf",
}
EXPECTED_REQUIRED_HANDOFF_FIELDS = {"scope_owner", "write_scope", "artifact_namespace", "run_id", "qa_run_id"}
EXPECTED_SHARED_ARTIFACTS = {
    "figure_intent",
    "source_refs",
    "claim_refs",
    "figure_handoff",
    "run_id",
    "qa_run_id",
    "qa_report",
    "human_review_status",
}
EXPECTED_VISIBLE_ARTIFACTS = {
    "complex-flowchart": {"editable_html", "static_image"},
}
EXPECTED_REPRODUCIBILITY_ARTIFACTS = {
    "complex-flowchart": {
        "structure_contract",
        "layout_js",
        "explanation_md",
        "agents_md",
        "qa_report",
        "render_metadata",
    },
}


def load_manifest(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError("manifest root must be an object")
    return value


def validate_manifest(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if manifest.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if manifest.get("selection_mode") != "ask_if_missing":
        errors.append("selection_mode must be ask_if_missing")
    if manifest.get("ownership_scope") != EXPECTED_OWNERSHIP_SCOPE:
        errors.append("ownership_scope must be figure_generation_only")
    if manifest.get("write_scope") != EXPECTED_WRITE_SCOPE:
        errors.append("write_scope must be candidate_local")
    reserved_roots = manifest.get("reserved_write_roots")
    if (
        not isinstance(reserved_roots, list)
        or set(reserved_roots) != EXPECTED_RESERVED_WRITE_ROOTS
        or len(reserved_roots) != len(EXPECTED_RESERVED_WRITE_ROOTS)
    ):
        errors.append("reserved_write_roots contract is incomplete")
    required_handoff_fields = manifest.get("required_handoff_fields")
    if (
        not isinstance(required_handoff_fields, list)
        or set(required_handoff_fields) != EXPECTED_REQUIRED_HANDOFF_FIELDS
        or len(required_handoff_fields) != len(EXPECTED_REQUIRED_HANDOFF_FIELDS)
    ):
        errors.append("required_handoff_fields contract is incomplete")

    shared_artifacts = manifest.get("required_shared_artifacts")
    if (
        not isinstance(shared_artifacts, list)
        or set(shared_artifacts) != EXPECTED_SHARED_ARTIFACTS
        or len(shared_artifacts) != len(EXPECTED_SHARED_ARTIFACTS)
    ):
        errors.append("required_shared_artifacts contract is incomplete")

    routes = manifest.get("routes")
    if not isinstance(routes, list):
        return ["routes must be a list"]

    route_ids = [route.get("route_id") for route in routes if isinstance(route, dict)]
    if len(routes) != len(EXPECTED_ROUTE_IDS) or set(route_ids) != EXPECTED_ROUTE_IDS or len(route_ids) != len(EXPECTED_ROUTE_IDS):
        errors.append(f"route_ids must be exactly {sorted(EXPECTED_ROUTE_IDS)}")

    by_id = {route.get("route_id"): route for route in routes if isinstance(route, dict)}
    for route_id in sorted(EXPECTED_ROUTE_IDS):
        route = by_id.get(route_id)
        if not route:
            continue
        for field in (
            "delegate_skill",
            "availability",
            "input_kind",
            "primary_output_kind",
            "user_visible_html",
            "required_visible_artifacts",
            "required_reproducibility_artifacts",
        ):
            if field not in route:
                errors.append(f"{route_id} missing {field}")
        if route.get("availability") not in EXPECTED_AVAILABILITIES:
            errors.append(f"{route_id} has invalid availability")
        if route.get("delegate_skill") != EXPECTED_DELEGATES[route_id]:
            errors.append(f"{route_id} delegate_skill does not match route contract")

        visible = route.get("required_visible_artifacts")
        if (
            not isinstance(visible, list)
            or set(visible) != EXPECTED_VISIBLE_ARTIFACTS[route_id]
            or len(visible) != len(EXPECTED_VISIBLE_ARTIFACTS[route_id])
        ):
            errors.append(f"{route_id} visible artifact contract is incomplete")

        reproducibility = route.get("required_reproducibility_artifacts")
        if (
            not isinstance(reproducibility, list)
            or set(reproducibility) != EXPECTED_REPRODUCIBILITY_ARTIFACTS[route_id]
            or len(reproducibility) != len(EXPECTED_REPRODUCIBILITY_ARTIFACTS[route_id])
        ):
            errors.append(f"{route_id} reproducibility artifact contract is incomplete")

    flowchart = by_id.get("complex-flowchart", {})
    if flowchart.get("primary_output_kind") != "html_and_static_image":
        errors.append("complex-flowchart must use html_and_static_image")
    if flowchart.get("user_visible_html") is not True:
        errors.append("complex-flowchart must expose editable HTML")
    if set(flowchart.get("required_visible_artifacts", [])) != {"editable_html", "static_image"}:
        errors.append("complex-flowchart visible artifacts must be editable_html and static_image")
    if set(flowchart.get("required_maintenance_set", [])) != {
        "prototype_html",
        "layout_js",
        "explanation_md",
        "agents_md",
    }:
        errors.append("complex-flowchart maintenance set is incomplete")
    return errors


def self_test(manifest: dict[str, Any]) -> None:
    errors = validate_manifest(manifest)
    if errors:
        raise AssertionError("valid manifest failed: " + "; ".join(errors))

    negative = copy.deepcopy(manifest)
    flowchart = next(route for route in negative["routes"] if route["route_id"] == "complex-flowchart")
    flowchart["required_visible_artifacts"] = ["static_image"]
    errors = validate_manifest(negative)
    if "complex-flowchart visible artifacts must be editable_html and static_image" not in errors:
        raise AssertionError("missing HTML regression was not detected")

    negative = copy.deepcopy(manifest)
    flowchart = next(route for route in negative["routes"] if route["route_id"] == "complex-flowchart")
    flowchart["required_visible_artifacts"] = ["editable_html"]
    errors = validate_manifest(negative)
    if "complex-flowchart visible artifacts must be editable_html and static_image" not in errors:
        raise AssertionError("missing static-image regression was not detected")

    negative = copy.deepcopy(manifest)
    negative["write_scope"] = "formal_dag"
    errors = validate_manifest(negative)
    if "write_scope must be candidate_local" not in errors:
        raise AssertionError("write-scope regression was not detected")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_manifest = Path(__file__).resolve().parents[1] / "references" / "route-manifest.json"
    parser.add_argument("--manifest", type=Path, default=default_manifest)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    manifest = load_manifest(args.manifest)
    errors = validate_manifest(manifest)
    if errors:
        print(json.dumps({"status": "failed", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    if args.self_test:
        self_test(manifest)
    print(json.dumps({"status": "passed", "route_count": len(manifest["routes"])}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
