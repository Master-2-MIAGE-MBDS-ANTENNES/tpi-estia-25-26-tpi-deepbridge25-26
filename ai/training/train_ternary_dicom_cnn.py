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

import numpy as np
import pydicom
import torch
import torch.nn.functional as F
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_training_monitoring import export as export_monitoring


LABEL_TO_INDEX = {
    "no_clear_lateralized_stenosis_signal": 0,
    "suspected_left_stenosis_signal": 1,
    "suspected_right_stenosis_signal": 2,
}
INDEX_TO_LABEL = {index: label for label, index in LABEL_TO_INDEX.items()}


def project_path(value: str) -> Path:
    return Path(value.replace("\\", os.sep))


def read_rows(path: Path, limit: int | None) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = [
            row
            for row in csv.DictReader(handle)
            if row.get("ternary_training_label") in LABEL_TO_INDEX
            and row.get("training_use_status", "").startswith("include")
        ]
    if limit is not None:
        rows = rows[:limit]
    return rows


def split_rows(rows: list[dict[str, str]], val_fraction: float, seed: int) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    by_label: dict[str, list[dict[str, str]]] = {label: [] for label in LABEL_TO_INDEX}
    for row in rows:
        by_label[row["ternary_training_label"]].append(row)

    rng = random.Random(seed)
    train_rows: list[dict[str, str]] = []
    val_rows: list[dict[str, str]] = []
    for label_rows in by_label.values():
        rng.shuffle(label_rows)
        val_count = max(1, int(round(len(label_rows) * val_fraction))) if len(label_rows) > 1 else 0
        val_rows.extend(label_rows[:val_count])
        train_rows.extend(label_rows[val_count:])

    rng.shuffle(train_rows)
    rng.shuffle(val_rows)
    return train_rows, val_rows


def split_rows_by_patient(rows: list[dict[str, str]], val_fraction: float, seed: int) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    patient_groups: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        patient_groups.setdefault(row.get("patient_id", ""), []).append(row)

    grouped_by_label: dict[str, list[list[dict[str, str]]]] = {label: [] for label in LABEL_TO_INDEX}
    for group in patient_groups.values():
        dominant_label = Counter(row["ternary_training_label"] for row in group).most_common(1)[0][0]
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
        "ternary_training_label",
        "evidence_json",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames} | {"split": split_name})


