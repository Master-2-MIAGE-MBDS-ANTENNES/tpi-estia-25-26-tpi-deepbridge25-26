"""Resolve a TSA/CTA-like series without manual slice or UID selection."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import pydicom


TARGET_WORDS = ("TSA", "CTA", "ANGIO", "CAROT", "CAROTIDE")


def resolve(scan_dir: Path, minimum_slices: int = 100) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "series_uid": "",
            "descriptions": set(),
            "patient_ids": set(),
            "sop_uids": set(),
            "positions": set(),
            "rows": set(),
            "columns": set(),
            "file_count": 0,
        }
    )
    counters = {"files_seen": 0, "metadata_failures": 0}
    for path in scan_dir.rglob("*.dcm"):
        counters["files_seen"] += 1
        try:
            dataset = pydicom.dcmread(
                str(path),
                stop_before_pixels=True,
                specific_tags=[
                    "PatientID",
                    "SeriesInstanceUID",
                    "SeriesDescription",
                    "SOPInstanceUID",
                    "ImagePositionPatient",
                    "Rows",
                    "Columns",
                ],
            )
        except Exception:
            counters["metadata_failures"] += 1
            continue
        uid = str(getattr(dataset, "SeriesInstanceUID", ""))
        if not uid:
            continue
        group = groups[uid]
        group["series_uid"] = uid
        group["file_count"] += 1
        group["descriptions"].add(str(getattr(dataset, "SeriesDescription", "")))
        group["patient_ids"].add(str(getattr(dataset, "PatientID", "")))
        group["sop_uids"].add(str(getattr(dataset, "SOPInstanceUID", "")))
        position = getattr(dataset, "ImagePositionPatient", None)
        if position is not None:
            group["positions"].add(tuple(round(float(value), 5) for value in position))
        group["rows"].add(int(getattr(dataset, "Rows", 0) or 0))
        group["columns"].add(int(getattr(dataset, "Columns", 0) or 0))

    series: list[dict[str, Any]] = []
    for group in groups.values():
        descriptions = sorted(value for value in group["descriptions"] if value)
        description_text = " ".join(descriptions).upper()
        keyword_match = any(word in description_text for word in TARGET_WORDS)
        record = {
            "series_uid": group["series_uid"],
            "series_descriptions": descriptions,
            "patient_ids": sorted(group["patient_ids"]),
            "file_count": group["file_count"],
            "sop_uid_count": len(group["sop_uids"]),
            "position_count": len(group["positions"]),
            "matrices": sorted(f"{rows}x{columns}" for rows in group["rows"] for columns in group["columns"] if rows and columns),
            "keyword_match": keyword_match,
            "eligible": bool(keyword_match and group["file_count"] >= minimum_slices),
        }
        series.append(record)
    series.sort(key=lambda item: (not item["eligible"], -int(item["file_count"]), item["series_uid"]))
    eligible = [item for item in series if item["eligible"]]
    selected = eligible[0] if eligible else None
    ties = [item for item in eligible if selected and item["file_count"] == selected["file_count"]]
    status = "PASS" if selected and len(ties) == 1 else ("AMBIGUOUS" if selected else "NOT_EVALUABLE")
    return {
        "status": status,
        "scan_dir": str(scan_dir),
        "minimum_slices": minimum_slices,
        "counters": counters,
        "selected": selected,
        "series": series,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-dir", type=Path, required=True)
    parser.add_argument("--minimum-slices", type=int, default=100)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = resolve(args.scan_dir, args.minimum_slices)
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
