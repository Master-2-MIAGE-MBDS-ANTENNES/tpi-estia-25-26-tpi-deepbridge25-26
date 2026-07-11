from __future__ import annotations

import argparse
import csv
import json
import os
import random
from collections import Counter
from pathlib import Path
from typing import Any

import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms


LABEL_TO_INDEX = {
    "no_clear_lateralized_stenosis_signal": 0,
    "suspected_left_stenosis_signal": 1,
    "suspected_right_stenosis_signal": 2,
}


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


class EvidenceDataset(Dataset[tuple[torch.Tensor, int]]):
    def __init__(self, rows: list[dict[str, str]], transform: transforms.Compose) -> None:
        self.rows = rows
        self.transform = transform

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        row = self.rows[index]
        image_path = project_path(row["evidence_png"])
        image = Image.open(image_path).convert("RGB")
        label = LABEL_TO_INDEX[row["ternary_training_label"]]
        return self.transform(image), label


def make_model(num_classes: int) -> nn.Module:
    model = models.resnet18(weights=None)
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["ternary_training_label"] for row in rows))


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

    return {
        "loss": total_loss / max(total, 1),
        "accuracy": correct / max(total, 1),
        "samples": float(total),
    }


def train(args: argparse.Namespace) -> dict[str, Any]:
    if args.require_cuda and not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this run, but torch.cuda.is_available() is False.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    rows = read_rows(args.labels_csv, args.limit)
    if len(rows) < 6:
        raise RuntimeError(f"Not enough rows to train: {len(rows)}")

    train_rows, val_rows = split_rows(rows, args.val_fraction, args.seed)
    transform = transforms.Compose(
        [
            transforms.Resize((args.image_size, args.image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
        ]
    )

    train_loader = DataLoader(
        EvidenceDataset(train_rows, transform),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    val_loader = DataLoader(
        EvidenceDataset(val_rows, transform),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )

    torch.manual_seed(args.seed)
    model = make_model(num_classes=len(LABEL_TO_INDEX)).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, Any]] = []
    best_val = -1.0
    best_path = args.out_dir / "best_model.pt"

    for epoch in range(1, args.epochs + 1):
        train_metrics = run_epoch(model, train_loader, device, criterion, optimizer)
        val_metrics = run_epoch(model, val_loader, device, criterion, optimizer=None)
        item = {
            "epoch": epoch,
            "train": train_metrics,
            "val": val_metrics,
        }
        history.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)

        if val_metrics["accuracy"] > best_val:
            best_val = val_metrics["accuracy"]
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "label_to_index": LABEL_TO_INDEX,
                    "args": vars(args),
                    "epoch": epoch,
                    "val_accuracy": best_val,
                },
                best_path,
            )

    summary = {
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
        "history": history,
        "best_model": str(best_path),
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/training/ternary-evidence-cnn"))
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--lr", type=float, default=3e-4)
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