def choose_three(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items:
        raise RuntimeError("No DICOM slice candidates found for row.")
    if len(items) >= 3:
        return [items[0], items[len(items) // 2], items[-1]]
    if len(items) == 2:
        return [items[0], items[0], items[1]]
    return [items[0], items[0], items[0]]


def selected_score_items(row: dict[str, str]) -> list[dict[str, Any]]:
    evidence_json = project_path(row["evidence_json"])
    payload = json.loads(evidence_json.read_text(encoding="utf-8"))
    scores = [item for item in payload["scores"] if "error" not in item and item.get("is_usable") and item.get("file")]
    by_index = {int(item["series_index"]): item for item in scores}

    selected_indices: list[int] = []
    for value in row.get("selected_slice_indices", "").split(";"):
        try:
            selected_indices.append(int(value))
        except ValueError:
            pass

    selected = [by_index[index] for index in selected_indices if index in by_index]
    if selected:
        return selected
    return sorted(scores, key=lambda item: (float(item.get("asymmetry", 0.0)), int(item.get("stronger_score", 0))), reverse=True)


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def hu_to_tensor(hu: np.ndarray, image_size: int) -> torch.Tensor:
    h, w = hu.shape
    y0, y1 = int(h * 0.18), int(h * 0.86)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    cropped = hu[y0:y1, x0:x1]
    windowed = np.clip(cropped, -100.0, 700.0)
    normalized = (windowed + 100.0) / 800.0
    tensor = torch.from_numpy(normalized.astype(np.float32)).unsqueeze(0).unsqueeze(0)
    resized = F.interpolate(tensor, size=(image_size, image_size), mode="bilinear", align_corners=False)
    return resized.squeeze(0)


class DicomTripletDataset(Dataset[tuple[torch.Tensor, int]]):
    def __init__(self, rows: list[dict[str, str]], image_size: int) -> None:
        self.rows = rows
        self.image_size = image_size

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        row = self.rows[index]
        items = choose_three(selected_score_items(row))
        slices = [hu_to_tensor(read_hu(project_path(item["file"])), self.image_size) for item in items]
        image = torch.cat(slices, dim=0)
        label = LABEL_TO_INDEX[row["ternary_training_label"]]
        return image, label


def make_model(num_classes: int) -> nn.Module:
    model = models.resnet18(weights=None)
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["ternary_training_label"] for row in rows))


def class_weight_tensor(rows: list[dict[str, str]], device: torch.device) -> torch.Tensor:
    counts = Counter(row["ternary_training_label"] for row in rows)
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


def confusion_matrix_from_predictions(truth: list[int], pred: list[int]) -> list[list[int]]:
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


def evaluate_predictions(
    model: nn.Module,
    loader: DataLoader[tuple[torch.Tensor, int]],
    device: torch.device,
) -> dict[str, Any]:
    model.eval()
    truth: list[int] = []
    pred: list[int] = []
    with torch.no_grad():
        for images, labels in loader:
            images = images.to(device, non_blocking=True)
            logits = model(images)
            truth.extend(int(value) for value in labels.cpu().tolist())
            pred.extend(int(value) for value in logits.argmax(dim=1).cpu().tolist())
    matrix = confusion_matrix_from_predictions(truth, pred)
    return {
        "confusion_matrix": matrix,
        "per_class_accuracy": per_class_accuracy(matrix),
        "truth": truth,
        "pred": pred,
    }


def feature_forward(model: nn.Module, images: torch.Tensor) -> torch.Tensor:
    x = model.conv1(images)
    x = model.bn1(x)
    x = model.relu(x)
    x = model.maxpool(x)
    x = model.layer1(x)
    x = model.layer2(x)
    x = model.layer3(x)
    x = model.layer4(x)
    x = model.avgpool(x)
    return torch.flatten(x, 1)


def analyze_features(
    model: nn.Module,
    rows: list[dict[str, str]],
    split_name: str,
    image_size: int,
    device: torch.device,
    out_dir: Path,
) -> dict[str, Any]:
    dataset = DicomTripletDataset(rows, image_size)
    loader = DataLoader(dataset, batch_size=1, shuffle=False, num_workers=0, pin_memory=device.type == "cuda")
    model.eval()
    embeddings: list[np.ndarray] = []
    logits_list: list[np.ndarray] = []
    labels: list[int] = []
    with torch.no_grad():
        for image, label in loader:
            image = image.to(device)
            features = feature_forward(model, image)
            logits = model.fc(features)
            embeddings.append(features.squeeze(0).cpu().numpy())
            logits_list.append(logits.squeeze(0).cpu().numpy())
            labels.append(int(label.item()))

    embedding_array = np.stack(embeddings).astype(np.float32)
    logits_array = np.stack(logits_list).astype(np.float32)
    probs = torch.softmax(torch.from_numpy(logits_array), dim=1).numpy()
    centered = embedding_array - embedding_array.mean(axis=0, keepdims=True)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    pcs = centered @ vt[:2].T if len(rows) >= 2 else np.zeros((len(rows), 2), dtype=np.float32)

    centroids: dict[str, np.ndarray] = {}
    for label_name, label_index in LABEL_TO_INDEX.items():
        mask = np.array(labels) == label_index
        if mask.any():
            centroids[label_name] = embedding_array[mask].mean(axis=0)

    centroid_distances: dict[str, float] = {}
    centroid_items = list(centroids.items())
    for i, (left_name, left_value) in enumerate(centroid_items):
        for right_name, right_value in centroid_items[i + 1 :]:
            centroid_distances[f"{left_name}__vs__{right_name}"] = float(np.linalg.norm(left_value - right_value))

    feature_csv = out_dir / f"features_{split_name}.csv"
    with feature_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        fieldnames = [
            "split",
            "patient_id",
            "series_uid",
            "series_description",
            "true_label",
            "pred_label",
            "pc1",
            "pc2",
            "prob_no_clear",
            "prob_left",
            "prob_right",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row, label, prob, coord in zip(rows, labels, probs, pcs):
            pred_index = int(np.argmax(prob))
            writer.writerow(
                {
                    "split": split_name,
                    "patient_id": row.get("patient_id", ""),
                    "series_uid": row.get("series_uid", ""),
                    "series_description": row.get("series_description", ""),
                    "true_label": INDEX_TO_LABEL[label],
                    "pred_label": INDEX_TO_LABEL[pred_index],
                    "pc1": float(coord[0]),
                    "pc2": float(coord[1]),
                    "prob_no_clear": float(prob[0]),
                    "prob_left": float(prob[1]),
                    "prob_right": float(prob[2]),
                }
            )

    return {
        "split": split_name,
        "feature_csv": str(feature_csv),
        "rows": len(rows),
        "centroid_distances": centroid_distances,
    }


def train(args: argparse.Namespace) -> dict[str, Any]:
    if args.require_cuda and not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this run, but torch.cuda.is_available() is False.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(args.seed)
    random.seed(args.seed)

    rows = read_rows(args.labels_csv, args.limit)
    if len(rows) < 6:
        raise RuntimeError(f"Not enough rows to train: {len(rows)}")
    if args.split_by_patient:
        train_rows, val_rows = split_rows_by_patient(rows, args.val_fraction, args.seed)
        split_strategy = "patient_level_stratified_by_dominant_label"
    else:
        train_rows, val_rows = split_rows(rows, args.val_fraction, args.seed)
        split_strategy = "row_level_stratified_by_label"

    train_loader = DataLoader(
        DicomTripletDataset(train_rows, args.image_size),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    val_loader = DataLoader(
        DicomTripletDataset(val_rows, args.image_size),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )

    model = make_model(num_classes=len(LABEL_TO_INDEX)).to(device)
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

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_split_csv(args.out_dir / "train_split.csv", train_rows, "train")
    write_split_csv(args.out_dir / "val_split.csv", val_rows, "val")
    history: list[dict[str, Any]] = []
    best_val = -1.0
    best_epoch = 0
    best_val_loss_at_best_acc: float | None = None
    no_improve_epochs = 0
    early_stopped = False
    stopped_epoch: int | None = None
    best_path = args.out_dir / "best_model.pt"

    def write_running_summary() -> None:
        summary_path = args.out_dir / "summary.json"
        partial_summary = {
            "input": "dicom_triplet_hu_roi",
            "split_strategy": split_strategy,
            "device": str(device),
            "torch": torch.__version__,
            "torch_cuda": torch.version.cuda,
            "cuda_available": torch.cuda.is_available(),
            "cudnn_available": torch.backends.cudnn.is_available(),
            "cudnn_version": torch.backends.cudnn.version() if torch.backends.cudnn.is_available() else None,
            "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "label_to_index": LABEL_TO_INDEX,
            "total_rows": len(rows),
            "train_rows": len(train_rows),
            "val_rows": len(val_rows),
            "train_label_counts": label_counts(train_rows),
            "val_label_counts": label_counts(val_rows),
            "class_weights": class_weights.detach().cpu().tolist() if class_weights is not None else None,
            "history": history,
            "best_epoch": best_epoch,
            "best_validation_accuracy": best_val,
            "early_stopping_enabled": args.patience > 0,
            "early_stopped": early_stopped,
            "stopped_epoch": stopped_epoch,
            "patience": args.patience,
            "min_delta": args.min_delta,
            "lr_scheduler": args.lr_scheduler,
            "best_model": str(best_path),
        }
        summary_path.write_text(json.dumps(partial_summary, ensure_ascii=False, indent=2), encoding="utf-8")
        partial_summary["monitoring"] = export_monitoring(summary_path, args.out_dir)
        summary_path.write_text(json.dumps(partial_summary, ensure_ascii=False, indent=2), encoding="utf-8")

    for epoch in range(1, args.epochs + 1):
        train_metrics = run_epoch(model, train_loader, device, criterion, optimizer)
        val_metrics = run_epoch(model, val_loader, device, criterion, optimizer=None)
        if scheduler is not None:
            scheduler.step(val_metrics["loss"])
        current_lr = float(optimizer.param_groups[0]["lr"])
        item = {"epoch": epoch, "train": train_metrics, "val": val_metrics, "lr": current_lr}
        history.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
        improved = val_metrics["accuracy"] > (best_val + args.min_delta)
        if not improved and abs(val_metrics["accuracy"] - best_val) <= args.min_delta:
            improved = best_val_loss_at_best_acc is None or val_metrics["loss"] < best_val_loss_at_best_acc
        if improved:
            best_val = val_metrics["accuracy"]
            best_epoch = epoch
            best_val_loss_at_best_acc = val_metrics["loss"]
            no_improve_epochs = 0
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "label_to_index": LABEL_TO_INDEX,
                    "args": vars(args),
                    "epoch": epoch,
                    "val_accuracy": best_val,
                    "val_loss": val_metrics["loss"],
                },
                best_path,
            )
        else:
            no_improve_epochs += 1
        write_running_summary()
        if args.patience > 0 and no_improve_epochs >= args.patience:
            early_stopped = True
            stopped_epoch = epoch
            write_running_summary()
            break

    checkpoint = torch.load(best_path, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model_state_dict"])
    train_eval = evaluate_predictions(model, train_loader, device)
    val_eval = evaluate_predictions(model, val_loader, device)
    feature_reports = [
        analyze_features(model, train_rows, "train", args.image_size, device, args.out_dir),
        analyze_features(model, val_rows, "val", args.image_size, device, args.out_dir),
    ]

    summary = {
        "input": "dicom_triplet_hu_roi",
        "split_strategy": split_strategy,
        "device": str(device),
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(),
        "cudnn_available": torch.backends.cudnn.is_available(),
        "cudnn_version": torch.backends.cudnn.version() if torch.backends.cudnn.is_available() else None,
        "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "label_to_index": LABEL_TO_INDEX,
        "total_rows": len(rows),
        "train_rows": len(train_rows),
        "val_rows": len(val_rows),
        "train_label_counts": label_counts(train_rows),
        "val_label_counts": label_counts(val_rows),
        "class_weights": class_weights.detach().cpu().tolist() if class_weights is not None else None,
        "history": history,
        "best_epoch": best_epoch,
        "best_validation_accuracy": best_val,
        "early_stopping_enabled": args.patience > 0,
        "early_stopped": early_stopped,
        "stopped_epoch": stopped_epoch,
        "patience": args.patience,
        "min_delta": args.min_delta,
        "lr_scheduler": args.lr_scheduler,
        "train_eval": {
            "confusion_matrix": train_eval["confusion_matrix"],
            "per_class_accuracy": train_eval["per_class_accuracy"],
        },
        "val_eval": {
            "confusion_matrix": val_eval["confusion_matrix"],
            "per_class_accuracy": val_eval["per_class_accuracy"],
        },
        "feature_reports": feature_reports,
        "best_model": str(best_path),
    }
    summary_path = args.out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    summary["monitoring"] = export_monitoring(summary_path, args.out_dir)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/training/ternary-dicom-cnn"))
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--require-cuda", action="store_true")
    parser.add_argument("--split-by-patient", action="store_true")
    parser.add_argument("--no-class-weights", action="store_true")
    parser.add_argument("--patience", type=int, default=0)
    parser.add_argument("--min-delta", type=float, default=0.0)
    parser.add_argument("--lr-scheduler", choices=["none", "plateau"], default="plateau")
    parser.add_argument("--plateau-factor", type=float, default=0.5)
    parser.add_argument("--plateau-patience", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(train(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
