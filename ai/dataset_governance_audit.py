from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import pydicom


TAGS = [
    "Modality",
    "PatientID",
    "SeriesInstanceUID",
    "SOPInstanceUID",
    "SliceLocation",
    "SeriesDescription",
    "StudyDescription",
    "InstanceNumber",
    "PixelSpacing",
    "SliceThickness",
    "SpacingBetweenSlices",
    "Rows",
    "Columns",
]


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "\\".join(_text(v) for v in value)
    return str(value)


def read_header(path: str, root: str) -> dict[str, Any]:
    file_path = Path(path)
    try:
        ds = pydicom.dcmread(path, stop_before_pixels=True, specific_tags=TAGS)
    except Exception as exc:
        return {
            "ok": False,
            "path": path,
            "error": f"{type(exc).__name__}: {exc}",
        }

    rel_parts = file_path.relative_to(root).parts
    return {
        "ok": True,
        "path": path,
        "cab_stem": rel_parts[0] if rel_parts else "",
        "modality": _text(getattr(ds, "Modality", "")),
        "patient_id": _text(getattr(ds, "PatientID", "")),
        "series_uid": _text(getattr(ds, "SeriesInstanceUID", "")),
        "sop_uid": _text(getattr(ds, "SOPInstanceUID", "")),
        "slice_location": _text(getattr(ds, "SliceLocation", "")),
        "series_description": _text(getattr(ds, "SeriesDescription", "")),
        "study_description": _text(getattr(ds, "StudyDescription", "")),
        "instance_number": _text(getattr(ds, "InstanceNumber", "")),
        "pixel_spacing": _text(getattr(ds, "PixelSpacing", "")),
        "slice_thickness": _text(getattr(ds, "SliceThickness", "")),
        "spacing_between_slices": _text(getattr(ds, "SpacingBetweenSlices", "")),
        "rows_cols": (
            f"{getattr(ds, 'Rows', '')}x{getattr(ds, 'Columns', '')}"
            if hasattr(ds, "Rows") and hasattr(ds, "Columns")
            else ""
        ),
    }


def mode(values: list[str]) -> str:
    clean = [v for v in values if v != ""]
    if not clean:
        return ""
    return Counter(clean).most_common(1)[0][0]


