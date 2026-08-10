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
from train_side_binary_dicom_volume_resnet import (
    LABEL_TO_INDEX,
    binary_metrics,
    confusion_matrix,
    per_class_accuracy,
    read_rows,
    roc_curve,
    split_rows_by_patient,
    write_evaluation_artifacts,
    write_split_csv,
)
from train_ternary_dicom_volume_resnet import project_path, read_score_items


os.environ.setdefault("TORCH_HOME", str(Path("artifacts/pretrained/torch").resolve()))

INDEX_TO_LABEL = {index: label for label, index in LABEL_TO_INDEX.items()}
IMAGENET_MEAN = torch.tensor([0.485, 0.456, 0.406], dtype=torch.float32).view(3, 1, 1)
IMAGENET_STD = torch.tensor([0.229, 0.224, 0.225], dtype=torch.float32).view(3, 1, 1)
RADIMAGENET_DIR = Path("artifacts/pretrained/radimagenet/RadImageNet_pytorch/RadImageNet_pytorch")


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def slice_to_rgb_tensor(
    hu: np.ndarray,
    image_size: int,
    normalization: str,
    spatial_crop: str,
    target_side: str,
) -> torch.Tensor:
    h, w = hu.shape
    y0, y1 = int(h * 0.18), int(h * 0.86)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    cropped = hu[y0:y1, x0:x1]
    if spatial_crop != "center":
        mid = cropped.shape[1] // 2
        use_left_half = target_side == "left"
        if spatial_crop == "contralateral_side_half":
            use_left_half = not use_left_half
        if spatial_crop not in {"target_side_half", "contralateral_side_half"}:
            raise ValueError(f"Unknown spatial crop mode: {spatial_crop}")
        cropped = cropped[:, :mid] if use_left_half else cropped[:, mid:]
    windowed = np.clip(cropped, -100.0, 700.0)
    normalized = (windowed + 100.0) / 800.0
    tensor = torch.from_numpy(normalized.astype(np.float32)).unsqueeze(0).unsqueeze(0)
    resized = F.interpolate(tensor, size=(image_size, image_size), mode="bilinear", align_corners=False)
    single = resized.squeeze(0)
    rgb = single.repeat(3, 1, 1)
    if normalization == "imagenet":
        return (rgb - IMAGENET_MEAN) / IMAGENET_STD
    if normalization == "radimagenet":
        return rgb.mul(2.0).sub(1.0)
    if normalization != "none":
        raise ValueError(f"Unknown normalization mode: {normalization}")
    return rgb


def select_slice_items(
    row: dict[str, str],
    num_slices: int,
    max_source_slices: int | None,
    slice_selection: str,
) -> list[dict[str, Any]]:
    items = read_score_items(row, max_source_slices)
    if slice_selection == "top_asymmetry":
        selected = sorted(
            items,
            key=lambda item: (float(item.get("asymmetry", 0.0)), float(item.get("stronger_score", 0.0))),
            reverse=True,
        )
        return (selected + selected[-1:] * num_slices)[:num_slices]
    if slice_selection == "evidence":
        by_index = {int(item.get("series_index", -1)): item for item in items}
        indices: list[int] = []
        for value in row.get("selected_slice_indices", "").split(";"):
            try:
                indices.append(int(value))
            except ValueError:
                pass
        selected = [by_index[index] for index in indices if index in by_index]
        if selected:
            return (selected + selected[-1:] * num_slices)[:num_slices]
    if len(items) >= num_slices:
        indices = np.linspace(0, len(items) - 1, num_slices, dtype=int).tolist()
        return [items[index] for index in indices]
    if not items:
        raise RuntimeError(f"No DICOM slices for row {row.get('patient_id', '')}")
    return items + [items[-1]] * (num_slices - len(items))


