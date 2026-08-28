"""Materialize auditable CCA/ICA branch bindings for candidate profiles.

This step only carries provenance already present on the measurement centerline.
It does not infer anatomy, validate a lumen boundary, or promote a stenosis
result to a medical conclusion.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


REQUIRED_COLUMNS = {
    "profile_index",
    "centerline_point_id",
    "source_series_index",
    "branch_label",
    "track_side",
    "equivalent_diameter_mm",
}
ALLOWED_SEGMENTS = {"CCA", "ICA"}
ALLOWED_SIDES = {"image_left", "image_right"}


def _binding(row: dict[str, str], row_number: int) -> dict[str, str]:
    segment = str(row.get("branch_label") or "").strip().upper()
    side = str(row.get("track_side") or "").strip()
    if segment not in ALLOWED_SEGMENTS or side not in ALLOWED_SIDES:
        return {
            "branch_id": "",
            "track_id": "",
            "branch_binding_status": "UNBOUND_REQUIRES_MANUAL_TRACK_SELECTION",
            "branch_binding_source": "missing source centerline branch provenance",
        }
    side_name = side.removeprefix("image_")
    return {
        "branch_id": f"{side_name}_{segment.lower()}",
        "track_id": f"{side_name}_{segment.lower()}_candidate",
        "branch_binding_status": "SOURCE_CENTERLINE_BRANCH_BOUND",
        "branch_binding_source": "04_measurement/measurement_centerline_points.csv",
    }


def bind_profile_rows(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if not rows:
        raise ValueError("diameter profile is empty")
    missing = sorted(REQUIRED_COLUMNS - set(rows[0]))
    if missing:
        raise ValueError(f"diameter profile is missing columns: {', '.join(missing)}")

    output_rows: list[dict[str, str]] = []
    counts: Counter[str] = Counter()
    unbound_rows = 0
    for row_number, source_row in enumerate(rows, start=2):
        binding = _binding(source_row, row_number)
        row = dict(source_row)
        row.update(binding)
        output_rows.append(row)
        if binding["branch_id"]:
            counts[binding["branch_id"]] += 1
        else:
            unbound_rows += 1

    audit = {
        "schema_version": "branch_labeled_diameter_profile_audit_v1",
        "status": "PASS_CANDIDATE_BRANCH_BOUND" if unbound_rows == 0 else "BLOCKED_BRANCH_BINDING",
        "row_count": len(output_rows),
        "bound_row_count": len(output_rows) - unbound_rows,
        "unbound_row_count": unbound_rows,
        "groups": dict(sorted(counts.items())),
        "binding_source": "measurement centerline provenance; no anatomy inference",
        "medical_identity_confirmed": False,
        "formal_stenosis_percent": None,
        "gates": {
            "branch_binding": unbound_rows == 0,
            "lumen_boundary_validated": False,
            "normal_reference_validated": False,
            "medical_anatomy_confirmed": False,
        },
    }
    return output_rows, audit


def write_bound_profile(input_path: Path, output_path: Path, audit_path: Path) -> dict[str, Any]:
    with input_path.open("r", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = list(rows[0]) if rows else []
    bound_rows, audit = bind_profile_rows(rows)
    extra = [
        "branch_id",
        "track_id",
        "branch_binding_status",
        "branch_binding_source",
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames + extra)
        writer.writeheader()
        writer.writerows(bound_rows)
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--input", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--audit-output", type=Path, default=None)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    measurement_dir = args.result_dir / "04_measurement"
    input_path = args.input or measurement_dir / "diameter_profile.csv"
    output_path = args.output or measurement_dir / "branch_labeled_diameter_profile.csv"
    audit_path = args.audit_output or measurement_dir / "branch_labeled_diameter_profile.audit.json"
    audit = write_bound_profile(input_path, output_path, audit_path)
    print(json.dumps({"output": str(output_path), "audit": str(audit_path), **audit}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