def as_float(value: str) -> float | None:
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def as_int(value: str) -> int | None:
    if value == "":
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def audit(root: Path, out_dir: Path, workers: int) -> dict[str, Any]:
    files = sorted(str(path) for path in root.rglob("*.dcm"))
    out_dir.mkdir(parents=True, exist_ok=True)

    modality_counts: Counter[str] = Counter()
    sop_counts: Counter[str] = Counter()
    patients: set[str] = set()
    series: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []
    valid = 0
    non_ct = 0
    ct_with_core_ids = 0
    missing_core = 0
    start = time.time()

    with ProcessPoolExecutor(max_workers=workers) as pool:
        for index, item in enumerate(
            pool.map(read_header, files, [str(root)] * len(files), chunksize=100),
            1,
        ):
            if index % 10000 == 0:
                print(f"metadata {index}/{len(files)} elapsed={time.time() - start:.1f}s", flush=True)

            if not item["ok"]:
                if len(errors) < 50:
                    errors.append({"path": item["path"], "error": item["error"]})
                continue

            valid += 1
            modality = item["modality"]
            modality_counts[modality] += 1
            if modality != "CT":
                non_ct += 1
                continue

            patient_id = item["patient_id"]
            series_uid = item["series_uid"]
            if not patient_id or not series_uid:
                missing_core += 1
                continue

            ct_with_core_ids += 1
            patients.add(patient_id)
            if item["sop_uid"]:
                sop_counts[item["sop_uid"]] += 1

            rec = series.setdefault(
                series_uid,
                {
                    "patient_id": patient_id,
                    "series_uid": series_uid,
                    "count": 0,
                    "slice_locations": [],
                    "instance_numbers": [],
                    "series_descriptions": [],
                    "study_descriptions": [],
                    "pixel_spacings": [],
                    "slice_thicknesses": [],
                    "spacing_between_slices": [],
                    "rows_cols": [],
                    "cab_stems": [],
                    "missing_slice_location_count": 0,
                },
            )
            rec["count"] += 1
            rec["series_descriptions"].append(item["series_description"])
            rec["study_descriptions"].append(item["study_description"])
            rec["pixel_spacings"].append(item["pixel_spacing"])
            rec["slice_thicknesses"].append(item["slice_thickness"])
            rec["spacing_between_slices"].append(item["spacing_between_slices"])
            rec["rows_cols"].append(item["rows_cols"])
            rec["cab_stems"].append(item["cab_stem"])

            slice_location = as_float(item["slice_location"])
            if slice_location is None:
                rec["missing_slice_location_count"] += 1
            else:
                rec["slice_locations"].append(slice_location)

            instance_number = as_int(item["instance_number"])
            if instance_number is not None:
                rec["instance_numbers"].append(instance_number)

    series_rows = []
    for rec in series.values():
        locs = rec["slice_locations"]
        inst = rec["instance_numbers"]
        has_slice_count = len(locs)
        series_rows.append(
            {
                "patient_id": rec["patient_id"],
                "series_uid": rec["series_uid"],
                "dicom_count": rec["count"],
                "series_description": mode(rec["series_descriptions"]),
                "study_description": mode(rec["study_descriptions"]),
                "has_slice_location_count": has_slice_count,
                "missing_slice_location_count": rec["missing_slice_location_count"],
                "has_any_slice_location": has_slice_count > 0,
                "all_missing_slice_location": has_slice_count == 0,
                "min_slice_location": min(locs) if locs else "",
                "max_slice_location": max(locs) if locs else "",
                "min_instance": min(inst) if inst else "",
                "max_instance": max(inst) if inst else "",
                "pixel_spacing_mode": mode(rec["pixel_spacings"]),
                "slice_thickness_mode": mode(rec["slice_thicknesses"]),
                "spacing_between_slices_mode": mode(rec["spacing_between_slices"]),
                "rows_cols_mode": mode(rec["rows_cols"]),
                "cab_stem_mode": mode(rec["cab_stems"]),
            }
        )

    series_rows.sort(key=lambda row: (row["patient_id"], row["series_uid"]))
    series_csv = out_dir / "metadata_series_manifest.csv"
    with series_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(series_rows[0].keys()))
        writer.writeheader()
        writer.writerows(series_rows)

    scan_counts_by_patient = Counter(row["patient_id"] for row in series_rows)
    duplicated_sop = sum(1 for count in sop_counts.values() if count > 1)
    extra_sop_files = sum(count - 1 for count in sop_counts.values() if count > 1)
    unique_ct_sop_instance_uids = len(sop_counts)
    summary = {
        "extracted_dcm_files": len(files),
        "valid_dicom_files": valid,
        "invalid_dicom_files": len(files) - valid,
        "ct_dicom_files_with_core_ids": ct_with_core_ids,
        "unique_ct_sop_instance_uids": unique_ct_sop_instance_uids,
        "non_ct_dicom_files": non_ct,
        "missing_patient_or_series": missing_core,
        "unique_patients_ct": len(patients),
        "unique_series_ct": len(series_rows),
        "series_without_any_slice_location": sum(
            1 for row in series_rows if row["all_missing_slice_location"]
        ),
        "single_file_series": sum(1 for row in series_rows if row["dicom_count"] == 1),
        "single_file_series_without_slice_location": sum(
            1
            for row in series_rows
            if row["dicom_count"] == 1 and row["all_missing_slice_location"]
        ),
        "duplicated_sop_instance_uids": duplicated_sop,
        "extra_files_from_duplicated_sop_uids": extra_sop_files,
        "cleaned_unique_ct_dicom_estimate": ct_with_core_ids - extra_sop_files,
        "modality_counts": dict(modality_counts),
        "scan_count_by_patient_distribution": {
            str(k): int(v) for k, v in sorted(Counter(scan_counts_by_patient.values()).items())
        },
        "min_dicom_per_series": min((row["dicom_count"] for row in series_rows), default=0),
        "max_dicom_per_series": max((row["dicom_count"] for row in series_rows), default=0),
        "series_manifest_csv": str(series_csv),
        "sample_errors": errors,
    }
    (out_dir / "metadata_audit_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(audit(args.root, args.out_dir, args.workers), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
