"""Build a non-diagnostic CCA/ICA label-boundary validation artifact.

This check separates three questions that must not be conflated:
1. Do the native TotalSegmentator labels cover a continuous CCA-to-ICA chain?
2. Does an automatically generated candidate stay within the corresponding
   label boundary, when that boundary exists?
3. Is the remaining gap supported by the original CTA intensity data?

The result is engineering evidence only. It never confirms anatomy or releases
formal stenosis measurement without MPR and human/expert review.
"""

from __future__ import annotations

import argparse
import gzip
import json
import struct
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial import cKDTree


VERSION = "cca_ica_label_anchor_validation_v1"
NOT_CONFIRMED = "NOT_CONFIRMED"
BLOCKED = "BLOCKED"
SUPPORTING_ONLY = "SUPPORTING_ONLY"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_nifti_mask(path: Path) -> np.ndarray:
    """Load the scalar little-endian NIfTI masks used by this project."""

    with gzip.open(path, "rb") as stream:
        raw = stream.read()
    if len(raw) < 352 or struct.unpack_from("<i", raw, 0)[0] != 348:
        raise ValueError(f"Unsupported NIfTI header: {path}")
    dims = struct.unpack_from("<8h", raw, 40)
    datatype = struct.unpack_from("<h", raw, 70)[0]
    offset = int(round(struct.unpack_from("<f", raw, 108)[0]))
    dtype = {
        2: np.uint8,
        4: np.int16,
        8: np.int32,
        16: np.float32,
        64: np.float64,
        256: np.int8,
        512: np.uint16,
        768: np.uint32,
    }.get(datatype)
    if dtype is None:
        raise ValueError(f"Unsupported NIfTI datatype {datatype}: {path}")
    shape_xyz = tuple(int(value) for value in dims[1:4])
    count = int(np.prod(shape_xyz))
    values = np.frombuffer(raw, dtype=dtype, count=count, offset=offset)
    if values.size != count:
        raise ValueError(f"Incomplete NIfTI data: {path}")
    return np.transpose(values.reshape(shape_xyz, order="F") > 0, (2, 1, 0))


def _label_profile(mask: np.ndarray, spacing: tuple[float, float, float]) -> dict[str, Any]:
    valid = np.flatnonzero(mask.any(axis=(1, 2)))
    if not len(valid):
        return {
            "series_range": [None, None],
            "voxel_slice_count": 0,
            "centroids": {},
        }
    centroids: dict[str, list[float]] = {}
    for z in valid:
        y, x = np.where(mask[int(z)])
        centroids[str(int(z))] = [
            round(float(y.mean()), 4),
            round(float(x.mean()), 4),
        ]
    return {
        "series_range": [int(valid[0]), int(valid[-1])],
        "voxel_slice_count": int(len(valid)),
        "span_mm": round(float((valid[-1] - valid[0]) * spacing[0]), 4),
        "centroids": centroids,
    }


def _candidate_point_voxel(point: dict[str, Any], xy_stride: float) -> tuple[int, int, int]:
    return (
        int(round(float(point["series_index"]))),
        int(round(float(point["y_px"]) * xy_stride)),
        int(round(float(point["x_px"]) * xy_stride)),
    )


def _candidate_label_distances(
    candidate: dict[str, Any],
    mask: np.ndarray,
    spacing: tuple[float, float, float],
    xy_stride: float,
) -> dict[str, Any]:
    points = list(candidate.get("points", []))
    label_points = np.argwhere(mask)
    if not points or not len(label_points):
        return {
            "point_count": len(points),
            "first_point_mm": None,
            "last_point_mm": None,
            "maximum_endpoint_distance_mm": None,
            "median_distance_mm": None,
        }
    tree = cKDTree(label_points.astype(float) * np.asarray(spacing, dtype=float))
    candidate_points = np.asarray(
        [_candidate_point_voxel(point, xy_stride) for point in points],
        dtype=float,
    ) * np.asarray(spacing, dtype=float)
    distances = tree.query(candidate_points, k=1)[0]
    endpoints = distances[[0, -1]]
    return {
        "point_count": len(points),
        "first_point_mm": round(float(endpoints[0]), 6),
        "last_point_mm": round(float(endpoints[-1]), 6),
        "maximum_endpoint_distance_mm": round(float(endpoints.max()), 6),
        "median_distance_mm": round(float(np.median(distances)), 6),
    }


