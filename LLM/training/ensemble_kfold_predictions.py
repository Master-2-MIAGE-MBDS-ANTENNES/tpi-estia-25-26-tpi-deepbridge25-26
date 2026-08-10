from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from statistics import mean, pstdev
from typing import Any

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from train_side_binary_dicom_volume_resnet import LABEL_TO_INDEX, binary_metrics, roc_curve


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def row_key(row: dict[str, str]) -> str:
    return "|".join(
        [
            row.get("patient_id", ""),
            row.get("series_uid", ""),
            row.get("target_side", ""),
            row.get("evidence_json", ""),
        ]
    )


def read_fold_predictions(kfold_dir: Path, fold_name: str, split: str) -> dict[str, dict[str, Any]]:
    rows = read_csv(kfold_dir / fold_name / f"cv_{split}.csv")
    predictions = read_csv(kfold_dir / fold_name / f"{split}_predictions.csv")
    if len(rows) != len(predictions):
        raise RuntimeError(
            f"Row count mismatch for {kfold_dir / fold_name}: "
            f"{len(rows)} rows vs {len(predictions)} predictions"
        )
    result: dict[str, dict[str, Any]] = {}
    for row, pred in zip(rows, predictions):
        key = row_key(row)
        label = row["side_training_label"]
        if label != pred["true_label"]:
            raise RuntimeError(
                f"Label mismatch in {kfold_dir / fold_name} for {key}: "
                f"{label!r} vs {pred['true_label']!r}"
            )
        result[key] = {
            "key": key,
            "patient_id": row.get("patient_id", ""),
            "series_uid": row.get("series_uid", ""),
            "target_side": row.get("target_side", ""),
            "true_label": label,
            "truth": LABEL_TO_INDEX[label],
            "prob_positive": float(pred["prob_positive"]),
        }
    return result


def common_fold_names(kfold_dirs: list[Path]) -> list[str]:
    names: set[str] | None = None
    for directory in kfold_dirs:
        current = {path.name for path in directory.glob("fold_*") if path.is_dir()}
        names = current if names is None else names & current
    if not names:
        raise RuntimeError("No common fold_* directories found.")
    return sorted(names)


def average_split(kfold_dirs: list[Path], fold_name: str, split: str) -> list[dict[str, Any]]:
    per_model = [read_fold_predictions(directory, fold_name, split) for directory in kfold_dirs]
    common_keys = set(per_model[0])
    for model_predictions in per_model[1:]:
        common_keys &= set(model_predictions)
    if not common_keys:
        raise RuntimeError(f"No common {split} rows for {fold_name}.")
    averaged: list[dict[str, Any]] = []
    for key in sorted(common_keys):
        items = [model_predictions[key] for model_predictions in per_model]
        labels = {item["true_label"] for item in items}
        if len(labels) != 1:
            raise RuntimeError(f"Truth label mismatch for {fold_name}/{key}: {labels}")
        first = items[0]
        averaged.append(
            {
                "fold": fold_name,
                "key": key,
                "patient_id": first["patient_id"],
                "series_uid": first["series_uid"],
                "target_side": first["target_side"],
                "true_label": first["true_label"],
                "truth": first["truth"],
                "prob_positive": mean(item["prob_positive"] for item in items),
                "model_count": len(items),
            }
        )
    return averaged


def confusion_at_threshold(rows: list[dict[str, Any]], threshold: float) -> list[list[int]]:
    matrix = [[0, 0], [0, 0]]
    for row in rows:
        pred = 1 if row["prob_positive"] >= threshold else 0
        matrix[int(row["truth"])][pred] += 1
    return matrix


