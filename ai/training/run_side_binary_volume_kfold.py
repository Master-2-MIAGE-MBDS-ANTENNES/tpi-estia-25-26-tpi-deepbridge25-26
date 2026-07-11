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
from train_side_binary_dicom_volume_resnet import LABEL_TO_INDEX, binary_metrics, read_rows, train


def patient_groups(rows: list[dict[str, str]]) -> list[list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row.get("patient_id", ""), []).append(row)
    return list(grouped.values())


def dominant_label(group: list[dict[str, str]]) -> str:
    return Counter(row["side_training_label"] for row in group).most_common(1)[0][0]


def make_patient_stratified_folds(rows: list[dict[str, str]], folds: int, seed: int) -> list[list[dict[str, str]]]:
    grouped_by_label: dict[str, list[list[dict[str, str]]]] = {label: [] for label in LABEL_TO_INDEX}
    for group in patient_groups(rows):
        grouped_by_label[dominant_label(group)].append(group)

    rng = random.Random(seed)
    fold_groups: list[list[list[dict[str, str]]]] = [[] for _ in range(folds)]
    for label_groups in grouped_by_label.values():
        rng.shuffle(label_groups)
        for index, group in enumerate(label_groups):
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
    result: dict[str, float | None] = {}
    index_to_label = {index: label for label, index in LABEL_TO_INDEX.items()}
    for index, row in enumerate(matrix):
        total = sum(row)
        result[index_to_label[index]] = row[index] / total if total else None
    return result


def balanced_accuracy(per_class: dict[str, float | None]) -> float | None:
    values = [value for value in per_class.values() if value is not None]
    return mean(values) if values else None


def summarize_fold(summary: dict[str, Any]) -> dict[str, Any]:
    val_eval = summary.get("val_eval", {})
    per_class = val_eval.get("per_class_accuracy", {})
    binary = val_eval.get("binary_metrics", {})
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
        "val_binary_metrics": binary,
        "val_roc_auc": val_eval.get("roc_auc"),
        "val_confusion_matrix": val_eval.get("confusion_matrix"),
        "early_stopped": summary.get("early_stopped"),
        "stopped_epoch": summary.get("stopped_epoch"),
    }


def numeric_stats(values: list[float | None]) -> dict[str, float | None]:
    clean = [value for value in values if value is not None]
    if not clean:
        return {"mean": None, "std": None, "min": None, "max": None}
    return {
        "mean": mean(clean),
        "std": pstdev(clean) if len(clean) > 1 else 0.0,
        "min": min(clean),
        "max": max(clean),
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.labels_csv, args.side, args.limit)
    if len(rows) < args.folds * 2:
        raise RuntimeError(f"Not enough rows for {args.folds} folds: {len(rows)}")

    folds = make_patient_stratified_folds(rows, args.folds, args.seed)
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
            batch_size=args.batch_size,
            depth=args.depth,
            image_size=args.image_size,
            max_source_slices=args.max_source_slices,
            lr=args.lr,
            weight_decay=args.weight_decay,
            backbone=args.backbone,
            pretrained_path=args.pretrained_path,
            freeze_encoder=args.freeze_encoder,
            val_fraction=0.2,
            seed=args.seed + fold_index,
            limit=None,
            num_workers=args.num_workers,
            require_cuda=args.require_cuda,
            no_class_weights=args.no_class_weights,
            patience=args.patience,
            lr_scheduler=args.lr_scheduler,
            plateau_factor=args.plateau_factor,
            plateau_patience=args.plateau_patience,
        )
        summary = train(train_args)
        summary["fold"] = fold_index
        (fold_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        report = summarize_fold(summary)
        fold_reports.append(report)
        matrix = report["val_confusion_matrix"]
        if matrix:
            aggregate_matrix = add_matrices(aggregate_matrix, matrix)

    aggregate_per_class = per_class_accuracy(aggregate_matrix)
    result = {
        "input": "side_binary_dicom_volume_hu_roi_kfold",
        "backbone": args.backbone,
        "pretrained_source": "torchvision R3D_18_Weights.DEFAULT" if args.backbone == "r3d18_kinetics400" else "",
        "freeze_encoder": args.freeze_encoder if args.backbone != "r3d18_scratch" else False,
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
        "f1_positive_stats": numeric_stats([
            item.get("val_binary_metrics", {}).get("f1_positive") for item in fold_reports
        ]),
        "roc_auc_stats": numeric_stats([item.get("val_roc_auc") for item in fold_reports]),
    }
    summary_path = args.out_dir / "kfold_summary.json"
    summary_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/side-aware-labels-v1/side_binary_long_labels.csv"))
    parser.add_argument("--side", choices=["left", "right"], required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--backbone", choices=["r3d18_scratch", "r3d18_kinetics400", "models_genesis_unet3d"], default="r3d18_scratch")
    parser.add_argument("--pretrained-path", type=Path, default=Path("artifacts/pretrained/modelsgenesis/Genesis_Chest_CT.pt"))
    parser.add_argument("--freeze-encoder", action="store_true")
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--depth", type=int, default=16)
    parser.add_argument("--image-size", type=int, default=128)
    parser.add_argument("--max-source-slices", type=int, default=24)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--require-cuda", action="store_true")
    parser.add_argument("--no-class-weights", action="store_true")
    parser.add_argument("--lr-scheduler", choices=["none", "plateau"], default="plateau")
    parser.add_argument("--plateau-factor", type=float, default=0.5)
    parser.add_argument("--plateau-patience", type=int, default=2)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