class SliceMilDataset(Dataset[tuple[torch.Tensor, int]]):
    def __init__(
        self,
        rows: list[dict[str, str]],
        num_slices: int,
        image_size: int,
        max_source_slices: int | None,
        slice_selection: str,
        normalization: str,
        spatial_crop: str,
        target_side: str,
    ) -> None:
        self.rows = rows
        self.num_slices = num_slices
        self.image_size = image_size
        self.max_source_slices = max_source_slices
        self.slice_selection = slice_selection
        self.normalization = normalization
        self.spatial_crop = spatial_crop
        self.target_side = target_side

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        row = self.rows[index]
        items = select_slice_items(row, self.num_slices, self.max_source_slices, self.slice_selection)
        slices = [
            slice_to_rgb_tensor(
                read_hu(project_path(item["file"])),
                self.image_size,
                self.normalization,
                self.spatial_crop,
                self.target_side,
            )
            for item in items
        ]
        bag = torch.stack(slices, dim=0)
        return bag, LABEL_TO_INDEX[row["side_training_label"]]


def load_radimagenet_backbone(trunk: nn.Module, checkpoint_path: Path) -> str:
    if not checkpoint_path.exists():
        raise FileNotFoundError(
            f"Missing RadImageNet checkpoint: {checkpoint_path}. "
            "Download and extract RadImageNet_pytorch.zip under artifacts/pretrained/radimagenet first."
        )
    raw_state = torch.load(checkpoint_path, map_location="cpu")
    if not isinstance(raw_state, dict):
        raise RuntimeError(f"Unexpected RadImageNet checkpoint type: {type(raw_state)!r}")
    state = {
        key.removeprefix("backbone."): value
        for key, value in raw_state.items()
        if key.startswith("backbone.")
    }
    missing, unexpected = trunk.load_state_dict(state, strict=False)
    if unexpected:
        raise RuntimeError(f"Unexpected RadImageNet keys for {checkpoint_path.name}: {unexpected[:10]}")
    allowed_missing = {key for key in missing if key.startswith(("1.", "2."))}
    problematic_missing = [key for key in missing if key not in allowed_missing]
    if problematic_missing:
        raise RuntimeError(f"Missing RadImageNet keys for {checkpoint_path.name}: {problematic_missing[:10]}")
    return str(checkpoint_path)


def encoder_source_label(encoder: str, weights_name: str) -> str:
    if encoder.startswith("radimagenet_"):
        return f"RadImageNet medical-imaging pretrained weights ({weights_name})"
    if encoder == "r3d18_kinetics400":
        return "Kinetics pretrained TorchVision video encoder"
    return f"TorchVision ImageNet pretrained weights ({weights_name})"


def make_slice_encoder(encoder: str) -> tuple[nn.Module, int, str, nn.Module]:
    if encoder == "resnet18":
        weights = models.ResNet18_Weights.DEFAULT
        resnet = models.resnet18(weights=weights)
        trunk = nn.Sequential(*list(resnet.children())[:-1])
        return trunk, int(resnet.fc.in_features), str(weights), trunk[7]
    elif encoder == "resnet50":
        weights = models.ResNet50_Weights.DEFAULT
        resnet = models.resnet50(weights=weights)
        trunk = nn.Sequential(*list(resnet.children())[:-1])
        return trunk, int(resnet.fc.in_features), str(weights), trunk[7]
    elif encoder == "radimagenet_resnet50":
        resnet = models.resnet50(weights=None)
        trunk = nn.Sequential(*list(resnet.children())[:-1])
        weights_name = load_radimagenet_backbone(trunk, RADIMAGENET_DIR / "ResNet50.pt")
        return trunk, int(resnet.fc.in_features), weights_name, trunk[7]
    elif encoder == "densenet121":
        weights = models.DenseNet121_Weights.DEFAULT
        densenet = models.densenet121(weights=weights)
        trunk = nn.Sequential(densenet.features, nn.ReLU(inplace=True), nn.AdaptiveAvgPool2d((1, 1)))
        return trunk, int(densenet.classifier.in_features), str(weights), densenet.features.denseblock4
    elif encoder == "radimagenet_densenet121":
        densenet = models.densenet121(weights=None)
        trunk = nn.Sequential(densenet.features, nn.ReLU(inplace=True), nn.AdaptiveAvgPool2d((1, 1)))
        weights_name = load_radimagenet_backbone(trunk, RADIMAGENET_DIR / "DenseNet121.pt")
        return trunk, int(densenet.classifier.in_features), weights_name, densenet.features.denseblock4
    elif encoder == "efficientnet_b0":
        weights = models.EfficientNet_B0_Weights.DEFAULT
        efficientnet = models.efficientnet_b0(weights=weights)
        trunk = nn.Sequential(efficientnet.features, efficientnet.avgpool)
        return trunk, int(efficientnet.classifier[1].in_features), str(weights), efficientnet.features[-1]
    elif encoder == "convnext_tiny":
        weights = models.ConvNeXt_Tiny_Weights.DEFAULT
        convnext = models.convnext_tiny(weights=weights)
        trunk = nn.Sequential(convnext.features, convnext.avgpool)
        return trunk, int(convnext.classifier[2].in_features), str(weights), convnext.features[-1]
    else:
        raise ValueError(f"Unknown slice encoder: {encoder}")


