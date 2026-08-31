"""Validate route-specific figure handoffs and their relative artifact paths."""

from __future__ import annotations

import argparse
import copy
import json
import re
import tempfile
from pathlib import Path, PureWindowsPath
from typing import Any


ROUTE_IDS = {"complex-flowchart"}
ROUTE_SKILLS = {
    "complex-flowchart": "flow-block-workflow",
}
ROUTE_CAPABILITIES = {
    "complex-flowchart": "capability:flow_block_workflow",
}
EXPECTED_SCOPE_OWNER = "deepbridge-figure-generation"
EXPECTED_WRITE_SCOPE = "candidate_local"
RESERVED_WRITE_ROOTS = {
    "llm/skills/deepbridge-paper-orchestrator",
    "llm/skills/deepbridge-figure-generation",
    "doc/3_dag-block-deepbridge-complex-flowchart",
    "llm/reports",
    "overleaf",
}
IMAGE_SUFFIXES = {".png", ".svg", ".pdf", ".tif", ".tiff"}
VALID_DELEGATE_STATUS = {"available", "missing_dependency", "unregistered", "incompatible"}
VALID_HUMAN_REVIEW_STATUS = {"pending", "approved", "rejected"}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError("JSON root must be an object")
    return value


def _is_safe_relative_path(raw_path: str) -> bool:
    """Reject absolute, rooted, drive-qualified, and traversal paths."""

    posix_path = Path(raw_path)
    windows_path = PureWindowsPath(raw_path)
    return (
        not posix_path.is_absolute()
        and not windows_path.is_absolute()
        and not windows_path.root
        and not windows_path.drive
        and ".." not in posix_path.parts
        and ".." not in windows_path.parts
    )


def _normalise_scope_path(raw_path: str) -> str:
    return raw_path.replace("\\", "/").strip("/").lower()


def _is_reserved_scope_path(raw_path: str) -> bool:
    normalised = _normalise_scope_path(raw_path)
    return any(normalised == root or normalised.startswith(f"{root}/") for root in RESERVED_WRITE_ROOTS)


def _is_reserved_location(path: Path) -> bool:
    normalised = str(path.resolve()).replace("\\", "/").rstrip("/").lower()
    return any(normalised.endswith(f"/{root}") or f"/{root}/" in normalised for root in RESERVED_WRITE_ROOTS)


def _artifact_entries(handoff: dict[str, Any], field: str, errors: list[str]) -> list[dict[str, Any]]:
    entries = handoff.get(field)
    if not isinstance(entries, list):
        errors.append(f"{field} must be a list")
        return []
    valid: list[dict[str, Any]] = []
    for index, entry in enumerate(entries):
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("role"), str)
            or not entry["role"].strip()
            or not isinstance(entry.get("path"), str)
            or not entry["path"].strip()
        ):
            errors.append(f"{field}[{index}] must contain role and path")
            continue
        valid.append(entry)
    return valid


def _check_paths(
    entries: list[dict[str, Any]], artifact_root: Path | None, field: str, errors: list[str]
) -> None:
    for entry in entries:
        raw_path = entry["path"]
        relative = Path(raw_path)
        if not _is_safe_relative_path(raw_path):
            errors.append(f"BLOCKED_FIGURE_ARTIFACT_PATH: {field}:{raw_path}")
            continue
        if artifact_root is not None:
            root_resolved = artifact_root.resolve()
            target_resolved = (artifact_root / relative).resolve()
            try:
                target_resolved.relative_to(root_resolved)
            except ValueError:
                errors.append(f"BLOCKED_FIGURE_ARTIFACT_PATH: outside root {field}:{raw_path}")
                continue
            if not target_resolved.is_file():
                errors.append(f"BLOCKED_FIGURE_ARTIFACT_PATH: missing {field}:{raw_path}")