def _cta_support_in_slice(
    volume: np.ndarray,
    point: dict[str, Any],
    *,
    xy_stride: float,
    low_hu: float,
    high_hu: float,
    xy_radius: int = 3,
    z_radius: int = 1,
) -> bool:
    z, y, x = _candidate_point_voxel(point, xy_stride)
    if not (0 <= z < volume.shape[0]):
        return False
    z0, z1 = max(0, z - z_radius), min(volume.shape[0], z + z_radius + 1)
    y0, y1 = max(0, y - xy_radius), min(volume.shape[1], y + xy_radius + 1)
    x0, x1 = max(0, x - xy_radius), min(volume.shape[2], x + xy_radius + 1)
    window = volume[z0:z1, y0:y1, x0:x1]
    return bool(((window >= low_hu) & (window <= high_hu)).any())


def _track_cta_support(
    volume: np.ndarray,
    track: dict[str, Any],
    *,
    xy_stride: float,
    low_hu: float,
    high_hu: float,
) -> dict[str, Any]:
    points = list(track.get("points", []))
    hits = [
        _cta_support_in_slice(
            volume,
            point,
            xy_stride=xy_stride,
            low_hu=low_hu,
            high_hu=high_hu,
        )
        for point in points
    ]
    return {
        "point_count": len(points),
        "supported_point_count": int(sum(hits)),
        "support_rate": round(sum(hits) / max(len(hits), 1), 6),
        "hu_range": [float(low_hu), float(high_hu)],
    }


