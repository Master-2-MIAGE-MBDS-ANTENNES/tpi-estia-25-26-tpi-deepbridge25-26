from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pydicom
from PIL import Image, ImageDraw


TARGET_CATEGORIES = {
    "high_confidence_cta_candidate",
    "medium_confidence_cta_candidate",
}


@dataclass(frozen=True)
class SeriesCandidate:
    patient_id: str
    series_uid: str
    series_description: str
    study_description: str
    dicom_count: int
    coarse_category: str
    series_quality: str
    evidence_json: str


def safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)[:140]


def as_int(value: str) -> int:
    try:
        return int(float(str(value).strip()))
    except Exception:
        return 0


def read_candidates(path: Path) -> list[SeriesCandidate]:
    rows: list[SeriesCandidate] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for item in csv.DictReader(handle):
            if item["coarse_category"] not in TARGET_CATEGORIES:
                continue
            rows.append(
                SeriesCandidate(
                    patient_id=item["patient_id"],
                    series_uid=item["series_uid"],
                    series_description=item["series_description"],
                    study_description=item["study_description"],
                    dicom_count=as_int(item["dicom_count"]),
                    coarse_category=item["coarse_category"],
                    series_quality=item["series_quality"],
                    evidence_json=item["evidence_json"],
                )
            )
    return rows


def load_source_metadata(candidate: SeriesCandidate) -> dict[str, Any]:
    path = Path(candidate.evidence_json)
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["source_metadata"]


def find_series_files(dicom_root: Path, cab_stem: str, series_uid: str) -> list[Path]:
    cab_dir = dicom_root / cab_stem
    if not cab_dir.exists():
        return []

    leaf_dirs: dict[Path, list[Path]] = {}
    for file_path in cab_dir.rglob("*.dcm"):
        leaf_dirs.setdefault(file_path.parent, []).append(file_path)

    if len(leaf_dirs) == 1:
        return sorted(next(iter(leaf_dirs.values())), key=lambda p: p.name)

    matched: list[Path] = []
    for files in leaf_dirs.values():
        if not files:
            continue
        try:
            ds = pydicom.dcmread(str(files[0]), stop_before_pixels=True, specific_tags=["SeriesInstanceUID"])
            if str(getattr(ds, "SeriesInstanceUID", "")) == series_uid:
                return sorted(files, key=lambda p: p.name)
        except Exception:
            pass
        for file_path in files:
            try:
                ds = pydicom.dcmread(str(file_path), stop_before_pixels=True, specific_tags=["SeriesInstanceUID"])
                if str(getattr(ds, "SeriesInstanceUID", "")) == series_uid:
                    matched.append(file_path)
            except Exception:
                continue
    return sorted(matched, key=lambda p: p.name)


def sort_key(path: Path) -> tuple[float, int, str]:
    ds = pydicom.dcmread(str(path), stop_before_pixels=True, specific_tags=["SliceLocation", "InstanceNumber"])
    try:
        loc = float(getattr(ds, "SliceLocation"))
    except Exception:
        loc = math.inf
    try:
        inst = int(getattr(ds, "InstanceNumber"))
    except Exception:
        inst = 0
    return loc, inst, str(path)


def read_hu(path: Path) -> np.ndarray:
    ds = pydicom.dcmread(str(path), stop_before_pixels=False)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
    return arr * slope + intercept


def window_u8(hu: np.ndarray, low: float = -100.0, high: float = 700.0) -> np.ndarray:
    clipped = np.clip(hu, low, high)
    return ((clipped - low) / (high - low) * 255.0).astype(np.uint8)


