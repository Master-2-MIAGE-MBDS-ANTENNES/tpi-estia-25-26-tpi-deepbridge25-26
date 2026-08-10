from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


def read_predictions(path: Path) -> tuple[list[int], list[float]]:
    truth: list[int] = []
    probs: list[float] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            truth.append(1 if row["true_label"] == "positive" else 0)
            probs.append(float(row["prob_positive"]))
    return truth, probs


def matrix_at_threshold(truth: list[int], probs: list[float], threshold: float) -> list[list[int]]:
    matrix = [[0, 0], [0, 0]]
    for y, prob in zip(truth, probs):
        pred = 1 if prob >= threshold else 0
        matrix[y][pred] += 1
    return matrix


def metrics(matrix: list[list[int]]) -> dict[str, float | None]:
    tn, fp = matrix[0]
    fn, tp = matrix[1]
    acc = (tn + tp) / max(1, tn + fp + fn + tp)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    specificity = tn / (tn + fp) if (tn + fp) else None
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    balanced = ((recall or 0.0) + (specificity or 0.0)) / 2 if recall is not None and specificity is not None else None
    return {
        "accuracy": acc,
        "precision_positive": precision,
        "recall_positive": recall,
        "specificity_negative": specificity,
        "f1_positive": f1,
        "balanced_accuracy": balanced,
    }


def choose_threshold(truth: list[int], probs: list[float], objective: str) -> tuple[float, dict[str, float | None]]:
    thresholds = sorted(set(probs))
    if not thresholds:
        return 0.5, metrics([[0, 0], [0, 0]])
    candidates = [0.0] + thresholds + [1.0]
    best_threshold = 0.5
    best_metrics: dict[str, float | None] = {}
    best_value = -1.0
    for threshold in candidates:
        item = metrics(matrix_at_threshold(truth, probs, threshold))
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


def run(args: argparse.Namespace) -> dict[str, Any]:
    fold_reports: list[dict[str, Any]] = []
    aggregate_matrix = [[0, 0], [0, 0]]
    for fold_dir in sorted(args.kfold_dir.glob("fold_*")):
        train_truth, train_probs = read_predictions(fold_dir / "train_predictions.csv")
        val_truth, val_probs = read_predictions(fold_dir / "val_predictions.csv")
        threshold, train_metrics = choose_threshold(train_truth, train_probs, args.objective)
        val_matrix = matrix_at_threshold(val_truth, val_probs, threshold)
        val_metrics = metrics(val_matrix)
        aggregate_matrix = add_matrices(aggregate_matrix, val_matrix)
        fold_reports.append(
            {
                "fold": fold_dir.name,
                "threshold_selected_on_train": threshold,
                "threshold_objective": args.objective,
                "train_metrics_at_threshold": train_metrics,
                "val_confusion_matrix_at_threshold": val_matrix,
                "val_metrics_at_threshold": val_metrics,
            }
        )
    aggregate_metrics = metrics(aggregate_matrix)
    result = {
        "kfold_dir": str(args.kfold_dir),
        "threshold_selection": f"threshold selected on each fold train predictions by {args.objective}",
        "fold_reports": fold_reports,
        "aggregate_confusion_matrix_at_threshold": aggregate_matrix,
        "aggregate_metrics_at_threshold": aggregate_metrics,
        "f1_positive_stats": numeric_stats([item["val_metrics_at_threshold"].get("f1_positive") for item in fold_reports]),
        "balanced_accuracy_stats": numeric_stats([item["val_metrics_at_threshold"].get("balanced_accuracy") for item in fold_reports]),
    }
    out_path = args.out_path or (args.kfold_dir / f"threshold_summary_{args.objective}.json")
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kfold_dir", type=Path)
    parser.add_argument("--objective", choices=["f1_positive", "balanced_accuracy"], default="f1_positive")
    parser.add_argument("--out-path", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