def _side_validation(
    image_side: str,
    anatomical_side: str,
    tracks: dict[str, dict[str, Any]],
    labels: dict[str, np.ndarray],
    volume: np.ndarray,
    *,
    spacing: tuple[float, float, float],
    xy_stride: float,
    low_hu: float,
    high_hu: float,
) -> dict[str, Any]:
    cca_name = f"common_carotid_artery_{anatomical_side}"
    ica_name = f"internal_carotid_artery_{anatomical_side}"
    cca = tracks.get(f"{image_side.removeprefix('image_')}_cca_candidate", {})
    ica = tracks.get(f"{image_side.removeprefix('image_')}_ica_candidate", {})
    cca_profile = _label_profile(labels[cca_name], spacing)
    ica_profile = _label_profile(labels[ica_name], spacing)
    cca_range = cca_profile["series_range"]
    ica_range = ica_profile["series_range"]
    if cca_range[1] is None or ica_range[0] is None:
        native_gap = None
        native_transition = "NOT_EVALUABLE"
    else:
        native_gap = max(0, int(ica_range[0]) - int(cca_range[1]) - 1)
        native_transition = "SUPPORTING_ONLY" if native_gap <= 8 else "INCOMPLETE_LABEL_CHAIN"
    candidate_points = list(cca.get("points", []))
    candidate_end = int(candidate_points[-1]["series_index"]) if candidate_points else None
    label_end = cca_range[1]
    overshoot = max(0, candidate_end - int(label_end)) if candidate_end is not None and label_end is not None else None
    cca_distance = _candidate_label_distances(cca, labels[cca_name], spacing, xy_stride)
    ica_distance = _candidate_label_distances(ica, labels[ica_name], spacing, xy_stride)
    # The candidate volume is already the downsampled grid.  Only the native
    # label masks need ``xy_stride`` expansion; applying it to the CTA volume
    # would query the wrong voxels and manufacture a false HU failure.
    cca_hu = _track_cta_support(volume, cca, xy_stride=1.0, low_hu=low_hu, high_hu=high_hu)
    ica_hu = _track_cta_support(volume, ica, xy_stride=1.0, low_hu=low_hu, high_hu=high_hu)
    boundary_status = (
        "PASS"
        if overshoot is not None and overshoot <= 8 and (cca_distance["maximum_endpoint_distance_mm"] or float("inf")) <= 5.0
        else "PARTIAL_SUPPORT"
    )
    return {
        "image_side": image_side,
        "engineering_anatomical_side_hypothesis": anatomical_side,
        "native_label_profiles": {"CCA": cca_profile, "ICA": ica_profile},
        "native_label_transition": {
            "gap_slices": native_gap,
            "gap_mm": round(float(native_gap * spacing[0]), 4) if native_gap is not None else None,
            "status": native_transition,
            "meaning": "Label coverage is continuous,cannotlabel reviewbifurcation point.",
        },
        "candidate_boundary_check": {
            "candidate_cca_end_series_index": candidate_end,
            "native_cca_end_series_index": label_end,
            "candidate_cca_overshoot_slices": overshoot,
            "status": boundary_status,
            "distance": cca_distance,
        },
        "candidate_cca_cta_hu_support": cca_hu,
        "candidate_ica_label_distance": ica_distance,
        "candidate_ica_cta_hu_support": ica_hu,
        "medical_identity_confirmed": False,
    }


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    index = _read_json(result_dir / "01_volume" / "volume_index.json")
    manifest = _read_json(result_dir / "08_totalsegmentator" / "run_manifest.json")
    graph = _read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    baseline = _read_json(result_dir / "05_review" / "label_carotid_baseline_v2.json")
    assignment = baseline.get("candidate_comparison", {}).get("best_engineering_assignment") or {
        "image_left": "right",
        "image_right": "left",
    }
    spacing = tuple(float(value) for value in index["spacing_zyx_mm"])
    xy_stride = float(index.get("xy_stride", 1))
    labels = {
        name: _load_nifti_mask(result_dir / relative)
        for name, relative in (manifest.get("required_label_sources") or {}).items()
        if name in {
            "common_carotid_artery_left",
            "common_carotid_artery_right",
            "internal_carotid_artery_left",
            "internal_carotid_artery_right",
        }
    }
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    tracks = {str(track.get("id")): track for track in graph.get("tracks", []) if isinstance(track, dict)}
    sides = {
        image_side: _side_validation(
            image_side,
            str(assignment.get(image_side)),
            tracks,
            labels,
            volume,
            spacing=spacing,
            xy_stride=xy_stride,
            low_hu=180.0,
            high_hu=1050.0,
        )
        for image_side in ("image_left", "image_right")
    }
    incomplete = any(
        side["native_label_transition"]["status"] == "INCOMPLETE_LABEL_CHAIN"
        for side in sides.values()
    )
    candidate_boundary_ok = all(
        side["candidate_boundary_check"]["status"] == "PASS"
        for side in sides.values()
    )
    automatic_status = SUPPORTING_ONLY if candidate_boundary_ok and not incomplete else BLOCKED
    payload = {
        "version": VERSION,
        "status": automatic_status,
        "case_id": result_dir.name,
        "method": {
            "name": "native_CCA_ICA_label_boundary_plus_independent_CTA_HU_support",
            "label_alignment_source": "05_review/label_carotid_baseline_v2.json",
            "uses_interpolation": False,
            "uses_straight_line_repair": False,
            "medical_identity_confirmed": False,
        },
        "selected_engineering_assignment": assignment,
        "sides": sides,
        "automatic_decision": {
            "status": automatic_status,
            "identity": NOT_CONFIRMED,
            "reason": (
                "review CCA/ICA label chainreview,reviewone sidecandidate CCA review CCA label review;"
                "resultconfirm,cannotlabel reviewisbifurcation point."
                if automatic_status == BLOCKED
                else "Label review with candidate points passed the gate,still requires MPR/confirm."
            ),
            "formal_stenosis_allowed": False,
        },
        "required_next_checks": [
            "native CTA review,review,or MPR confirm CCA startwithbifurcationcontinuity.",
            "confirmlabel reviewisreviewenhancedlumen,reviewnotorreview.",
            "manualreview reviewer_id,review_time,review CCA/ICA review,review NOT_CONFIRMED.",
        ],
    }
    output = (output or result_dir / "05_review" / "cca_ica_label_anchor_validation_v1.json").resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
