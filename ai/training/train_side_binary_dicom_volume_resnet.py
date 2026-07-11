from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import torch
import torch.nn.functional as F
from torch import nn
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_training_monitoring import export as export_monitoring
from train_ternary_dicom_volume_resnet import volume_from_row
from torchvision.models.video import R3D_18_Weights, r3d_18


LABEL_TO_INDEX = {
    "negative": 0,
    "positive": 1,
}
INDEX_TO_LABEL = {index: label for label, index in LABEL_TO_INDEX.items()}

os.environ.setdefault("TORCH_HOME", str(Path("artifacts/pretrained/torch").resolve()))


def read_rows(path: Path, side: str, limit: int | None) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = [
            row
            for row in csv.DictReader(handle)
            if row.get("side_training_label") in LABEL_TO_INDEX
            and row.get("training_use_status", "").startswith("include")
            and (side == "all" or row.get("target_side") == side)
        ]
    if limit is not None:
        rows = rows[:limit]
    return rows


def split_rows_by_patient(rows: list[dict[str, str]], val_fraction: float, seed: int) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    patient_groups: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        patient_groups.setdefault(row.get("patient_id", ""), []).append(row)

    grouped_by_label: dict[str, list[list[dict[str, str]]]] = {label: [] for label in LABEL_TO_INDEX}
    for group in patient_groups.values():
        dominant_label = Counter(row["side_training_label"] for row in group).most_common(1)[0][0]
        grouped_by_label[dominant_label].append(group)

    rng = random.Random(seed)
    train_rows: list[dict[str, str]] = []
    val_rows: list[dict[str, str]] = []
    for groups in grouped_by_label.values():
        rng.shuffle(groups)
        val_count = max(1, int(round(len(groups) * val_fraction))) if len(groups) > 1 else 0
        for group in groups[:val_count]:
            val_rows.extend(group)
        for group in groups[val_count:]:
            train_rows.extend(group)

    rng.shuffle(train_rows)
    rng.shuffle(val_rows)
    return train_rows, val_rows


def write_split_csv(path: Path, rows: list[dict[str, str]], split_name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "split",
        "patient_id",
        "series_uid",
        "series_description",
        "target_side",
        "side_training_label",
        "side_training_target",
        "source_ternary_label",
        "evidence_json",
        "selected_slice_indices",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames} | {"split": split_name})


class DicomSideBinaryVolumeDataset(Dataset[tuple[torch.Tensor, int]]):
    def __init__(self, rows: list[dict[str, str]], depth: int, image_size: int, max_source_slices: int | None) -> None:
        self.rows = rows
        self.depth = depth
        self.image_size = image_size
        self.max_source_slices = max_source_slices

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        row = self.rows[index]
        image = volume_from_row(row, self.depth, self.image_size, self.max_source_slices)
        label = LABEL_TO_INDEX[row["side_training_label"]]
        return image, label


