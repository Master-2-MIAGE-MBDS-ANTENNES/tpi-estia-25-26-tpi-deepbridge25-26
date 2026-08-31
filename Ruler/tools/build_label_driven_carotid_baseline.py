"""Build an independent CCA/ICA label baseline for candidate attribution review.

This artifact is deliberately separate from the HU/component tracker.  It
describes only the geometry present in the TotalSegmentator masks: one largest
3-D component per label and one native centroid per valid slice.  It is
supporting evidence, not an anatomy confirmation or a clinical result.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT_ROOT = ROOT / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_ROOT))

from label_identity_audit_v1 import load_nifti_mask_zyx, track_label_support  # noqa: E402


VERSION = "label_carotid_baseline_v2"
INDEPENDENT_SUPPORT_THRESHOLD = 0.8
MIN_LABEL_COVERAGE_RATE = 0.85
MAX_MEDIAN_DISTANCE_MM = 3.0
TARGETS = (
    ("left", "CCA", "common_carotid_artery_left", "left_cca_candidate"),
    ("right", "CCA", "common_carotid_artery_right", "right_cca_candidate"),
    ("left", "ICA", "internal_carotid_artery_left", "left_ica_candidate"),
    ("right", "ICA", "internal_carotid_artery_right", "right_ica_candidate"),
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _largest_component(mask: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    labels, count = ndimage.label(mask, structure=ndimage.generate_binary_structure(3, 2))
    if count == 0:
        return np.zeros_like(mask, dtype=bool), {"component_count": 0, "kept_voxels": 0}
    sizes = np.bincount(labels.ravel())
    component_id = int(np.argmax(sizes[1:]) + 1)
    selected = labels == component_id
    return selected, {
        "component_count": int(count),
        "selected_component_id": component_id,
        "kept_voxels": int(selected.sum()),
    }


def _baseline_track(
    mask: np.ndarray,
    side: str,
    segment: str,
    source_label: str,
    xy_stride: int,
    spacing_zyx_mm: tuple[float, float, float],
    minimum_voxels_per_slice: int,
) -> tuple[dict[str, Any], np.ndarray]:
    selected, component = _largest_component(mask)
    spacing_z, spacing_y, spacing_x = spacing_zyx_mm
    points: list[dict[str, Any]] = []
    for z in range(selected.shape[0]):
        y, x = np.where(selected[z])
        if len(x) < minimum_voxels_per_slice:
            continue
        cx = float(np.mean(x))
        cy = float(np.mean(y))
        area_mm2 = float(len(x)) * spacing_y * spacing_x
        points.append(
            {
                "series_index": int(z),
                "x_px": round(cx / xy_stride, 6),
                "y_px": round(cy / xy_stride, 6),
                "native_x_voxel": round(cx, 6),
                "native_y_voxel": round(cy, 6),
                "native_area_voxels": int(len(x)),
                "diameter_proxy_mm": round(2.0 * np.sqrt(max(area_mm2, 0.0) / np.pi), 6),
                "source": "totalsegmentator_label_native_slice_centroid",
            }
        )
    track = {
        "id": f"{side}_{segment.lower()}_label_baseline",
        "side": f"anatomical_{side}",
        "segment": segment,
        "role": "label_baseline",
        "status": "LABEL_BASELINE_SUPPORT",
        "point_count": len(points),
        "start_series_index": points[0]["series_index"] if points else None,
        "end_series_index": points[-1]["series_index"] if points else None,
        "span_mm": round((points[-1]["series_index"] - points[0]["series_index"]) * spacing_z, 6) if points else 0.0,
        "points": points,
        "component": component,
        "source_label": source_label,
        "medical_identity_confirmed": False,
    }
    return track, selected


def _candidate_comparison(
    candidate: dict[str, Any],
    baseline_mask: np.ndarray,
    baseline_track: dict[str, Any],
    xy_stride: int,
    spacing_zyx_mm: tuple[float, float, float],
) -> dict[str, Any]:
    points = list(candidate.get("points", []))
    label_start = baseline_track.get("start_series_index")
    label_end = baseline_track.get("end_series_index")
    series = [int(point["series_index"]) for point in points if "series_index" in point]
    candidate_start = min(series) if series else None
    candidate_end = max(series) if series else None
    label_span = max(1, int(label_end - label_start + 1)) if label_start is not None and label_end is not None else 0
    overlap = (
        max(0, min(candidate_end, label_end) - max(candidate_start, label_start) + 1)
        if candidate_start is not None and candidate_end is not None and label_start is not None and label_end is not None
        else 0
    )
    support = track_label_support(candidate, baseline_mask, xy_scale=(xy_stride, xy_stride), xy_radius=4, z_radius=1)
    native_points = np.asarray(
        [
            [
                float(point["series_index"]) * spacing_zyx_mm[0],
                float(point["y_px"]) * xy_stride * spacing_zyx_mm[1],
                float(point["x_px"]) * xy_stride * spacing_zyx_mm[2],
            ]
            for point in points
        ],
        dtype=float,
    )
    label_voxels = np.argwhere(baseline_mask)
    label_points = label_voxels.astype(float) * np.asarray(spacing_zyx_mm, dtype=float)
    tree = cKDTree(label_points) if len(label_points) else None
    distances = tree.query(native_points, k=1)[0] if tree is not None and len(native_points) else np.asarray([], dtype=float)
    endpoint_distances = distances[[0, -1]] if len(distances) else np.asarray([], dtype=float)
    return {
        "candidate_track_id": str(candidate.get("id")),
        "segment": baseline_track.get("segment"),
        "candidate_series_range": [candidate_start, candidate_end],
        "label_series_range": [label_start, label_end],
        "candidate_label_overlap_slices": int(overlap),
        "candidate_label_coverage_rate": round(overlap / label_span, 6) if label_span else 0.0,
        "candidate_to_label_gap_slices": max(0, int(candidate_start - label_end)) if candidate_start is not None and label_end is not None else None,
        "track_label_support": support,
        # Keep both endpoints. Using only the nearest endpoint can hide a
        # candidate that starts on a label but extends far beyond it.
        "endpoint_distances_mm": {
            "first_point": round(float(endpoint_distances[0]), 6) if len(endpoint_distances) else None,
            "last_point": round(float(endpoint_distances[-1]), 6) if len(endpoint_distances) else None,
            "minimum": round(float(np.min(endpoint_distances)), 6) if len(endpoint_distances) else None,
            "maximum": round(float(np.max(endpoint_distances)), 6) if len(endpoint_distances) else None,
        },
        "endpoint_distance_mm": round(float(np.min(endpoint_distances)), 6) if len(endpoint_distances) else None,
        "max_endpoint_distance_mm": round(float(np.max(endpoint_distances)), 6) if len(endpoint_distances) else None,
        "median_distance_mm": round(float(np.median(distances)), 6) if len(distances) else None,
        "medical_identity_confirmed": False,
    }


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    graph = _read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    manifest = _read_json(result_dir / "08_totalsegmentator" / "run_manifest.json")
    source_map = manifest.get("required_label_sources", {})
    xy_stride = int(volume_index.get("xy_stride", 1))
    spacing = tuple(float(value) for value in volume_index["spacing_zyx_mm"])
    baseline_tracks: dict[tuple[str, str], dict[str, Any]] = {}
    baseline_masks: dict[tuple[str, str], np.ndarray] = {}
    source_labels: dict[str, str] = {}
    for side, segment, label_name, _ in TARGETS:
        relative = source_map.get(label_name)
        if not relative:
            raise ValueError(f"Missing source mapping for {label_name}")
        path = result_dir / relative
        if not path.is_file():
            raise FileNotFoundError(path)
        track, selected = _baseline_track(
            load_nifti_mask_zyx(path), side, segment, label_name, xy_stride, spacing, minimum_voxels_per_slice=3
        )
        baseline_tracks[(side, segment)] = track
        baseline_masks[(side, segment)] = selected
        source_labels[label_name] = relative

    graph_tracks = {str(track.get("id")): track for track in graph.get("tracks", []) if isinstance(track, dict)}
    assignments = (
        {"image_left": "left", "image_right": "right"},
        {"image_left": "right", "image_right": "left"},
    )
    comparisons = []
    for assignment in assignments:
        rows = []
        for image_side, anatomy_side in assignment.items():
            for segment in ("CCA", "ICA"):
                candidate_id = f"{image_side.removeprefix('image_')}_{segment.lower()}_candidate"
                row = _candidate_comparison(
                    graph_tracks.get(candidate_id, {}),
                    baseline_masks[(anatomy_side, segment)],
                    baseline_tracks[(anatomy_side, segment)],
                    xy_stride,
                    spacing,
                )
                row["candidate_side"] = image_side
                row["anatomical_side_hypothesis"] = anatomy_side
                rows.append(row)
        score = float(np.mean([row["track_label_support"]["support_rate"] for row in rows])) if rows else 0.0
        comparisons.append({"assignment": assignment, "score": round(score, 6), "rows": rows})
    comparisons.sort(key=lambda item: item["score"], reverse=True)
    best = comparisons[0] if comparisons else None
    second = comparisons[1]["score"] if len(comparisons) > 1 else 0.0
    best_rows = best.get("rows", []) if best else []
    independent_support = bool(
        best
        and best["score"] >= INDEPENDENT_SUPPORT_THRESHOLD
        and best_rows
        and all(
            float(row.get("track_label_support", {}).get("support_rate") or 0.0) >= INDEPENDENT_SUPPORT_THRESHOLD
            and float(row.get("candidate_label_coverage_rate") or 0.0) >= MIN_LABEL_COVERAGE_RATE
            and float(row.get("median_distance_mm") or float("inf")) <= MAX_MEDIAN_DISTANCE_MM
            for row in best_rows
        )
    )
    return {
        "version": VERSION,
        "status": "SUPPORTING_ONLY",
        "case_id": result_dir.name,
        "source": {
            "volume": "01_volume/volume.npz",
            "candidate_graph": "03_graph/four_vessel_candidates_v3.json",
            "label_manifest": "08_totalsegmentator/run_manifest.json",
            "label_sources": source_labels,
        },
        "method": {
            "name": "largest_3d_component_per_CCA_ICA_label_then_native_slice_centroid",
            "xy_stride": xy_stride,
            "spacing_zyx_mm": list(spacing),
            "interpolation_used": False,
            "manual_seed_used": False,
            "primary_candidate_replaced": False,
        },
        "baseline_tracks": list(baseline_tracks.values()),
        "candidate_comparison": {
            "assignments": comparisons,
            "best_engineering_assignment": best["assignment"] if best and best["score"] > second else None,
            "best_score": best["score"] if best else 0.0,
            "assignment_margin": round((best["score"] if best else 0.0) - second, 6),
            "independent_support_status": "SUPPORTING" if independent_support else "NOT_SUPPORTED_BY_INDEPENDENT_LABEL_BASELINE",
            "medical_identity_confirmed": False,
        },
        "validation_policy": {
            "independent_support_threshold": INDEPENDENT_SUPPORT_THRESHOLD,
            "minimum_label_coverage_rate": MIN_LABEL_COVERAGE_RATE,
            "maximum_median_distance_mm": MAX_MEDIAN_DISTANCE_MM,
            "policy_effect": "thresholds only classify engineering support; they never replace MPR or expert confirmation",
        },
        "limitations": [
            "label baselinereview TotalSegmentator reviewcoverage,confirmreviewidentity.",
            "label review,review,leftrightandstill requiresnative CTA MPR review.",
            "Current automatic candidate baseline review,orreviewformal stenosis percentage.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build(args.result_dir, args.output)
    output = (args.output or args.result_dir / "05_review" / "label_carotid_baseline_v2.json").resolve()
    _write_json(output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