def validate_handoff(handoff: dict[str, Any], artifact_root: Path | None = None) -> list[str]:
    errors: list[str] = []
    if handoff.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    route_id = handoff.get("route_id")
    if route_id not in ROUTE_IDS:
        errors.append("BLOCKED_FIGURE_ROUTE_UNRESOLVED")
    elif handoff.get("route_skill") != ROUTE_SKILLS[route_id] or handoff.get("delegate_capability") != ROUTE_CAPABILITIES[route_id]:
        errors.append("BLOCKED_FIGURE_ROUTE_DELEGATE_MISMATCH")
    if handoff.get("scope_owner") != EXPECTED_SCOPE_OWNER:
        errors.append("BLOCKED_FIGURE_SCOPE_CONFLICT")
    if handoff.get("write_scope") != EXPECTED_WRITE_SCOPE:
        errors.append("BLOCKED_FIGURE_WRITE_SCOPE_INVALID")
    artifact_namespace = handoff.get("artifact_namespace")
    if (
        not isinstance(artifact_namespace, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", artifact_namespace)
    ):
        errors.append("BLOCKED_FIGURE_SCOPE_CONFLICT")
    if handoff.get("delegate_status") != "available":
        status = handoff.get("delegate_status")
        errors.append(f"BLOCKED_FIGURE_DELEGATE_UNAVAILABLE: {status!r}")
    for field in ("intent_ref", "source_refs", "claim_refs", "source_hashes"):
        value = handoff.get(field)
        if not value:
            errors.append(f"BLOCKED_FIGURE_PROVENANCE_MISSING: {field}")
    run_id = handoff.get("run_id")
    qa_run_id = handoff.get("qa_run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        errors.append("BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING: run_id")
    if not isinstance(qa_run_id, str) or not qa_run_id.strip():
        errors.append("BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING: qa_run_id")
    if isinstance(run_id, str) and isinstance(qa_run_id, str) and run_id != qa_run_id:
        errors.append("BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING: qa_run_id does not match run_id")
    if handoff.get("qa_status") != "passed":
        errors.append("BLOCKED_FIGURE_QA_NOT_PASSED")
    human_review_status = handoff.get("human_review_status")
    if human_review_status not in VALID_HUMAN_REVIEW_STATUS:
        errors.append("BLOCKED_FIGURE_HUMAN_REVIEW_STATUS")
    elif human_review_status == "rejected":
        errors.append("BLOCKED_FIGURE_HUMAN_REVIEW_REJECTED")
    artifact_root_rel = handoff.get("artifact_root_rel")
    if not isinstance(artifact_root_rel, str) or not artifact_root_rel.strip():
        errors.append("BLOCKED_FIGURE_ARTIFACT_ROOT_MISSING")
    elif not _is_safe_relative_path(artifact_root_rel):
        errors.append("BLOCKED_FIGURE_ARTIFACT_ROOT_PATH")
    elif isinstance(artifact_namespace, str) and artifact_namespace.lower() not in _normalise_scope_path(artifact_root_rel).split("/"):
        errors.append("BLOCKED_FIGURE_ARTIFACT_COLLISION")
    if artifact_root is not None and not artifact_root.is_dir():
        errors.append("BLOCKED_FIGURE_ARTIFACT_ROOT_MISSING")
    if isinstance(artifact_root_rel, str) and _is_reserved_scope_path(artifact_root_rel):
        errors.append("BLOCKED_FIGURE_SCOPE_CONFLICT")
    if artifact_root is not None and _is_reserved_location(artifact_root):
        errors.append("BLOCKED_FIGURE_SCOPE_CONFLICT")

    visible = _artifact_entries(handoff, "visible_artifacts", errors)
    reproducibility = _artifact_entries(handoff, "reproducibility_artifacts", errors)
    _check_paths(visible, artifact_root, "visible_artifacts", errors)
    _check_paths(reproducibility, artifact_root, "reproducibility_artifacts", errors)

    visible_roles = {entry.get("role") for entry in visible}
    reproducibility_roles = {entry.get("role") for entry in reproducibility}
    if route_id == "complex-flowchart":
        editable_html = [entry for entry in visible if entry.get("role") == "editable_html"]
        if not editable_html:
            errors.append("BLOCKED_COMPLEX_FLOWCHART_HTML_MISSING")
        if len(editable_html) != 1:
            errors.append("BLOCKED_COMPLEX_FLOWCHART_HTML_COUNT")
        if "static_image" not in visible_roles:
            errors.append("BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_MISSING")
        static_images = [entry for entry in visible if entry.get("role") == "static_image"]
        if len(static_images) != 1:
            errors.append("BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_COUNT")
        for entry in visible:
            if entry.get("role") == "editable_html" and Path(str(entry["path"])).suffix.lower() != ".html":
                errors.append("BLOCKED_COMPLEX_FLOWCHART_HTML_EXTENSION")
            if entry.get("role") == "static_image" and Path(str(entry["path"])).suffix.lower() not in IMAGE_SUFFIXES:
                errors.append("BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_EXTENSION")
            if entry.get("role") == "direct_image":
                errors.append("BLOCKED_FIGURE_OUTPUT_CONTRACT: numeric direct-image route is retired")
        required = {"layout_js", "explanation_md", "agents_md", "structure_contract", "qa_report", "render_metadata"}
        missing = required - reproducibility_roles
        if missing:
            errors.append(f"BLOCKED_COMPLEX_FLOWCHART_MAINTENANCE_SET_INCOMPLETE: {sorted(missing)}")
    return errors


def _write_fixture(root: Path, relative_paths: list[str]) -> None:
    for relative in relative_paths:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("fixture", encoding="utf-8")


def _base_handoff(route_id: str, visible: list[dict[str, str]], reproducibility: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "route_id": route_id,
        "route_skill": ROUTE_SKILLS[route_id],
        "delegate_capability": ROUTE_CAPABILITIES[route_id],
        "delegate_status": "available",
        "scope_owner": EXPECTED_SCOPE_OWNER,
        "write_scope": EXPECTED_WRITE_SCOPE,
        "artifact_namespace": "figure-run-test",
        "run_id": "figure-run:test",
        "qa_run_id": "figure-run:test",
        "intent_ref": "figure-intent:test",
        "claim_refs": ["claim:test"],
        "source_refs": ["source:test"],
        "source_hashes": {"source:test": "sha256:test"},
        "artifact_root_rel": "test-artifacts/figure-run-test",
        "visible_artifacts": visible,
        "reproducibility_artifacts": reproducibility,
        "qa_status": "passed",
        "human_review_status": "pending",
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="figure-handoff-test-") as temp_dir:
        root = Path(temp_dir)
        flow_paths = ["flow.html", "flow.png", "figure.svg", "flow.txt", "flow-layout.js", "flow.md", "AGENTS.md", "structure.md", "qa.md", "render.json"]
        _write_fixture(root, flow_paths)
        flowchart = _base_handoff(
            "complex-flowchart",
            [{"role": "editable_html", "path": "flow.html"}, {"role": "static_image", "path": "flow.png"}],
            [
            {"role": "layout_js", "path": "flow-layout.js"},
                {"role": "explanation_md", "path": "flow.md"},
                {"role": "agents_md", "path": "AGENTS.md"},
                {"role": "structure_contract", "path": "structure.md"},
                {"role": "qa_report", "path": "qa.md"},
                {"role": "render_metadata", "path": "render.json"},
            ],
        )
        assert not validate_handoff(flowchart, root), validate_handoff(flowchart, root)

        negative = copy.deepcopy(flowchart)
        negative["visible_artifacts"] = [{"role": "static_image", "path": "flow.png"}]
        errors = validate_handoff(negative, root)
        assert "BLOCKED_COMPLEX_FLOWCHART_HTML_MISSING" in errors

        negative = copy.deepcopy(flowchart)
        negative["visible_artifacts"] = [{"role": "editable_html", "path": "flow.html"}]
        errors = validate_handoff(negative, root)
        assert "BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_MISSING" in errors

        negative = copy.deepcopy(flowchart)
        negative["visible_artifacts"].append({"role": "direct_image", "path": "figure.svg"})
        errors = validate_handoff(negative, root)
        assert any(error.startswith("BLOCKED_FIGURE_OUTPUT_CONTRACT") for error in errors)

        negative = copy.deepcopy(flowchart)
        negative["delegate_status"] = "missing_dependency"
        errors = validate_handoff(negative, root)
        assert any(error.startswith("BLOCKED_FIGURE_DELEGATE_UNAVAILABLE") for error in errors)

        negative = copy.deepcopy(flowchart)
        negative["route_skill"] = "wrong-delegate"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_ROUTE_DELEGATE_MISMATCH" in errors

        negative = copy.deepcopy(flowchart)
        negative["qa_run_id"] = "old-run"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_CURRENT_RUN_EVIDENCE_MISSING: qa_run_id does not match run_id" in errors

        negative = copy.deepcopy(flowchart)
        negative["visible_artifacts"] = [{"role": "editable_html", "path": "flow.html"}, {"role": "static_image", "path": "flow.txt"}]
        errors = validate_handoff(negative, root)
        assert "BLOCKED_COMPLEX_FLOWCHART_STATIC_IMAGE_EXTENSION" in errors

        negative = copy.deepcopy(flowchart)
        negative["visible_artifacts"] = [{"role": "editable_html", "path": "flow.html"}, {"role": "static_image", "path": "missing.svg"}]
        errors = validate_handoff(negative, root)
        assert any(error.startswith("BLOCKED_FIGURE_ARTIFACT_PATH: missing") for error in errors)

        negative = copy.deepcopy(flowchart)
        negative["artifact_root_rel"] = "../outside"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_ARTIFACT_ROOT_PATH" in errors

        negative = copy.deepcopy(flowchart)
        negative["human_review_status"] = "rejected"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_HUMAN_REVIEW_REJECTED" in errors

        negative = copy.deepcopy(flowchart)
        negative["scope_owner"] = "deepbridge-paper-orchestrator"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_SCOPE_CONFLICT" in errors

        negative = copy.deepcopy(flowchart)
        negative["write_scope"] = "formal_dag"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_WRITE_SCOPE_INVALID" in errors

        negative = copy.deepcopy(flowchart)
        negative["artifact_root_rel"] = "LLM/reports/figures"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_SCOPE_CONFLICT" in errors

        negative = copy.deepcopy(flowchart)
        negative["artifact_root_rel"] = "test-artifacts/shared"
        errors = validate_handoff(negative, root)
        assert "BLOCKED_FIGURE_ARTIFACT_COLLISION" in errors

        negative = copy.deepcopy(flowchart)
        negative["visible_artifacts"] = [{"role": "editable_html", "path": "flow.html"}, {"role": "static_image", "path": "../outside.svg"}]
        errors = validate_handoff(negative, root)
        assert any(error.startswith("BLOCKED_FIGURE_ARTIFACT_PATH") for error in errors)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--artifact-root", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "passed", "mode": "self_test"}, ensure_ascii=False, indent=2))
        return 0
    if args.handoff is None:
        parser.error("--handoff is required unless --self-test is used")
    if args.artifact_root is None:
        parser.error("--artifact-root is required unless --self-test is used")
    handoff = load_json(args.handoff)
    errors = validate_handoff(handoff, args.artifact_root)
    if errors:
        print(json.dumps({"status": "failed", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"status": "passed", "route_id": handoff["route_id"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
