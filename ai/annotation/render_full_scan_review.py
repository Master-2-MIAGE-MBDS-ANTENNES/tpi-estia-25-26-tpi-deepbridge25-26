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
from PIL import Image, ImageDraw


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


def sort_key(path: Path) -> tuple[float, int, str]:
    try:
        ds = pydicom.dcmread(str(path), stop_before_pixels=True, force=True)
        ipp = getattr(ds, "ImagePositionPatient", None)
        if ipp is not None and len(ipp) >= 3:
            return (float(ipp[2]), int(getattr(ds, "InstanceNumber", 0) or 0), str(path))
        location = getattr(ds, "SliceLocation", None)
        if location is not None:
            return (float(location), int(getattr(ds, "InstanceNumber", 0) or 0), str(path))
        return (float(getattr(ds, "InstanceNumber", 0) or 0), 0, str(path))
    except Exception:
        return (0.0, 0, str(path))


def load_payload(row: dict[str, str]) -> dict[str, Any]:
    return json.loads(project_path(row["evidence_json"]).read_text(encoding="utf-8"))


def infer_series_files(payload: dict[str, Any]) -> list[Path]:
    score_files = [
        project_path(item["file"])
        for item in payload.get("scores", [])
        if item.get("file") and project_path(item["file"]).exists()
    ]
    if not score_files:
        raise RuntimeError("No score file path available to infer the original series directory.")
    series_dir = score_files[0].parent
    files = [path for path in series_dir.iterdir() if path.is_file()]
    dicom_files: list[Path] = []
    for path in files:
        try:
            pydicom.dcmread(str(path), stop_before_pixels=True, force=True)
            dicom_files.append(path)
        except Exception:
            pass
    if not dicom_files:
        raise RuntimeError(f"No DICOM files found in inferred series directory: {series_dir}")
    return sorted(dicom_files, key=sort_key)


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False, force=True)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def window_u8(hu: np.ndarray, low: float = -100.0, high: float = 700.0) -> np.ndarray:
    clipped = np.clip(hu, low, high)
    return ((clipped - low) / (high - low) * 255.0).astype(np.uint8)


def orientation_note(path: Path) -> str:
    try:
        ds = pydicom.dcmread(str(path), stop_before_pixels=True, force=True)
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


