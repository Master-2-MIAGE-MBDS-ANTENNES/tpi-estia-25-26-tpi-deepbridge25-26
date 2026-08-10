from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


SIDE_ZH = {
    "image_left": "左侧",
    "image_right": "右侧",
    "no_clear_side_proxy": "未见明确偏侧",
}

GRADE_ZH = {
    "high_asymmetry_proxy": "高不对称",
    "medium_asymmetry_proxy": "中等不对称",
    "low_asymmetry_proxy": "低不对称",
}

TERNARY_ZH = {
    "suspected_left_stenosis_signal": "左侧疑似明显狭窄信号",
    "suspected_right_stenosis_signal": "右侧疑似明显狭窄信号",
    "no_clear_lateralized_stenosis_signal": "未见明确偏侧狭窄信号",
}

DERIVED_SERIES_KEYWORDS = (
    " MIP",
    "MIP",
    " SAG",
    "SAG ",
    " COR",
    "COR ",
    "CRANE",
    "C SPINE",
    "THICK AXIALS",
)


def as_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def as_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except Exception:
        return default


def split_training_label(label: str) -> tuple[str, str]:
    if "__" not in label:
        return "no_clear_side_proxy", "low_asymmetry_proxy"
    side, grade = label.split("__", 1)
    return side, grade


def review_priority(row: dict[str, str]) -> str:
    status, _ = training_use_status(row)
    if status.startswith("exclude"):
        return "P0_check_excluded_series"

    side, grade = split_training_label(row.get("ml_training_label", ""))
    usable = as_int(row.get("usable_slice_count"))
    score = as_float(row.get("image_asymmetry_proxy_score"))

    if side != "no_clear_side_proxy" and grade == "high_asymmetry_proxy":
        return "P1_check_high_asymmetry_side"
    if side == "no_clear_side_proxy" and grade == "medium_asymmetry_proxy":
        return "P2_check_ambiguous_medium_asymmetry"
    if score < 0.05:
        return "P4_low_signal_for_training"
    return "P3_check_sample"


def training_use_status(row: dict[str, str]) -> tuple[str, str]:
    desc = (row.get("series_description") or "").upper()
    usable = as_int(row.get("usable_slice_count"))
    side, grade = split_training_label(row.get("ml_training_label", ""))

    matched = [keyword.strip() for keyword in DERIVED_SERIES_KEYWORDS if keyword in desc]
    if matched:
        return "exclude_non_axial_or_derived_series", f"series_description contains {', '.join(sorted(set(matched)))}"
    if usable < 6:
        return "exclude_low_usable_slices", f"only {usable} usable slices"
    if side == "no_clear_side_proxy" and grade == "low_asymmetry_proxy":
        return "include_low_asymmetry_control", "left/right scores are close; keep as a weak low-asymmetry control class"
    return "include_training_candidate", "image-derived weak label has enough usable slices and no derived-view keyword"


def ternary_label(row: dict[str, str]) -> tuple[str, str]:
    side, grade = split_training_label(row.get("ml_training_label", ""))
    if side == "image_left" and grade in {"high_asymmetry_proxy", "medium_asymmetry_proxy"}:
        return "suspected_left_stenosis_signal", "left side has lower vessel-window signal than right side"
    if side == "image_right" and grade in {"high_asymmetry_proxy", "medium_asymmetry_proxy"}:
        return "suspected_right_stenosis_signal", "right side has lower vessel-window signal than left side"
    return "no_clear_lateralized_stenosis_signal", "no strong lateralized vessel-window asymmetry was selected"


def reason_zh(row: dict[str, str]) -> str:
    side, grade = split_training_label(row.get("ml_training_label", ""))
    left = as_float(row.get("median_left_score"))
    right = as_float(row.get("median_right_score"))
    ratio = as_float(row.get("ratio_weaker_to_stronger"), 1.0)
    asym = as_float(row.get("image_asymmetry_proxy_score"))
    usable = as_int(row.get("usable_slice_count"))
    selected = row.get("selected_slice_indices", "")

    if side == "image_left":
        side_reason = "左侧 vessel-window 候选血管信号低于右侧，因此把左侧作为疑似偏侧。"
    elif side == "image_right":
        side_reason = "右侧 vessel-window 候选血管信号低于左侧，因此把右侧作为疑似偏侧。"
    else:
        side_reason = "左右两侧 vessel-window 候选血管信号差距较小，因此暂不强行指定疑似偏侧。"

    return (
        f"训练弱标签为 {row.get('ml_training_label', '')}（{SIDE_ZH.get(side, side)}，"
        f"{GRADE_ZH.get(grade, grade)}）。脚本只使用 DICOM 图像像素：在有用切片 {usable} 张中，"
        f"选取不对称较明显的层 {selected or '未记录'} 汇总；左侧中位分数 {left:.1f}，"
        f"右侧中位分数 {right:.1f}，弱侧/强侧比例 {ratio:.3f}，不对称分数 {asym:.3f}。"
        f"{side_reason}这是一版用于启动监督学习的数据弱标签，不是医学诊断。"
    )


