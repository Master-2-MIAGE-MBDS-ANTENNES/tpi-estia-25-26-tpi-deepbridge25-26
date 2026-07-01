from __future__ import annotations

import argparse
import ast
import csv
import json
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pydicom
from PIL import Image, ImageDraw


CTA_KEYWORDS = (
    "TSA",
    "TSAO",
    "ANGIO TSA",
    "CAROTIDE",
    "CAROTIDES",
)

AUXILIARY_KEYWORDS = (
    "RAPPORT DOSE",
    "SCREEN SAVE",
    "COMPARISONAUTOATLASMATCHING",
    "AW ELECTRONIC FILM",
    "REFORMATTED",
    "SMART PREP",
)


@dataclass(frozen=True)
class SeriesRow:
    patient_id: str
    series_uid: str
    dicom_count: int
    series_description: str
    study_description: str
    has_slice_location_count: int
    missing_slice_location_count: int
    has_any_slice_location: bool
    all_missing_slice_location: bool
    pixel_spacing_mode: str
    slice_thickness_mode: str
    spacing_between_slices_mode: str
    rows_cols_mode: str
    cab_stem_mode: str


def truthy(value: str) -> bool:
    return str(value).strip().lower() == "true"


def as_int(value: str) -> int:
    try:
        return int(float(str(value).strip()))
    except Exception:
        return 0


def as_float(value: str) -> float | None:
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_manifest(path: Path) -> list[SeriesRow]:
    rows: list[SeriesRow] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for item in csv.DictReader(handle):
            rows.append(
                SeriesRow(
                    patient_id=item["patient_id"],
                    series_uid=item["series_uid"],
                    dicom_count=as_int(item["dicom_count"]),
                    series_description=item["series_description"],
                    study_description=item["study_description"],
                    has_slice_location_count=as_int(item["has_slice_location_count"]),
                    missing_slice_location_count=as_int(item["missing_slice_location_count"]),
                    has_any_slice_location=truthy(item["has_any_slice_location"]),
                    all_missing_slice_location=truthy(item["all_missing_slice_location"]),
                    pixel_spacing_mode=item["pixel_spacing_mode"],
                    slice_thickness_mode=item["slice_thickness_mode"],
                    spacing_between_slices_mode=item["spacing_between_slices_mode"],
                    rows_cols_mode=item["rows_cols_mode"],
                    cab_stem_mode=item["cab_stem_mode"],
                )
            )
    return rows


def classify(row: SeriesRow) -> dict[str, Any]:
    desc = row.series_description.upper()
    study = row.study_description.upper()
    combined = f"{desc} {study}"
    reasons: list[str] = []

    likely_cta_name = any(keyword in combined for keyword in CTA_KEYWORDS)
    auxiliary_name = any(keyword in combined for keyword in AUXILIARY_KEYWORDS)
    slice_thickness = as_float(row.slice_thickness_mode)
    thin_enough = slice_thickness is not None and slice_thickness <= 1.25
    has_volume = row.dicom_count >= 100 and row.has_any_slice_location
    high_count = row.dicom_count >= 300
    standard_matrix = row.rows_cols_mode == "512x512"

    if auxiliary_name:
        category = "excluded_auxiliary_non_target"
        quality = "bad"
        carotid_visible = "unlikely"
        reasons.append("series description looks like report, screen save, atlas matching, or reformatted auxiliary output")
    elif row.all_missing_slice_location:
        category = "excluded_no_spatial_ordering"
        quality = "bad"
        carotid_visible = "unlikely"
        reasons.append("series has no SliceLocation and is not reliable as a 3D CTA volume")
    elif not has_volume:
        category = "excluded_short_or_incomplete_volume"
        quality = "bad"
        carotid_visible = "uncertain"
        reasons.append("series is too short or incomplete for CTA volume review")
    elif likely_cta_name and high_count and thin_enough and standard_matrix:
        category = "high_confidence_cta_candidate"
        quality = "good"
        carotid_visible = "likely"
        reasons.append("CTA-like description with thin slices, 512x512 matrix, and enough ordered slices")
    elif likely_cta_name and has_volume:
        category = "medium_confidence_cta_candidate"
        quality = "medium"
        carotid_visible = "likely" if thin_enough else "uncertain"
        reasons.append("CTA-like description with ordered slices, but one quality criterion is weaker or missing")
    else:
        category = "low_confidence_review_candidate"
        quality = "medium" if has_volume else "bad"
        carotid_visible = "uncertain"
        reasons.append("ordered CT volume, but description is not clearly carotid/TSA CTA")

    if not standard_matrix:
        reasons.append(f"matrix is {row.rows_cols_mode or 'unknown'}, not standard 512x512")
    if slice_thickness is None:
        reasons.append("slice thickness is missing")
    elif slice_thickness > 1.25:
        reasons.append(f"slice thickness is {slice_thickness}, thicker than expected CTA target")
    if row.missing_slice_location_count:
        reasons.append(f"{row.missing_slice_location_count} slices are missing SliceLocation")

    return {
        "coarse_category": category,
        "series_quality": quality,
        "carotid_visible_proxy": carotid_visible,
        "suspected_side": "unknown_requires_human_or_model_review",
        "severity_guess": "unknown_requires_human_or_model_review",
        "needs_human_review": category.endswith("cta_candidate") or category == "low_confidence_review_candidate",
        "classification_method": "metadata_and_preview_heuristic_v1",
        "reasons": reasons,
    }


