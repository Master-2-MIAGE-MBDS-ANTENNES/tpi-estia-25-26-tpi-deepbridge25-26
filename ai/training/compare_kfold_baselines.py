from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def fmt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def experiment_name(path: Path) -> str:
    return path.name


def threshold_metrics(kfold_dir: Path, objective: str) -> dict[str, Any]:
    path = kfold_dir / f"threshold_summary_{objective}.json"
    if not path.exists():
        return {}
    data = read_json(path)
    return data.get("aggregate_metrics_at_threshold", {})


def binary_metrics(matrix: list[list[int]]) -> dict[str, float | None]:
    if len(matrix) != 2 or any(len(row) != 2 for row in matrix):
        return {}
    tn, fp = matrix[0]
    fn, tp = matrix[1]
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    specificity = tn / (tn + fp) if (tn + fp) else None
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    balanced = (recall + specificity) / 2 if recall is not None and specificity is not None else None
    return {
        "precision_positive": precision,
        "recall_positive": recall,
        "specificity_negative": specificity,
        "f1_positive": f1,
        "balanced_accuracy": balanced,
    }


def summarize_dir(kfold_dir: Path) -> dict[str, Any]:
    summary_path = kfold_dir / "kfold_summary.json"
    ensemble_path = kfold_dir / "ensemble_summary.json"
    if not summary_path.exists() and ensemble_path.exists():
        return summarize_ensemble_dir(kfold_dir)
    if not summary_path.exists():
        raise FileNotFoundError(f"Missing kfold_summary.json in {kfold_dir}")
    data = read_json(summary_path)
    first_fold_summary = kfold_dir / "fold_01" / "summary.json"
    first_fold = read_json(first_fold_summary) if first_fold_summary.exists() else {}
    matrix = data.get("aggregate_confusion_matrix", [])
    binary = data.get("aggregate_binary_metrics") or binary_metrics(matrix)
    f1_threshold = threshold_metrics(kfold_dir, "f1_positive")
    balanced_threshold = threshold_metrics(kfold_dir, "balanced_accuracy")
    return {
        "experiment": experiment_name(kfold_dir),
        "side": data.get("target_side", ""),
        "encoder": data.get("encoder", data.get("backbone", first_fold.get("model", ""))),
        "pooling": data.get("pooling", ""),
        "spatial_crop": data.get("spatial_crop", first_fold.get("spatial_crop", "center")),
        "normalization": data.get("normalization", ""),
        "folds": data.get("folds", ""),
        "rows": data.get("total_rows", ""),
        "confusion_matrix": json.dumps(matrix, separators=(",", ":")),
        "f1_positive": binary.get("f1_positive"),
        "balanced_accuracy": binary.get("balanced_accuracy", data.get("aggregate_balanced_accuracy")),
        "recall_positive": binary.get("recall_positive"),
        "specificity_negative": binary.get("specificity_negative"),
        "roc_auc_mean": data.get("roc_auc_stats", {}).get("mean"),
        "threshold_f1_positive": f1_threshold.get("f1_positive"),
        "threshold_f1_balanced_accuracy": f1_threshold.get("balanced_accuracy"),
        "threshold_balanced_positive_f1": balanced_threshold.get("f1_positive"),
        "threshold_balanced_accuracy": balanced_threshold.get("balanced_accuracy"),
    }


def summarize_ensemble_dir(ensemble_dir: Path) -> dict[str, Any]:
    data = read_json(ensemble_dir / "ensemble_summary.json")
    default = data.get("aggregate_default_threshold", {})
    matrix = default.get("confusion_matrix", [])
    binary = binary_metrics(matrix)
    members = data.get("ensemble_members", [])
    return {
        "experiment": experiment_name(ensemble_dir),
        "side": "right" if "right" in ensemble_dir.name else "",
        "encoder": f"ensemble[{len(members)}]",
        "pooling": "",
        "spatial_crop": "",
        "normalization": "",
        "folds": data.get("folds", ""),
        "rows": data.get("total_val_rows", ""),
        "confusion_matrix": json.dumps(matrix, separators=(",", ":")),
        "f1_positive": binary.get("f1_positive"),
        "balanced_accuracy": binary.get("balanced_accuracy"),
        "recall_positive": binary.get("recall_positive"),
        "specificity_negative": binary.get("specificity_negative"),
        "roc_auc_mean": data.get("aggregate_roc_auc"),
        "threshold_f1_positive": None,
        "threshold_f1_balanced_accuracy": None,
        "threshold_balanced_positive_f1": None,
        "threshold_balanced_accuracy": None,
    }


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "experiment",
        "side",
        "encoder",
        "pooling",
        "spatial_crop",
        "normalization",
        "f1_positive",
        "balanced_accuracy",
        "roc_auc_mean",
        "threshold_balanced_accuracy",
    ]
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(fmt(row.get(column)) for column in columns) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kfold_dirs", nargs="+", type=Path)
    parser.add_argument("--out-csv", type=Path, default=Path("outputs/training/baseline_comparison.csv"))
    parser.add_argument("--out-md", type=Path, default=Path("outputs/training/baseline_comparison.md"))
    args = parser.parse_args()

    rows = [summarize_dir(path) for path in args.kfold_dirs]
    rows.sort(key=lambda row: (row.get("balanced_accuracy") is None, -(row.get("balanced_accuracy") or -1)))
    write_csv(rows, args.out_csv)
    write_markdown(rows, args.out_md)
    print(json.dumps({"rows": rows, "out_csv": str(args.out_csv), "out_md": str(args.out_md)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
