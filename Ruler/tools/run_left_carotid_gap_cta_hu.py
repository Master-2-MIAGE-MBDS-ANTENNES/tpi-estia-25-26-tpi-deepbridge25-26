"""Run the bounded CTA/HU repair candidate for the left CCA-ICA gap."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import ndimage
from skimage.graph import route_through_array

from build_three_route_comparison_viewer import (
    _polyline_bridge_mask,
    expand_label_to_native,
    load_nifti_mask_zyx,
    nearest_mask_points,
    read_json,
)


def local_polyline_mask(
    shape: tuple[int, int, int],
    points_zyx: np.ndarray,
    spacing: tuple[float, float, float],
    radius_mm: float,
    lower: np.ndarray | None = None,
    upper: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create a bounded mask around a path without allocating a full volume."""
    if lower is None or upper is None:
        radius_vox = np.ceil(radius_mm / np.asarray(spacing)).astype(int) + 2
        lower = np.maximum(
            np.floor(points_zyx.min(axis=0)).astype(int) - radius_vox,
            0,
        )
        upper = np.minimum(
            np.ceil(points_zyx.max(axis=0)).astype(int) + radius_vox + 1,
            np.asarray(shape),
        )
    lower = np.asarray(lower, dtype=int)
    upper = np.asarray(upper, dtype=int)
    local_points = points_zyx - lower
    local_shape = tuple((upper - lower).astype(int))
    local_mask = _polyline_bridge_mask(local_shape, local_points, spacing, radius_mm)
    return local_mask, lower, upper


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--experiment-dir", type=Path, required=True)
    args = parser.parse_args()
    result_dir = args.result_dir.resolve()
    experiment_dir = args.experiment_dir.resolve()
    metadata = read_json(experiment_dir / "experiment_input_manifest.json")
    # Endpoints and the review tracks are defined on the native viewer grid.
    # The previous experiment mixed them with the 256x256 volume, which made
    # the corridor metric invalid even when the route followed the vessel.
    highres_index = read_json(result_dir / "01_volume_highres" / "volume_fullres_index.json")
    spacing = tuple(float(value) for value in highres_index["spacing_zyx_mm"])
    lowres_index = read_json(result_dir / "01_volume" / "volume_index.json")
    xy_stride = int(lowres_index.get("xy_stride", 1))
    highres_shape = tuple(int(value) for value in highres_index["volume_shape_zyx"])
    lowres_volume = np.load(
        result_dir / "01_volume" / "volume.npz",
        allow_pickle=False,
    )["volume"]
    lowres_spacing = tuple(float(value) for value in lowres_index["spacing_zyx_mm"])
    lowres_shape = tuple(int(value) for value in lowres_index["volume_shape_zyx"])

    # Recompute the endpoints from the original labels instead of trusting a
    # stale experiment coordinate. This makes the gap definition label-based.
    cca = expand_label_to_native(
        load_nifti_mask_zyx(
            result_dir / "08_totalsegmentator" / "output" / "full_total" / "common_carotid_artery_left.nii.gz"
        ),
        highres_shape,
    )
    ica = expand_label_to_native(
        load_nifti_mask_zyx(
            result_dir / "08_totalsegmentator" / "output" / "headneck_bones_vessels" / "internal_carotid_artery_left.nii.gz"
        ),
        highres_shape,
    )
    start_highres, end_highres = nearest_mask_points(cca, ica, spacing)
    start = start_highres.copy()
    end = end_highres.copy()
    start[1:] /= xy_stride
    end[1:] /= xy_stride

    graph = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    tracks = [
        track for track in graph.get("tracks", [])
        if track.get("id") in {"left_cca_candidate", "left_ica_candidate"}
    ]

    # Build a local centerline corridor from the recorded CCA/ICA tracks. The
    # route is allowed to deviate within this corridor, but not jump freely.
    seed = np.zeros(lowres_shape, dtype=bool)
    for track in tracks:
        for point in track.get("points", []):
            series = float(point["series_index"])
            if series < start[0] - 55 or series > end[0] + 55:
                continue
            index = np.rint([
                series,
                float(point["y_px"]),
                (lowres_shape[2] - 1) - float(point["x_px"]),
            ]).astype(int)
            if np.all(index >= 0) and np.all(index < np.asarray(lowres_shape)):
                seed[tuple(index)] = True
    seed = ndimage.binary_dilation(seed, structure=ndimage.generate_binary_structure(3, 1), iterations=1)
    corridor_distance = ndimage.distance_transform_edt(~seed, sampling=lowres_spacing)
    corridor_mm = 8.0

    padding_vox = np.ceil(np.asarray([16.0, 12.0, 12.0]) / np.asarray(lowres_spacing)).astype(int)
    lower = np.maximum(np.floor(np.minimum(start, end)).astype(int) - padding_vox, 0)
    upper = np.minimum(np.ceil(np.maximum(start, end)).astype(int) + padding_vox + 1, np.asarray(lowres_shape))
    region = tuple(slice(int(lo), int(hi)) for lo, hi in zip(lower, upper))
    local = lowres_volume[region].astype(np.float32)
    local_distance = corridor_distance[region]
    enhanced = (local >= 180.0) & (local <= 1200.0)
    cost = 1.0 + np.abs(local - 450.0) / 700.0
    cost = cost.astype(np.float32)
    cost[~enhanced] += 90.0
    cost += np.minimum(local_distance, corridor_mm * 3.0).astype(np.float32) * 2.5
    cost[local_distance > corridor_mm] += 120.0
    local_start = tuple((np.rint(start).astype(int) - lower).tolist())
    local_end = tuple((np.rint(end).astype(int) - lower).tolist())
    route, _ = route_through_array(cost, local_start, local_end, fully_connected=True, geometric=True)
    route_points = np.asarray(route, dtype=int) + lower
    route_hu = lowres_volume[route_points[:, 0], route_points[:, 1], route_points[:, 2]]
    route_distance = corridor_distance[tuple(route_points.T)]
    enhanced_fraction = float(np.mean((route_hu >= 180.0) & (route_hu <= 1200.0)))
    corridor_fraction = float(np.mean(route_distance <= corridor_mm))
    segment_lengths = np.linalg.norm(np.diff(route_points, axis=0) * np.asarray(lowres_spacing), axis=1)
    path_length_mm = float(segment_lengths.sum())
    direct_distance_mm = float(np.linalg.norm((end - start) * np.asarray(lowres_spacing)))
    detour_ratio = path_length_mm / max(direct_distance_mm, 1e-6)

    radius_mm = 3.2
    repair_mask = _polyline_bridge_mask(lowres_volume.shape, route_points, lowres_spacing, radius_mm)
    midpoint = max(1, min(len(route_points) - 1, len(route_points) // 2))
    route_points_highres = route_points.copy().astype(float)
    route_points_highres[:, 1:] *= xy_stride
    _, delta_lower, delta_upper = local_polyline_mask(
        highres_shape,
        route_points_highres,
        spacing,
        radius_mm,
    )
    cca_delta, delta_lower, delta_upper = local_polyline_mask(
        highres_shape,
        route_points_highres[: midpoint + 1],
        spacing,
        radius_mm,
        lower=delta_lower,
        upper=delta_upper,
    )
    ica_delta, ica_lower, ica_upper = local_polyline_mask(
        highres_shape,
        route_points_highres[midpoint:],
        spacing,
        radius_mm,
        lower=delta_lower,
        upper=delta_upper,
    )
    if not np.array_equal(delta_lower, ica_lower) or not np.array_equal(delta_upper, ica_upper):
        raise RuntimeError("CCA/ICA local delta bounds diverged; refusing ambiguous label assignment")
    np.savez_compressed(
        experiment_dir / "cta_hu_repair_mask.npz",
        mask=repair_mask,
        route_points_zyx=route_points,
        spacing_zyx=np.asarray(lowres_spacing, dtype=np.float32),
    )
    np.savez_compressed(
        experiment_dir / "adjusted_label_deltas.npz",
        common_carotid_artery_left=cca_delta,
        internal_carotid_artery_left=ica_delta,
        route_points_zyx=route_points_highres,
        lower_zyx=delta_lower,
        upper_zyx=delta_upper,
        split_index=np.asarray([midpoint], dtype=np.int32),
    )
    adjustment_status = (
        "PASS_ADJUSTED_LABEL_CANDIDATE"
        if enhanced_fraction >= 0.75 and corridor_fraction >= 0.9 and detour_ratio <= 3.0
        else "REVIEW_REQUIRED"
    )
    manifest = {
        "status": adjustment_status,
        "method": "cta_hu_weighted_path_with_centerline_corridor",
        "gapMm": metadata["gapMm"],
        "computedGapMm": round(float(np.linalg.norm((end_highres - start_highres) * np.asarray(spacing))), 3),
        "endpointSource": "nearest_points_between_original_left_CCA_and_ICA_labels",
        "pointCount": int(len(route_points)),
        "enhancedHuFraction": round(enhanced_fraction, 4),
        "centerlineCorridorFraction": round(corridor_fraction, 4),
        "pathLengthMm": round(path_length_mm, 3),
        "directDistanceMm": round(direct_distance_mm, 3),
        "detourRatio": round(detour_ratio, 4),
        "radiusMm": radius_mm,
        "straightLineFallback": False,
        "adjustedLabelPolicy": {
            "enabled": adjustment_status == "PASS_ADJUSTED_LABEL_CANDIDATE",
            "source": "adjusted_label_deltas.npz",
            "labels": [
                "common_carotid_artery_left",
                "internal_carotid_artery_left",
            ],
            "splitMethod": "route_midpoint_between_existing_CCA_and_ICA_endpoints",
            "originalLabelsOverwritten": False,
        },
        "qualityGate": {
            "enhancedHuFractionMin": 0.75,
            "centerlineCorridorFractionMin": 0.9,
            "detourRatioMax": 3.0,
        },
        "artifacts": {
            "mask": "cta_hu_repair_mask.npz",
            "adjustedLabelDeltas": "adjusted_label_deltas.npz",
        },
    }
    (experiment_dir / "cta_hu_repair_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