def max_window_sum(mask: np.ndarray, window: int = 17) -> tuple[int, tuple[int, int]]:
    if mask.size == 0:
        return 0, (0, 0)
    arr = mask.astype(np.int32)
    padded = np.pad(arr, ((1, 0), (1, 0)), mode="constant")
    integral = padded.cumsum(axis=0).cumsum(axis=1)
    h, w = arr.shape
    if h < window or w < window:
        total = int(arr.sum())
        return total, (w // 2, h // 2)
    sums = (
        integral[window:, window:]
        - integral[:-window, window:]
        - integral[window:, :-window]
        + integral[:-window, :-window]
    )
    y, x = np.unravel_index(int(np.argmax(sums)), sums.shape)
    return int(sums[y, x]), (int(x + window // 2), int(y + window // 2))


def score_slice(hu: np.ndarray) -> dict[str, Any]:
    h, w = hu.shape
    y0, y1 = int(h * 0.18), int(h * 0.86)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    mid = (x0 + x1) // 2

    vessel = (hu >= 140) & (hu <= 650)
    body = hu > -500
    bone = hu > 750
    air = hu < -700
    body_fraction = float(body.mean())
    bone_fraction = float(bone.mean())
    air_fraction = float(air.mean())

    left_roi = vessel[y0:y1, x0:mid]
    right_roi = vessel[y0:y1, mid:x1]
    left_score, left_peak = max_window_sum(left_roi)
    right_score, right_peak = max_window_sum(right_roi)
    left_peak_xy = (left_peak[0] + x0, left_peak[1] + y0)
    right_peak_xy = (right_peak[0] + mid, right_peak[1] + y0)

    stronger = max(left_score, right_score)
    weaker = min(left_score, right_score)
    ratio = weaker / stronger if stronger > 0 else 1.0
    asymmetry = 1.0 - ratio if stronger > 0 else 0.0

    return {
        "shape": [h, w],
        "left_score": left_score,
        "right_score": right_score,
        "left_peak_xy": left_peak_xy,
        "right_peak_xy": right_peak_xy,
        "body_fraction": body_fraction,
        "bone_fraction": bone_fraction,
        "air_fraction": air_fraction,
        "stronger_score": stronger,
        "ratio_weaker_to_stronger": ratio,
        "asymmetry": asymmetry,
        "is_usable": stronger >= 25 and 0.08 < body_fraction < 0.78 and bone_fraction < 0.30 and air_fraction < 0.72,
    }


def grade_from_ratio(ratio: float, signal: int) -> str:
    if signal < 25:
        return "uncertain_low_signal"
    if ratio < 0.25:
        return "severe_proxy"
    if ratio < 0.45:
        return "moderate_proxy"
    if ratio < 0.65:
        return "mild_proxy"
    return "no_clear_proxy"


def summarize_scores(scores: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [s for s in scores if s["is_usable"]]
    if len(usable) < 4:
        return {
            "image_lesion_side_proxy": "uncertain",
            "image_left_stenosis_proxy": "uncertain_low_signal",
            "image_right_stenosis_proxy": "uncertain_low_signal",
            "confidence": "low",
            "reason": "Too few usable contrast-vessel candidate slices were found.",
            "usable_slice_count": len(usable),
        }

    # Use the most asymmetric usable slices, but keep enough slices to avoid a single-slice artifact.
    selected = sorted(usable, key=lambda s: (s["asymmetry"], s["stronger_score"]), reverse=True)[: min(12, len(usable))]
    left_values = np.array([s["left_score"] for s in selected], dtype=np.float32)
    right_values = np.array([s["right_score"] for s in selected], dtype=np.float32)
    left_med = float(np.median(left_values))
    right_med = float(np.median(right_values))
    stronger = max(left_med, right_med)
    weaker = min(left_med, right_med)
    ratio = weaker / stronger if stronger > 0 else 1.0
    grade = grade_from_ratio(ratio, int(stronger))

    if grade == "no_clear_proxy":
        side = "no_clear_lateralized_proxy"
        left_grade = "no_clear_proxy"
        right_grade = "no_clear_proxy"
        confidence = "medium" if len(usable) >= 8 else "low"
    elif left_med < right_med:
        side = "image_left"
        left_grade = grade
        right_grade = "contralateral_no_clear_proxy"
        confidence = "medium" if len(usable) >= 8 else "low"
    else:
        side = "image_right"
        right_grade = grade
        left_grade = "contralateral_no_clear_proxy"
        confidence = "medium" if len(usable) >= 8 else "low"

    reason = (
        f"Image-derived proxy from axial CTA slices: median left vessel-window score={left_med:.1f}, "
        f"median right vessel-window score={right_med:.1f}, weaker/stronger ratio={ratio:.2f}. "
        "Lower score side is treated as a suspected stenosis proxy for ML weak labeling. "
        "Slices are sampled from the middle neck-oriented part of the ordered CTA volume."
    )
    return {
        "image_lesion_side_proxy": side,
        "image_left_stenosis_proxy": left_grade,
        "image_right_stenosis_proxy": right_grade,
        "confidence": confidence,
        "reason": reason,
        "usable_slice_count": len(usable),
        "selected_slice_count": len(selected),
        "median_left_score": round(left_med, 3),
        "median_right_score": round(right_med, 3),
        "ratio_weaker_to_stronger": round(float(ratio), 4),
        "selected_indices": [s["series_index"] for s in selected],
    }


def draw_overlay(hu: np.ndarray, score: dict[str, Any], text: str) -> Image.Image:
    base = Image.fromarray(window_u8(hu)).convert("RGB")
    draw = ImageDraw.Draw(base)
    h, w = hu.shape
    y0, y1 = int(h * 0.18), int(h * 0.86)
    x0, x1 = int(w * 0.10), int(w * 0.90)
    mid = (x0 + x1) // 2
    draw.rectangle([x0, y0, mid, y1], outline=(0, 255, 0), width=2)
    draw.rectangle([mid, y0, x1, y1], outline=(255, 180, 0), width=2)
    lx, ly = score["left_peak_xy"]
    rx, ry = score["right_peak_xy"]
    draw.ellipse([lx - 8, ly - 8, lx + 8, ly + 8], outline=(0, 255, 0), width=2)
    draw.ellipse([rx - 8, ry - 8, rx + 8, ry + 8], outline=(255, 180, 0), width=2)
    draw.rectangle([0, 0, w, 34], fill=(0, 0, 0))
    draw.text((6, 6), text, fill=(255, 255, 255))
    return base


def make_evidence_sheet(series_dir: Path, slice_items: list[tuple[int, Path, np.ndarray, dict[str, Any]]], out_path: Path) -> None:
    if not slice_items:
        return
    thumbs: list[Image.Image] = []
    for series_index, path, hu, score in slice_items[:6]:
        text = f"idx={series_index} L={score['left_score']} R={score['right_score']} ratio={score['ratio_weaker_to_stronger']:.2f}"
        img = draw_overlay(hu, score, text)
        img.thumbnail((256, 256), Image.Resampling.BILINEAR)
        thumb = Image.new("RGB", (256, 256), (0, 0, 0))
        thumb.paste(img, ((256 - img.width) // 2, (256 - img.height) // 2))
        thumbs.append(thumb)
    cols = 3
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 256, rows * 256), (0, 0, 0))
    for i, img in enumerate(thumbs):
        sheet.paste(img, ((i % cols) * 256, (i // cols) * 256))
    series_dir.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def sample_indices(n: int, max_slices: int, lower_fraction: float = 0.20, upper_fraction: float = 0.72) -> list[int]:
    if n <= max_slices:
        return list(range(n))
    start = max(0, min(n - 1, int(n * lower_fraction)))
    stop = max(start + 1, min(n - 1, int(n * upper_fraction)))
    return sorted(set(np.linspace(start, stop, max_slices, dtype=int).tolist()))


def read_excel_sidecar(path: Path | None) -> dict[str, dict[str, str]]:
    if path is None or not path.exists():
        return {}
    mapping: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code = row.get("code") or ""
            if code:
                mapping[code.lower()] = row
    return mapping


def label_candidate(
    candidate: SeriesCandidate,
    dicom_root: Path,
    out_dir: Path,
    max_slices: int,
    excel_by_code: dict[str, dict[str, str]],
) -> dict[str, Any]:
    metadata = load_source_metadata(candidate)
    cab_stem = metadata["cab_stem_mode"]
    files = find_series_files(dicom_root, cab_stem, candidate.series_uid)
    ordered = sorted(files, key=sort_key)
    indices = sample_indices(len(ordered), max_slices) if ordered else []

    scores: list[dict[str, Any]] = []
    cached_hu: dict[int, np.ndarray] = {}
    for idx in indices:
        try:
            hu = read_hu(ordered[idx])
            score = score_slice(hu)
            score["series_index"] = idx + 1
            score["file"] = str(ordered[idx])
            cached_hu[idx] = hu
            scores.append(score)
        except Exception as exc:
            scores.append({"series_index": idx + 1, "file": str(ordered[idx]), "error": f"{type(exc).__name__}: {exc}", "is_usable": False})

    summary = summarize_scores([s for s in scores if "error" not in s])
    usable_scores = [s for s in scores if "error" not in s and s.get("is_usable")]
    evidence_scores = sorted(usable_scores, key=lambda s: (s["asymmetry"], s["stronger_score"]), reverse=True)[:6]
    evidence_items = []
    for score in evidence_scores:
        idx = score["series_index"] - 1
        hu = cached_hu.get(idx)
        if hu is None:
            try:
                hu = read_hu(ordered[idx])
            except Exception:
                continue
        evidence_items.append((score["series_index"], ordered[idx], hu, score))

    series_out = out_dir / "evidence_images" / safe_name(candidate.patient_id) / safe_name(candidate.series_uid)
    evidence_png = series_out / "image_weak_label_evidence.png"
    if evidence_items:
        make_evidence_sheet(series_out, evidence_items, evidence_png)

    excel = excel_by_code.get(cab_stem.lower(), {})
    result = {
        "patient_id": candidate.patient_id,
        "series_uid": candidate.series_uid,
        "cab_stem": cab_stem,
        "series_description": candidate.series_description,
        "study_description": candidate.study_description,
        "dicom_count": candidate.dicom_count,
        "coarse_category": candidate.coarse_category,
        "image_lesion_side_proxy": summary["image_lesion_side_proxy"],
        "image_left_stenosis_proxy": summary["image_left_stenosis_proxy"],
        "image_right_stenosis_proxy": summary["image_right_stenosis_proxy"],
        "image_label_confidence": summary["confidence"],
        "image_label_reason": summary["reason"],
        "usable_slice_count": summary["usable_slice_count"],
        "sampled_slice_count": len(indices),
        "selected_slice_indices": ";".join(str(i) for i in summary.get("selected_indices", [])),
        "median_left_score": summary.get("median_left_score", ""),
        "median_right_score": summary.get("median_right_score", ""),
        "ratio_weaker_to_stronger": summary.get("ratio_weaker_to_stronger", ""),
        "evidence_png": str(evidence_png) if evidence_png.exists() else "",
        "evidence_json": str(out_dir / "series_json" / f"{safe_name(candidate.patient_id)}__{safe_name(candidate.series_uid)}.json"),
        "excel_j30_complication_sidecar": excel.get("j30_complication", ""),
        "excel_ait_avc_sidecar": excel.get("ait_avc", ""),
        "excel_neuro_complication_sidecar": excel.get("neuro_complication", ""),
        "excel_anomaly_sidecar": excel.get("anomaly", ""),
        "label_method": "image_heuristic_v0.2_neck_centered_vessel_window_asymmetry",
    }
    json_payload = {
        "result": result,
        "metadata": metadata,
        "scores": scores,
        "caveat": (
            "Weak image-derived label for machine-learning bootstrapping. "
            "It is not a medical diagnosis and should be reviewed before use as ground truth."
        ),
    }
    json_path = Path(result["evidence_json"])
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def add_training_bins(rows: list[dict[str, Any]]) -> None:
    scores: list[float] = []
    for row in rows:
        try:
            ratio = float(row["ratio_weaker_to_stronger"])
        except Exception:
            ratio = 1.0
        score = max(0.0, min(1.0, 1.0 - ratio))
        row["image_asymmetry_proxy_score"] = round(score, 4)
        scores.append(score)

    if not scores:
        return

    q33, q66 = np.quantile(np.array(scores, dtype=np.float32), [0.33, 0.66])
    for row in rows:
        score = float(row["image_asymmetry_proxy_score"])
        if score >= float(q66):
            grade = "high_asymmetry_proxy"
        elif score >= float(q33):
            grade = "medium_asymmetry_proxy"
        else:
            grade = "low_asymmetry_proxy"

        try:
            left = float(row["median_left_score"])
            right = float(row["median_right_score"])
        except Exception:
            left = right = 0.0

        if score < 0.05:
            side = "no_clear_side_proxy"
        elif left < right:
            side = "image_left"
        elif right < left:
            side = "image_right"
        else:
            side = "no_clear_side_proxy"

        row["ml_asymmetry_grade"] = grade
        row["ml_suspected_side"] = side
        row["ml_training_label"] = f"{side}__{grade}"


def run(args: argparse.Namespace) -> dict[str, Any]:
    candidates = read_candidates(args.classification_csv)
    if args.max_series:
        candidates = candidates[: args.max_series]
    excel_by_code = read_excel_sidecar(args.excel_sidecar)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for i, candidate in enumerate(candidates, 1):
        print(f"[{i}/{len(candidates)}] weak-label {candidate.patient_id} {candidate.series_description}", flush=True)
        rows.append(label_candidate(candidate, args.dicom_root, args.out_dir, args.max_slices, excel_by_code))

    labels_csv = args.out_dir / "image_weak_stenosis_labels.csv"
    add_training_bins(rows)
    write_csv(labels_csv, rows)
    summary = {
        "candidate_series": len(rows),
        "labels_csv": str(labels_csv),
        "evidence_json_dir": str(args.out_dir / "series_json"),
        "evidence_image_dir": str(args.out_dir / "evidence_images"),
        "label_method": "image_heuristic_v0.2_neck_centered_vessel_window_asymmetry",
        "side_counts": {},
        "confidence_counts": {},
        "ml_training_label_counts": {},
    }
    for row in rows:
        summary["side_counts"][row["image_lesion_side_proxy"]] = summary["side_counts"].get(row["image_lesion_side_proxy"], 0) + 1
        summary["confidence_counts"][row["image_label_confidence"]] = summary["confidence_counts"].get(row["image_label_confidence"], 0) + 1
        summary["ml_training_label_counts"][row["ml_training_label"]] = summary["ml_training_label_counts"].get(row["ml_training_label"], 0) + 1
    (args.out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--classification-csv", type=Path, required=True)
    parser.add_argument("--dicom-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--excel-sidecar", type=Path)
    parser.add_argument("--max-slices", type=int, default=72)
    parser.add_argument("--max-series", type=int)
    args = parser.parse_args()
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
