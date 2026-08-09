"""Build a stricter pair-curve candidate with hard 3D continuity gates.

This version keeps the v1 detector but refuses to connect candidates that jump
too far between adjacent ordered slices. It is still a candidate generator;
the hard gate improves traceability but does not establish vessel anatomy.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from carotid_geometry_prototype import read_hu, read_series_records
from carotid_pair_curve_prototype import (
    PairCandidate,
    curve_summary,
    pair_candidates,
    point_row,
    save_contact_sheet,
    slice_components,
    write_csv,
)
from carotid_tree_prototype import load_geometry, voxel_to_patient


VERSION = "carotid_pair_curve_prototype_v2"


def pair_step_px(previous: PairCandidate, current: PairCandidate) -> float:
    left_step = math.hypot(
        current.left.x - previous.left.x,
        current.left.y - previous.left.y,
    )
    right_step = math.hypot(
        current.right.x - previous.right.x,
        current.right.y - previous.right.y,
    )
    return max(left_step, right_step)


def continuity_score(previous: PairCandidate | None, current: PairCandidate) -> float:
    if previous is None:
        return 0.5
    step = pair_step_px(previous, current)
    return math.exp(-step / 12.0)


def select_curve(
    candidates_per_slice: list[list[PairCandidate]],
    minimum_score: float,
    maximum_step_px: float,
) -> list[PairCandidate | None]:
    selected: list[PairCandidate | None] = []
    previous: PairCandidate | None = None
    for candidates in candidates_per_slice:
        if previous is not None:
            candidates = [
                candidate
                for candidate in candidates
                if pair_step_px(previous, candidate) <= maximum_step_px
            ]
        if not candidates:
            selected.append(None)
            previous = None
            continue
        scored = [
            (
                candidate,
                0.70 * candidate.base_score
                + 0.30 * continuity_score(previous, candidate),
            )
            for candidate in candidates
        ]
        candidate, score = max(scored, key=lambda item: item[1])
        if score < minimum_score:
            selected.append(None)
            previous = None
            continue
        selected.append(candidate)
        previous = candidate
    return selected


def longest_run(values: list[PairCandidate | None]) -> tuple[int, int] | None:
    best: tuple[int, int] | None = None
    start: int | None = None
    for index, value in enumerate(values + [None]):
        if value is not None and start is None:
            start = index
        if value is None and start is not None:
            current = (start, index - 1)
            if best is None or current[1] - current[0] > best[1] - best[0]:
                best = current
            start = None
    return best


def run(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    all_records, counters = read_series_records(Path(args.cab_dir), args.series_uid)
    records = [
        record
        for record in all_records
        if args.focus_position_min_mm <= record.position_mm <= args.focus_position_max_mm
    ]
    if not records:
        raise SystemExit("No ordered slices found in the focus window")

    geometry = load_geometry(Path(records[0].path))
    positions = [record.position_mm for record in records if record.position_mm is not None]
    z_step = float(np.median(np.abs(np.diff(positions)))) if len(positions) > 1 else 1.0
    candidates_per_slice: list[list[PairCandidate]] = []
    read_failures = 0
    for index, record in enumerate(records):
        try:
            hu = read_hu(Path(record.path))
            if args.xy_stride > 1:
                hu = hu[:: args.xy_stride, :: args.xy_stride]
            components = slice_components(
                hu,
                record,
                args.xy_stride,
                args.low_hu,
                args.high_hu,
                args.min_area_px,
                args.max_area_px,
            )
            candidates_per_slice.append(pair_candidates(components, hu.shape))
        except Exception:
            read_failures += 1
            candidates_per_slice.append([])
        if index % 100 == 0 or index == len(records) - 1:
            print(f"scanned {index + 1}/{len(records)} slices", flush=True)

    selected = select_curve(
        candidates_per_slice,
        args.minimum_pair_score,
        args.maximum_step_px,
    )
    run_range = longest_run(selected)
    rows: list[dict[str, Any]] = []
    if run_range is not None:
        left_distance = 0.0
        right_distance = 0.0
        previous_left: np.ndarray | None = None
        previous_right: np.ndarray | None = None
        for index in range(run_range[0], run_range[1] + 1):
            pair = selected[index]
            if pair is None:
                continue
            left = voxel_to_patient(
                (index, round(pair.left.y), round(pair.left.x)),
                geometry,
                z_step,
                args.xy_stride,
            )
            right = voxel_to_patient(
                (index, round(pair.right.y), round(pair.right.x)),
                geometry,
                z_step,
                args.xy_stride,
            )
            if previous_left is not None:
                left_distance += float(np.linalg.norm(left - previous_left))
            if previous_right is not None:
                right_distance += float(np.linalg.norm(right - previous_right))
            rows.append(
                point_row(
                    index,
                    records[index],
                    pair,
                    geometry,
                    z_step,
                    args.xy_stride,
                    left_distance,
                    right_distance,
                )
            )
            previous_left, previous_right = left, right

    rows_by_index = {int(row["slice_index"]): row for row in rows}
    summary = {
        "image_left": curve_summary(rows, "image_left"),
        "image_right": curve_summary(rows, "image_right"),
    }
    contact_indices: list[int] = []
    if rows:
        contact_indices.extend(
            np.linspace(
                int(rows[0]["slice_index"]),
                int(rows[-1]["slice_index"]),
                9,
                dtype=int,
            ).tolist()
        )
    contact_path = out_dir / "candidate_pair_curve_v2_contact_sheet.png"
    if contact_indices:
        save_contact_sheet(records, rows_by_index, contact_indices, contact_path)
    curve_path = out_dir / "candidate_pair_curve_v2.csv"
    write_csv(curve_path, rows)

    step_values: list[float] = []
    for previous, current in zip(selected, selected[1:]):
        if previous is not None and current is not None:
            step_values.append(pair_step_px(previous, current))
    max_step = max(step_values, default=None)
    result = {
        "version": VERSION,
        "overall_status": "candidate_curve_ready_for_review" if len(rows) >= 20 else "candidate_curve_insufficient",
        "medical_annotation_status": "not_medical_annotation",
        "checks": [
            {
                "name": "exact_series_match",
                "status": "PASS" if records else "FAIL",
                "detail": f"{len(records)} ordered focus slices from the requested SeriesInstanceUID",
            },
            {
                "name": "hard_3d_continuity_gate",
                "status": "PASS" if max_step is None or max_step <= args.maximum_step_px else "FAIL",
                "detail": f"maximum observed paired movement is {max_step:.3f} downsampled px; limit is {args.maximum_step_px:.3f} px"
                if max_step is not None
                else "No adjacent paired points were available",
            },
            {
                "name": "continuous_pair_curve",
                "status": "PASS" if len(rows) >= 20 else "FAIL",
                "detail": f"strict primary contiguous run has {len(rows)} paired samples",
            },
            {
                "name": "anatomical_identity",
                "status": "NOT_EVALUABLE",
                "detail": "Continuity does not prove that either branch is a carotid lumen",
            },
            {
                "name": "stenosis_localization",
                "status": "NOT_EVALUABLE",
                "detail": "A stable candidate minimum still requires a validated lumen mask and expert review",
            },
        ],
        "source": {
            "cab_dir": str(args.cab_dir),
            "dicom_files_seen": counters["dicom_files_seen"],
            "series_slices": len(all_records),
            "focus_slices": len(records),
            "pixel_read_failures": read_failures,
        },
        "focus_window_mm": [args.focus_position_min_mm, args.focus_position_max_mm],
        "parameters": {
            "xy_stride": args.xy_stride,
            "hu_range": [args.low_hu, args.high_hu],
            "component_area_px": [args.min_area_px, args.max_area_px],
            "minimum_pair_score": args.minimum_pair_score,
            "maximum_step_px": args.maximum_step_px,
        },
        "curve_run": {"start_slice": run_range[0], "end_slice": run_range[1]} if run_range else None,
        "continuity": {
            "max_observed_step_px": max_step,
            "step_count": len(step_values),
            "step_p95_px": float(np.percentile(step_values, 95)) if step_values else None,
        },
        "sides": summary,
        "artifacts": {
            "curve_csv": str(curve_path),
            "contact_sheet": str(contact_path) if contact_indices else None,
        },
        "warnings": [
            "The branches remain image-axis candidates, not confirmed anatomical carotid centerlines.",
            "Equivalent diameters remain based on 2D thresholded component area.",
            "Hard continuity gates can remove true vessel segments as well as false jumps.",
        ],
    }
    result_path = out_dir / "candidate_pair_curve_v2_result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--focus-position-min-mm", type=float, required=True)
    parser.add_argument("--focus-position-max-mm", type=float, required=True)
    parser.add_argument("--xy-stride", type=int, default=2)
    parser.add_argument("--low-hu", type=float, default=350.0)
    parser.add_argument("--high-hu", type=float, default=1400.0)
    parser.add_argument("--min-area-px", type=int, default=8)
    parser.add_argument("--max-area-px", type=int, default=500)
    parser.add_argument("--minimum-pair-score", type=float, default=0.48)
    parser.add_argument("--maximum-step-px", type=float, default=10.0)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.xy_stride <= 0:
        raise SystemExit("--xy-stride must be positive")
    if args.maximum_step_px <= 0:
        raise SystemExit("--maximum-step-px must be positive")
    run(args)


if __name__ == "__main__":
    main()
