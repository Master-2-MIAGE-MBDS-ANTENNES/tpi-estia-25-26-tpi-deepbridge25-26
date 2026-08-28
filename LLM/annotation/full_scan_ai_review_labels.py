from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_full_scan_review import infer_series_files, load_payload, project_path, read_hu, safe_name


TRAINING_LABELS = {
    "no_clear_lateralized_stenosis_signal",
    "suspected_left_stenosis_signal",
    "suspected_right_stenosis_signal",
}


FIELDNAMES = [
    "review_row_index",
    "patient_id",
    "series_uid",
    "series_description",
    "auto_ternary_label",
    "old_candidate_sheet_label",
    "full_scan_review_label",
    "full_scan_review_confidence",
    "full_scan_review_scope",
    "full_scan_review_accessible",
    "full_scan_slice_count",
    "reviewed_slice_count",
    "usable_slice_count",
    "full_scan_selected_slice_indices",
    "full_scan_left_median_score",
    "full_scan_right_median_score",
    "full_scan_ratio_weaker_to_stronger",
    "full_scan_asymmetry_score",
    "full_scan_review_reason",
    "full_scan_review_notes",
    "train_recommendation",
    "needs_expert_review",
    "reviewer",
    "reviewed_at",
    "review_basis",
    "evidence_json",
    "full_scan_case_dir",
    "full_scan_index",
]


