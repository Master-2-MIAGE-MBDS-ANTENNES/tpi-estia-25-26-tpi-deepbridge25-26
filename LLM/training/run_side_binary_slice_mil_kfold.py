from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, pstdev
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_side_binary_dicom_volume_resnet import LABEL_TO_INDEX, binary_metrics, read_rows
from train_side_binary_slice_mil import train


def patient_groups(rows: list[dict[str, str]]) -> list[list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row.get("patient_id", ""), []).append(row)
    return list(grouped.values())


def make_folds(rows: list[dict[str, str]], folds: int, seed: int) -> list[list[dict[str, str]]]:
    grouped_by_label: dict[str, list[list[dict[str, str]]]] = {label: [] for label in LABEL_TO_INDEX}
    for group in patient_groups(rows):
        label = Counter(row["side_training_label"] for row in group).most_common(1)[0][0]
        grouped_by_label[label].append(group)
    rng = random.Random(seed)
    fold_groups: list[list[list[dict[str, str]]]] = [[] for _ in range(folds)]
    for groups in grouped_by_label.values():
        rng.shuffle(groups)
        for index, group in enumerate(groups):
            fold_groups[index % folds].append(group)
    result: list[list[dict[str, str]]] = []
    for groups in fold_groups:
        fold_rows = [row for group in groups for row in group]
        rng.shuffle(fold_rows)
        result.append(fold_rows)
    return result


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["side_training_label"] for row in rows))


def add_matrices(left: list[list[int]], right: list[list[int]]) -> list[list[int]]:
    return [[left[i][j] + right[i][j] for j in range(len(left[i]))] for i in range(len(left))]


def per_class_accuracy(matrix: list[list[int]]) -> dict[str, float | None]:
    index_to_label = {index: label for label, index in LABEL_TO_INDEX.items()}
    result: dict[str, float | None] = {}
    for index, row in enumerate(matrix):
        total = sum(row)
        result[index_to_label[index]] = row[index] / total if total else None
    return result


def balanced_accuracy(per_class: dict[str, float | None]) -> float | None:
    values = [value for value in per_class.values() if value is not None]
    return mean(values) if values else None


def numeric_stats(values: list[float | None]) -> dict[str, float | None]:
    clean = [value for value in values if value is not None]
    if not clean:
        return {"mean": None, "std": None, "min": None, "max": None}
    return {"mean": mean(clean), "std": pstdev(clean) if len(clean) > 1 else 0.0, "min": min(clean), "max": max(clean)}