def read_sort_key(path: Path) -> tuple[float, int, str]:
    ds = pydicom.dcmread(str(path), stop_before_pixels=True, specific_tags=["SliceLocation", "InstanceNumber"])
    loc = getattr(ds, "SliceLocation", None)
    inst = getattr(ds, "InstanceNumber", None)
    try:
        loc_value = float(loc)
    except Exception:
        loc_value = math.inf
    try:
        inst_value = int(inst)
    except Exception:
        inst_value = 0
    return loc_value, inst_value, str(path)


def find_series_files(dicom_root: Path, row: SeriesRow) -> list[Path]:
    cab_dir = dicom_root / row.cab_stem_mode
    if not cab_dir.exists():
        return []

    leaf_dirs: dict[Path, list[Path]] = {}
    for file_path in cab_dir.rglob("*.dcm"):
        leaf_dirs.setdefault(file_path.parent, []).append(file_path)

    if len(leaf_dirs) == 1:
        return sorted(next(iter(leaf_dirs.values())), key=lambda p: p.name)

    for files in leaf_dirs.values():
        if not files:
            continue
        try:
            ds = pydicom.dcmread(
                str(files[0]),
                stop_before_pixels=True,
                specific_tags=["SeriesInstanceUID"],
            )
            if str(getattr(ds, "SeriesInstanceUID", "")) == row.series_uid:
                return sorted(files, key=lambda p: p.name)
        except Exception:
            continue

    matched: list[Path] = []
    for files in leaf_dirs.values():
        for file_path in files:
            try:
                ds = pydicom.dcmread(
                    str(file_path),
                    stop_before_pixels=True,
                    specific_tags=["SeriesInstanceUID"],
                )
                if str(getattr(ds, "SeriesInstanceUID", "")) == row.series_uid:
                    matched.append(file_path)
            except Exception:
                continue
    return sorted(matched, key=lambda p: p.name)


def window_image(hu: np.ndarray, low: float, high: float) -> np.ndarray:
    clipped = np.clip(hu, low, high)
    return ((clipped - low) / (high - low) * 255.0).astype(np.uint8)


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def save_png(array: np.ndarray, path: Path) -> None:
    Image.fromarray(array).save(path)


def resize_height(image: Image.Image, target_height: int) -> Image.Image:
    if image.height == target_height:
        return image
    width = max(1, round(image.width * target_height / image.height))
    return image.resize((width, target_height), Image.Resampling.BILINEAR)


def parse_pixel_spacing(value: str) -> tuple[float, float] | None:
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, (list, tuple)) and len(parsed) >= 2:
            return float(parsed[0]), float(parsed[1])
    except Exception:
        pass
    parts = text.replace("\\", ",").replace("[", "").replace("]", "").split(",")
    if len(parts) >= 2:
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            return None
    return None


def resize_to_physical_aspect(
    image: Image.Image,
    *,
    width_mm: float,
    height_mm: float,
    target_height: int = 768,
) -> Image.Image:
    if width_mm <= 0 or height_mm <= 0:
        return resize_height(image, 512)
    width = max(1, round(target_height * width_mm / height_mm))
    return image.resize((width, target_height), Image.Resampling.BILINEAR)


