from __future__ import annotations

import argparse
import csv
import json
import os
import random
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pydicom
import torch
import torch.nn.functional as F
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision.models.video import r3d_18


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


def read_score_items(row: dict[str, str], max_source_slices: int | None) -> list[dict[str, Any]]:
    payload = json.loads(project_path(row["evidence_json"]).read_text(encoding="utf-8"))
    scores = [item for item in payload["scores"] if "error" not in item and item.get("is_usable") and item.get("file")]
    if not scores:
        scores = [item for item in payload["scores"] if "error" not in item and item.get("file")]
    scores = sorted(scores, key=lambda item: int(item.get("series_index", 0)))
    if max_source_slices is not None and len(scores) > max_source_slices:
        indices = np.linspace(0, len(scores) - 1, max_source_slices, dtype=int).tolist()
        scores = [scores[index] for index in indices]
    if not scores:
        raise RuntimeError(f"No usable DICOM slice paths in {row.get('evidence_json', '')}")
    return scores


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def crop_window_slice(hu: np.ndarray, image_size: int) -> torch.Tensor:
    h, w = hu.shape
    y0, y1 = int(h * 0.18), int(h * 0.86)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    cropped = hu[y0:y1, x0:x1]
    windowed = np.clip(cropped, -100.0, 700.0)
    normalized = (windowed + 100.0) / 800.0
    tensor = torch.from_numpy(normalized.astype(np.float32)).unsqueeze(0).unsqueeze(0)
    resized = F.interpolate(tensor, size=(image_size, image_size), mode="bilinear", align_corners=False)
    return resized.squeeze(0).squeeze(0)


def volume_from_row(row: dict[str, str], depth: int, image_size: int, max_source_slices: int | None) -> torch.Tensor:
    score_items = read_score_items(row, max_source_slices)
    slices = [crop_window_slice(read_hu(project_path(item["file"])), image_size) for item in score_items]
    volume = torch.stack(slices, dim=0).unsqueeze(0).unsqueeze(0)
    volume = F.interpolate(volume, size=(depth, image_size, image_size), mode="trilinear", align_corners=False)
    return volume.squeeze(0)


class DicomVolumeDataset(Dataset[tuple[torch.Tensor, int]]):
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
        label = LABEL_TO_INDEX[row["ternary_training_label"]]
        return image, label


def make_model(num_classes: int) -> nn.Module:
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


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["ternary_training_label"] for row in rows))


def class_weight_tensor(rows: list[dict[str, str]], device: torch.device) -> torch.Tensor:
    counts = Counter(row["ternary_training_label"] for row in rows)
    total = sum(counts.values())
    weights = []
    for index in range(len(LABEL_TO_INDEX)):
        label = INDEX_TO_LABEL[index]
        weights.append(total / (len(LABEL_TO_INDEX) * max(1, counts.get(label, 0))))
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
        result[INDEX_TO_LABEL[index]] = row[index] / total if total else None
    return result


def evaluate(model: nn.Module, loader: DataLoader[tuple[torch.Tensor, int]], device: torch.device) -> dict[str, Any]:
    model.eval()
    truth: list[int] = []
    pred: list[int] = []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device, non_blocking=True))
            truth.extend(int(item) for item in labels.cpu().tolist())
            pred.extend(int(item) for item in logits.argmax(dim=1).cpu().tolist())
    matrix = confusion_matrix(truth, pred)
    return {"confusion_matrix": matrix, "per_class_accuracy": per_class_accuracy(matrix)}


def write_history(path: Path, history: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["epoch", "train_loss", "train_accuracy", "val_loss", "val_accuracy"])
        writer.writeheader()
        for item in history:
            writer.writerow(
                {
                    "epoch": item["epoch"],
                    "train_loss": item["train"]["loss"],
                    "train_accuracy": item["train"]["accuracy"],
                    "val_loss": item["val"]["loss"],
                    "val_accuracy": item["val"]["accuracy"],
                }
            )


def train(args: argparse.Namespace) -> dict[str, Any]:
    if args.require_cuda and not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this run, but torch.cuda.is_available() is False.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(args.seed)
    random.seed(args.seed)

    rows = read_rows(args.labels_csv, args.limit)
    train_rows, val_rows = split_rows_by_patient(rows, args.val_fraction, args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    train_loader = DataLoader(
        DicomVolumeDataset(train_rows, args.depth, args.image_size, args.max_source_slices),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    val_loader = DataLoader(
        DicomVolumeDataset(val_rows, args.depth, args.image_size, args.max_source_slices),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )

    model = make_model(num_classes=len(LABEL_TO_INDEX)).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weight_tensor(train_rows, device))
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)

    best_accuracy = -1.0
    history: list[dict[str, Any]] = []
    best_path = args.out_dir / "best_model.pt"

    for epoch in range(1, args.epochs + 1):
        train_metrics = run_epoch(model, train_loader, device, criterion, optimizer)
        val_metrics = run_epoch(model, val_loader, device, criterion, optimizer=None)
        item = {"epoch": epoch, "train": train_metrics, "val": val_metrics}
        history.append(item)
        write_history(args.out_dir / "history.csv", history)
        print(json.dumps(item, ensure_ascii=False), flush=True)

        if val_metrics["accuracy"] > best_accuracy:
            best_accuracy = val_metrics["accuracy"]
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "label_to_index": LABEL_TO_INDEX,
                    "args": vars(args),
                    "epoch": epoch,
                    "val_accuracy": best_accuracy,
                },
                best_path,
            )

    checkpoint = torch.load(best_path, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model_state_dict"])

    summary = {
        "input": "dicom_volume_hu_roi",
        "model": "torchvision.models.video.r3d_18",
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
        "history": history,
        "best_model": str(best_path),
        "train_eval": evaluate(model, train_loader, device),
        "val_eval": evaluate(model, val_loader, device),
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/training/ternary-dicom-volume-r3d18"))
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
    args = parser.parse_args()
    print(json.dumps(train(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