def compact_review_row(row: dict[str, str]) -> dict[str, str]:
    return {
        "patient_id": row.get("patient_id", ""),
        "series_description": row.get("series_description", ""),
        "ml_training_label": row.get("ml_training_label", ""),
        "ternary_training_label": row.get("ternary_training_label", ""),
        "ternary_training_label_zh": row.get("ternary_training_label_zh", ""),
        "ternary_training_reason": row.get("ternary_training_reason", ""),
        "ml_suspected_side": row.get("ml_suspected_side", ""),
        "ml_asymmetry_grade": row.get("ml_asymmetry_grade", ""),
        "image_asymmetry_proxy_score": row.get("image_asymmetry_proxy_score", ""),
        "median_left_score": row.get("median_left_score", ""),
        "median_right_score": row.get("median_right_score", ""),
        "usable_slice_count": row.get("usable_slice_count", ""),
        "selected_slice_indices": row.get("selected_slice_indices", ""),
        "training_use_status": row.get("training_use_status", ""),
        "training_use_reason": row.get("training_use_reason", ""),
        "review_priority": row.get("review_priority", ""),
        "weak_label_reason_zh": row.get("weak_label_reason_zh", ""),
        "evidence_png": row.get("evidence_png", ""),
        "evidence_json": row.get("evidence_json", ""),
        "series_uid": row.get("series_uid", ""),
    }


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_csv(args.labels_csv)
    for row in rows:
        status, status_reason = training_use_status(row)
        tri_label, tri_reason = ternary_label(row)
        row["training_use_status"] = status
        row["training_use_reason"] = status_reason
        row["ternary_training_label"] = tri_label
        row["ternary_training_label_zh"] = TERNARY_ZH.get(tri_label, tri_label)
        row["ternary_training_reason"] = tri_reason
        row["review_priority"] = review_priority(row)
        row["weak_label_reason_zh"] = reason_zh(row)

    enriched_csv = args.out_dir / "image_weak_stenosis_labels_zh_review.csv"
    write_csv(enriched_csv, rows)

    queue_rows = sorted(
        (compact_review_row(row) for row in rows),
        key=lambda row: (
            row["review_priority"],
            -as_float(row["image_asymmetry_proxy_score"]),
            row["patient_id"],
        ),
    )
    queue_csv = args.out_dir / "manual_review_queue.csv"
    write_csv(queue_csv, queue_rows)

    training_rows = [
        compact_review_row(row)
        for row in rows
        if row["training_use_status"].startswith("include")
    ]
    training_csv = args.out_dir / "training_ready_weak_labels.csv"
    write_csv(training_csv, training_rows)

    ternary_rows = [
        compact_review_row(row)
        for row in rows
        if row["training_use_status"].startswith("include")
    ]
    ternary_csv = args.out_dir / "training_ready_ternary_labels.csv"
    write_csv(ternary_csv, ternary_rows)

    counts: dict[str, int] = {}
    ternary_counts: dict[str, int] = {}
    priority_counts: dict[str, int] = {}
    training_use_counts: dict[str, int] = {}
    for row in rows:
        counts[row["ml_training_label"]] = counts.get(row["ml_training_label"], 0) + 1
        if row["training_use_status"].startswith("include"):
            ternary_counts[row["ternary_training_label"]] = ternary_counts.get(row["ternary_training_label"], 0) + 1
        priority_counts[row["review_priority"]] = priority_counts.get(row["review_priority"], 0) + 1
        training_use_counts[row["training_use_status"]] = training_use_counts.get(row["training_use_status"], 0) + 1

    summary = {
        "source_labels_csv": str(args.labels_csv),
        "enriched_csv": str(enriched_csv),
        "manual_review_queue_csv": str(queue_csv),
        "training_ready_csv": str(training_csv),
        "training_ready_ternary_csv": str(ternary_csv),
        "row_count": len(rows),
        "training_ready_count": len(training_rows),
        "ml_training_label_counts": counts,
        "ternary_training_label_counts": ternary_counts,
        "review_priority_counts": priority_counts,
        "training_use_status_counts": training_use_counts,
        "note": (
            "Chinese review fields are derived from the image-only weak-label scores. "
            "Excel sidecar fields, when present, are copied through only as comparison metadata."
        ),
    }
    summary_path = args.out_dir / "review_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
