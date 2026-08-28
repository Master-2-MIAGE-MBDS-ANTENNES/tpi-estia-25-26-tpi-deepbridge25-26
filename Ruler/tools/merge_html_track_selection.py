"""Merge a viewer-exported track selection into a review template.

This tool only fills ``selected_tracks`` and appends an evidence reference.
It deliberately does not change review gates, reviewer identity, or review
status, and it never overwrites the source template by default.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SELECTION_SCHEMA = "html-track-selection-v1"
PENDING = "PENDING_MANUAL_REVIEW"
SIDES = ("image_left", "image_right")
SEGMENTS = ("CCA", "ICA")


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _selected_tracks(selection: dict[str, Any]) -> dict[str, dict[str, str]]:
    if selection.get("schemaVersion") != SELECTION_SCHEMA:
        raise ValueError(f"unsupported selection schema: {selection.get('schemaVersion')!r}")
    selected = selection.get("selected_tracks")
    if not isinstance(selected, dict):
        raise ValueError("selection must contain selected_tracks")

    normalized: dict[str, dict[str, str]] = {}
    for side in SIDES:
        side_value = selected.get(side)
        if not isinstance(side_value, dict):
            raise ValueError(f"selected_tracks.{side} is missing")
        normalized[side] = {}
        for segment in SEGMENTS:
            track_id = side_value.get(segment)
            if not isinstance(track_id, str) or not track_id.strip() or track_id == PENDING:
                raise ValueError(f"selected_tracks.{side}.{segment} is not a concrete track ID")
            normalized[side][segment] = track_id
    return normalized


def merge(
    template_file: Path,
    selection_file: Path,
    output_file: Path | None = None,
) -> Path:
    template = _read_json(template_file)
    selection = _read_json(selection_file)
    if template.get("version") != "manual_anatomy_review_v1":
        raise ValueError("source file is not a manual anatomy review template")
    if selection.get("caseId") != template.get("case_id"):
        raise ValueError("case_id mismatch between template and HTML selection")

    selected_tracks = _selected_tracks(selection)
    result = dict(template)
    result["selected_tracks"] = selected_tracks
    evidence_refs = list(result.get("evidence_refs") or [])
    source_ref = {"kind": "html_track_selection", "path": selection_file.name}
    if source_ref not in evidence_refs:
        evidence_refs.append(source_ref)
    result["evidence_refs"] = evidence_refs
    result["notes"] = (
        str(result.get("notes") or "").rstrip()
        + " HTML reviewSelectreview;reviewgatestill requiresmanual/confirm."
    ).strip()

    output = output_file or template_file.with_name("manual_anatomy_review.selected.json")
    output = output.resolve()
    if output == template_file.resolve():
        raise ValueError("refusing to overwrite the review template")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(merge(args.template, args.selection, args.output))


if __name__ == "__main__":
    main()
