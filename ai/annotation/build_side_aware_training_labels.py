from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


TERNARY_LEFT = "suspected_left_stenosis_signal"
TERNARY_RIGHT = "suspected_right_stenosis_signal"
TERNARY_NO_CLEAR = "no_clear_lateralized_stenosis_signal"
TERNARY_LABELS = {TERNARY_LEFT, TERNARY_RIGHT, TERNARY_NO_CLEAR}

SIDE_POSITIVE = "suspected_lateralized_signal"
SIDE_NEGATIVE = "not_target_lateralized_signal"
SIDE_UNCLEAR = "unclear_lateralized_signal"

BINARY_POSITIVE = "positive"
BINARY_NEGATIVE = "negative"

WIDE_FIELDS = [
    "patient_id",
    "series_uid",
    "series_description",
    "source_ternary_label",
    "left_side_label",
    "right_side_label",
    "left_binary_label",
    "right_binary_label",
    "left_binary_target",
    "right_binary_target",
    "review_confidence",
    "train_recommendation",
    "training_use_status",
    "training_use_reason",
    "evidence_json",
    "selected_slice_indices",
    "full_scan_review_accessible",
    "full_scan_review_scope",
    "full_scan_slice_count",
    "reviewed_slice_count",
    "usable_slice_count",
    "full_scan_left_median_score",
    "full_scan_right_median_score",
    "full_scan_ratio_weaker_to_stronger",
    "full_scan_asymmetry_score",
    "side_label_policy",
]

LONG_FIELDS = [
    "patient_id",
    "series_uid",
    "series_description",
    "target_side",
    "side_training_label",
    "side_training_target",
    "source_ternary_label",
    "side_label",
    "opposite_side_label",
    "review_confidence",
    "train_recommendation",
    "training_use_status",
    "training_use_reason",
    "evidence_json",
    "selected_slice_indices",
    "full_scan_review_accessible",
    "full_scan_review_scope",
    "full_scan_slice_count",
    "reviewed_slice_count",
    "usable_slice_count",
    "full_scan_left_median_score",
    "full_scan_right_median_score",
    "full_scan_ratio_weaker_to_stronger",
    "full_scan_asymmetry_score",
    "side_label_policy",
]


def ternary_label(row: dict[str, str]) -> str:
    for key in ("full_scan_review_label", "ternary_training_label", "manual_ai_review_label"):
        label = row.get(key, "").strip()
        if label in TERNARY_LABELS:
            return label
    return ""


def selected_indices(row: dict[str, str]) -> str:
    return row.get("full_scan_selected_slice_indices", "").strip() or row.get("selected_slice_indices", "").strip()


def side_labels(label: str) -> tuple[str, str]:
    if label == TERNARY_LEFT:
        return SIDE_POSITIVE, SIDE_NEGATIVE
    if label == TERNARY_RIGHT:
        return SIDE_NEGATIVE, SIDE_POSITIVE
    if label == TERNARY_NO_CLEAR:
        return SIDE_UNCLEAR, SIDE_UNCLEAR
    return "", ""


def binary_label(side_label: str, include_unclear_as_negative: bool) -> str:
    if side_label == SIDE_POSITIVE:
        return BINARY_POSITIVE
    if side_label == SIDE_NEGATIVE:
        return BINARY_NEGATIVE
    if include_unclear_as_negative and side_label == SIDE_UNCLEAR:
        return BINARY_NEGATIVE
    return ""


def training_status(row: dict[str, str], label: str) -> str:
    if label not in TERNARY_LABELS:
        return "exclude_unknown_ternary_label"
    if not row.get("evidence_json", "").strip():
        return "exclude_missing_evidence_json"
    if not selected_indices(row):
        return "exclude_missing_selected_slices"
    return "include_side_binary_candidate"


def normalize_row(row: dict[str, str], include_unclear_as_negative: bool) -> dict[str, str]:
    label = ternary_label(row)
    left_label, right_label = side_labels(label)
    left_binary = binary_label(left_label, include_unclear_as_negative)
    right_binary = binary_label(right_label, include_unclear_as_negative)
    status = training_status(row, label)
    reason = row.get("full_scan_review_reason_zh", "").strip() or row.get("training_use_reason", "").strip()
    policy = (
        "derived from lateralized full-scan project labels; negative means the "
        "target side was not selected as the lateralized suspected side, or was "
        "unclear when --include-unclear-as-negative is used. It does not mean healthy."
    )
    return {
        "patient_id": row.get("patient_id", ""),
        "series_uid": row.get("series_uid", ""),
        "series_description": row.get("series_description", ""),
        "source_ternary_label": label,
        "left_side_label": left_label,
        "right_side_label": right_label,
        "left_binary_label": left_binary,
        "right_binary_label": right_binary,
        "left_binary_target": "1" if left_binary == BINARY_POSITIVE else ("0" if left_binary == BINARY_NEGATIVE else ""),
        "right_binary_target": "1" if right_binary == BINARY_POSITIVE else ("0" if right_binary == BINARY_NEGATIVE else ""),
        "review_confidence": row.get("full_scan_review_confidence", "") or row.get("review_confidence", ""),
        "train_recommendation": row.get("train_recommendation", ""),
        "training_use_status": status,
        "training_use_reason": reason,
        "evidence_json": row.get("evidence_json", ""),
        "selected_slice_indices": selected_indices(row),
        "full_scan_review_accessible": row.get("full_scan_review_accessible", ""),
        "full_scan_review_scope": row.get("full_scan_review_scope", ""),
        "full_scan_slice_count": row.get("full_scan_slice_count", ""),
        "reviewed_slice_count": row.get("reviewed_slice_count", ""),
        "usable_slice_count": row.get("usable_slice_count", ""),
        "full_scan_left_median_score": row.get("full_scan_left_median_score", ""),
        "full_scan_right_median_score": row.get("full_scan_right_median_score", ""),
        "full_scan_ratio_weaker_to_stronger": row.get("full_scan_ratio_weaker_to_stronger", ""),
        "full_scan_asymmetry_score": row.get("full_scan_asymmetry_score", ""),
        "side_label_policy": policy,
    }


