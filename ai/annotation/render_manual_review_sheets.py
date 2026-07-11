from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
from typing import Any

import numpy as np
import pydicom
from PIL import Image, ImageDraw, ImageFont


def project_path(value: str) -> Path:
    return Path(value.replace("\\", os.sep))


def safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)[:140]


def read_rows(path: Path, limit: int | None) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if limit is not None:
        rows = rows[:limit]
    return rows


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def orientation_note(path: Path) -> str:
    try:
        ds = pydicom.dcmread(str(path), stop_before_pixels=True, specific_tags=["ImageOrientationPatient", "PatientPosition"])
        iop = [float(value) for value in getattr(ds, "ImageOrientationPatient", [])]
        patient_position = str(getattr(ds, "PatientPosition", ""))
        if len(iop) >= 3:
            row_x = iop[0]
            if row_x > 0.5:
                mapping = "image_right ~= patient_left"
            elif row_x < -0.5:
                mapping = "image_right ~= patient_right"
            else:
                mapping = "image-left/right mapping uncertain"
            return f"{patient_position} | IOP row_x={row_x:.2f} | {mapping}"
        return f"{patient_position} | IOP unavailable"
    except Exception as exc:
        return f"orientation unavailable: {type(exc).__name__}"


def window_u8(hu: np.ndarray, low: float = -100.0, high: float = 700.0) -> np.ndarray:
    clipped = np.clip(hu, low, high)
    return ((clipped - low) / (high - low) * 255.0).astype(np.uint8)


def selected_items(row: dict[str, str], max_slices: int) -> list[dict[str, Any]]:
    payload = json.loads(project_path(row["evidence_json"]).read_text(encoding="utf-8"))
    scores = [item for item in payload["scores"] if "error" not in item and item.get("file")]
    usable = [item for item in scores if item.get("is_usable")]
    by_index = {int(item["series_index"]): item for item in usable}

    selected_indices: list[int] = []
    for value in row.get("selected_slice_indices", "").split(";"):
        try:
            selected_indices.append(int(value))
        except ValueError:
            pass

    selected = [by_index[index] for index in selected_indices if index in by_index]
    if not selected:
        selected = sorted(usable or scores, key=lambda item: (float(item.get("asymmetry", 0.0)), int(item.get("stronger_score", 0))), reverse=True)
    if len(selected) > max_slices:
        indices = np.linspace(0, len(selected) - 1, max_slices, dtype=int).tolist()
        selected = [selected[index] for index in indices]
    return selected


def draw_slice(item: dict[str, Any], tile_size: int) -> Image.Image:
    hu = read_hu(project_path(item["file"]))
    img = Image.fromarray(window_u8(hu)).convert("RGB")
    img.thumbnail((tile_size, tile_size), Image.Resampling.BILINEAR)
    tile = Image.new("RGB", (tile_size, tile_size + 34), (0, 0, 0))
    tile.paste(img, ((tile_size - img.width) // 2, 0))
    draw = ImageDraw.Draw(tile)
    text = (
        f"idx={item.get('series_index')} "
        f"L={item.get('left_score','')} R={item.get('right_score','')} "
        f"r={float(item.get('ratio_weaker_to_stronger', 0.0)):.2f}"
    )
    draw.rectangle([0, tile_size, tile_size, tile_size + 34], fill=(0, 0, 0))
    draw.text((6, tile_size + 8), text, fill=(255, 255, 255))
    return tile


def render_case(row: dict[str, str], out_dir: Path, max_slices: int, tile_size: int) -> dict[str, str]:
    case_id = f"{safe_name(row.get('patient_id', 'unknown'))}__{safe_name(row.get('series_uid', 'unknown'))}"
    case_dir = out_dir / "cases" / case_id
    case_dir.mkdir(parents=True, exist_ok=True)
    items = selected_items(row, max_slices)
    tiles = [draw_slice(item, tile_size) for item in items]
    cols = 4
    rows_count = max(1, math.ceil(len(tiles) / cols))
    header_h = 96
    sheet = Image.new("RGB", (cols * tile_size, header_h + rows_count * (tile_size + 34)), (0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    title = f"{row.get('patient_id')} | {row.get('series_description')} | auto={row.get('ternary_training_label', '')}"
    subtitle = f"status={row.get('training_use_status', '')} | reason={row.get('training_use_reason', '')}"
    orient = orientation_note(project_path(items[0]["file"])) if items else "orientation unavailable"
    draw.text((10, 10), title, fill=(255, 255, 255))
    draw.text((10, 34), subtitle, fill=(220, 220, 220))
    draw.text((10, 58), orient, fill=(255, 220, 120))
    draw.text((10, 78), "Raw HU window [-100,700], non-expert visual review only.", fill=(180, 220, 255))
    for i, tile in enumerate(tiles):
        x = (i % cols) * tile_size
        y = header_h + (i // cols) * (tile_size + 34)
        sheet.paste(tile, (x, y))
    sheet_path = case_dir / "manual_review_sheet.png"
    sheet.save(sheet_path)
    return {
        "patient_id": row.get("patient_id", ""),
        "series_uid": row.get("series_uid", ""),
        "series_description": row.get("series_description", ""),
        "auto_ternary_label": row.get("ternary_training_label", ""),
        "training_use_status": row.get("training_use_status", ""),
        "orientation_note": orient,
        "review_sheet": str(sheet_path),
        "evidence_json": row.get("evidence_json", ""),
        "selected_slice_indices": row.get("selected_slice_indices", ""),
    }


def make_batch_sheets(manifest_rows: list[dict[str, str]], out_dir: Path, batch_size: int, thumb_width: int) -> None:
    batch_dir = out_dir / "batches"
    batch_dir.mkdir(parents=True, exist_ok=True)
    for batch_start in range(0, len(manifest_rows), batch_size):
        batch = manifest_rows[batch_start : batch_start + batch_size]
        thumbs: list[Image.Image] = []
        for item in batch:
            img = Image.open(project_path(item["review_sheet"])).convert("RGB")
            ratio = thumb_width / img.width
            thumb = img.resize((thumb_width, int(img.height * ratio)), Image.Resampling.BILINEAR)
            thumbs.append(thumb)
        width = thumb_width
        height = sum(img.height for img in thumbs)
        sheet = Image.new("RGB", (width, height), (0, 0, 0))
        y = 0
        for img in thumbs:
            sheet.paste(img, (0, y))
            y += img.height
        batch_index = batch_start // batch_size + 1
        sheet.save(batch_dir / f"batch_{batch_index:03d}.png")


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.labels_csv, args.limit)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows = [render_case(row, args.out_dir, args.max_slices, args.tile_size) for row in rows]
    manifest_path = args.out_dir / "manual_review_manifest.csv"
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)
    make_batch_sheets(manifest_rows, args.out_dir, args.batch_size, args.batch_thumb_width)
    summary = {
        "labels_csv": str(args.labels_csv),
        "out_dir": str(args.out_dir),
        "manifest": str(manifest_path),
        "row_count": len(manifest_rows),
        "case_dir": str(args.out_dir / "cases"),
        "batch_dir": str(args.out_dir / "batches"),
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", type=Path, default=Path("artifacts/image-weak-labels-v2/image_weak_stenosis_labels_zh_review.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/manual-review-v1"))
    parser.add_argument("--max-slices", type=int, default=12)
    parser.add_argument("--tile-size", type=int, default=224)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--batch-thumb-width", type=int, default=896)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
