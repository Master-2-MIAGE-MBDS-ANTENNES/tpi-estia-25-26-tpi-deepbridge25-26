"""Build a non-diagnostic CCA baseline directly from TotalSegmentator masks.

The baseline is deliberately independent from the HU/component tracker.  It
is an audit artifact: every point is the centroid of the largest connected
component in one native label slice.  It must not replace the automatic
candidate or be interpreted as expert anatomy confirmation.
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


VERSION = "label_cca_baseline_v1"
ANATOMICAL_SIDES = ("left", "right")
LABELS = {
    "left": "common_carotid_artery_left",
    "right": "common_carotid_artery_right",
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _largest_component(mask: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    """Keep one reproducible 3-D component without inventing missing voxels."""

    labels, count = ndimage.label(mask, structure=ndimage.generate_binary_structure(3, 2))
    if count == 0:
        return np.zeros_like(mask, dtype=bool), {"component_count": 0, "kept_voxels": 0}
    sizes = np.bincount(labels.ravel())
    component_id = int(np.argmax(sizes[1:]) + 1)
    kept = labels == component_id
    return kept, {
        "component_count": int(count),
        "selected_component_id": component_id,
        "kept_voxels": int(kept.sum()),
    }


def _baseline_track(
    mask: np.ndarray,
    side: str,
    xy_stride: int,
    spacing_zyx_mm: tuple[float, float, float],
    minimum_voxels_per_slice: int,
) -> tuple[dict[str, Any], np.ndarray, dict[int, tuple[float, float]]]:
    main, component_info = _largest_component(mask)
    points: list[dict[str, Any]] = []
    centroids_native: dict[int, tuple[float, float]] = {}
    spacing_z, spacing_y, spacing_x = spacing_zyx_mm
    for z in range(main.shape[0]):
        y, x = np.where(main[z])
        if len(x) < minimum_voxels_per_slice:
            continue
        cx = float(np.mean(x))
        cy = float(np.mean(y))
        centroids_native[z] = (cy, cx)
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
                "source": "totalsegmentator_cca_label_slice_centroid",
            }
        )
    track = {
        "id": f"{side}_cca_label_baseline",
        "side": f"anatomical_{side}",
        "segment": "CCA",
        "role": "label_baseline",
        "status": "LABEL_BASELINE_SUPPORT",
        "point_count": len(points),
        "start_series_index": points[0]["series_index"] if points else None,
        "end_series_index": points[-1]["series_index"] if points else None,
        "span_mm": round((points[-1]["series_index"] - points[0]["series_index"]) * spacing_z, 6) if points else 0.0,
        "points": points,
        "component": component_info,
        "source_label": LABELS[side],
        "medical_identity_confirmed": False,
    }
    return track, main, centroids_native


def _track_by_id(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(track.get("id")): track for track in graph.get("tracks", []) if isinstance(track, dict)}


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
    candidate_series = [int(point["series_index"]) for point in points if "series_index" in point]
    candidate_start = min(candidate_series) if candidate_series else None
    candidate_end = max(candidate_series) if candidate_series else None
    label_span = max(1, int(label_end - label_start + 1)) if label_start is not None and label_end is not None else 0
    overlap = (
        max(0, min(candidate_end, label_end) - max(candidate_start, label_start) + 1)
        if candidate_start is not None and candidate_end is not None and label_start is not None and label_end is not None
        else 0
    )
    support = track_label_support(
        candidate,
        baseline_mask,
        xy_scale=(xy_stride, xy_stride),
        xy_radius=4,
        z_radius=1,
    )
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
        "candidate_series_range": [candidate_start, candidate_end],
        "label_series_range": [label_start, label_end],
        "candidate_label_overlap_slices": int(overlap),
        "candidate_label_coverage_rate": round(overlap / label_span, 6) if label_span else 0.0,
        "candidate_to_label_gap_slices": max(0, int(candidate_start - label_end)) if candidate_start is not None and label_end is not None else None,
        "track_label_support": support,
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
    labels: dict[str, np.ndarray] = {}
    tracks: list[dict[str, Any]] = []
    track_masks: dict[str, np.ndarray] = {}
    for side in ANATOMICAL_SIDES:
        label_name = LABELS[side]
        relative = source_map.get(label_name)
        if not relative:
            raise ValueError(f"Missing source mapping for {label_name}")
        path = result_dir / relative
        if not path.is_file():
            raise FileNotFoundError(path)
        mask = load_nifti_mask_zyx(path)
        track, main, _ = _baseline_track(mask, side, xy_stride, spacing, minimum_voxels_per_slice=3)
        labels[side] = main
        track_masks[side] = main
        tracks.append(track)

    raw_tracks = _track_by_id(graph)
    assignments = [
        {"image_left": "left", "image_right": "right"},
        {"image_left": "right", "image_right": "left"},
    ]
    comparisons: list[dict[str, Any]] = []
    for assignment in assignments:
        rows = []
        for image_side, anatomical_side in assignment.items():
            candidate_id = f"{image_side.removeprefix('image_')}_cca_candidate"
            candidate = raw_tracks.get(candidate_id, {})
            row = _candidate_comparison(candidate, labels[anatomical_side], tracks[0 if anatomical_side == "left" else 1], xy_stride, spacing)
            row["candidate_side"] = image_side
            row["anatomical_side_hypothesis"] = anatomical_side
            rows.append(row)
        score = float(np.mean([row["track_label_support"]["support_rate"] for row in rows])) if rows else 0.0
        comparisons.append({"assignment": assignment, "score": round(score, 6), "rows": rows})
    comparisons.sort(key=lambda item: item["score"], reverse=True)
    best = comparisons[0] if comparisons else None
    second = comparisons[1]["score"] if len(comparisons) > 1 else 0.0
    return {
        "version": VERSION,
        "status": "SUPPORTING_ONLY",
        "case_id": result_dir.name,
        "source": {
            "series": "00_source/series_manifest.json",
            "candidate_graph": "03_graph/four_vessel_candidates_v3.json",
            "label_manifest": "08_totalsegmentator/run_manifest.json",
            "label_sources": {side: source_map[LABELS[side]] for side in ANATOMICAL_SIDES},
        },
        "method": {
            "name": "largest_3d_component_per_label_then_native_slice_centroid",
            "xy_stride": xy_stride,
            "spacing_zyx_mm": list(spacing),
            "interpolation_used": False,
            "manual_seed_used": False,
            "primary_candidate_replaced": False,
        },
        "baseline_tracks": tracks,
        "candidate_comparison": {
            "assignments": comparisons,
            "best_engineering_assignment": best["assignment"] if best and best["score"] > second else None,
            "best_score": best["score"] if best else 0.0,
            "assignment_margin": round((best["score"] if best else 0.0) - second, 6),
            "medical_identity_confirmed": False,
        },
        "limitations": [
            "label baselinereview TotalSegmentator reviewcoverage,confirmreviewidentity.",
            "label review,andstill requiresnative CTA MPR review.",
            "Current automatic candidate baseline review,orreviewformal stenosis percentage.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build(args.result_dir, args.output)
    output = (args.output or args.result_dir / "05_review" / "label_cca_baseline_v1.json").resolve()
    _write_json(output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