class SliceMilClassifier(nn.Module):
    def __init__(self, encoder: str, freeze_encoder: bool, train_last_block_only: bool, pooling: str) -> None:
        super().__init__()
        if freeze_encoder and train_last_block_only:
            raise ValueError("--freeze-encoder and --train-last-block-only cannot be used together.")
        if pooling not in {"attention", "mean", "max"}:
            raise ValueError(f"Unknown pooling mode: {pooling}")
        self.pooling = pooling
        self.encoder_name = encoder
        self.encoder, self.feature_dim, self.weights_name, trainable_tail = make_slice_encoder(encoder)
        if freeze_encoder or train_last_block_only:
            for parameter in self.encoder.parameters():
                parameter.requires_grad = False
        if train_last_block_only:
            for parameter in trainable_tail.parameters():
                parameter.requires_grad = True
        self.attention = None
        if pooling == "attention":
            self.attention = nn.Sequential(
                nn.Linear(self.feature_dim, 128),
                nn.Tanh(),
                nn.Linear(128, 1),
            )
        self.classifier = nn.Linear(self.feature_dim, len(LABEL_TO_INDEX))

    def forward(self, bag: torch.Tensor) -> torch.Tensor:
        batch, slices, channels, height, width = bag.shape
        flat = bag.view(batch * slices, channels, height, width)
        features = self.encoder(flat).flatten(1).view(batch, slices, self.feature_dim)
        if self.pooling == "mean":
            pooled = features.mean(dim=1)
        elif self.pooling == "max":
            pooled = features.max(dim=1).values
        else:
            if self.attention is None:
                raise RuntimeError("Attention pooling was requested but the attention module is missing.")
            attention_logits = self.attention(features).squeeze(-1)
            weights = torch.softmax(attention_logits, dim=1).unsqueeze(-1)
            pooled = (features * weights).sum(dim=1)
        return self.classifier(pooled)


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    return dict(Counter(row["side_training_label"] for row in rows))


def class_weight_tensor(rows: list[dict[str, str]], device: torch.device) -> torch.Tensor:
    counts = Counter(row["side_training_label"] for row in rows)
    total = sum(counts.values())
    return torch.tensor(
        [total / (len(LABEL_TO_INDEX) * max(1, counts.get(INDEX_TO_LABEL[index], 0))) for index in range(len(LABEL_TO_INDEX))],
        dtype=torch.float32,
        device=device,
    )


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
    for bags, labels in loader:
        bags = bags.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)
        with torch.set_grad_enabled(training):
            logits = model(bags)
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


