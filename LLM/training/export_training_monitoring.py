from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


def load_summary(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def history_rows(summary: dict[str, Any]) -> list[dict[str, float | int]]:
    rows: list[dict[str, float | int]] = []
    for item in summary["history"]:
        train = item["train"]
        val = item["val"]
        rows.append(
            {
                "epoch": int(item["epoch"]),
                "train_loss": float(train["loss"]),
                "train_accuracy": float(train["accuracy"]),
                "val_loss": float(val["loss"]),
                "val_accuracy": float(val["accuracy"]),
                "loss_gap_val_minus_train": float(val["loss"]) - float(train["loss"]),
                "accuracy_gap_train_minus_val": float(train["accuracy"]) - float(val["accuracy"]),
            }
        )
    return rows


def write_history_csv(rows: list[dict[str, float | int]], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def best_epoch(rows: list[dict[str, float | int]], key: str, maximize: bool) -> dict[str, float | int]:
    return sorted(rows, key=lambda row: float(row[key]), reverse=maximize)[0]


def trend(rows: list[dict[str, float | int]]) -> dict[str, Any]:
    first = rows[0]
    last = rows[-1]
    best_acc = best_epoch(rows, "val_accuracy", maximize=True)
    best_loss = best_epoch(rows, "val_loss", maximize=False)
    return {
        "epochs": len(rows),
        "first_train_loss": first["train_loss"],
        "last_train_loss": last["train_loss"],
        "first_val_loss": first["val_loss"],
        "last_val_loss": last["val_loss"],
        "first_train_accuracy": first["train_accuracy"],
        "last_train_accuracy": last["train_accuracy"],
        "first_val_accuracy": first["val_accuracy"],
        "last_val_accuracy": last["val_accuracy"],
        "best_val_accuracy_epoch": best_acc["epoch"],
        "best_val_accuracy": best_acc["val_accuracy"],
        "best_val_loss_epoch": best_loss["epoch"],
        "best_val_loss": best_loss["val_loss"],
        "final_loss_gap_val_minus_train": last["loss_gap_val_minus_train"],
        "final_accuracy_gap_train_minus_val": last["accuracy_gap_train_minus_val"],
    }


def scale(value: float, min_value: float, max_value: float, size: float) -> float:
    if max_value <= min_value:
        return size / 2
    return (value - min_value) / (max_value - min_value) * size


def polyline(points: list[tuple[float, float]], color: str) -> str:
    data = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polyline fill="none" stroke="{color}" stroke-width="2.2" points="{data}" />'


def write_svg(rows: list[dict[str, float | int]], path: Path) -> None:
    width = 920
    height = 520
    margin = 56
    panel_gap = 48
    panel_h = (height - margin * 2 - panel_gap) / 2
    panel_w = width - margin * 2

    epochs = [float(row["epoch"]) for row in rows]
    min_epoch, max_epoch = min(epochs), max(epochs)

    losses = [float(row["train_loss"]) for row in rows] + [float(row["val_loss"]) for row in rows]
    loss_min, loss_max = min(losses), max(losses)
    acc_min, acc_max = 0.0, 1.0

    def points(metric: str, panel_top: float, min_value: float, max_value: float) -> list[tuple[float, float]]:
        result = []
        for row in rows:
            x = margin + scale(float(row["epoch"]), min_epoch, max_epoch, panel_w)
            y = panel_top + panel_h - scale(float(row[metric]), min_value, max_value, panel_h)
            result.append((x, y))
        return result

    loss_top = margin
    acc_top = margin + panel_h + panel_gap
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#111" />',
        '<style>text{font-family:Arial,sans-serif;font-size:13px;fill:#ddd}.title{font-size:18px;font-weight:700}.axis{stroke:#777;stroke-width:1}.grid{stroke:#333;stroke-width:1}</style>',
        f'<text x="{margin}" y="28" class="title">Training Monitoring</text>',
        f'<text x="{margin}" y="{loss_top - 14}">Loss</text>',
        f'<line class="axis" x1="{margin}" y1="{loss_top + panel_h}" x2="{margin + panel_w}" y2="{loss_top + panel_h}" />',
        f'<line class="axis" x1="{margin}" y1="{loss_top}" x2="{margin}" y2="{loss_top + panel_h}" />',
        polyline(points("train_loss", loss_top, loss_min, loss_max), "#68d391"),
        polyline(points("val_loss", loss_top, loss_min, loss_max), "#fc8181"),
        f'<text x="{margin + panel_w - 185}" y="{loss_top + 18}">train_loss</text>',
        f'<rect x="{margin + panel_w - 210}" y="{loss_top + 8}" width="18" height="4" fill="#68d391" />',
        f'<text x="{margin + panel_w - 185}" y="{loss_top + 38}">val_loss</text>',
        f'<rect x="{margin + panel_w - 210}" y="{loss_top + 28}" width="18" height="4" fill="#fc8181" />',
        f'<text x="{margin}" y="{acc_top - 14}">Accuracy</text>',
        f'<line class="axis" x1="{margin}" y1="{acc_top + panel_h}" x2="{margin + panel_w}" y2="{acc_top + panel_h}" />',
        f'<line class="axis" x1="{margin}" y1="{acc_top}" x2="{margin}" y2="{acc_top + panel_h}" />',
        polyline(points("train_accuracy", acc_top, acc_min, acc_max), "#63b3ed"),
        polyline(points("val_accuracy", acc_top, acc_min, acc_max), "#f6e05e"),
        f'<text x="{margin + panel_w - 185}" y="{acc_top + 18}">train_accuracy</text>',
        f'<rect x="{margin + panel_w - 210}" y="{acc_top + 8}" width="18" height="4" fill="#63b3ed" />',
        f'<text x="{margin + panel_w - 185}" y="{acc_top + 38}">val_accuracy</text>',
        f'<rect x="{margin + panel_w - 210}" y="{acc_top + 28}" width="18" height="4" fill="#f6e05e" />',
    ]
    for row in rows:
        x = margin + scale(float(row["epoch"]), min_epoch, max_epoch, panel_w)
        svg.append(f'<text x="{x - 4:.1f}" y="{height - 20}">{int(row["epoch"])}</text>')
    svg.append("</svg>")
    path.write_text("\n".join(svg), encoding="utf-8")


def write_report(summary: dict[str, Any], rows: list[dict[str, float | int]], path: Path) -> None:
    t = trend(rows)
    lines = [
        "# Training Monitoring Report",
        "",
        f"- run input: `{summary.get('input', '')}`",
        f"- device: `{summary.get('device', '')}` / `{summary.get('device_name', '')}`",
        f"- rows: train `{summary.get('train_rows')}`, val `{summary.get('val_rows')}`",
        f"- epochs completed: `{t['epochs']}`",
        f"- best validation accuracy: `{float(t['best_val_accuracy']):.3f}` at epoch `{t['best_val_accuracy_epoch']}`",
        f"- best validation loss: `{float(t['best_val_loss']):.3f}` at epoch `{t['best_val_loss_epoch']}`",
        f"- train loss: `{float(t['first_train_loss']):.3f}` -> `{float(t['last_train_loss']):.3f}`",
        f"- val loss: `{float(t['first_val_loss']):.3f}` -> `{float(t['last_val_loss']):.3f}`",
        f"- train accuracy: `{float(t['first_train_accuracy']):.3f}` -> `{float(t['last_train_accuracy']):.3f}`",
        f"- val accuracy: `{float(t['first_val_accuracy']):.3f}` -> `{float(t['last_val_accuracy']):.3f}`",
        f"- final loss gap val-train: `{float(t['final_loss_gap_val_minus_train']):.3f}`",
        f"- final accuracy gap train-val: `{float(t['final_accuracy_gap_train_minus_val']):.3f}`",
        "",
        "Interpretation:",
        "",
        early_stopping_line(summary),
        "- The checkpoint is selected by best validation accuracy.",
        "- The widening train/validation gap indicates overfitting and noisy validation behavior.",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def early_stopping_line(summary: dict[str, Any]) -> str:
    if not summary.get("early_stopping_enabled"):
        return "- This run did not use early stopping; it completed the configured epoch count."
    if summary.get("early_stopped"):
        return (
            f"- Early stopping triggered at epoch `{summary.get('stopped_epoch')}` "
            f"with patience `{summary.get('patience')}`."
        )
    return "- Early stopping was enabled but did not trigger."


def export(summary_path: Path, out_dir: Path | None) -> dict[str, str]:
    summary = load_summary(summary_path)
    rows = history_rows(summary)
    target_dir = out_dir or summary_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    history_path = target_dir / "history.csv"
    report_path = target_dir / "training_monitoring_report.md"
    trend_path = target_dir / "training_monitoring.json"
    svg_path = target_dir / "loss_accuracy_curves.svg"
    write_history_csv(rows, history_path)
    trend_path.write_text(json.dumps(trend(rows), ensure_ascii=False, indent=2), encoding="utf-8")
    write_svg(rows, svg_path)
    write_report(summary, rows, report_path)
    return {
        "history_csv": str(history_path),
        "monitoring_json": str(trend_path),
        "curves_svg": str(svg_path),
        "report_md": str(report_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("summary_json", type=Path)
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(export(args.summary_json, args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
