"""Create a traceable, non-diagnostic carotid geometry candidate report.

This is an engineering prototype for one DICOM series. It deliberately stops
before segmentation, centerline extraction, anatomical side mapping, and
NASCET/ECST measurement. High-HU connected components are only candidate
regions for human or model review.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pydicom
from PIL import Image, ImageDraw
from scipy import ndimage


GEOMETRY_STATUS = "geometry_candidate_only"
MEDICAL_ANNOTATION_STATUS = "not_medical_annotation"
VERSION = "carotid_geometry_prototype_v1"


@dataclass(frozen=True)
class SliceRecord:
    path: str
    patient_id: str
    series_uid: str
    series_description: str
    sop_instance_uid: str
    position_mm: float | None
    instance_number: int | None
    pixel_spacing_row_mm: float | None
    pixel_spacing_col_mm: float | None
    slice_thickness_mm: float | None
    rows: int | None
    columns: int | None


@dataclass(frozen=True)
class ComponentCandidate:
    center_x_px: float
    center_y_px: float
    area_px: int
    equivalent_diameter_mm: float | None
    mean_hu: float
    score: float
    status: str


def as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def as_int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def float_list(value: Any) -> list[float] | None:
    if value is None:
        return None
    try:
        parsed = [float(item) for item in value]
    except (TypeError, ValueError):
        return None
    return parsed


def project_position(ds: Any) -> float | None:
    """Use the image-plane normal when available, with metadata fallbacks."""

    position = float_list(getattr(ds, "ImagePositionPatient", None))
    orientation = float_list(getattr(ds, "ImageOrientationPatient", None))
    if position and len(position) >= 3 and orientation and len(orientation) >= 6:
        row = np.asarray(orientation[:3], dtype=np.float64)
        column = np.asarray(orientation[3:6], dtype=np.float64)
        normal = np.cross(row, column)
        norm = np.linalg.norm(normal)
        if norm > 0:
            return float(np.dot(np.asarray(position[:3]), normal / norm))
    return as_float(getattr(ds, "SliceLocation", None))


def iter_dicom_files(cab_dir: Path) -> Iterable[Path]:
    for path in cab_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() == ".dcm":
            yield path


def read_series_records(cab_dir: Path, series_uid: str) -> tuple[list[SliceRecord], dict[str, int]]:
    if not cab_dir.exists():
        raise FileNotFoundError(f"CAB directory does not exist: {cab_dir}")

    records: list[SliceRecord] = []
    counters = {"dicom_files_seen": 0, "metadata_read_failures": 0, "series_mismatch": 0, "duplicate_sop": 0}
    seen_sop: set[str] = set()

    for path in iter_dicom_files(cab_dir):
        counters["dicom_files_seen"] += 1
        try:
            ds = pydicom.dcmread(
                str(path),
                stop_before_pixels=True,
                specific_tags=[
                    "PatientID",
                    "SeriesInstanceUID",
                    "SeriesDescription",
                    "SOPInstanceUID",
                    "ImagePositionPatient",
                    "ImageOrientationPatient",
                    "SliceLocation",
                    "InstanceNumber",
                    "PixelSpacing",
                    "SliceThickness",
                    "Rows",
                    "Columns",
                ],
            )
        except Exception:
            counters["metadata_read_failures"] += 1
            continue

        current_uid = str(getattr(ds, "SeriesInstanceUID", ""))
        if current_uid != series_uid:
            counters["series_mismatch"] += 1
            continue

        sop_uid = str(getattr(ds, "SOPInstanceUID", ""))
        if sop_uid and sop_uid in seen_sop:
            counters["duplicate_sop"] += 1
            continue
        if sop_uid:
            seen_sop.add(sop_uid)

        spacing = float_list(getattr(ds, "PixelSpacing", None)) or []
        records.append(
            SliceRecord(
                path=str(path),
                patient_id=str(getattr(ds, "PatientID", "")),
                series_uid=current_uid,
                series_description=str(getattr(ds, "SeriesDescription", "")),
                sop_instance_uid=sop_uid,
                position_mm=project_position(ds),
                instance_number=as_int(getattr(ds, "InstanceNumber", None)),
                pixel_spacing_row_mm=spacing[0] if len(spacing) >= 1 else None,
                pixel_spacing_col_mm=spacing[1] if len(spacing) >= 2 else None,
                slice_thickness_mm=as_float(getattr(ds, "SliceThickness", None)),
                rows=as_int(getattr(ds, "Rows", None)),
                columns=as_int(getattr(ds, "Columns", None)),
            )
        )

    if not records:
        raise RuntimeError(f"No DICOM files matched SeriesInstanceUID: {series_uid}")

    records.sort(
        key=lambda item: (
            item.position_mm is None,
            item.position_mm if item.position_mm is not None else math.inf,
            item.instance_number if item.instance_number is not None else math.inf,
            item.path,
        )
    )
    return records, counters


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    array = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return array * slope + intercept


def window_image(hu: np.ndarray, low: float = -100.0, high: float = 700.0) -> np.ndarray:
    clipped = np.clip(hu, low, high)
    return ((clipped - low) / (high - low) * 255.0).astype(np.uint8)


def resize_gray(array: np.ndarray, size: int = 256) -> Image.Image:
    image = Image.fromarray(array.astype(np.uint8), mode="L")
    return image.resize((size, size), Image.Resampling.BILINEAR)


def save_array(array: np.ndarray, path: Path) -> None:
    Image.fromarray(array.astype(np.uint8), mode="L").save(path)


def save_fit_height(array: np.ndarray, path: Path, target_height: int = 512) -> None:
    image = Image.fromarray(array.astype(np.uint8), mode="L")
    if image.height != target_height:
        width = max(1, round(image.width * target_height / image.height))
        image = image.resize((width, target_height), Image.Resampling.BILINEAR)
    image.save(path)


def component_diameter_mm(area_px: int, record: SliceRecord) -> float | None:
    if not record.pixel_spacing_row_mm or not record.pixel_spacing_col_mm:
        return None
    area_mm2 = area_px * record.pixel_spacing_row_mm * record.pixel_spacing_col_mm
    return float(2.0 * math.sqrt(area_mm2 / math.pi))


def pick_component(
    components: list[ComponentCandidate],
    side: str,
    shape: tuple[int, int],
    previous: tuple[float, float] | None,
) -> ComponentCandidate | None:
    if not components:
        return None
    height, width = shape
    target_x = width * (0.38 if side == "image_left" else 0.62)
    target_y = height * 0.50
    if side == "image_left":
        side_components = [
            item for item in components if width * 0.18 <= item.center_x_px < width * 0.49
        ]
    else:
        side_components = [
            item for item in components if width * 0.51 < item.center_x_px <= width * 0.82
        ]
    if not side_components:
        return None

    def score(item: ComponentCandidate) -> float:
        x_score = math.exp(-abs(item.center_x_px - target_x) / (width * 0.16))
        y_score = math.exp(-abs(item.center_y_px - target_y) / (height * 0.35))
        area_score = math.exp(-abs(math.log(max(item.area_px, 1) / 80.0)) / 1.8)
        previous_score = 1.0
        if previous is not None:
            previous_score = math.exp(
                -math.hypot(item.center_x_px - previous[0], item.center_y_px - previous[1])
                / (width * 0.18)
            )
        return 0.37 * x_score + 0.20 * y_score + 0.20 * area_score + 0.23 * previous_score

    best = max(side_components, key=score)
    candidate_score = score(best)
    status = "candidate" if candidate_score >= 0.48 else "weak_candidate" if candidate_score >= 0.32 else "not_detected"
    if status == "not_detected":
        return None
    return ComponentCandidate(
        center_x_px=best.center_x_px,
        center_y_px=best.center_y_px,
        area_px=best.area_px,
        equivalent_diameter_mm=best.equivalent_diameter_mm,
        mean_hu=best.mean_hu,
        score=float(candidate_score),
        status=status,
    )


def detect_candidates(
    hu: np.ndarray,
    record: SliceRecord,
    previous: dict[str, tuple[float, float] | None],
    threshold_hu: float,
    min_area_px: int,
    max_area_px: int,
) -> dict[str, ComponentCandidate | None]:
    if hu.ndim != 2:
        return {"image_left": None, "image_right": None}
    height, width = hu.shape
    mask = hu >= threshold_hu
    mask[: round(height * 0.08), :] = False
    mask[round(height * 0.92) :, :] = False
    mask[:, : round(width * 0.12)] = False
    mask[:, round(width * 0.88) :] = False

    labels, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    if count == 0:
        return {"image_left": None, "image_right": None}
    areas = np.bincount(labels.ravel())
    objects = ndimage.find_objects(labels)
    components: list[ComponentCandidate] = []
    for label_id in range(1, count + 1):
        area = int(areas[label_id]) if label_id < len(areas) else 0
        if area < min_area_px or area > max_area_px:
            continue
        region = objects[label_id - 1]
        if region is None:
            continue
        ys, xs = region
        component = labels[region] == label_id
        local_y, local_x = np.nonzero(component)
        if len(local_x) == 0:
            continue
        center_x = float(local_x.mean() + xs.start)
        center_y = float(local_y.mean() + ys.start)
        mean_hu = float(hu[region][component].mean())
        components.append(
            ComponentCandidate(
                center_x_px=center_x,
                center_y_px=center_y,
                area_px=area,
                equivalent_diameter_mm=component_diameter_mm(area, record),
                mean_hu=mean_hu,
                score=0.0,
                status="unscored",
            )
        )

    result = {
        "image_left": pick_component(components, "image_left", hu.shape, previous.get("image_left")),
        "image_right": pick_component(components, "image_right", hu.shape, previous.get("image_right")),
    }
    for side, candidate in result.items():
        if candidate and candidate.status == "candidate":
            previous[side] = (candidate.center_x_px, candidate.center_y_px)
    return result


def candidate_row(index: int, record: SliceRecord, candidates: dict[str, ComponentCandidate | None]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "slice_index": index,
        "file_name": Path(record.path).name,
        "position_mm": record.position_mm,
    }
    for side in ("image_left", "image_right"):
        prefix = f"{side}_"
        candidate = candidates.get(side)
        row[f"{prefix}x_px"] = candidate.center_x_px if candidate else None
        row[f"{prefix}y_px"] = candidate.center_y_px if candidate else None
        row[f"{prefix}area_px"] = candidate.area_px if candidate else None
        row[f"{prefix}equivalent_diameter_mm"] = candidate.equivalent_diameter_mm if candidate else None
        row[f"{prefix}mean_hu"] = candidate.mean_hu if candidate else None
        row[f"{prefix}candidate_score"] = candidate.score if candidate else None
        row[f"{prefix}status"] = candidate.status if candidate else "not_detected"
    return row


def finite_values(rows: list[dict[str, Any]], side: str) -> np.ndarray:
    values = np.full(len(rows), np.nan, dtype=np.float64)
    key = f"{side}_equivalent_diameter_mm"
    score_key = f"{side}_candidate_score"
    for index, row in enumerate(rows):
        value = as_float(row.get(key))
        score = as_float(row.get(score_key))
        if value is not None and score is not None and score >= 0.40:
            values[index] = value
    return values


def interpolate_for_smoothing(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    valid = np.isfinite(values)
    if valid.sum() < 2:
        return values.copy(), valid
    indices = np.arange(len(values))
    filled = values.copy()
    valid_indices = indices[valid]
    filled[~valid] = np.interp(indices[~valid], valid_indices, values[valid])
    return filled, valid


def summarize_side(rows: list[dict[str, Any]], records: list[SliceRecord], side: str) -> dict[str, Any]:
    values = finite_values(rows, side)
    valid = np.isfinite(values)
    summary: dict[str, Any] = {
        "coordinate_system": "image_axis_only",
        "candidate_count": int(valid.sum()),
        "coverage_percent": round(float(valid.mean() * 100.0), 2) if len(valid) else 0.0,
        "min_equivalent_diameter_mm": None,
        "reference_equivalent_diameter_mm": None,
        "relative_diameter_drop_proxy_percent": None,
        "min_slice_index": None,
        "min_position_mm": None,
        "status": "insufficient_candidate_points",
    }
    if valid.sum() < 5:
        return summary

    filled, _ = interpolate_for_smoothing(values)
    smoothed = ndimage.median_filter(filled, size=9, mode="nearest")
    valid_indices = np.flatnonzero(valid)
    first, last = int(valid_indices[0]), int(valid_indices[-1])
    search_indices = valid_indices[(valid_indices >= first + 2) & (valid_indices <= last - 2)]
    if len(search_indices) == 0:
        search_indices = valid_indices
    min_index = int(search_indices[np.argmin(smoothed[search_indices])])
    minimum = float(smoothed[min_index])
    reference = float(np.percentile(smoothed[valid_indices], 75))
    relative_drop = max(0.0, (1.0 - minimum / reference) * 100.0) if reference > 0 else None
    summary.update(
        {
            "min_equivalent_diameter_mm": round(minimum, 4),
            "reference_equivalent_diameter_mm": round(reference, 4),
            "relative_diameter_drop_proxy_percent": round(relative_drop, 2) if relative_drop is not None else None,
            "min_slice_index": min_index,
            "min_position_mm": records[min_index].position_mm,
            "status": "candidate_curve_ready_for_review",
        }
    )
    return summary


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "slice_index",
        "file_name",
        "position_mm",
        "image_left_x_px",
        "image_left_y_px",
        "image_left_area_px",
        "image_left_equivalent_diameter_mm",
        "image_left_mean_hu",
        "image_left_candidate_score",
        "image_left_status",
        "image_right_x_px",
        "image_right_y_px",
        "image_right_area_px",
        "image_right_equivalent_diameter_mm",
        "image_right_mean_hu",
        "image_right_candidate_score",
        "image_right_status",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_manifest(path: Path, records: list[SliceRecord], counters: dict[str, int]) -> None:
    payload = {
        "status": GEOMETRY_STATUS,
        "record_count": len(records),
        "scan_counters": counters,
        "records": [asdict(record) for record in records],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def save_volume_previews(images: list[np.ndarray], out_dir: Path) -> dict[str, str]:
    if not images:
        return {}
    volume = np.stack(images, axis=0)
    paths: dict[str, str] = {}
    axial = volume.max(axis=0)
    coronal = volume.max(axis=1)
    sagittal = volume.max(axis=2)
    for name, array in (
        ("axial_mip_preview.png", axial),
        ("coronal_mip_preview.png", coronal),
        ("sagittal_mip_preview.png", sagittal),
    ):
        path = out_dir / name
        save_fit_height(array, path)
        paths[name.removesuffix(".png")] = str(path)
    return paths


def draw_candidate(image: Image.Image, candidate: dict[str, Any] | None, color: str, label: str) -> None:
    if not candidate or candidate.get("x_px") is None or candidate.get("y_px") is None:
        return
    scale_x = image.width / 512.0
    scale_y = image.height / 512.0
    x = float(candidate["x_px"]) * scale_x
    y = float(candidate["y_px"]) * scale_y
    radius = max(5.0, 5.0 * min(scale_x, scale_y))
    draw = ImageDraw.Draw(image)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=2)
    draw.line((x - radius * 1.7, y, x + radius * 1.7, y), fill=color, width=1)
    draw.line((x, y - radius * 1.7, x, y + radius * 1.7), fill=color, width=1)
    draw.text((x + radius + 2, y - radius - 2), label, fill=color)


def save_candidate_contact_sheet(
    records: list[SliceRecord], rows: list[dict[str, Any]], out_path: Path, indices: list[int]
) -> None:
    cell_size = 320
    footer = 28
    sheet = Image.new("RGB", (cell_size * 3, (cell_size + footer) * 3), "black")
    draw = ImageDraw.Draw(sheet)
    for cell, index in enumerate(indices[:9]):
        try:
            image = Image.fromarray(window_image(read_hu(Path(records[index].path))), mode="L")
            image = image.resize((cell_size, cell_size), Image.Resampling.BILINEAR).convert("RGB")
        except Exception:
            image = Image.new("RGB", (cell_size, cell_size), "black")
        row = rows[index]
        draw_candidate(
            image,
            {
                "x_px": row.get("image_left_x_px"),
                "y_px": row.get("image_left_y_px"),
            },
            "red",
            "image-left",
        )
        draw_candidate(
            image,
            {
                "x_px": row.get("image_right_x_px"),
                "y_px": row.get("image_right_y_px"),
            },
            "cyan",
            "image-right",
        )
        x = (cell % 3) * cell_size
        y = (cell // 3) * (cell_size + footer)
        sheet.paste(image, (x, y))
        text = f"slice {index + 1}/{len(records)} z={records[index].position_mm}mm"
        draw.text((x + 4, y + cell_size + 5), text, fill="white")
    sheet.save(out_path)


def region_indices(rows: list[dict[str, Any]], total: int) -> tuple[int, int]:
    usable: list[int] = []
    for index, row in enumerate(rows):
        scores = [as_float(row.get(f"{side}_candidate_score")) or 0.0 for side in ("image_left", "image_right")]
        if max(scores) >= 0.40:
            usable.append(index)
    if len(usable) >= 5:
        return max(0, min(usable) - 30), min(total - 1, max(usable) + 30)
    return max(0, round(total * 0.20)), min(total - 1, round(total * 0.80))


def run(args: argparse.Namespace) -> dict[str, Any]:
    cab_dir = Path(args.cab_dir)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    all_records, counters = read_series_records(cab_dir, args.series_uid)
    records = all_records
    focus_window = None
    if args.focus_position_min_mm is not None or args.focus_position_max_mm is not None:
        if args.focus_position_min_mm is None or args.focus_position_max_mm is None:
            raise SystemExit("Both focus position bounds are required when using a focus window")
        if args.focus_position_min_mm >= args.focus_position_max_mm:
            raise SystemExit("focus position minimum must be smaller than focus position maximum")
        focus_window = [args.focus_position_min_mm, args.focus_position_max_mm]
        records = [
            record
            for record in all_records
            if record.position_mm is not None
            and args.focus_position_min_mm <= record.position_mm <= args.focus_position_max_mm
        ]
        if not records:
            raise SystemExit("The focus window did not contain any ordered slices")
    processing_scope = "full_series"
    if focus_window is not None:
        processing_scope = "explicit_position_focus_window"
    if args.max_slices:
        records = records[: args.max_slices]
        processing_scope = "partial_smoke_test"

    rows: list[dict[str, Any]] = []
    preview_images: list[np.ndarray] = []
    previous: dict[str, tuple[float, float] | None] = {"image_left": None, "image_right": None}
    pixel_failures = 0
    for index, record in enumerate(records):
        try:
            hu = read_hu(Path(record.path))
        except Exception:
            pixel_failures += 1
            rows.append(candidate_row(index, record, {"image_left": None, "image_right": None}))
            continue
        candidates = detect_candidates(
            hu,
            record,
            previous,
            threshold_hu=args.threshold_hu,
            min_area_px=args.min_component_area,
            max_area_px=args.max_component_area,
        )
        rows.append(candidate_row(index, record, candidates))
        if index % args.preview_z_stride == 0 and hu.ndim == 2:
            preview_images.append(np.asarray(resize_gray(window_image(hu), args.preview_size)))
        if index % 100 == 0 or index == len(records) - 1:
            print(f"processed {index + 1}/{len(records)} slices", flush=True)

    manifest_path = out_dir / "dicom_series_manifest.json"
    write_manifest(manifest_path, records, counters)
    csv_path = out_dir / "candidate_geometry.csv"
    write_csv(csv_path, rows)
    preview_paths = save_volume_previews(preview_images, out_dir)

    start, end = region_indices(rows, len(records))
    contact_indices = np.linspace(start, end, num=min(9, end - start + 1), dtype=int).tolist()
    contact_path = out_dir / "candidate_contact_sheet.png"
    save_candidate_contact_sheet(records, rows, contact_path, contact_indices)

    side_summaries = {
        side: summarize_side(rows, records, side) for side in ("image_left", "image_right")
    }
    first = records[0]
    positions = [record.position_mm for record in records if record.position_mm is not None]
    spacing_diffs = np.diff(positions) if len(positions) >= 2 else np.asarray([])
    spacing_diffs = np.abs(spacing_diffs[np.isfinite(spacing_diffs)])
    result = {
        "version": VERSION,
        "status": GEOMETRY_STATUS,
        "medical_annotation_status": MEDICAL_ANNOTATION_STATUS,
        "patient_id": args.patient_id or first.patient_id,
        "series_uid": args.series_uid,
        "series_description": first.series_description,
        "processing_scope": processing_scope,
        "source": {
            "cab_dir": str(cab_dir),
            "dicom_files_seen": counters["dicom_files_seen"],
            "full_series_unique_slices": len(all_records),
            "matched_unique_slices": len(records),
            "pixel_read_failures": pixel_failures,
            "duplicate_sop_removed": counters["duplicate_sop"],
        },
        "geometry_index": {
            "ordered_by": "ImagePositionPatient projected on slice normal, with SliceLocation/InstanceNumber fallback",
            "position_min_mm": min(positions) if positions else None,
            "position_max_mm": max(positions) if positions else None,
            "median_position_step_mm": float(np.median(spacing_diffs)) if len(spacing_diffs) else None,
            "pixel_spacing_row_mm": first.pixel_spacing_row_mm,
            "pixel_spacing_col_mm": first.pixel_spacing_col_mm,
            "slice_thickness_mm": first.slice_thickness_mm,
            "matrix": [first.rows, first.columns],
        },
        "candidate_detector": {
            "method": "2D high-HU connected components with image-axis side priors and continuity score",
            "threshold_hu": args.threshold_hu,
            "component_area_px": [args.min_component_area, args.max_component_area],
            "anatomical_side_mapping": "not performed; image-left/image-right labels are not patient-left/patient-right",
        },
        "candidate_region": {
            "slice_start": start,
            "slice_end": end,
            "contact_sheet_indices": contact_indices,
            "explicit_position_focus_window_mm": focus_window,
        },
        "sides": side_summaries,
        "artifacts": {
            "dicom_series_manifest": str(manifest_path),
            "candidate_geometry_csv": str(csv_path),
            "candidate_contact_sheet": str(contact_path),
            **preview_paths,
        },
        "warnings": [
            "Candidate points are generated by a heuristic and are not vessel or lumen segmentation masks.",
            "Equivalent diameters are based on thresholded 2D component area, not orthogonal centerline cross-sections.",
            "No anatomical left/right mapping, stenosis diagnosis, NASCET score, or ECST score is produced.",
            "The relative diameter drop is a geometry proxy for review only and must not be reported as a clinical stenosis percentage.",
        ],
    }
    result_path = out_dir / "case_result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    limitation_path = out_dir / "LIMITATIONS.md"
    limitation_path.write_text(
        "# Geometry candidate prototype\n\n"
        "Status: `geometry_candidate_only`\n\n"
        "This output is an engineering aid for reviewing a DICOM series. It uses high-HU connected components, image-axis priors, and a continuity score. It does not establish the carotid lumen, anatomical side, lesion location, NASCET/ECST score, or a medical diagnosis.\n\n"
        "Before any formal measurement, a reviewer must confirm the carotid bifurcation, internal carotid artery, lumen boundaries, and the reference segment. The next implementation should consume a validated segmentation mask and extract orthogonal centerline cross-sections.\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True, help="One decompressed examination/CAB directory")
    parser.add_argument("--series-uid", required=True, help="Exact SeriesInstanceUID to process")
    parser.add_argument("--output-dir", type=Path, required=True, help="Ignored local artifact directory")
    parser.add_argument("--patient-id", default="", help="Optional patient identifier for output provenance")
    parser.add_argument("--threshold-hu", type=float, default=180.0)
    parser.add_argument("--min-component-area", type=int, default=8)
    parser.add_argument("--max-component-area", type=int, default=800)
    parser.add_argument("--preview-z-stride", type=int, default=4)
    parser.add_argument("--preview-size", type=int, default=256)
    parser.add_argument("--focus-position-min-mm", type=float, default=None)
    parser.add_argument("--focus-position-max-mm", type=float, default=None)
    parser.add_argument("--max-slices", type=int, default=0, help="Use only the first N slices for a smoke test")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.preview_z_stride <= 0:
        raise SystemExit("--preview-z-stride must be positive")
    run(args)


if __name__ == "__main__":
    main()
