"""Resolve one CTA/TSA-like DICOM series with an auditable score and ambiguity gate."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import pydicom


KEYWORD_WEIGHTS = {
    "TSA": 40.0,
    "CTA": 40.0,
    "ANGIO": 35.0,
    "CAROT": 35.0,
    "CAROTIDE": 35.0,
}
EXCLUDED_WORDS = ("DOSE", "SCREEN", "ATLAS", "ELECTRONIC FILM", "RAPPORT")


def _description_score(descriptions: list[str]) -> tuple[float, list[str]]:
    text = " ".join(descriptions).upper()
    matched = [word for word in KEYWORD_WEIGHTS if word in text]
    score = max((KEYWORD_WEIGHTS[word] for word in matched), default=0.0)
    if any(word in text for word in EXCLUDED_WORDS):
        score -= 100.0
    return score, matched


def _score_series(record: dict[str, Any], minimum_slices: int) -> dict[str, Any]:
    keyword_score, matched_words = _description_score(record["series_descriptions"])
    file_count = int(record["file_count"])
    sop_count = int(record["sop_uid_count"])
    position_count = int(record["position_count"])
    matrices = record["matrices"]
    complete_sop_ratio = sop_count / max(file_count, 1)
    position_ratio = position_count / max(file_count, 1)
    score = keyword_score
    score += min(30.0, file_count / 20.0)
    score += 15.0 if file_count >= minimum_slices else -40.0
    score += 15.0 * complete_sop_ratio
    score += 15.0 * position_ratio
    score += 10.0 if len(matrices) == 1 else -10.0
    eligible = bool(
        keyword_score > 0
        and file_count >= minimum_slices
        and sop_count == file_count
        and position_count >= minimum_slices
        and len(matrices) == 1
    )
    return {
        **record,
        "matched_keywords": matched_words,
        "score": round(score, 6),
        "complete_sop_ratio": round(complete_sop_ratio, 6),
        "position_ratio": round(position_ratio, 6),
        "eligible": eligible,
        "exclusion_reason": None if eligible else _exclusion_reason(record, minimum_slices, keyword_score),
    }


def _exclusion_reason(record: dict[str, Any], minimum_slices: int, keyword_score: float) -> str:
    reasons: list[str] = []
    if keyword_score <= 0:
        reasons.append("description_not_cta_like")
    if int(record["file_count"]) < minimum_slices:
        reasons.append("too_few_slices")
    if int(record["sop_uid_count"]) != int(record["file_count"]):
        reasons.append("duplicate_or_missing_sop_uid")
    if int(record["position_count"]) < minimum_slices:
        reasons.append("insufficient_spatial_positions")
    if len(record["matrices"]) != 1:
        reasons.append("inconsistent_matrix")
    return ";".join(reasons) or "metadata_gate_failed"


def _select_series(series: list[dict[str, Any]], minimum_score_margin: float = 5.0) -> tuple[str, dict[str, Any] | None, str | None]:
    eligible = sorted(
        (item for item in series if item.get("eligible")),
        key=lambda item: (-float(item["score"]), -int(item["file_count"]), str(item["series_uid"])),
    )
    if not eligible:
        return "NOT_EVALUABLE", None, None
    selected = eligible[0]
    if len(eligible) > 1:
        margin = float(selected["score"]) - float(eligible[1]["score"])
        if margin < minimum_score_margin:
            return "AMBIGUOUS", None, "top_series_score_margin_below_threshold"
    selected = {
        **selected,
        "selection_reason": "unique_highest_score_with_complete_spatial_series",
    }
    return "PASS", selected, None


def resolve(scan_dir: Path, minimum_slices: int = 100, minimum_score_margin: float = 5.0) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "series_uid": "",
            "series_descriptions": set(),
            "patient_ids": set(),
            "sop_uids": set(),
            "positions": set(),
            "matrices": set(),
            "file_count": 0,
        }
    )
    counters = {"files_seen": 0, "metadata_failures": 0}
    for path in scan_dir.rglob("*.dcm"):
        counters["files_seen"] += 1
        try:
            dataset = pydicom.dcmread(
                str(path),
                stop_before_pixels=True,
                specific_tags=[
                    "PatientID",
                    "SeriesInstanceUID",
                    "SeriesDescription",
                    "SOPInstanceUID",
                    "ImagePositionPatient",
                    "Rows",
                    "Columns",
                ],
            )
        except Exception:
            counters["metadata_failures"] += 1
            continue
        uid = str(getattr(dataset, "SeriesInstanceUID", ""))
        if not uid:
            continue
        group = groups[uid]
        group["series_uid"] = uid
        group["file_count"] += 1
        group["series_descriptions"].add(str(getattr(dataset, "SeriesDescription", "")))
        group["patient_ids"].add(str(getattr(dataset, "PatientID", "")))
        group["sop_uids"].add(str(getattr(dataset, "SOPInstanceUID", "")))
        position = getattr(dataset, "ImagePositionPatient", None)
        if position is not None:
            group["positions"].add(tuple(round(float(value), 5) for value in position))
        rows = int(getattr(dataset, "Rows", 0) or 0)
        columns = int(getattr(dataset, "Columns", 0) or 0)
        if rows and columns:
            group["matrices"].add(f"{rows}x{columns}")

    records: list[dict[str, Any]] = []
    for group in groups.values():
        record = {
            "series_uid": group["series_uid"],
            "series_descriptions": sorted(value for value in group["series_descriptions"] if value),
            "patient_ids": sorted(group["patient_ids"]),
            "file_count": group["file_count"],
            "sop_uid_count": len(group["sop_uids"]),
            "position_count": len(group["positions"]),
            "matrices": sorted(group["matrices"]),
        }
        records.append(_score_series(record, minimum_slices))
    records.sort(key=lambda item: (-float(item["score"]), str(item["series_uid"])))
    status, selected, selection_error = _select_series(records, minimum_score_margin)
    return {
        "version": "resolve_target_series_v4",
        "status": status,
        "scan_dir": str(scan_dir),
        "minimum_slices": minimum_slices,
        "minimum_score_margin": minimum_score_margin,
        "counters": counters,
        "selected": selected,
        "selection_error": selection_error,
        "series": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-dir", type=Path, required=True)
    parser.add_argument("--minimum-slices", type=int, default=100)
    parser.add_argument("--minimum-score-margin", type=float, default=5.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = resolve(args.scan_dir, args.minimum_slices, args.minimum_score_margin)
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
