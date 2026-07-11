from __future__ import annotations

import argparse
import csv
from pathlib import Path


TRAINING_LABELS = {
    "no_clear_lateralized_stenosis_signal",
    "suspected_left_stenosis_signal",
    "suspected_right_stenosis_signal",
}


FIELDNAMES = [
    "patient_id",
    "series_uid",
    "series_description",
    "ternary_training_label",
    "training_use_status",
    "training_use_reason",
    "review_confidence",
    "train_recommendation",
    "quality_code",
    "evidence_json",
    "selected_slice_indices",
    "review_sheet",
    "auto_ternary_label",
    "full_scan_review_accessible",
    "full_scan_review_scope",
    "full_scan_selected_slice_indices",
    "full_scan_review_notes",
]


FULL_SCAN_CONFIDENCE_VALUES = {"high", "very_high", "certain", "sure", "confident"}
FULL_SCAN_REVIEW_SCOPES = {
    "targeted_with_full_scan_available",
    "reviewed_relevant_range",
    "reviewed_all_pages",
    "reviewed_all_slices",
}


def full_scan_ready(row: dict[str, str]) -> bool:
    accessible = row.get("full_scan_review_accessible", "").strip().lower()
    scope = row.get("full_scan_review_scope", "").strip().lower()
    confidence = row.get("full_scan_review_confidence", "").strip().lower()
    selected = row.get("full_scan_selected_slice_indices", "").strip()
    return (
        accessible in {"yes", "true", "1", "y"}
        and scope in FULL_SCAN_REVIEW_SCOPES
        and confidence in FULL_SCAN_CONFIDENCE_VALUES
        and bool(selected)
    )


def build(input_csv: Path, output_csv: Path, allow_candidate_sheet_only: bool) -> dict[str, int]:
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    selected: list[dict[str, str]] = []
    rejected_not_full_scan = 0
    for row in rows:
        if allow_candidate_sheet_only:
            label = row.get("manual_ai_review_label", "")
        else:
            if not full_scan_ready(row):
                rejected_not_full_scan += 1
                continue
            label = row.get("full_scan_review_label", "")
        if label not in TRAINING_LABELS:
            continue
        if row.get("train_recommendation") == "exclude_from_training":
            continue
        selected.append(
            {
                "patient_id": row.get("patient_id", ""),
                "series_uid": row.get("series_uid", ""),
                "series_description": row.get("series_description", ""),
                "ternary_training_label": label,
                "training_use_status": "include_manual_ai_review_candidate",
                "training_use_reason": row.get("full_scan_review_reason_zh", "") or row.get("manual_ai_reason_zh", ""),
                "review_confidence": row.get("full_scan_review_confidence", "") or row.get("review_confidence", ""),
                "train_recommendation": row.get("train_recommendation", ""),
                "quality_code": row.get("quality_code", ""),
                "evidence_json": row.get("evidence_json", ""),
                "selected_slice_indices": row.get("full_scan_selected_slice_indices", "") or row.get("selected_slice_indices", ""),
                "review_sheet": row.get("full_scan_index", "") or row.get("review_sheet", ""),
                "auto_ternary_label": row.get("auto_ternary_label", ""),
                "full_scan_review_accessible": row.get("full_scan_review_accessible", ""),
                "full_scan_review_scope": row.get("full_scan_review_scope", ""),
                "full_scan_selected_slice_indices": row.get("full_scan_selected_slice_indices", ""),
                "full_scan_review_notes": row.get("full_scan_review_notes", ""),
            }
        )

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(selected)

    counts: dict[str, int] = {"total": len(selected)}
    counts["rejected_not_full_scan_ready"] = rejected_not_full_scan
    for row in selected:
        label = row["ternary_training_label"]
        counts[label] = counts.get(label, 0) + 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, default=Path("artifacts/manual-review-v1/manual_ai_review_labels.csv"))
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("artifacts/manual-review-v1/training_ready_manual_ai_labels.csv"),
    )
    parser.add_argument(
        "--allow-candidate-sheet-only",
        action="store_true",
        help="Legacy escape hatch. By default, labels must come from full-scan review.",
    )
    args = parser.parse_args()
    print(build(args.input_csv, args.output_csv, args.allow_candidate_sheet_only))


if __name__ == "__main__":
    main()