def score_lookup(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    for item in payload.get("scores", []):
        try:
            result[int(item["series_index"])] = item
        except Exception:
            pass
    return result


def draw_tile(path: Path, series_index: int, thumb_size: int, scores: dict[int, dict[str, Any]]) -> Image.Image:
    try:
        hu = read_hu(path)
        img = Image.fromarray(window_u8(hu)).convert("RGB")
        img.thumbnail((thumb_size, thumb_size), Image.Resampling.BILINEAR)
    except Exception as exc:
        img = Image.new("RGB", (thumb_size, thumb_size), (30, 0, 0))
        ImageDraw.Draw(img).text((6, 6), f"read error: {type(exc).__name__}", fill=(255, 180, 180))

    tile_h = thumb_size + 42
    tile = Image.new("RGB", (thumb_size, tile_h), (0, 0, 0))
    tile.paste(img, ((thumb_size - img.width) // 2, 0))
    draw = ImageDraw.Draw(tile)
    item = scores.get(series_index, {})
    if item:
        text = (
            f"idx={series_index} L={item.get('left_score','')} R={item.get('right_score','')} "
            f"a={float(item.get('asymmetry', 0.0)):.2f}"
        )
    else:
        text = f"idx={series_index} not sampled"
    draw.rectangle([0, thumb_size, thumb_size, tile_h], fill=(0, 0, 0))
    draw.text((5, thumb_size + 5), text, fill=(255, 255, 255))
    return tile


def render_page(
    files: list[Path],
    start: int,
    page_files: list[Path],
    page_path: Path,
    row: dict[str, str],
    payload: dict[str, Any],
    thumb_size: int,
    cols: int,
) -> None:
    scores = score_lookup(payload)
    tiles = [draw_tile(path, start + offset + 1, thumb_size, scores) for offset, path in enumerate(page_files)]
    header_h = 112
    tile_h = thumb_size + 42
    rows_count = max(1, math.ceil(len(tiles) / cols))
    sheet = Image.new("RGB", (cols * thumb_size, header_h + rows_count * tile_h), (0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    title = f"{row.get('patient_id')} | {row.get('series_description')} | auto={row.get('auto_ternary_label') or row.get('ternary_training_label','')}"
    page = f"slices {start + 1}-{start + len(page_files)} / {len(files)}"
    orient = orientation_note(page_files[0]) if page_files else "orientation unavailable"
    draw.text((10, 10), title, fill=(255, 255, 255))
    draw.text((10, 34), page, fill=(220, 220, 220))
    draw.text((10, 58), orient, fill=(255, 220, 120))
    draw.text((10, 82), "Full-scan review page: every slice is reachable; reviewer records the scope used.", fill=(180, 220, 255))
    for i, tile in enumerate(tiles):
        x = (i % cols) * thumb_size
        y = header_h + (i // cols) * tile_h
        sheet.paste(tile, (x, y))
    page_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(page_path)


def write_case_index(case_dir: Path, row: dict[str, str], page_paths: list[Path], total_slices: int) -> Path:
    links = "\n".join(f'<li><a href="{path.name}">{path.name}</a></li>' for path in page_paths)
    html = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Full scan review {row.get('patient_id')}</title>
  <style>body{{font-family:Arial,sans-serif;max-width:980px;margin:24px auto;line-height:1.4}}</style>
</head>
<body>
  <h1>Full Scan Review</h1>
  <p><b>Patient:</b> {row.get('patient_id','')}<br>
  <b>Series:</b> {row.get('series_uid','')}<br>
  <b>Description:</b> {row.get('series_description','')}<br>
  <b>Total slices:</b> {total_slices}</p>
  <p>Every rendered page is available for inspection. The reviewer does not have to use every page for every label, but must be able to navigate the full series and record the review scope, selected evidence slice indices, and confidence in the CSV template.</p>
  <ol>{links}</ol>
</body>
</html>
"""
    index_path = case_dir / "index.html"
    index_path.write_text(html, encoding="utf-8")
    return index_path


def render_case(row: dict[str, str], out_dir: Path, page_size: int, thumb_size: int, cols: int) -> dict[str, str]:
    payload = load_payload(row)
    files = infer_series_files(payload)
    case_id = f"{safe_name(row.get('patient_id', 'unknown'))}__{safe_name(row.get('series_uid', 'unknown'))}"
    case_dir = out_dir / "cases" / case_id
    page_paths: list[Path] = []
    for page_number, start in enumerate(range(0, len(files), page_size), start=1):
        page_files = files[start : start + page_size]
        page_path = case_dir / f"full_scan_page_{page_number:03d}.png"
        render_page(files, start, page_files, page_path, row, payload, thumb_size, cols)
        page_paths.append(page_path)
    index_path = write_case_index(case_dir, row, page_paths, len(files))
    return {
        "patient_id": row.get("patient_id", ""),
        "series_uid": row.get("series_uid", ""),
        "series_description": row.get("series_description", ""),
        "auto_ternary_label": row.get("auto_ternary_label", row.get("ternary_training_label", "")),
        "evidence_json": row.get("evidence_json", ""),
        "full_scan_index": str(index_path),
        "full_scan_case_dir": str(case_dir),
        "full_scan_slice_count": str(len(files)),
        "full_scan_page_count": str(len(page_paths)),
        "full_scan_review_accessible": "yes",
        "full_scan_review_scope": "",
        "full_scan_selected_slice_indices": "",
        "full_scan_review_label": "",
        "full_scan_review_confidence": "",
        "full_scan_review_notes": "",
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    rows = read_rows(args.input_csv, args.limit)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows = [render_case(row, args.out_dir, args.page_size, args.thumb_size, args.cols) for row in rows]
    manifest_path = args.out_dir / "full_scan_review_manifest.csv"
    template_path = args.out_dir / "full_scan_review_labels_template.csv"
    fieldnames = list(manifest_rows[0].keys()) if manifest_rows else []
    for path in [manifest_path, template_path]:
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(manifest_rows)
    summary = {
        "input_csv": str(args.input_csv),
        "out_dir": str(args.out_dir),
        "case_count": len(manifest_rows),
        "manifest": str(manifest_path),
        "labels_template": str(template_path),
        "requirement": "Every rendered page must be available for inspection; label rows must record review scope, evidence slices, and confidence.",
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-csv", type=Path, default=Path("artifacts/manual-review-v1/manual_review_manifest.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts/full-scan-review-v1"))
    parser.add_argument("--page-size", type=int, default=48)
    parser.add_argument("--thumb-size", type=int, default=128)
    parser.add_argument("--cols", type=int, default=6)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