def make_contact_sheet(images: list[np.ndarray], labels: list[str], out_path: Path) -> None:
    thumbs = [Image.fromarray(img).resize((180, 180), Image.Resampling.BILINEAR) for img in images]
    sheet = Image.new("L", (3 * 180, 3 * 205), 0)
    draw = ImageDraw.Draw(sheet)
    for idx, thumb in enumerate(thumbs[:9]):
        x = (idx % 3) * 180
        y = (idx // 3) * 205
        sheet.paste(thumb, (x, y))
        draw.text((x + 4, y + 182), labels[idx], fill=255)
    sheet.save(out_path)


def generate_previews(files: list[Path], out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sort_items: list[tuple[tuple[float, int, str], Path]] = []
    for file_path in files:
        try:
            sort_items.append((read_sort_key(file_path), file_path))
        except Exception:
            continue
    ordered = [path for _, path in sorted(sort_items, key=lambda item: item[0])]
    if not ordered:
        return {"preview_status": "failed_no_ordered_files"}

    n = len(ordered)
    contact_indices = np.linspace(0, n - 1, num=min(9, n), dtype=int).tolist()
    mip_indices = np.linspace(0, n - 1, num=min(96, n), dtype=int).tolist()
    mid_index = n // 2

    contact_images: list[np.ndarray] = []
    contact_labels: list[str] = []
    for index in contact_indices:
        try:
            hu = read_hu(ordered[index])
            contact_images.append(window_image(hu, -100, 700))
            contact_labels.append(f"slice {index + 1}/{n}")
        except Exception:
            continue

    preview_paths: dict[str, str] = {}
    if contact_images:
        contact_path = out_dir / "contact_sheet_angio.png"
        make_contact_sheet(contact_images, contact_labels, contact_path)
        preview_paths["contact_sheet_angio"] = str(contact_path)

    try:
        mid_hu = read_hu(ordered[mid_index])
        axial_path = out_dir / "axial_mid_angio.png"
        save_png(window_image(mid_hu, -100, 700), axial_path)
        preview_paths["axial_mid_angio"] = str(axial_path)
    except Exception:
        pass

    stack: list[np.ndarray] = []
    for index in mip_indices:
        try:
            stack.append(read_hu(ordered[index]))
        except Exception:
            continue
    if stack:
        volume = np.stack(stack, axis=0)
        axial_mip = window_image(np.max(volume, axis=0), -100, 700)
        coronal_mip = window_image(np.max(volume, axis=1), -100, 700)
        sagittal_mip = window_image(np.max(volume, axis=2), -100, 700)

        axial_mip_path = out_dir / "axial_mip_angio.png"
        coronal_mip_path = out_dir / "coronal_mip_angio.png"
        sagittal_mip_path = out_dir / "sagittal_mip_angio.png"
        coronal_physical_path = out_dir / "coronal_mip_angio_physical.png"
        sagittal_physical_path = out_dir / "sagittal_mip_angio_physical.png"
        save_png(axial_mip, axial_mip_path)
        resize_height(Image.fromarray(coronal_mip), 512).save(coronal_mip_path)
        resize_height(Image.fromarray(sagittal_mip), 512).save(sagittal_mip_path)
        preview_paths["axial_mip_angio"] = str(axial_mip_path)
        preview_paths["coronal_mip_angio"] = str(coronal_mip_path)
        preview_paths["sagittal_mip_angio"] = str(sagittal_mip_path)

        selected_locs = [
            sort_items[index][0][0]
            for index in mip_indices
            if math.isfinite(sort_items[index][0][0])
        ]
        pixel_spacing = None
        try:
            first_ds = pydicom.dcmread(
                str(ordered[mid_index]),
                stop_before_pixels=True,
                specific_tags=["PixelSpacing", "SliceThickness"],
            )
            pixel_spacing = parse_pixel_spacing(str(getattr(first_ds, "PixelSpacing", "")))
        except Exception:
            pixel_spacing = None
        if pixel_spacing and selected_locs:
            row_spacing, col_spacing = pixel_spacing
            z_extent_mm = max(selected_locs) - min(selected_locs)
            if z_extent_mm <= 0:
                z_extent_mm = len(selected_locs) * float(getattr(first_ds, "SliceThickness", 1) or 1)
            coronal_width_mm = volume.shape[2] * col_spacing
            sagittal_width_mm = volume.shape[1] * row_spacing
            resize_to_physical_aspect(
                Image.fromarray(coronal_mip),
                width_mm=coronal_width_mm,
                height_mm=z_extent_mm,
            ).save(coronal_physical_path)
            resize_to_physical_aspect(
                Image.fromarray(sagittal_mip),
                width_mm=sagittal_width_mm,
                height_mm=z_extent_mm,
            ).save(sagittal_physical_path)
            preview_paths["coronal_mip_angio_physical"] = str(coronal_physical_path)
            preview_paths["sagittal_mip_angio_physical"] = str(sagittal_physical_path)

    return {
        "preview_status": "generated" if preview_paths else "failed_no_images",
        "ordered_file_count": n,
        "preview_paths": preview_paths,
    }


def safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)[:120]


def copy_manifest_files(out_dir: Path, manifest_path: Path) -> None:
    source_dir = out_dir / "source_manifests"
    source_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(manifest_path, source_dir / manifest_path.name)
    for sibling in (
        manifest_path.parent / "metadata_audit_summary.json",
        manifest_path.parent / "cab_listing_summary.json",
        manifest_path.parent / "cab_listing_counts.csv",
    ):
        if sibling.exists():
            shutil.copy2(sibling, source_dir / sibling.name)


def write_csv_with_fallback(path: Path, rows: list[dict[str, Any]]) -> Path:
    target = path
    try:
        handle = target.open("w", encoding="utf-8-sig", newline="")
    except PermissionError:
        target = path.with_name(f"{path.stem}.new{path.suffix}")
        handle = target.open("w", encoding="utf-8-sig", newline="")
    with handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return target


def run(
    manifest_path: Path,
    dicom_root: Path,
    out_dir: Path,
    preview_categories: set[str],
    max_preview_series: int | None,
) -> dict[str, Any]:
    rows = parse_manifest(manifest_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir = out_dir / "series_evidence"
    preview_root = out_dir / "previews"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    preview_root.mkdir(parents=True, exist_ok=True)
    copy_manifest_files(out_dir, manifest_path)

    output_rows: list[dict[str, Any]] = []
    category_counts: dict[str, int] = {}
    preview_series_count = 0

    for index, row in enumerate(rows, 1):
        info = classify(row)
        category = info["coarse_category"]
        category_counts[category] = category_counts.get(category, 0) + 1
        print(f"[{index}/{len(rows)}] {row.patient_id} {category} {row.series_description}", flush=True)

        series_files: list[Path] = []
        preview_info: dict[str, Any] = {"preview_status": "not_generated"}
        should_preview = category in preview_categories
        if should_preview and max_preview_series is not None and preview_series_count >= max_preview_series:
            should_preview = False
            preview_info = {"preview_status": "skipped_preview_limit_reached"}

        if should_preview:
            preview_series_count += 1
            series_files = find_series_files(dicom_root, row)
            series_out = preview_root / safe_name(row.patient_id) / safe_name(row.series_uid)
            if series_files:
                preview_info = generate_previews(series_files, series_out)
            else:
                preview_info = {"preview_status": "failed_series_files_not_found"}

        evidence = {
            "patient_id": row.patient_id,
            "series_uid": row.series_uid,
            "source_metadata": row.__dict__,
            "classification": info,
            "evidence": {
                "dicom_root": str(dicom_root),
                "manifest": str(manifest_path),
                "series_file_count_found": len(series_files) if series_files else None,
                **preview_info,
            },
            "medical_caveat": (
                "This is a coarse engineering classification for dataset triage and annotation preparation. "
                "It is not a medical diagnosis and does not replace expert review."
            ),
        }
        evidence_path = evidence_dir / f"{safe_name(row.patient_id)}__{safe_name(row.series_uid)}.json"
        evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

        output_rows.append(
            {
                "patient_id": row.patient_id,
                "series_uid": row.series_uid,
                "series_description": row.series_description,
                "study_description": row.study_description,
                "dicom_count": row.dicom_count,
                "rows_cols": row.rows_cols_mode,
                "slice_thickness": row.slice_thickness_mode,
                "spacing_between_slices": row.spacing_between_slices_mode,
                "has_slice_location_count": row.has_slice_location_count,
                "missing_slice_location_count": row.missing_slice_location_count,
                "coarse_category": category,
                "series_quality": info["series_quality"],
                "carotid_visible_proxy": info["carotid_visible_proxy"],
                "suspected_side": info["suspected_side"],
                "severity_guess": info["severity_guess"],
                "needs_human_review": info["needs_human_review"],
                "classification_method": info["classification_method"],
                "reasons": " | ".join(info["reasons"]),
                "evidence_json": str(evidence_path),
                "preview_status": preview_info.get("preview_status", "not_generated"),
                "preview_dir": str((preview_root / safe_name(row.patient_id) / safe_name(row.series_uid)))
                if should_preview
                else "",
            }
        )

    csv_path = write_csv_with_fallback(
        out_dir / "series_coarse_classification.csv",
        output_rows,
    )

    summary = {
        "series_total": len(rows),
        "category_counts": category_counts,
        "classification_csv": str(csv_path),
        "evidence_dir": str(evidence_dir),
        "preview_root": str(preview_root),
        "preview_categories": sorted(preview_categories),
        "preview_series_count": preview_series_count,
        "max_preview_series": max_preview_series,
        "medical_caveat": "Coarse triage only; all CTA candidates require expert review before becoming labels.",
    }
    summary_path = out_dir / "classification_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--dicom-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument(
        "--preview-category",
        action="append",
        default=["high_confidence_cta_candidate", "medium_confidence_cta_candidate"],
    )
    parser.add_argument("--max-preview-series", type=int, default=20)
    parser.add_argument("--no-previews", action="store_true")
    args = parser.parse_args()
    preview_categories = set() if args.no_previews else set(args.preview_category)
    summary = run(
        args.manifest,
        args.dicom_root,
        args.out_dir,
        preview_categories,
        None if args.no_previews else args.max_preview_series,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
