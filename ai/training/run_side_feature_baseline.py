from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


LABELS = {"negative": 0, "positive": 1}


def read_rows(path: Path, side: str) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [
            row
            for row in csv.DictReader(handle)
            if row.get("target_side") == side
            and row.get("side_training_label") in LABELS
            and row.get("training_use_status", "").startswith("include")
        ]


def patient_folds(rows: list[dict[str, str]], folds: int, seed: int) -> list[list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row.get("patient_id", ""), []).append(row)
    by_label: dict[str, list[list[dict[str, str]]]] = {label: [] for label in LABELS}
    for group in grouped.values():
        label = Counter(row["side_training_label"] for row in group).most_common(1)[0][0]
        by_label[label].append(group)
    rng = random.Random(seed)
    fold_groups: list[list[list[dict[str, str]]]] = [[] for _ in range(folds)]
    for groups in by_label.values():
        rng.shuffle(groups)
        for index, group in enumerate(groups):
            fold_groups[index % folds].append(group)
    result: list[list[dict[str, str]]] = []
    for groups in fold_groups:
        fold_rows = [row for group in groups for row in group]
        rng.shuffle(fold_rows)
        result.append(fold_rows)
    return result


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["side_training_label"] for row in rows))


def feature_score(row: dict[str, str], side: str) -> float:
    left = float(row.get("full_scan_left_median_score") or 0.0)
    right = float(row.get("full_scan_right_median_score") or 0.0)
    if side == "left":
        return right - left
    if side == "right":
        return left - right
    raise ValueError(side)


def matrix_at_threshold(rows: list[dict[str, str]], side: str, threshold: float) -> list[list[int]]:
    matrix = [[0, 0], [0, 0]]
    for row in rows:
        truth = LABELS[row["side_training_label"]]
        pred = 1 if feature_score(row, side) >= threshold else 0
        matrix[truth][pred] += 1
    return matrix


def metrics(matrix: list[list[int]]) -> dict[str, float | None]:
    tn, fp = matrix[0]
    fn, tp = matrix[1]
    accuracy = (tn + tp) / max(1, tn + fp + fn + tp)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    specificity = tn / (tn + fp) if (tn + fp) else None
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    balanced = (recall + specificity) / 2 if recall is not None and specificity is not None else None
    return {
        "accuracy": accuracy,
        "precision_positive": precision,
        "recall_positive": recall,
        "specificity_negative": specificity,
        "f1_positive": f1,
        "balanced_accuracy": balanced,
    }


def choose_threshold(rows: list[dict[str, str]], side: str, objective: str) -> tuple[float, dict[str, float | None]]:
    scores = sorted(set(feature_score(row, side) for row in rows))
    candidates = [min(scores) - 1.0] + scores + [max(scores) + 1.0]
    best_threshold = 0.0
    best_metrics: dict[str, float | None] = {}
    best_value = -1.0
    for threshold in candidates:
        item = metrics(matrix_at_threshold(rows, side, threshold))
        value = item.get(objective)
        score = value if value is not None else -1.0
        if score > best_value:
            best_value = score
            best_threshold = threshold
            best_metrics = item
    return best_threshold, best_metrics


def add_matrices(left: list[list[int]], right: list[list[int]]) -> list[list[int]]:
    return [[left[i][j] + right[i][j] for j in range(2)] for i in range(2)]


def numeric_stats(values: list[float | None]) -> dict[str, float | None]:
    clean = [value for value in values if value is not None]
    if not clean:
        return {"mean": None, "std": None, "min": None, "max": None}
    return {"mean": mean(clean), "std": pstdev(clean) if len(clean) > 1 else 0.0, "min": min(clean), "max": max(clean)}


def write_predictions(path: Path, rows: list[dict[str, str]], side: str, threshold: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["patient_id", "series_uid", "true_label", "feature_score", "threshold", "pred_label"],
        )
        writer.writeheader()
        for row in rows:
            score = feature_score(row, side)
            pred = "positive" if score >= threshold else "negative"
            writer.writerow(
                {
                    "patient_id": row.get("patient_id", ""),
                    "series_uid": row.get("series_uid", ""),
                    "true_label": row["side_training_label"],
                    "feature_score": score,
                    "threshold": threshold,
                    "pred_label": pred,
                }
            )


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.labels_csv, args.side)
    folds = patient_folds(rows, args.folds, args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    fold_reports: list[dict[str, Any]] = []
    aggregate_matrix = [[0, 0], [0, 0]]
    for fold_index, val_rows in enumerate(folds, start=1):
        train_rows = [row for index, fold_rows in enumerate(folds, start=1) if index != fold_index for row in fold_rows]
        threshold, train_metrics = choose_threshold(train_rows, args.side, args.objective)
        val_matrix = matrix_at_threshold(val_rows, args.side, threshold)
        val_metrics = metrics(val_matrix)
        aggregate_matrix = add_matrices(aggregate_matrix, val_matrix)
        fold_dir = args.out_dir / f"fold_{fold_index:02d}"
        write_predictions(fold_dir / "val_predictions.csv", val_rows, args.side, threshold)
        fold_reports.append(
            {
                "fold": fold_index,
                "train_rows": len(train_rows),
                "val_rows": len(val_rows),
                "train_label_counts": label_counts(train_rows),
                "val_label_counts": label_counts(val_rows),
                "threshold_selected_on_train": threshold,
                "train_metrics_at_threshold": train_metrics,
                "val_confusion_matrix": val_matrix,
                "val_metrics": val_metrics,
            }
        )
    aggregate_metrics = metrics(aggregate_matrix)
    result = {
        "input": "side_feature_threshold_baseline",
        "labels_csv": str(args.labels_csv),
        "target_side": args.side,
        "folds": args.folds,
        "feature_definition": "left score = right_median - left_median; right score = left_median - right_median",
        "threshold_objective": args.objective,
        "total_rows": len(rows),
        "total_label_counts": label_counts(rows),
        "fold_reports": fold_reports,
        "aggregate_confusion_matrix": aggregate_matrix,
        "aggregate_metrics": aggregate_metrics,
        "f1_positive_stats": numeric_stats([item["val_metrics"].get("f1_positive") for item in fold_reports]),
        "balanced_accuracy_stats": numeric_stats([item["val_metrics"].get("balanced_accuracy") for item in fold_reports]),
    }
    (args.out_dir / "feature_baseline_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/side-aware-labels-v1/side_binary_long_labels.csv"))
    parser.add_argument("--side", choices=["left", "right"], required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--objective", choices=["f1_positive", "balanced_accuracy"], default="balanced_accuracy")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