def summarize_fold(summary: dict[str, Any]) -> dict[str, Any]:
    val_eval = summary.get("val_eval", {})
    per_class = val_eval.get("per_class_accuracy", {})
    return {
        "fold": summary.get("fold"),
        "train_rows": summary.get("train_rows"),
        "val_rows": summary.get("val_rows"),
        "train_label_counts": summary.get("train_label_counts"),
        "val_label_counts": summary.get("val_label_counts"),
        "best_epoch": summary.get("best_epoch"),
        "best_validation_accuracy": summary.get("best_validation_accuracy"),
        "balanced_validation_accuracy": balanced_accuracy(per_class),
        "val_per_class_accuracy": per_class,
        "val_binary_metrics": val_eval.get("binary_metrics", {}),
        "val_roc_auc": val_eval.get("roc_auc"),
        "val_confusion_matrix": val_eval.get("confusion_matrix"),
        "early_stopped": summary.get("early_stopped"),
        "stopped_epoch": summary.get("stopped_epoch"),
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.labels_csv, args.side, args.limit)
    folds = make_folds(rows, args.folds, args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    fold_reports: list[dict[str, Any]] = []
    aggregate_matrix = [[0, 0], [0, 0]]
    for fold_index, val_rows in enumerate(folds, start=1):
        train_rows = [row for index, fold_rows in enumerate(folds, start=1) if index != fold_index for row in fold_rows]
        fold_dir = args.out_dir / f"fold_{fold_index:02d}"
        train_csv = fold_dir / "cv_train.csv"
        val_csv = fold_dir / "cv_val.csv"
        write_rows(train_csv, train_rows)
        write_rows(val_csv, val_rows)
        print(
            json.dumps(
                {
                    "fold": fold_index,
                    "train_rows": len(train_rows),
                    "val_rows": len(val_rows),
                    "train_label_counts": label_counts(train_rows),
                    "val_label_counts": label_counts(val_rows),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        train_args = SimpleNamespace(
            labels_csv=args.labels_csv,
            train_csv=train_csv,
            val_csv=val_csv,
            side=args.side,
            out_dir=fold_dir,
            epochs=args.epochs,
            patience=args.patience,
            batch_size=args.batch_size,
            encoder=args.encoder,
            num_slices=args.num_slices,
            slice_selection=args.slice_selection,
            pooling=args.pooling,
            spatial_crop=args.spatial_crop,
            normalization=args.normalization,
            image_size=args.image_size,
            max_source_slices=args.max_source_slices,
            lr=args.lr,
            weight_decay=args.weight_decay,
            val_fraction=0.2,
            seed=args.seed + fold_index,
            limit=None,
            num_workers=args.num_workers,
            require_cuda=args.require_cuda,
            freeze_encoder=args.freeze_encoder,
            train_last_block_only=args.train_last_block_only,
            no_class_weights=args.no_class_weights,
            plateau_factor=args.plateau_factor,
            plateau_patience=args.plateau_patience,
        )
        summary = train(train_args)
        summary["fold"] = fold_index
        (fold_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        report = summarize_fold(summary)
        fold_reports.append(report)
        if report["val_confusion_matrix"]:
            aggregate_matrix = add_matrices(aggregate_matrix, report["val_confusion_matrix"])

    aggregate_per_class = per_class_accuracy(aggregate_matrix)
    result = {
        "input": "side_binary_slice_mil_kfold",
        "encoder": args.encoder,
        "normalization": args.normalization,
        "pooling": args.pooling,
        "spatial_crop": args.spatial_crop,
        "labels_csv": str(args.labels_csv),
        "target_side": args.side,
        "folds": args.folds,
        "split_strategy": "patient_level_stratified_kfold_by_side_binary_label",
        "total_rows": len(rows),
        "total_label_counts": label_counts(rows),
        "fold_reports": fold_reports,
        "aggregate_confusion_matrix": aggregate_matrix,
        "aggregate_per_class_accuracy": aggregate_per_class,
        "aggregate_binary_metrics": binary_metrics(aggregate_matrix),
        "aggregate_balanced_accuracy": balanced_accuracy(aggregate_per_class),
        "best_validation_accuracy_stats": numeric_stats([item["best_validation_accuracy"] for item in fold_reports]),
        "balanced_validation_accuracy_stats": numeric_stats([item["balanced_validation_accuracy"] for item in fold_reports]),
        "f1_positive_stats": numeric_stats([item.get("val_binary_metrics", {}).get("f1_positive") for item in fold_reports]),
        "roc_auc_stats": numeric_stats([item.get("val_roc_auc") for item in fold_reports]),
    }
    (args.out_dir / "kfold_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/side-aware-labels-v1/side_binary_long_labels.csv"))
    parser.add_argument("--side", choices=["left", "right"], required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--patience", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument(
        "--encoder",
        choices=[
            "resnet18",
            "resnet50",
            "radimagenet_resnet50",
            "densenet121",
            "radimagenet_densenet121",
            "efficientnet_b0",
            "convnext_tiny",
        ],
        default="resnet18",
    )
    parser.add_argument("--num-slices", type=int, default=16)
    parser.add_argument("--slice-selection", choices=["uniform", "top_asymmetry", "evidence"], default="uniform")
    parser.add_argument("--pooling", choices=["attention", "mean", "max"], default="attention")
    parser.add_argument("--spatial-crop", choices=["center", "target_side_half", "contralateral_side_half"], default="center")
    parser.add_argument("--normalization", choices=["none", "imagenet", "radimagenet"], default="none")
    parser.add_argument("--image-size", type=int, default=160)
    parser.add_argument("--max-source-slices", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--require-cuda", action="store_true")
    parser.add_argument("--freeze-encoder", action="store_true")
    parser.add_argument("--train-last-block-only", action="store_true")
    parser.add_argument("--no-class-weights", action="store_true")
    parser.add_argument("--plateau-factor", type=float, default=0.5)
    parser.add_argument("--plateau-patience", type=int, default=2)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