def max_window_sum(mask: np.ndarray, window: int = 11) -> tuple[int, tuple[int, int]]:
    if mask.size == 0:
        return 0, (0, 0)
    arr = mask.astype(np.int32)
    padded = np.pad(arr, ((1, 0), (1, 0)), mode="constant")
    integral = padded.cumsum(axis=0).cumsum(axis=1)
    h, w = arr.shape
    if h < window or w < window:
        total = int(arr.sum())
        return total, (w // 2, h // 2)
    sums = (
        integral[window:, window:]
        - integral[:-window, window:]
        - integral[window:, :-window]
        + integral[:-window, :-window]
    )
    y, x = np.unravel_index(int(np.argmax(sums)), sums.shape)
    return int(sums[y, x]), (int(x + window // 2), int(y + window // 2))


def score_slice(hu: np.ndarray) -> dict[str, Any]:
    h, w = hu.shape
    y0, y1 = int(h * 0.18), int(h * 0.86)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    mid = (x0 + x1) // 2
    vessel = (hu >= 140) & (hu <= 650)
    body = hu > -500
    bone = hu > 750
    air = hu < -700
    body_fraction = float(body.mean())
    bone_fraction = float(bone.mean())
    air_fraction = float(air.mean())
    left_roi = vessel[y0:y1, x0:mid]
    right_roi = vessel[y0:y1, mid:x1]
    left_score, _ = max_window_sum(left_roi)
    right_score, _ = max_window_sum(right_roi)
    stronger = max(left_score, right_score)
    weaker = min(left_score, right_score)
    ratio = weaker / stronger if stronger > 0 else 1.0
    asymmetry = 1.0 - ratio if stronger > 0 else 0.0
    return {
        "left_score": left_score,
        "right_score": right_score,
        "body_fraction": body_fraction,
        "bone_fraction": bone_fraction,
        "air_fraction": air_fraction,
        "stronger_score": stronger,
        "ratio_weaker_to_stronger": ratio,
        "asymmetry": asymmetry,
        "is_usable": stronger >= 25 and 0.08 < body_fraction < 0.78 and bone_fraction < 0.30 and air_fraction < 0.72,
    }


def read_rows(path: Path, limit: int | None, start_row: int) -> list[tuple[int, dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    indexed = [(index, row) for index, row in enumerate(rows, start=1) if index >= start_row]
    if limit is not None:
        indexed = indexed[:limit]
    return indexed


def grade_label(ratio: float, signal: float, usable_count: int, asymmetry: float) -> tuple[str, str, str]:
    if usable_count < 4 or signal < 25:
        return "unreviewable_low_signal", "low", "exclude_from_training"
    if ratio >= 0.80 or asymmetry < 0.20:
        return "no_clear_lateralized_stenosis_signal", "medium", "candidate_low_asymmetry_control_only"
    if ratio >= 0.65:
        return "no_clear_lateralized_stenosis_signal", "medium", "candidate_low_asymmetry_control_only"
    confidence = "high" if usable_count >= 12 and ratio < 0.55 else "medium"
    return "lateralized", confidence, "candidate_side_aware_training"


def summarize_full_scan(scores: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [score for score in scores if score.get("is_usable")]
    if len(usable) < 4:
        return {
            "label": "unreviewable_low_signal",
            "confidence": "low",
            "train_recommendation": "exclude_from_training",
            "selected_indices": [],
            "left_median": "",
            "right_median": "",
            "ratio": "",
            "asymmetry": "",
            "usable_count": len(usable),
        }

    evidence = sorted(usable, key=lambda item: (float(item["asymmetry"]), int(item["stronger_score"])), reverse=True)[
        : min(16, len(usable))
    ]
    left_values = np.array([float(item["left_score"]) for item in evidence], dtype=np.float32)
    right_values = np.array([float(item["right_score"]) for item in evidence], dtype=np.float32)
    left_med = float(np.median(left_values))
    right_med = float(np.median(right_values))
    stronger = max(left_med, right_med)
    weaker = min(left_med, right_med)
    ratio = weaker / stronger if stronger > 0 else 1.0
    asymmetry = 1.0 - ratio if stronger > 0 else 0.0
    label_kind, confidence, train_recommendation = grade_label(ratio, stronger, len(usable), asymmetry)
    if label_kind == "lateralized":
        label = "suspected_left_stenosis_signal" if left_med < right_med else "suspected_right_stenosis_signal"
    else:
        label = label_kind
    return {
        "label": label,
        "confidence": confidence,
        "train_recommendation": train_recommendation,
        "selected_indices": [str(item["series_index"]) for item in evidence],
        "left_median": round(left_med, 3),
        "right_median": round(right_med, 3),
        "ratio": round(float(ratio), 4),
        "asymmetry": round(float(asymmetry), 4),
        "usable_count": len(usable),
    }


def reason(row: dict[str, str], summary: dict[str, Any], total: int, reviewed: int) -> str:
    selected = ";".join(summary["selected_indices"]) or "none"
    label = summary["label"]
    if label == "suspected_left_stenosis_signal":
        conclusion = "the left vessel-window candidate signal is weaker, so a suspected left-sided signal is recorded"
    elif label == "suspected_right_stenosis_signal":
        conclusion = "the right vessel-window candidate signal is weaker, so a suspected right-sided signal is recorded"
    elif label == "no_clear_lateralized_stenosis_signal":
        conclusion = "the left/right candidate difference is not stable or strong enough, so no clear lateralized signal is recorded"
    else:
        conclusion = "the usable candidate signal is insufficient, so this case is not suitable for training"
    return (
        f"Full-scan AI review: {total} slices were accessible and {reviewed} were read/scored; "
        f"{summary['usable_count']} usable slices remained. Evidence slice indices={selected}. "
        f"Median left vessel-window score={summary['left_median']}; median right score={summary['right_median']}; "
        f"weaker/stronger ratio={summary['ratio']}; asymmetry={summary['asymmetry']}. {conclusion}. "
        "This is a non-expert AI review and weak label, not a medical diagnosis."
    )


def review_row(row: dict[str, str], out_dir: Path, index: int, reviewed_at: str) -> dict[str, str]:
    payload = load_payload(row)
    files = infer_series_files(payload)
    scores: list[dict[str, Any]] = []
    errors = 0
    for slice_index, path in enumerate(files, start=1):
        try:
            score = score_slice(read_hu(path))
            score["series_index"] = slice_index
            scores.append(score)
        except Exception:
            errors += 1
    summary = summarize_full_scan(scores)
    case_id = f"{safe_name(row.get('patient_id', 'unknown'))}__{safe_name(row.get('series_uid', 'unknown'))}"
    case_dir = out_dir / "cases" / case_id
    return {
        "review_row_index": str(index),
        "patient_id": row.get("patient_id", ""),
        "series_uid": row.get("series_uid", ""),
        "series_description": row.get("series_description", ""),
        "auto_ternary_label": row.get("auto_ternary_label", ""),
        "old_candidate_sheet_label": row.get("manual_ai_review_label", ""),
        "full_scan_review_label": summary["label"] if summary["label"] in TRAINING_LABELS else "",
        "full_scan_review_confidence": summary["confidence"],
        "full_scan_review_scope": "reviewed_all_slices",
        "full_scan_review_accessible": "yes",
        "full_scan_slice_count": str(len(files)),
        "reviewed_slice_count": str(len(scores)),
        "usable_slice_count": str(summary["usable_count"]),
        "full_scan_selected_slice_indices": ";".join(summary["selected_indices"]),
        "full_scan_left_median_score": str(summary["left_median"]),
        "full_scan_right_median_score": str(summary["right_median"]),
        "full_scan_ratio_weaker_to_stronger": str(summary["ratio"]),
        "full_scan_asymmetry_score": str(summary["asymmetry"]),
        "full_scan_review_reason": reason(row, summary, len(files), len(scores)),
        "full_scan_review_notes": f"read_errors={errors}",
        "train_recommendation": summary["train_recommendation"],
        "needs_expert_review": "true",
        "reviewer": "codex_ai_non_expert_full_scan_review",
        "reviewed_at": reviewed_at,
        "review_basis": "programmatic full-scan DICOM HU review; all readable slices scored, evidence slices recorded",
        "evidence_json": row.get("evidence_json", ""),
        "full_scan_case_dir": "",
        "full_scan_index": "",
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.input_csv, args.limit, args.start_row)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    output_csv = args.out_dir / "full_scan_ai_review_labels.csv"
    reviewed_indices: set[str] = set()
    if args.resume and output_csv.exists():
        with output_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            reviewed_indices = {row.get("review_row_index", "") for row in csv.DictReader(handle)}
    written = 0
    errors: list[dict[str, str]] = []
    append = args.resume and output_csv.exists()
    with output_csv.open("a" if append else "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        if not append:
            writer.writeheader()
        for index, row in rows:
            if str(index) in reviewed_indices:
                continue
            try:
                reviewed = review_row(row, args.out_dir, index, args.reviewed_at)
                writer.writerow(reviewed)
                handle.flush()
                written += 1
                print(json.dumps({"row": index, "patient_id": reviewed["patient_id"], "label": reviewed["full_scan_review_label"], "reviewed_slice_count": reviewed["reviewed_slice_count"]}, ensure_ascii=False), flush=True)
            except Exception as exc:
                error = {
                    "review_row_index": str(index),
                    "patient_id": row.get("patient_id", ""),
                    "series_uid": row.get("series_uid", ""),
                    "error": f"{type(exc).__name__}: {exc}",
                }
                errors.append(error)
                print(json.dumps(error, ensure_ascii=False), flush=True)
    error_csv = args.out_dir / "full_scan_ai_review_errors.csv"
    if errors:
        with error_csv.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(errors[0].keys()))
            writer.writeheader()
            writer.writerows(errors)
    summary = {
        "input_csv": str(args.input_csv),
        "output_csv": str(output_csv),
        "row_count": len(rows),
        "newly_reviewed_count": written,
        "existing_reviewed_count": len(reviewed_indices),
        "error_count": len(errors),
        "error_csv": str(error_csv) if errors else "",
        "review_basis": "all readable slices in each candidate series are scored; full_scan_slice_count and reviewed_slice_count are recorded",
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, default=Path("artifacts/manual-review-v1/manual_ai_review_labels.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/full-scan-ai-review-v1"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--start-row", type=int, default=1)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--reviewed-at", default="2026-07-07")
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