class ModelsGenesisClassifier(nn.Module):
    def __init__(self, pretrained_path: Path, num_classes: int, freeze_encoder: bool) -> None:
        super().__init__()
        genesis_dir = Path(__file__).resolve().parents[2] / ".deepbridge_refs" / "ModelsGenesis" / "pytorch"
        sys.path.insert(0, str(genesis_dir))
        import unet3d  # type: ignore

        self.base_model = unet3d.UNet3D()
        checkpoint = torch.load(pretrained_path, map_location="cpu", weights_only=False)
        state_dict = checkpoint["state_dict"] if isinstance(checkpoint, dict) and "state_dict" in checkpoint else checkpoint
        clean_state_dict = {key.replace("module.", ""): value for key, value in state_dict.items()}
        self.base_model.load_state_dict(clean_state_dict)
        if freeze_encoder:
            for parameter in self.base_model.parameters():
                parameter.requires_grad = False
        self.dense_1 = nn.Linear(512, 256)
        self.dropout = nn.Dropout(p=0.25)
        self.dense_2 = nn.Linear(256, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        self.base_model(x)
        features = self.base_model.out512
        pooled = F.avg_pool3d(features, kernel_size=features.size()[2:]).view(features.size(0), -1)
        hidden = F.relu(self.dense_1(pooled))
        return self.dense_2(self.dropout(hidden))


def make_r3d18_model(num_classes: int) -> nn.Module:
    model = r3d_18(weights=None)
    old_conv = model.stem[0]
    model.stem[0] = nn.Conv3d(
        1,
        old_conv.out_channels,
        kernel_size=old_conv.kernel_size,
        stride=old_conv.stride,
        padding=old_conv.padding,
        bias=False,
    )
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model


class R3D18KineticsClassifier(nn.Module):
    def __init__(self, num_classes: int, freeze_encoder: bool) -> None:
        super().__init__()
        self.model = r3d_18(weights=R3D_18_Weights.DEFAULT)
        self.weights_name = str(R3D_18_Weights.DEFAULT)
        self.model.fc = nn.Linear(self.model.fc.in_features, num_classes)
        if freeze_encoder:
            for name, parameter in self.model.named_parameters():
                parameter.requires_grad = name.startswith("fc.")

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if x.size(1) == 1:
            x = x.repeat(1, 3, 1, 1, 1)
        return self.model(x)


def make_model(args: argparse.Namespace, num_classes: int) -> nn.Module:
    if args.backbone == "r3d18_scratch":
        return make_r3d18_model(num_classes)
    if args.backbone == "r3d18_kinetics400":
        return R3D18KineticsClassifier(num_classes, args.freeze_encoder)
    if args.backbone == "models_genesis_unet3d":
        return ModelsGenesisClassifier(args.pretrained_path, num_classes, args.freeze_encoder)
    raise ValueError(f"Unknown backbone: {args.backbone}")


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["side_training_label"] for row in rows))


def class_weight_tensor(rows: list[dict[str, str]], device: torch.device) -> torch.Tensor:
    counts = Counter(row["side_training_label"] for row in rows)
    total = sum(counts.values())
    weights = []
    for index in range(len(LABEL_TO_INDEX)):
        label = INDEX_TO_LABEL[index]
        count = max(1, counts.get(label, 0))
        weights.append(total / (len(LABEL_TO_INDEX) * count))
    return torch.tensor(weights, dtype=torch.float32, device=device)


def run_epoch(
    model: nn.Module,
    loader: DataLoader[tuple[torch.Tensor, int]],
    device: torch.device,
    criterion: nn.Module,
    optimizer: torch.optim.Optimizer | None,
) -> dict[str, float]:
    training = optimizer is not None
    model.train(training)
    total_loss = 0.0
    correct = 0
    total = 0

    for images, labels in loader:
        images = images.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)
        with torch.set_grad_enabled(training):
            logits = model(images)
            loss = criterion(logits, labels)
            if training:
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                optimizer.step()
        batch_size = labels.size(0)
        total_loss += float(loss.detach().cpu()) * batch_size
        correct += int((logits.argmax(dim=1) == labels).sum().detach().cpu())
        total += batch_size

    return {"loss": total_loss / max(total, 1), "accuracy": correct / max(total, 1), "samples": float(total)}


def confusion_matrix(truth: list[int], pred: list[int]) -> list[list[int]]:
    size = len(LABEL_TO_INDEX)
    matrix = [[0 for _ in range(size)] for _ in range(size)]
    for true_label, pred_label in zip(truth, pred):
        matrix[true_label][pred_label] += 1
    return matrix


def per_class_accuracy(matrix: list[list[int]]) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    for index, row in enumerate(matrix):
        total = sum(row)
        result[INDEX_TO_LABEL[index]] = (row[index] / total) if total else None
    return result


def binary_metrics(matrix: list[list[int]]) -> dict[str, float | None]:
    tn, fp = matrix[0]
    fn, tp = matrix[1]
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    specificity = tn / (tn + fp) if (tn + fp) else None
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    balanced = None
    if recall is not None and specificity is not None:
        balanced = (recall + specificity) / 2
    return {
        "precision_positive": precision,
        "recall_positive": recall,
        "specificity_negative": specificity,
        "f1_positive": f1,
        "balanced_accuracy": balanced,
    }