def evaluate(model: nn.Module, loader: DataLoader[tuple[torch.Tensor, int]], device: torch.device) -> dict[str, Any]:
    model.eval()
    truth: list[int] = []
    pred: list[int] = []
    prob_positive: list[float] = []
    with torch.no_grad():
        for bags, labels in loader:
            logits = model(bags.to(device, non_blocking=True))
            probs = torch.softmax(logits, dim=1)
            truth.extend(int(item) for item in labels.cpu().tolist())
            pred.extend(int(item) for item in logits.argmax(dim=1).cpu().tolist())
            prob_positive.extend(float(item) for item in probs[:, LABEL_TO_INDEX["positive"]].cpu().tolist())
    matrix = confusion_matrix(truth, pred)
    points, auc = roc_curve(truth, prob_positive)
    return {
        "confusion_matrix": matrix,
        "per_class_accuracy": per_class_accuracy(matrix),
        "binary_metrics": binary_metrics(matrix),
        "roc_auc": auc,
        "roc_curve": points,
        "truth": truth,
        "pred": pred,
        "prob_positive": prob_positive,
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
        train_rows, val_rows = split_rows_by_patient(rows, args.val_fraction, args.seed)
        split_strategy = "patient_level_stratified_by_side_binary_label"
    if len(rows) < 6 or not train_rows or not val_rows:
        raise RuntimeError(f"Not enough rows: total={len(rows)}, train={len(train_rows)}, val={len(val_rows)}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_split_csv(args.out_dir / "train_split.csv", train_rows, "train")
    write_split_csv(args.out_dir / "val_split.csv", val_rows, "val")

    train_loader = DataLoader(
        SliceMilDataset(
            train_rows,
            args.num_slices,
            args.image_size,
            args.max_source_slices,
            args.slice_selection,
            args.normalization,
            args.spatial_crop,
            args.side,
        ),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    val_loader = DataLoader(
        SliceMilDataset(
            val_rows,
            args.num_slices,
            args.image_size,
            args.max_source_slices,
            args.slice_selection,
            args.normalization,
            args.spatial_crop,
            args.side,
        ),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )
    train_eval_loader = DataLoader(
        SliceMilDataset(
            train_rows,
            args.num_slices,
            args.image_size,
            args.max_source_slices,
            args.slice_selection,
            args.normalization,
            args.spatial_crop,
            args.side,
        ),
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=device.type == "cuda",
    )

    model = SliceMilClassifier(
        encoder=args.encoder,
        freeze_encoder=args.freeze_encoder,
        train_last_block_only=args.train_last_block_only,
        pooling=args.pooling,
    ).to(device)
    class_weights = None if args.no_class_weights else class_weight_tensor(train_rows, device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=args.plateau_factor, patience=args.plateau_patience)

    history: list[dict[str, Any]] = []
    best_accuracy = -1.0
    best_epoch = 0
    no_improve_epochs = 0
    early_stopped = False
    stopped_epoch: int | None = None
    best_path = args.out_dir / "best_model.pt"

    def write_summary(final: bool = False) -> None:
        summary_path = args.out_dir / "summary.json"
        summary: dict[str, Any] = {
            "input": "side_binary_slice_mil",
            "model": f"{args.encoder}_{args.pooling}_mil",
            "paper_basis": "Deep multiple instance learning for scan-level labels; pretrained slice encoder",
            "pretrained_source": encoder_source_label(args.encoder, model.weights_name),
            "encoder": args.encoder,
            "normalization": args.normalization,
            "pooling": args.pooling,
            "spatial_crop": args.spatial_crop,
            "target_side": args.side,
            "split_strategy": split_strategy,
            "device": str(device),
            "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "num_slices": args.num_slices,
            "slice_selection": args.slice_selection,
            "image_size": args.image_size,
            "max_source_slices": args.max_source_slices,
            "freeze_encoder": args.freeze_encoder,
            "train_last_block_only": args.train_last_block_only,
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
            "early_stopped": early_stopped,
            "stopped_epoch": stopped_epoch,
            "patience": args.patience,
            "best_model": str(best_path),
        }
        if final:
            train_eval = evaluate(model, train_eval_loader, device)
            val_eval = evaluate(model, val_loader, device)
            summary["train_eval"] = {k: v for k, v in train_eval.items() if k not in {"truth", "pred", "prob_positive", "roc_curve"}}
            summary["val_eval"] = {k: v for k, v in val_eval.items() if k not in {"truth", "pred", "prob_positive", "roc_curve"}}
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
    parser.add_argument("--side", choices=["left", "right"], default="right")
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/training/side-binary-slice-mil"))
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
    parser.add_argument("--val-fraction", type=float, default=0.2)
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
    print(json.dumps(train(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