def metrics_at_threshold(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    matrix = confusion_at_threshold(rows, threshold)
    metrics = binary_metrics(matrix)
    correct = matrix[0][0] + matrix[1][1]
    total = sum(sum(item) for item in matrix)
    return {
        "threshold": threshold,
        "confusion_matrix": matrix,
        "accuracy": correct / total if total else None,
        **metrics,
    }


def candidate_thresholds(rows: list[dict[str, Any]]) -> list[float]:
    values = sorted({float(row["prob_positive"]) for row in rows})
    if not values:
        return [0.5]
    thresholds = [0.0, 0.5, 1.0]
    thresholds.extend(values)
    for left, right in zip(values, values[1:]):
        thresholds.append((left + right) / 2.0)
    return sorted(set(thresholds))


def select_threshold(rows: list[dict[str, Any]], objective: str) -> tuple[float, dict[str, Any]]:
    metric_name = "f1_positive" if objective == "f1_positive" else "balanced_accuracy"
    best_threshold = 0.5
    best_metrics = metrics_at_threshold(rows, best_threshold)
    best_score = best_metrics.get(metric_name)
    for threshold in candidate_thresholds(rows):
        metrics = metrics_at_threshold(rows, threshold)
        score = metrics.get(metric_name)
        if score is None:
            continue
        if best_score is None or score > best_score:
            best_threshold = threshold
            best_metrics = metrics
            best_score = score
    return best_threshold, best_metrics


def add_matrices(left: list[list[int]], right: list[list[int]]) -> list[list[int]]:
    return [[left[row][col] + right[row][col] for col in range(2)] for row in range(2)]


def summarize_metric(values: list[float | None]) -> dict[str, float | None]:
    clean = [value for value in values if value is not None]
    if not clean:
        return {"mean": None, "std": None, "min": None, "max": None}
    return {
        "mean": mean(clean),
        "std": pstdev(clean) if len(clean) > 1 else 0.0,
        "min": min(clean),
        "max": max(clean),
    }


def write_predictions(
    path: Path,
    rows: list[dict[str, Any]],
    fold_reports: list[dict[str, Any]],
) -> None:
    thresholds_by_fold = {
        report["fold"]: {
            "default": 0.5,
            "f1_train": report["f1_threshold_selected_on_train"],
            "balanced_train": report["balanced_threshold_selected_on_train"],
        }
        for report in fold_reports
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "fold",
        "patient_id",
        "series_uid",
        "target_side",
        "true_label",
        "prob_positive",
        "default_threshold",
        "default_pred_label",
        "f1_train_threshold",
        "f1_train_pred_label",
        "balanced_train_threshold",
        "balanced_train_pred_label",
        "model_count",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            thresholds = thresholds_by_fold[row["fold"]]
            writer.writerow(
                {
                    "fold": row["fold"],
                    "patient_id": row["patient_id"],
                    "series_uid": row["series_uid"],
                    "target_side": row["target_side"],
                    "true_label": row["true_label"],
                    "prob_positive": row["prob_positive"],
                    "default_threshold": thresholds["default"],
                    "default_pred_label": "positive"
                    if row["prob_positive"] >= thresholds["default"]
                    else "negative",
                    "f1_train_threshold": thresholds["f1_train"],
                    "f1_train_pred_label": "positive"
                    if row["prob_positive"] >= thresholds["f1_train"]
                    else "negative",
                    "balanced_train_threshold": thresholds["balanced_train"],
                    "balanced_train_pred_label": "positive"
                    if row["prob_positive"] >= thresholds["balanced_train"]
                    else "negative",
                    "model_count": row["model_count"],
                }
            )


def run(args: argparse.Namespace) -> dict[str, Any]:
    kfold_dirs = [path.resolve() for path in args.kfold_dirs]
    fold_names = common_fold_names(kfold_dirs)
    aggregate_default = [[0, 0], [0, 0]]
    aggregate_f1 = [[0, 0], [0, 0]]
    aggregate_balanced = [[0, 0], [0, 0]]
    fold_reports: list[dict[str, Any]] = []
    all_val_rows: list[dict[str, Any]] = []
    warnings: list[str] = []

    for fold_name in fold_names:
        val_rows = average_split(kfold_dirs, fold_name, "val")
        all_val_rows.extend(val_rows)
        train_rows: list[dict[str, Any]] = []
        train_f1_metrics: dict[str, Any] | None = None
        train_balanced_metrics: dict[str, Any] | None = None
        f1_threshold = 0.5
        balanced_threshold = 0.5
        threshold_selection_warning = ""
        try:
            train_rows = average_split(kfold_dirs, fold_name, "train")
            f1_threshold, train_f1_metrics = select_threshold(train_rows, "f1_positive")
            balanced_threshold, train_balanced_metrics = select_threshold(train_rows, "balanced_accuracy")
        except RuntimeError as exc:
            threshold_selection_warning = (
                "train threshold selection skipped because train_predictions.csv "
                f"cannot be safely aligned with cv_train.csv: {exc}"
            )
            warnings.append(f"{fold_name}: {threshold_selection_warning}")
        default_metrics = metrics_at_threshold(val_rows, 0.5)
        f1_metrics = metrics_at_threshold(val_rows, f1_threshold)
        balanced_metrics = metrics_at_threshold(val_rows, balanced_threshold)
        aggregate_default = add_matrices(aggregate_default, default_metrics["confusion_matrix"])
        aggregate_f1 = add_matrices(aggregate_f1, f1_metrics["confusion_matrix"])
        aggregate_balanced = add_matrices(aggregate_balanced, balanced_metrics["confusion_matrix"])
        _, auc = roc_curve([row["truth"] for row in val_rows], [row["prob_positive"] for row in val_rows])
        fold_reports.append(
            {
                "fold": fold_name,
                "train_rows": len(train_rows),
                "val_rows": len(val_rows),
                "val_roc_auc": auc,
                "threshold_selection_warning": threshold_selection_warning,
                "default_threshold_metrics": default_metrics,
                "f1_threshold_selected_on_train": f1_threshold,
                "train_metrics_at_f1_threshold": train_f1_metrics,
                "val_metrics_at_f1_threshold": f1_metrics,
                "balanced_threshold_selected_on_train": balanced_threshold,
                "train_metrics_at_balanced_threshold": train_balanced_metrics,
                "val_metrics_at_balanced_threshold": balanced_metrics,
            }
        )

    truth = [row["truth"] for row in all_val_rows]
    prob_positive = [row["prob_positive"] for row in all_val_rows]
    _, aggregate_auc = roc_curve(truth, prob_positive)
    default_metrics = {"confusion_matrix": aggregate_default, **binary_metrics(aggregate_default)}
    f1_metrics = {"confusion_matrix": aggregate_f1, **binary_metrics(aggregate_f1)}
    balanced_metrics = {"confusion_matrix": aggregate_balanced, **binary_metrics(aggregate_balanced)}
    result = {
        "input": "side_binary_slice_mil_ensemble_oof",
        "ensemble_members": [str(path) for path in kfold_dirs],
        "folds": len(fold_names),
        "total_val_rows": len(all_val_rows),
        "aggregate_roc_auc": aggregate_auc,
        "aggregate_default_threshold": default_metrics,
        "aggregate_train_selected_f1_threshold": f1_metrics,
        "aggregate_train_selected_balanced_threshold": balanced_metrics,
        "fold_reports": fold_reports,
        "warnings": warnings,
        "fold_roc_auc_stats": summarize_metric([item["val_roc_auc"] for item in fold_reports]),
        "default_f1_stats": summarize_metric(
            [item["default_threshold_metrics"].get("f1_positive") for item in fold_reports]
        ),
        "default_balanced_accuracy_stats": summarize_metric(
            [item["default_threshold_metrics"].get("balanced_accuracy") for item in fold_reports]
        ),
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "ensemble_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_predictions(args.out_dir / "ensemble_val_predictions.csv", all_val_rows, fold_reports)
    md = [
        "| metric | value |",
        "| --- | --- |",
        f"| members | {len(kfold_dirs)} |",
        f"| rows | {len(all_val_rows)} |",
        f"| default F1 | {default_metrics.get('f1_positive'):.3f} |",
        f"| default balanced accuracy | {default_metrics.get('balanced_accuracy'):.3f} |",
        f"| ROC AUC | {aggregate_auc:.3f} |",
        f"| train-selected F1-threshold F1 | {f1_metrics.get('f1_positive'):.3f} |",
        f"| train-selected F1-threshold balanced accuracy | {f1_metrics.get('balanced_accuracy'):.3f} |",
        f"| train-selected balanced-threshold F1 | {balanced_metrics.get('f1_positive'):.3f} |",
        f"| train-selected balanced-threshold balanced accuracy | {balanced_metrics.get('balanced_accuracy'):.3f} |",
    ]
    (args.out_dir / "ensemble_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kfold_dirs", nargs="+", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