def to_long_rows(row: dict[str, str]) -> list[dict[str, str]]:
    common = {
        "patient_id": row["patient_id"],
        "series_uid": row["series_uid"],
        "series_description": row["series_description"],
        "source_ternary_label": row["source_ternary_label"],
        "review_confidence": row["review_confidence"],
        "train_recommendation": row["train_recommendation"],
        "training_use_status": row["training_use_status"],
        "training_use_reason": row["training_use_reason"],
        "evidence_json": row["evidence_json"],
        "selected_slice_indices": row["selected_slice_indices"],
        "full_scan_review_accessible": row["full_scan_review_accessible"],
        "full_scan_review_scope": row["full_scan_review_scope"],
        "full_scan_slice_count": row["full_scan_slice_count"],
        "reviewed_slice_count": row["reviewed_slice_count"],
        "usable_slice_count": row["usable_slice_count"],
        "full_scan_left_median_score": row["full_scan_left_median_score"],
        "full_scan_right_median_score": row["full_scan_right_median_score"],
        "full_scan_ratio_weaker_to_stronger": row["full_scan_ratio_weaker_to_stronger"],
        "full_scan_asymmetry_score": row["full_scan_asymmetry_score"],
        "side_label_policy": row["side_label_policy"],
    }
    return [
        common
        | {
            "target_side": "left",
            "side_training_label": row["left_binary_label"],
            "side_training_target": row["left_binary_target"],
            "side_label": row["left_side_label"],
            "opposite_side_label": row["right_side_label"],
        },
        common
        | {
            "target_side": "right",
            "side_training_label": row["right_binary_label"],
            "side_training_target": row["right_binary_target"],
            "side_label": row["right_side_label"],
            "opposite_side_label": row["left_side_label"],
        },
    ]


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def count_field(rows: list[dict[str, str]], key: str) -> dict[str, int]:
    return dict(Counter(row.get(key, "") for row in rows))


def build(input_csv: Path, out_dir: Path, include_unclear_as_negative: bool) -> dict[str, object]:
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        source_rows = list(csv.DictReader(handle))

    wide_rows = [normalize_row(row, include_unclear_as_negative) for row in source_rows]
    long_rows = [item for row in wide_rows for item in to_long_rows(row)]
    trainable_long_rows = [
        row
        for row in long_rows
        if row["training_use_status"].startswith("include") and row["side_training_label"] in {BINARY_POSITIVE, BINARY_NEGATIVE}
    ]
    left_rows = [row for row in trainable_long_rows if row["target_side"] == "left"]
    right_rows = [row for row in trainable_long_rows if row["target_side"] == "right"]

    wide_csv = out_dir / "side_aware_labels.csv"
    long_csv = out_dir / "side_binary_long_labels.csv"
    left_csv = out_dir / "left_binary_training_labels.csv"
    right_csv = out_dir / "right_binary_training_labels.csv"
    write_csv(wide_csv, WIDE_FIELDS, wide_rows)
    write_csv(long_csv, LONG_FIELDS, long_rows)
    write_csv(left_csv, LONG_FIELDS, left_rows)
    write_csv(right_csv, LONG_FIELDS, right_rows)

    summary: dict[str, object] = {
        "input_csv": str(input_csv),
        "include_unclear_as_negative": include_unclear_as_negative,
        "row_count": len(source_rows),
        "wide_csv": str(wide_csv),
        "long_csv": str(long_csv),
        "left_binary_training_csv": str(left_csv),
        "right_binary_training_csv": str(right_csv),
        "source_ternary_counts": count_field(wide_rows, "source_ternary_label"),
        "left_binary_counts": count_field(left_rows, "side_training_label"),
        "right_binary_counts": count_field(right_rows, "side_training_label"),
        "training_use_status_counts": count_field(wide_rows, "training_use_status"),
        "policy_note": (
            "Side binary labels are derived from existing lateralized project labels. "
            "They are suitable for a representation-learning experiment, not for medical diagnosis."
        ),
    }
    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, default=Path("artifacts/full-scan-ai-review-v1/full_scan_ai_review_labels.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/side-aware-labels-v1"))
    parser.add_argument(
        "--include-unclear-as-negative",
        action="store_true",
        help="Include no-clear ternary rows as negative examples for both sides.",
    )
    args = parser.parse_args()
    print(json.dumps(build(args.input_csv, args.out_dir, args.include_unclear_as_negative), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