def roc_curve(truth: list[int], prob_positive: list[float]) -> tuple[list[dict[str, float]], float | None]:
    if not truth or len(set(truth)) < 2:
        return [], None
    thresholds = [float("inf")] + sorted(set(prob_positive), reverse=True) + [float("-inf")]
    points: list[dict[str, float]] = []
    positives = sum(1 for value in truth if value == 1)
    negatives = sum(1 for value in truth if value == 0)
    for threshold in thresholds:
        pred = [1 if prob >= threshold else 0 for prob in prob_positive]
        tp = sum(1 for y, p in zip(truth, pred) if y == 1 and p == 1)
        fp = sum(1 for y, p in zip(truth, pred) if y == 0 and p == 1)
        tpr = tp / positives if positives else 0.0
        fpr = fp / negatives if negatives else 0.0
        points.append(
            {
                "threshold": threshold,
                "fpr": fpr,
                "tpr": tpr,
            }
        )
    sorted_points = sorted(points, key=lambda item: item["fpr"])
    auc = 0.0
    for left, right in zip(sorted_points, sorted_points[1:]):
        auc += (right["fpr"] - left["fpr"]) * (right["tpr"] + left["tpr"]) / 2
    return points, auc


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_roc_svg(points: list[dict[str, float]], path: Path, title: str) -> None:
    width = 520
    height = 520
    margin = 56
    plot = width - margin * 2
    def xy(fpr: float, tpr: float) -> tuple[float, float]:
        return margin + fpr * plot, margin + (1.0 - tpr) * plot
    coords = [xy(item["fpr"], item["tpr"]) for item in sorted(points, key=lambda row: row["fpr"])]
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#111" />',
        '<style>text{font-family:Arial,sans-serif;font-size:13px;fill:#ddd}.axis{stroke:#777;stroke-width:1}.diag{stroke:#555;stroke-width:1;stroke-dasharray:5 5}.roc{stroke:#63b3ed;stroke-width:2.4;fill:none}</style>',
        f'<text x="{margin}" y="28">{title}</text>',
        f'<line class="axis" x1="{margin}" y1="{margin + plot}" x2="{margin + plot}" y2="{margin + plot}" />',
        f'<line class="axis" x1="{margin}" y1="{margin}" x2="{margin}" y2="{margin + plot}" />',
        f'<line class="diag" x1="{margin}" y1="{margin + plot}" x2="{margin + plot}" y2="{margin}" />',
        f'<polyline class="roc" points="{polyline}" />',
        f'<text x="{margin + plot - 35}" y="{margin + plot + 34}">FPR</text>',
        f'<text x="12" y="{margin + 8}">TPR</text>',
        "</svg>",
    ]
    path.write_text("\n".join(svg), encoding="utf-8")


def evaluate(model: nn.Module, loader: DataLoader[tuple[torch.Tensor, int]], device: torch.device) -> dict[str, Any]:
    model.eval()
    truth: list[int] = []
    pred: list[int] = []
    prob_positive: list[float] = []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device, non_blocking=True))
            probs = torch.softmax(logits, dim=1)
            truth.extend(int(item) for item in labels.cpu().tolist())
            pred.extend(int(item) for item in logits.argmax(dim=1).cpu().tolist())
            prob_positive.extend(float(item) for item in probs[:, LABEL_TO_INDEX["positive"]].cpu().tolist())
    matrix = confusion_matrix(truth, pred)
    roc_points, auc = roc_curve(truth, prob_positive)
    return {
        "confusion_matrix": matrix,
        "per_class_accuracy": per_class_accuracy(matrix),
        "binary_metrics": binary_metrics(matrix),
        "roc_auc": auc,
        "roc_curve": roc_points,
        "truth": truth,
        "pred": pred,
        "prob_positive": prob_positive,
    }


