"""Evaluate a centerline diameter profile as a transparent stenosis candidate.

This module deliberately produces a candidate-only result. It does not promote
the terminal profile segment to a medically validated reference segment.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import median
from typing import Any


COMMON_CAROTID_STENOSIS_SITE = "carotid_bifurcation_or_proximal_ica"


def _read_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _float(row: dict[str, Any], key: str) -> float | None:
    value = row.get(key)
    if value in (None, ""):
        return None
    return float(value)


def _location_from_tracks(
    minimum: dict[str, Any],
    tracks: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    target_site = COMMON_CAROTID_STENOSIS_SITE
    if not tracks:
        return {
            "target_site": target_site,
            "status": "NOT_EVALUABLE",
            "reason": "No serialized CCA/ICA candidate tracks were supplied.",
        }

    side = str(minimum.get("track_side") or "")
    source_index = int(minimum["source_series_index"])
    side_tracks = [
        track
        for track in tracks
        if str(track.get("side")) == side
        and str(track.get("segment")) in {"CCA", "ICA"}
        and str(track.get("role")) == "target"
    ]
    cca = next((track for track in side_tracks if str(track.get("segment")) == "CCA"), None)
    ica = next((track for track in side_tracks if str(track.get("segment")) == "ICA"), None)
    if cca is None or ica is None:
        return {
            "target_site": target_site,
            "status": "NOT_EVALUABLE",
            "reason": "Both CCA and ICA target tracks are required to locate the bifurcation.",
        }

    cca_start = int(cca["start_series_index"])
    cca_end = int(cca["end_series_index"])
    ica_start = int(ica["start_series_index"])
    bifurcation_index = int(round((cca_end + ica_start) / 2.0))
    if cca_start <= source_index <= cca_end:
        segment = "CCA"
    elif int(ica["start_series_index"]) <= source_index <= int(ica["end_series_index"]):
        segment = "ICA"
    else:
        segment = "OUTSIDE_TARGET_TRACKS"
    distance = abs(source_index - bifurcation_index)
    # This is an engineering location gate, not a diagnostic threshold. The
    # source-series spacing and the actual lumen anatomy still require review.
    near_bifurcation_limit_slices = 20
    if segment in {"CCA", "ICA"} and distance <= near_bifurcation_limit_slices:
        status = "POTENTIAL_COMMON_SITE_NEEDS_REVIEW"
        reason = "The minimum lies near the serialized CCA-ICA transition."
    else:
        status = "OUTSIDE_COMMON_SITE"
        reason = "The minimum is not near the serialized CCA-ICA transition."
    return {
        "target_site": target_site,
        "status": status,
        "reason": reason,
        "segment": segment,
        "bifurcation_source_series_index": bifurcation_index,
        "distance_to_bifurcation_source_slices": distance,
        "near_bifurcation_limit_slices": near_bifurcation_limit_slices,
        "cca_track": str(cca.get("id")),
        "ica_track": str(ica.get("id")),
    }


def _bifurcation_for_side(
    track_side: str,
    tracks: list[dict[str, Any]] | None,
) -> int | None:
    if not tracks:
        return None
    side_tracks = [
        track
        for track in tracks
        if str(track.get("side")) == track_side
        and str(track.get("segment")) in {"CCA", "ICA"}
        and str(track.get("role")) == "target"
    ]
    cca = next((track for track in side_tracks if str(track.get("segment")) == "CCA"), None)
    ica = next((track for track in side_tracks if str(track.get("segment")) == "ICA"), None)
    if cca is None or ica is None:
        return None
    return int(round((int(cca["end_series_index"]) + int(ica["start_series_index"])) / 2.0))


def _candidate_for_side(
    rows: list[dict[str, Any]],
    edge_exclusion_points: int,
    reference_fraction: float,
    tracks: list[dict[str, Any]] | None = None,
    site_window_slices: int = 40,
) -> dict[str, Any]:
    ordered = sorted(rows, key=lambda row: int(row["profile_index"]))
    usable = [
        row
        for row in ordered
        if row.get("sampling_quality") == "PASS"
        and _float(row, "equivalent_diameter_mm") is not None
    ]
    if len(usable) <= edge_exclusion_points * 2:
        return {
            "status": "NOT_EVALUABLE",
            "reason": "insufficient_interior_samples",
            "sample_count": len(usable),
        }

    interior = usable[edge_exclusion_points:-edge_exclusion_points]
    global_minimum = min(interior, key=lambda row: float(row["equivalent_diameter_mm"]))
    bifurcation_index = _bifurcation_for_side(str(global_minimum.get("track_side") or ""), tracks)
    site_rows = [
        row
        for row in interior
        if bifurcation_index is not None
        and abs(int(row["source_series_index"]) - bifurcation_index) <= site_window_slices
        and (row.get("branch_label") or "").strip().upper() in {"CCA", "ICA"}
    ]
    site_minimum = min(site_rows, key=lambda row: float(row["equivalent_diameter_mm"])) if site_rows else None
    ica_site_rows = [
        row for row in site_rows
        if (row.get("branch_label") or "").strip().upper() == "ICA"
    ]
    cca_site_rows = [
        row for row in site_rows
        if (row.get("branch_label") or "").strip().upper() == "CCA"
    ]
    ica_minimum = min(ica_site_rows, key=lambda row: float(row["equivalent_diameter_mm"])) if ica_site_rows else None
    cca_minimum = min(cca_site_rows, key=lambda row: float(row["equivalent_diameter_mm"])) if cca_site_rows else None
    # Prefer an ICA minimum for the ICA-style screen. Keep the absolute
    # near-bifurcation minimum separately so a smaller CCA value is not lost.
    minimum = (
        ica_minimum
        if ica_minimum is not None
        else (site_minimum or global_minimum)
    )
    minimum_selection = "ica_first_near_bifurcation" if ica_minimum is not None else "site_minimum_fallback"
    # If the screened minimum is on ICA, preserve that branch boundary for the
    # denominator as well. Falling back to the mixed side profile would make a
    # CCA point silently enter an ICA-style reference calculation.
    ica_rows = [
        row for row in usable
        if (row.get("branch_label") or "").strip().upper() == "ICA"
    ]
    branch_label = (minimum.get("branch_label") or "").strip().upper()
    use_ica_reference = branch_label == "ICA" and len(ica_rows) >= 2
    reference_pool = ica_rows if use_ica_reference else usable
    reference_count = max(
        12 if use_ica_reference else 2,
        int(round(len(reference_pool) * reference_fraction)),
    )
    reference_start = max(0, len(reference_pool) - reference_count)
    # This terminal segment is a reproducible engineering proxy. Even when it
    # is ICA-only, it is not a medically validated disease-free reference.
    reference_rows = reference_pool[reference_start:]
    reference_values = [float(row["equivalent_diameter_mm"]) for row in reference_rows]
    reference_diameter = float(median(reference_values))
    minimum_diameter = float(minimum["equivalent_diameter_mm"])
    percentage = max(0.0, min(100.0, (1.0 - minimum_diameter / reference_diameter) * 100.0))

    # A centerline minimum is not enough to establish the anatomical site.
    # Keep this gate explicit so a proxy percentage cannot be mistaken for a
    # clinically localized carotid stenosis.
    if branch_label in {"CCA", "ICA"}:
        location_status = "POTENTIAL_COMMON_SITE_NEEDS_BIFURCATION_REVIEW"
        location_reason = "The candidate row has a CCA/ICA label, but the bifurcation transition is not independently confirmed."
    else:
        location_status = "NOT_EVALUABLE"
        location_reason = "The candidate row has no validated CCA/ICA branch label or bifurcation coordinate."

    if percentage >= 70.0:
        signal_band = "severe_candidate_proxy"
    elif percentage >= 50.0:
        signal_band = "moderate_candidate_proxy"
    else:
        signal_band = "below_50_percent_candidate_proxy"

    location_assessment = (
        _location_from_tracks(
            {
                **minimum,
                "track_side": minimum.get("track_side"),
                "source_series_index": int(minimum["source_series_index"]),
            },
            tracks,
        )
        if tracks
        else {
            "target_site": COMMON_CAROTID_STENOSIS_SITE,
            "status": location_status,
            "reason": location_reason,
        }
    )
    numeric_screen_positive = signal_band in {"moderate_candidate_proxy", "severe_candidate_proxy"}
    location_near_common_site = location_assessment.get("status") == "POTENTIAL_COMMON_SITE_NEEDS_REVIEW"
    # NASCET-style comparison requires the minimum to be on the ICA track. A
    # CCA minimum can be reported for review, but must not be treated as an ICA
    # stenosis screen merely because it is close to the bifurcation.
    reference_segment_compatible = branch_label == "ICA"
    location_screen_positive = location_near_common_site and reference_segment_compatible
    screening_reason_codes: list[str] = []
    if not numeric_screen_positive:
        screening_reason_codes.append("NUMERIC_SIGNAL_BELOW_50_PERCENT")
    if not location_near_common_site:
        screening_reason_codes.append("OUTSIDE_COMMON_SITE_WINDOW")
    if not reference_segment_compatible:
        screening_reason_codes.append("MINIMUM_ON_CCA_NOT_ICA_REFERENCE_SEGMENT")
    screening_status = (
        "SCREEN_POSITIVE_CANDIDATE_ONLY"
        if numeric_screen_positive and location_screen_positive
        else "SCREEN_NEGATIVE_OR_INSUFFICIENT_CANDIDATE_ONLY"
    )

    return {
        "status": "PASS_CANDIDATE_ONLY",
        "sample_count": len(usable),
        "measurement_scope": "bifurcation_proximal_window" if site_rows else "full_track_fallback",
        "site_window_source_slices": site_window_slices,
        "global_minimum": {
            "profile_index": int(global_minimum["profile_index"]),
            "source_series_index": int(global_minimum["source_series_index"]),
            "distance_along_centerline_mm": float(global_minimum["distance_along_centerline_mm"]),
            "equivalent_diameter_mm": float(global_minimum["equivalent_diameter_mm"]),
            "branch_label": (global_minimum.get("branch_label") or "").strip() or None,
            "track_side": global_minimum.get("track_side"),
        },
        "minimum": {
            "profile_index": int(minimum["profile_index"]),
            "source_series_index": int(minimum["source_series_index"]),
            "distance_along_centerline_mm": float(minimum["distance_along_centerline_mm"]),
            "equivalent_diameter_mm": minimum_diameter,
            "branch_label": (minimum.get("branch_label") or "").strip() or None,
            "track_side": minimum.get("track_side"),
        },
        "site_minimum_all_segments": (
            {
                "profile_index": int(site_minimum["profile_index"]),
                "source_series_index": int(site_minimum["source_series_index"]),
                "distance_along_centerline_mm": float(site_minimum["distance_along_centerline_mm"]),
                "equivalent_diameter_mm": float(site_minimum["equivalent_diameter_mm"]),
                "branch_label": (site_minimum.get("branch_label") or "").strip() or None,
                "track_side": site_minimum.get("track_side"),
            }
            if site_minimum
            else None
        ),
        "site_segment_minima": {
            "CCA": (
                {
                    "profile_index": int(cca_minimum["profile_index"]),
                    "source_series_index": int(cca_minimum["source_series_index"]),
                    "equivalent_diameter_mm": float(cca_minimum["equivalent_diameter_mm"]),
                }
                if cca_minimum is not None
                else None
            ),
            "ICA": (
                {
                    "profile_index": int(ica_minimum["profile_index"]),
                    "source_series_index": int(ica_minimum["source_series_index"]),
                    "equivalent_diameter_mm": float(ica_minimum["equivalent_diameter_mm"]),
                }
                if ica_minimum is not None
                else None
            ),
        },
        "minimum_selection": minimum_selection,
        "reference_proxy": {
            "rule": "terminal_ica_profile_segment_median" if use_ica_reference else "terminal_profile_segment_median",
            "start_profile_index": int(reference_rows[0]["profile_index"]),
            "end_profile_index": int(reference_rows[-1]["profile_index"]),
            "sample_count": len(reference_rows),
            "diameter_mm": reference_diameter,
            "source_branch": "ICA" if use_ica_reference else "mixed_or_unlabeled",
            "minimum_proxy_samples": 12 if use_ica_reference else 2,
            "validated_normal_distal_ica": False,
            "compatible_with_ica_style_reference": reference_segment_compatible,
            "compatibility_note": (
                "Minimum is on the ICA branch; distal reference remains unvalidated."
                if reference_segment_compatible
                else "Minimum is on CCA; do not interpret this reference as an ICA NASCET reference."
            ),
        },
        "candidate_stenosis_percent": round(percentage, 4),
        "candidate_signal_band": signal_band,
        "candidate_high_confidence_stenosis": False,
        "candidate_screening": {
            "status": screening_status,
            "numeric_signal_positive": numeric_screen_positive,
            "location_positive": location_screen_positive,
            "near_common_site": location_near_common_site,
            "reference_segment_compatible": reference_segment_compatible,
            "reason_codes": screening_reason_codes,
            "medical_diagnosis": False,
        },
        "site_window_sample_count": len(site_rows),
        "location_assessment": location_assessment,
        "formal_stenosis_percent": None,
        "interpretation": "proxy_candidate_only_requires_validated_lumen_reference_and_anatomy_review",
    }


def evaluate(
    profile_path: Path,
    output_path: Path,
    tracks_path: Path | None = None,
) -> dict[str, Any]:
    rows = _read_rows(profile_path)
    tracks = None
    if tracks_path is not None:
        tracks_payload = json.loads(tracks_path.read_text(encoding="utf-8"))
        tracks = tracks_payload.get("tracks", [])
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row.get("track_side") or "unknown", []).append(row)

    sides = {
        side: _candidate_for_side(
            side_rows,
            edge_exclusion_points=5,
            reference_fraction=0.25,
            tracks=tracks,
        )
        for side, side_rows in sorted(grouped.items())
    }
    payload = {
        "schema_version": "1.1",
        "status": "PASS_CANDIDATE_ONLY",
        "method": "centerline_orthogonal_diameter_candidate_v1",
        "profile_source": str(profile_path),
        "formula": "(1 - minimum_lumen_diameter_mm / reference_proxy_diameter_mm) * 100",
        "rules": {
            "edge_exclusion_points": 5,
            "reference_fraction": 0.25,
            "reference_proxy_is_not_medically_validated": True,
            "uses_centerline_diameter_profile": True,
            "track_location_input": str(tracks_path) if tracks_path else None,
            "common_site_gate": COMMON_CAROTID_STENOSIS_SITE,
            "high_confidence_requires": [
                "validated_normal_distal_ica_reference_segment",
                "validated_cca_ica_bifurcation_location",
                "expert_or_manual_anatomy_review",
            ],
        },
        "sides": sides,
        "formal_result": {
            "stenosis_percent": None,
            "status": "NOT_EVALUABLE",
            "missing": [
                "validated_lumen_boundary",
                "validated_normal_distal_ica_reference_segment",
                "expert_or_manual_anatomy_review",
            ],
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tracks", type=Path, default=None)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.profile, args.output, args.tracks), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