def write_evaluation_artifacts(
    split_name: str,
    evaluation: dict[str, Any],
    out_dir: Path,
    rows: list[dict[str, str]] | None = None,
) -> dict[str, str]:
    prediction_rows: list[dict[str, Any]] = []
    for index, (truth, pred, prob) in enumerate(
        zip(evaluation["truth"], evaluation["pred"], evaluation["prob_positive"])
    ):
        source = rows[index] if rows is not None and index < len(rows) else {}
        prediction_rows.append(
            {
                "patient_id": source.get("patient_id", ""),
                "series_uid": source.get("series_uid", ""),
                "target_side": source.get("target_side", ""),
                "evidence_json": source.get("evidence_json", ""),
                "true_label": INDEX_TO_LABEL[truth],
                "pred_label": INDEX_TO_LABEL[pred],
                "prob_positive": prob,
            }
        )
    predictions_path = out_dir / f"{split_name}_predictions.csv"
    write_csv(
        predictions_path,
        prediction_rows,
        [
            "patient_id",
            "series_uid",
            "target_side",
            "evidence_json",
            "true_label",
            "pred_label",
            "prob_positive",
        ],
    )

    roc_path = out_dir / f"{split_name}_roc_curve.csv"
    write_csv(roc_path, evaluation["roc_curve"], ["threshold", "fpr", "tpr"])

    roc_svg_path = out_dir / f"{split_name}_roc_curve.svg"
    if evaluation["roc_curve"]:
        write_roc_svg(evaluation["roc_curve"], roc_svg_path, f"{split_name} ROC")
    return {
        "predictions_csv": str(predictions_path),
        "roc_curve_csv": str(roc_path),
        "roc_curve_svg": str(roc_svg_path) if evaluation["roc_curve"] else "",
    }


def train(args: argparse.Namespace) -> dict[str, Any]:
    if args.require_cuda and not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this run, but torch.cuda.is_available() is False.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(args.seed)
    random.seed(args.seed)

    if args.train_csv and args.val_csv:
        train_rows = read_rows(args.train_csv, args.side, args.limit)
        val_rows = read_rows(args.val_csv, args.side, args.limit)
        rows = train_rows + val_rows
        split_strategy = "patient_level_cross_validation_fold"
    else:
        rows = read_rows(args.labels_csv, args.side, args.limit)
        if len(rows) < 6:
            raise RuntimeError(f"Not enough rows to train: {len(rows)}")
        train_rows, val_rows = split_rows_by_patient(rows, args.val_fraction, args.seed)
        split_strategy = "patient_level_stratified_by_side_binary_label"
    if not train_rows or not val_rows:
        raise RuntimeError(f"Train/validation split failed: train={len(train_rows)}, val={len(val_rows)}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_split_csv(args.out_dir / "train_split.csv", train_rows, "train")
    write_split_csv(args.out_dir / "val_split.csv", val_rows, "val")

    train_loader = DataLoader(
        DicomSideBinaryVolumeDataset(train_rows, args.depth, args.image_size, args.max_source_slices),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    val_loader = DataLoader(
        DicomSideBinaryVolumeDataset(val_rows, args.depth, args.image_size, args.max_source_slices),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    train_eval_loader = DataLoader(
        DicomSideBinaryVolumeDataset(train_rows, args.depth, args.image_size, args.max_source_slices),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )

    model = make_model(args, num_classes=len(LABEL_TO_INDEX)).to(device)
    class_weights = None if args.no_class_weights else class_weight_tensor(train_rows, device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = None
    if args.lr_scheduler == "plateau":
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer,
            mode="min",
            factor=args.plateau_factor,
            patience=args.plateau_patience,
        )

    best_accuracy = -1.0
    best_epoch = 0
    no_improve_epochs = 0
    early_stopped = False
    stopped_epoch: int | None = None
    history: list[dict[str, Any]] = []
    best_path = args.out_dir / "best_model.pt"

    def write_summary(final: bool = False) -> None:
        summary_path = args.out_dir / "summary.json"
        summary: dict[str, Any] = {
            "input": "side_binary_dicom_volume_hu_roi",
            "model": args.backbone,
            "pretrained_path": str(args.pretrained_path) if args.backbone == "models_genesis_unet3d" else "",
            "pretrained_source": "torchvision R3D_18_Weights.DEFAULT" if args.backbone == "r3d18_kinetics400" else "",
            "freeze_encoder": args.freeze_encoder if args.backbone != "r3d18_scratch" else False,
            "target_side": args.side,
            "split_strategy": split_strategy,
            "device": str(device),
            "torch": torch.__version__,
            "torch_cuda": torch.version.cuda,
            "cuda_available": torch.cuda.is_available(),
            "cudnn_available": torch.backends.cudnn.is_available(),
            "cudnn_version": torch.backends.cudnn.version() if torch.backends.cudnn.is_available() else None,
            "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "depth": args.depth,
            "image_size": args.image_size,
            "max_source_slices": args.max_source_slices,
            "label_to_index": LABEL_TO_INDEX,
            "total_rows": len(rows),
            "train_rows": len(train_rows),
            "val_rows": len(val_rows),
            "train_label_counts": label_counts(train_rows),
            "val_label_counts": label_counts(val_rows),
            "class_weights": class_weights.detach().cpu().tolist() if class_weights is not None else None,
            "history": history,
            "best_epoch": best_epoch,
            "best_validation_accuracy": best_accuracy,
            "early_stopping_enabled": args.patience > 0,
            "early_stopped": early_stopped,
            "stopped_epoch": stopped_epoch,
            "patience": args.patience,
            "lr_scheduler": args.lr_scheduler,
            "best_model": str(best_path),
        }
        if final:
            train_eval = evaluate(model, train_eval_loader, device)
            val_eval = evaluate(model, val_loader, device)
            summary["train_eval"] = {
                key: value
                for key, value in train_eval.items()
                if key not in {"truth", "pred", "prob_positive", "roc_curve"}
            }
            summary["val_eval"] = {
                key: value
                for key, value in val_eval.items()
                if key not in {"truth", "pred", "prob_positive", "roc_curve"}
            }
            summary["evaluation_artifacts"] = {
                "train": write_evaluation_artifacts("train", train_eval, args.out_dir, train_rows),
                "val": write_evaluation_artifacts("val", val_eval, args.out_dir, val_rows),
            }
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        if history:
            summary["monitoring"] = export_monitoring(summary_path, args.out_dir)
            summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    for epoch in range(1, args.epochs + 1):
        train_metrics = run_epoch(model, train_loader, device, criterion, optimizer)
        val_metrics = run_epoch(model, val_loader, device, criterion, optimizer=None)
        if scheduler is not None:
            scheduler.step(val_metrics["loss"])
        item = {"epoch": epoch, "train": train_metrics, "val": val_metrics, "lr": float(optimizer.param_groups[0]["lr"])}
        history.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
        if val_metrics["accuracy"] > best_accuracy:
            best_accuracy = val_metrics["accuracy"]
            best_epoch = epoch
            no_improve_epochs = 0
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "label_to_index": LABEL_TO_INDEX,
                    "args": vars(args),
                    "epoch": epoch,
                    "val_accuracy": best_accuracy,
                    "val_loss": val_metrics["loss"],
                },
                best_path,
            )
        else:
            no_improve_epochs += 1
        write_summary()
        if args.patience > 0 and no_improve_epochs >= args.patience:
            early_stopped = True
            stopped_epoch = epoch
            break

    checkpoint = torch.load(best_path, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model_state_dict"])
    write_summary(final=True)
    return json.loads((args.out_dir / "summary.json").read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/side-aware-labels-v1/side_binary_long_labels.csv"))
    parser.add_argument("--train-csv", type=Path)
    parser.add_argument("--val-csv", type=Path)
    parser.add_argument("--side", choices=["left", "right", "all"], default="left")
    parser.add_argument("--backbone", choices=["r3d18_scratch", "r3d18_kinetics400", "models_genesis_unet3d"], default="r3d18_scratch")
    parser.add_argument("--pretrained-path", type=Path, default=Path("artifacts/pretrained/modelsgenesis/Genesis_Chest_CT.pt"))
    parser.add_argument("--freeze-encoder", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/training/side-binary-dicom-volume-r3d18"))
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--depth", type=int, default=16)
    parser.add_argument("--image-size", type=int, default=128)
    parser.add_argument("--max-source-slices", type=int, default=24)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--require-cuda", action="store_true")
    parser.add_argument("--no-class-weights", action="store_true")
    parser.add_argument("--patience", type=int, default=0)
    parser.add_argument("--lr-scheduler", choices=["none", "plateau"], default="plateau")
    parser.add_argument("--plateau-factor", type=float, default=0.5)
    parser.add_argument("--plateau-patience", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(train(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
