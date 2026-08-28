"""Audit candidate CCA/ICA identity against the case's segmentation labels.

The audit is deliberately limited to engineering evidence.  It checks whether
the independently generated candidate tracks spatially agree with the case's
TotalSegmentator CCA/ICA masks and whether the image-side to anatomical-side
assignment is stable.  It never produces a medical probability or confirms
anatomy without human/expert review.
"""

from __future__ import annotations

import gzip
import json
import struct
from pathlib import Path
from typing import Any, Iterable

import numpy as np


VERSION = "label_identity_audit_v1"
PASS = "PASS"
NOT_EVALUABLE = "NOT_EVALUABLE"
SUPPORTING_LABEL_ALIGNMENT = "SUPPORTING_LABEL_ALIGNMENT"
SUPPORTING_CTA_CONTINUITY = "SUPPORTING_CTA_CONTINUITY"
SUPPORTING_ORIGIN_CONTINUITY = "SUPPORTING_ORIGIN_CONTINUITY"
SUPPORTING_LABEL_CHAIN = "SUPPORTING_LABEL_CHAIN"

_SEGMENTS = ("CCA", "ICA")
_ANATOMICAL_SIDES = ("left", "right")


def _required_next_checks() -> list[str]:
    return [
        "review/manualnative CTA reviewimageconfirm CCA originwithaortareview/brachiocephalic trunkreviewcontinuity",
        "review/Confirmed by reviewer CCA bifurcation pointreview ICA reviewcranialcontinuity",
        "review/Confirmed by reviewercandidate centerlinereviewlumenreview,orreview",
        "reviewreviewreview reviewer_id,review_time,source_images andreview",
    ]


def _point_xyz(point: dict[str, Any], xy_scale: tuple[float, float]) -> tuple[int, int, int]:
    y_scale, x_scale = xy_scale
    return (
        int(round(float(point["series_index"]))),
        int(round(float(point["y_px"]) * y_scale)),
        int(round(float(point["x_px"]) * x_scale)),
    )


def _local_hit(
    mask: np.ndarray,
    point: dict[str, Any],
    xy_scale: tuple[float, float],
    xy_radius: int,
    z_radius: int,
) -> bool:
    z, y, x = _point_xyz(point, xy_scale)
    if z < 0 or z >= mask.shape[0]:
        return False
    z0, z1 = max(0, z - z_radius), min(mask.shape[0], z + z_radius + 1)
    y0, y1 = max(0, y - xy_radius), min(mask.shape[1], y + xy_radius + 1)
    x0, x1 = max(0, x - xy_radius), min(mask.shape[2], x + xy_radius + 1)
    if y0 >= y1 or x0 >= x1:
        return False
    return bool(mask[z0:z1, y0:y1, x0:x1].any())


def track_label_support(
    track: dict[str, Any],
    label_mask: np.ndarray,
    *,
    xy_scale: tuple[float, float] = (2.0, 2.0),
    xy_radius: int = 4,
    z_radius: int = 1,
) -> dict[str, Any]:
    """Return local label support for one candidate track.

    The source track is generated on the downsampled 256x256 grid while the
    TotalSegmentator mask is normally on the 512x512 grid.  The scale is
    explicit in the result so a later reviewer can reproduce the mapping.
    """

    points = list(track.get("points", []))
    hits = [
        _local_hit(label_mask, point, xy_scale, int(xy_radius), int(z_radius))
        for point in points
    ]
    hit_count = sum(hits)
    point_count = len(points)
    return {
        "track_id": track.get("id"),
        "segment": track.get("segment"),
        "candidate_side": track.get("side"),
        "point_count": point_count,
        "supported_point_count": hit_count,
        "support_rate": round(hit_count / max(point_count, 1), 6),
        "xy_scale": [float(xy_scale[0]), float(xy_scale[1])],
        "xy_radius_native_voxels": int(xy_radius),
        "z_radius_slices": int(z_radius),
    }


def _tracks_by_side_segment(tracks: Iterable[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (str(track.get("side")), str(track.get("segment"))): track
        for track in tracks
        if track.get("side") in {"image_left", "image_right"}
        and track.get("segment") in _SEGMENTS
    }


def _assignment_rows(
    tracks: dict[tuple[str, str], dict[str, Any]],
    labels: dict[str, np.ndarray],
    assignment: dict[str, str],
    *,
    xy_scale: tuple[float, float],
    xy_radius: int,
    z_radius: int,
) -> tuple[list[dict[str, Any]], float, bool]:
    rows: list[dict[str, Any]] = []
    for image_side, anatomical_side in assignment.items():
        for segment in _SEGMENTS:
            track = tracks.get((image_side, segment))
            label_name = (
                f"common_carotid_artery_{anatomical_side}"
                if segment == "CCA"
                else f"internal_carotid_artery_{anatomical_side}"
            )
            label = labels.get(label_name)
            if track is None or label is None:
                row = {
                    "candidate_side": image_side,
                    "anatomical_side": anatomical_side,
                    "segment": segment,
                    "label": label_name,
                    "status": NOT_EVALUABLE,
                    "support_rate": 0.0,
                }
                support = 0.0
            else:
                row = track_label_support(
                    track,
                    label,
                    xy_scale=xy_scale,
                    xy_radius=xy_radius,
                    z_radius=z_radius,
                )
                row.update({
                    "anatomical_side": anatomical_side,
                    "label": label_name,
                    "status": PASS,
                })
                support = float(row["support_rate"])
            rows.append(row)
    score = sum(float(row["support_rate"]) for row in rows) / max(len(rows), 1)
    complete = all(
        row["status"] == PASS and row["segment"] in _SEGMENTS
        for row in rows
    ) and len(rows) == 4
    return rows, score, complete


def evaluate_side_assignments(
    tracks: Iterable[dict[str, Any]],
    labels: dict[str, np.ndarray],
    *,
    xy_scale: tuple[float, float] = (2.0, 2.0),
    xy_radius: int = 4,
    z_radius: int = 1,
    min_track_support: float = 0.60,
    min_assignment_margin: float = 0.10,
) -> dict[str, Any]:
    """Compare direct and swapped image/anatomical side assignments."""

    track_map = _tracks_by_side_segment(tracks)
    assignments = [
        {
            "image_left": "left",
            "image_right": "right",
        },
        {
            "image_left": "right",
            "image_right": "left",
        },
    ]
    evaluated: list[dict[str, Any]] = []
    for assignment in assignments:
        rows, score, complete = _assignment_rows(
            track_map,
            labels,
            assignment,
            xy_scale=xy_scale,
            xy_radius=xy_radius,
            z_radius=z_radius,
        )
        evaluated.append({
            "assignment": assignment,
            "score": round(score, 6),
            "complete": complete,
            "rows": rows,
        })

    ranked = sorted(evaluated, key=lambda item: float(item["score"]), reverse=True)
    best = ranked[0] if ranked else None
    second_score = float(ranked[1]["score"]) if len(ranked) > 1 else 0.0
    best_score = float(best["score"]) if best else 0.0
    margin = best_score - second_score
    best_rows = best["rows"] if best else []
    track_threshold_ok = bool(best) and all(
        row["status"] == PASS
        and float(row["support_rate"]) >= float(min_track_support)
        for row in best_rows
    )
    selected = None
    status = NOT_EVALUABLE
    if best and best["complete"] and track_threshold_ok and margin >= float(min_assignment_margin):
        selected = best["assignment"]
        status = SUPPORTING_LABEL_ALIGNMENT

    return {
        "status": status,
        "evidence_type": "engineering_label_alignment",
        "evaluated_assignments": evaluated,
        "selected_assignment": selected,
        "best_score": round(best_score, 6),
        "assignment_margin": round(margin, 6),
        "thresholds": {
            "min_track_support": float(min_track_support),
            "min_assignment_margin": float(min_assignment_margin),
            "xy_scale": [float(xy_scale[0]), float(xy_scale[1])],
            "xy_radius_native_voxels": int(xy_radius),
            "z_radius_slices": int(z_radius),
        },
        "medical_identity_confirmed": False,
        "required_next_checks": _required_next_checks(),
    }


def _local_cta_hit(
    volume: np.ndarray,
    point: dict[str, Any],
    *,
    low_hu: float,
    high_hu: float,
    xy_radius: int,
    z_radius: int,
) -> bool:
    z = int(round(float(point["series_index"])))
    y = int(round(float(point["y_px"])))
    x = int(round(float(point["x_px"])))
    if z < 0 or z >= volume.shape[0]:
        return False
    z0, z1 = max(0, z - z_radius), min(volume.shape[0], z + z_radius + 1)
    y0, y1 = max(0, y - xy_radius), min(volume.shape[1], y + xy_radius + 1)
    x0, x1 = max(0, x - xy_radius), min(volume.shape[2], x + xy_radius + 1)
    if y0 >= y1 or x0 >= x1:
        return False
    window = volume[z0:z1, y0:y1, x0:x1]
    return bool(((window >= low_hu) & (window <= high_hu)).any())


def _cta_track_support(
    volume: np.ndarray,
    track: dict[str, Any],
    *,
    low_hu: float,
    high_hu: float,
    xy_radius: int,
    z_radius: int,
) -> dict[str, Any]:
    points = list(track.get("points", []))
    hits = [
        _local_cta_hit(
            volume,
            point,
            low_hu=low_hu,
            high_hu=high_hu,
            xy_radius=xy_radius,
            z_radius=z_radius,
        )
        for point in points
    ]
    hit_count = sum(hits)
    return {
        "track_id": track.get("id"),
        "segment": track.get("segment"),
        "candidate_side": track.get("side"),
        "point_count": len(points),
        "supported_point_count": hit_count,
        "support_rate": round(hit_count / max(len(points), 1), 6),
        "hu_range": [float(low_hu), float(high_hu)],
        "xy_radius_source_voxels": int(xy_radius),
        "z_radius_slices": int(z_radius),
    }


def _endpoint_distance_mm(
    cca: dict[str, Any],
    ica: dict[str, Any],
    spacing_zyx_mm: tuple[float, float, float],
) -> float:
    if not cca.get("points") or not ica.get("points"):
        return float("inf")
    first = cca["points"][-1]
    second = ica["points"][0]
    dz = (float(first["series_index"]) - float(second["series_index"])) * float(spacing_zyx_mm[0])
    dy = (float(first["y_px"]) - float(second["y_px"])) * float(spacing_zyx_mm[1])
    dx = (float(first["x_px"]) - float(second["x_px"])) * float(spacing_zyx_mm[2])
    return float(np.sqrt(dz * dz + dy * dy + dx * dx))


def evaluate_candidate_cta_continuity(
    volume: np.ndarray,
    tracks: Iterable[dict[str, Any]],
    *,
    spacing_zyx_mm: tuple[float, float, float],
    low_hu: float = 180.0,
    high_hu: float = 1050.0,
    xy_radius: int = 3,
    z_radius: int = 1,
    min_track_support: float = 0.80,
    max_junction_distance_mm: float = 5.0,
) -> dict[str, Any]:
    """Check CTA/HU continuity independently of TotalSegmentator labels."""

    track_map = _tracks_by_side_segment(tracks)
    sides: dict[str, Any] = {}
    for image_side in ("image_left", "image_right"):
        cca = track_map.get((image_side, "CCA"))
        ica = track_map.get((image_side, "ICA"))
        if cca is None or ica is None:
            sides[image_side] = {
                "status": NOT_EVALUABLE,
                "reason": "CCA or ICA candidate track is missing",
                "medical_identity_confirmed": False,
            }
            continue
        cca_support = _cta_track_support(
            volume,
            cca,
            low_hu=low_hu,
            high_hu=high_hu,
            xy_radius=xy_radius,
            z_radius=z_radius,
        )
        ica_support = _cta_track_support(
            volume,
            ica,
            low_hu=low_hu,
            high_hu=high_hu,
            xy_radius=xy_radius,
            z_radius=z_radius,
        )
        endpoint_distance = _endpoint_distance_mm(cca, ica, spacing_zyx_mm)
        supported = (
            float(cca_support["support_rate"]) >= float(min_track_support)
            and float(ica_support["support_rate"]) >= float(min_track_support)
            and endpoint_distance <= float(max_junction_distance_mm)
        )
        sides[image_side] = {
            "status": SUPPORTING_CTA_CONTINUITY if supported else NOT_EVALUABLE,
            "cca": cca_support,
            "ica": ica_support,
            "junction": {
                "endpoint_distance_mm": round(endpoint_distance, 6),
                "max_allowed_distance_mm": float(max_junction_distance_mm),
                "method": "candidate_CCA_terminal_point_to_candidate_ICA_initial_point",
            },
            "medical_identity_confirmed": False,
        }
    return {
        "status": (
            SUPPORTING_CTA_CONTINUITY
            if sides and all(item.get("status") == SUPPORTING_CTA_CONTINUITY for item in sides.values())
            else NOT_EVALUABLE
        ),
        "evidence_type": "engineering_cta_hu_continuity",
        "sides": sides,
        "source_grid": "candidate volume grid; no label-side mapping used",
        "thresholds": {
            "hu_range": [float(low_hu), float(high_hu)],
            "min_track_support": float(min_track_support),
            "max_junction_distance_mm": float(max_junction_distance_mm),
        },
        "medical_identity_confirmed": False,
        "required_next_checks": _required_next_checks(),
    }


def load_nifti_mask_zyx(path: Path) -> np.ndarray:
    """Load a scalar little-endian NIfTI mask without adding nibabel."""

    with gzip.open(path, "rb") as stream:
        raw = stream.read()
    if len(raw) < 352 or struct.unpack_from("<i", raw, 0)[0] != 348:
        raise ValueError(f"Unsupported NIfTI header: {path}")
    dims = struct.unpack_from("<8h", raw, 40)
    datatype = struct.unpack_from("<h", raw, 70)[0]
    voxel_offset = int(round(struct.unpack_from("<f", raw, 108)[0]))
    dtype_map = {
        2: np.uint8,
        4: np.int16,
        8: np.int32,
        16: np.float32,
        64: np.float64,
        256: np.int8,
        512: np.uint16,
        768: np.uint32,
    }
    if datatype not in dtype_map:
        raise ValueError(f"Unsupported NIfTI datatype {datatype}: {path}")
    shape_xyz = tuple(int(value) for value in dims[1:4])
    count = int(np.prod(shape_xyz))
    values = np.frombuffer(raw, dtype=dtype_map[datatype], count=count, offset=voxel_offset)
    if values.size != count:
        raise ValueError(f"Incomplete NIfTI data: {path}")
    return np.transpose(values.reshape(shape_xyz, order="F") > 0, (2, 1, 0))


def _load_required_labels(result_dir: Path, manifest: dict[str, Any]) -> tuple[dict[str, np.ndarray], dict[str, str]]:
    source_map = manifest.get("required_label_sources", {})
    labels: dict[str, np.ndarray] = {}
    paths: dict[str, str] = {}
    for name in (
        "aorta",
        "brachiocephalic_trunk",
        "common_carotid_artery_left",
        "common_carotid_artery_right",
        "internal_carotid_artery_left",
        "internal_carotid_artery_right",
    ):
        relative = source_map.get(name)
        if not relative:
            continue
        path = result_dir / relative
        if not path.exists():
            continue
        labels[name] = load_nifti_mask_zyx(path)
        paths[name] = relative
    return labels, paths


def build_label_identity_audit(
    result_dir: Path,
    graph: dict[str, Any],
    volume_index: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a reproducible label-to-track identity evidence report."""

    config = dict(config or {})
    manifest_path = result_dir / "08_totalsegmentator" / "run_manifest.json"
    if not manifest_path.exists():
        return {
            "version": VERSION,
            "status": NOT_EVALUABLE,
            "evidence_type": "engineering_label_alignment",
            "reason": "TotalSegmentator run manifest is missing",
            "medical_identity_confirmed": False,
            "required_next_checks": _required_next_checks(),
        }
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    try:
        labels, paths = _load_required_labels(result_dir, manifest)
    except (OSError, ValueError) as exc:
        return {
            "version": VERSION,
            "status": NOT_EVALUABLE,
            "evidence_type": "engineering_label_alignment",
            "reason": str(exc),
            "medical_identity_confirmed": False,
            "required_next_checks": _required_next_checks(),
        }

    label_names = {
        "common_carotid_artery_left",
        "common_carotid_artery_right",
        "internal_carotid_artery_left",
        "internal_carotid_artery_right",
    }
    origin_label_names = {"aorta", "brachiocephalic_trunk"}
    missing = sorted(label_names - set(labels))
    xy_stride = float(volume_index.get("xy_stride", 2))
    report = evaluate_side_assignments(
        graph.get("tracks", []),
        labels,
        xy_scale=(xy_stride, xy_stride),
        xy_radius=int(config.get("label_alignment_xy_radius", 4)),
        z_radius=int(config.get("label_alignment_z_radius", 1)),
        min_track_support=float(config.get("label_alignment_min_track_support", 0.60)),
        min_assignment_margin=float(config.get("label_alignment_min_assignment_margin", 0.10)),
    )
    report["origin_continuity"] = evaluate_origin_continuity(
        graph.get("tracks", []),
        labels,
        xy_scale=(xy_stride, xy_stride),
        spacing_zyx_mm=tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        z_radius=int(config.get("label_alignment_origin_z_radius", volume_index.get("volume_shape_zyx", [2])[0])),
        max_cca_distance_mm=float(config.get("label_alignment_origin_max_cca_distance_mm", 5.0)),
        max_upstream_distance_mm=float(config.get("label_alignment_origin_max_upstream_distance_mm", 5.0)),
    )
    volume_path = result_dir / "01_volume" / "volume.npz"
    if volume_path.exists():
        volume = np.load(volume_path, allow_pickle=False)["volume"]
        report["cta_continuity"] = evaluate_candidate_cta_continuity(
            volume,
            graph.get("tracks", []),
            spacing_zyx_mm=tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
            low_hu=float(config.get("label_alignment_cta_low_hu", 180.0)),
            high_hu=float(config.get("label_alignment_cta_high_hu", 1050.0)),
            xy_radius=int(config.get("label_alignment_cta_xy_radius", 3)),
            z_radius=int(config.get("label_alignment_cta_z_radius", 1)),
            min_track_support=float(config.get("label_alignment_cta_min_track_support", 0.80)),
            max_junction_distance_mm=float(config.get("label_alignment_max_junction_distance_mm", 5.0)),
        )
    else:
        report["cta_continuity"] = {
            "status": NOT_EVALUABLE,
            "evidence_type": "engineering_cta_hu_continuity",
            "reason": "candidate volume is missing",
            "medical_identity_confirmed": False,
        }
    report.update({
        "version": VERSION,
        "label_sources": paths,
        "missing_labels": missing,
        "missing_origin_labels": sorted(origin_label_names - set(labels)),
        "source_grid": {
            "candidate_volume_shape_zyx": volume_index.get("volume_shape_zyx"),
            "label_mask_shape_zyx": {
                name: [int(value) for value in mask.shape]
                for name, mask in labels.items()
            },
            "candidate_xy_stride": xy_stride,
            "mapping": "candidate x/y multiplied by xy_stride; z series_index preserved; no x-axis flip",
        },
        "medical_identity_confirmed": False,
        "formal_result": None,
    })
    if missing:
        report["status"] = NOT_EVALUABLE
        report["reason"] = "One or more required CCA/ICA labels are missing"
    return report


def _nearest_label_distance_mm(
    point: dict[str, Any],
    label_mask: np.ndarray,
    *,
    xy_scale: tuple[float, float],
    spacing_zyx_mm: tuple[float, float, float],
    z_radius: int,
) -> float:
    """Measure the nearest native-mask voxel to a candidate point."""

    z, y, x = _point_xyz(point, xy_scale)
    if z < 0 or z >= label_mask.shape[0]:
        return float("inf")
    z0 = max(0, z - int(z_radius))
    z1 = min(label_mask.shape[0], z + int(z_radius) + 1)
    local_z, local_y, local_x = np.where(label_mask[z0:z1])
    if local_z.size == 0:
        return float("inf")
    dz = (local_z.astype(float) + z0 - z) * float(spacing_zyx_mm[0])
    dy = (local_y.astype(float) - y) * float(spacing_zyx_mm[1])
    dx = (local_x.astype(float) - x) * float(spacing_zyx_mm[2])
    return float(np.sqrt(dz * dz + dy * dy + dx * dx).min())


def _track_to_label_distance_mm(
    track: dict[str, Any],
    label_mask: np.ndarray,
    *,
    xy_scale: tuple[float, float],
    spacing_zyx_mm: tuple[float, float, float],
    z_radius: int,
) -> float:
    distances = [
        _nearest_label_distance_mm(
            point,
            label_mask,
            xy_scale=xy_scale,
            spacing_zyx_mm=spacing_zyx_mm,
            z_radius=z_radius,
        )
        for point in track.get("points", [])
    ]
    return min(distances, default=float("inf"))


def _mask_series_range(mask: np.ndarray) -> list[int] | None:
    present = np.flatnonzero(mask.any(axis=(1, 2)))
    if present.size == 0:
        return None
    return [int(present.min()), int(present.max())]


def _same_slice_centroid_distance_mm(
    first_mask: np.ndarray,
    second_mask: np.ndarray,
    *,
    spacing_zyx_mm: tuple[float, float, float],
) -> float:
    """Return a coarse same-slice proximity measure for two label masks.

    This is deliberately a centroid proxy, not a claim that two masks form a
    connected vessel. It is useful for separating an upstream coverage gap
    from an obvious registration failure before MPR review.
    """

    z_limit = min(first_mask.shape[0], second_mask.shape[0])
    best = float("inf")
    y_spacing, x_spacing = float(spacing_zyx_mm[1]), float(spacing_zyx_mm[2])
    for z in range(z_limit):
        first = np.argwhere(first_mask[z])
        second = np.argwhere(second_mask[z])
        if first.size == 0 or second.size == 0:
            continue
        first_center = first.mean(axis=0)
        second_center = second.mean(axis=0)
        dy = (first_center[0] - second_center[0]) * y_spacing
        dx = (first_center[1] - second_center[1]) * x_spacing
        best = min(best, float(np.sqrt(dy * dy + dx * dx)))
    return best


def _evaluate_label_chain(
    track: dict[str, Any],
    cca_mask: np.ndarray,
    upstream_mask: np.ndarray,
    *,
    xy_scale: tuple[float, float],
    spacing_zyx_mm: tuple[float, float, float],
    z_radius: int,
    max_cca_distance_mm: float,
) -> dict[str, Any]:
    """Describe candidate -> CCA label -> upstream label as separate evidence."""

    series = [
        int(point["series_index"])
        for point in track.get("points", [])
        if "series_index" in point
    ]
    candidate_range = [min(series), max(series)] if series else None
    cca_range = _mask_series_range(cca_mask)
    upstream_range = _mask_series_range(upstream_mask)
    points = list(track.get("points", []))
    endpoint_rows = []
    for endpoint_name, point in (("first", points[0]), ("last", points[-1])) if points else ():
        endpoint_rows.append({
            "name": endpoint_name,
            "series_index": int(point.get("series_index", -1)),
            "distance_to_cca_label_mm": round(
                _nearest_label_distance_mm(
                    point,
                    cca_mask,
                    xy_scale=xy_scale,
                    spacing_zyx_mm=spacing_zyx_mm,
                    z_radius=z_radius,
                ),
                4,
            ),
        })
    nearest_endpoint = min(
        endpoint_rows,
        key=lambda item: item["distance_to_cca_label_mm"],
        default=None,
    )
    overlap = None
    if cca_range and upstream_range:
        start = max(cca_range[0], upstream_range[0])
        end = min(cca_range[1], upstream_range[1])
        if start <= end:
            overlap = [start, end]
    direction = None
    gap_slices = None
    if cca_range and upstream_range and candidate_range:
        if upstream_range[0] < cca_range[0]:
            direction = "toward_decreasing_series"
            # The gap is between the candidate start and the CCA label's
            # nearest boundary, not between both ranges' lower bounds.
            gap_slices = max(0, candidate_range[0] - cca_range[1])
        elif upstream_range[1] > cca_range[1]:
            direction = "toward_increasing_series"
            gap_slices = max(0, cca_range[0] - candidate_range[1])
        else:
            direction = "not_inferred"
            gap_slices = None
    centroid_distance = _same_slice_centroid_distance_mm(
        cca_mask,
        upstream_mask,
        spacing_zyx_mm=spacing_zyx_mm,
    )
    endpoint_supported = bool(
        nearest_endpoint
        and nearest_endpoint["distance_to_cca_label_mm"] <= float(max_cca_distance_mm)
    )
    return {
        "status": SUPPORTING_LABEL_CHAIN if endpoint_supported and overlap else NOT_EVALUABLE,
        "candidate_series_range": candidate_range,
        "cca_label_series_range": cca_range,
        "upstream_label_series_range": upstream_range,
        "candidate_to_cca_label_gap_slices": gap_slices,
        "upstream_direction_hypothesis": direction,
        "cca_upstream_series_overlap": overlap,
        "cca_upstream_same_slice_centroid_distance_mm": round(centroid_distance, 4) if np.isfinite(centroid_distance) else None,
        "candidate_endpoints": endpoint_rows,
        "nearest_candidate_endpoint": nearest_endpoint,
        "requires_source_mpr_review": True,
        "medical_identity_confirmed": False,
    }


def evaluate_origin_continuity(
    tracks: Iterable[dict[str, Any]],
    labels: dict[str, np.ndarray],
    *,
    xy_scale: tuple[float, float] = (2.0, 2.0),
    spacing_zyx_mm: tuple[float, float, float] = (1.0, 1.0, 1.0),
    z_radius: int = 2,
    max_cca_distance_mm: float = 5.0,
    max_upstream_distance_mm: float = 5.0,
) -> dict[str, Any]:
    """Audit CCA-to-upstream-label proximity without asserting anatomy.

    The upstream mask is the union of the aorta and brachiocephalic-trunk
    labels. This is intentionally a proximity gate, not a vessel tracing
    result: a true origin still requires source-image or expert review.
    """

    track_map = _tracks_by_side_segment(tracks)
    candidate_coverage = {}
    for image_side in ("image_left", "image_right"):
        track = track_map.get((image_side, "CCA"))
        points = track.get("points", []) if isinstance(track, dict) else []
        series = [int(point["series_index"]) for point in points if "series_index" in point]
        candidate_coverage[image_side] = {
            "series_range": [min(series), max(series)] if series else None,
            "point_count": len(series),
            "upstream_extension_required": True,
        }
    upstream_parts = [labels.get(name) for name in ("aorta", "brachiocephalic_trunk")]
    upstream_parts = [mask for mask in upstream_parts if mask is not None]
    upstream = np.logical_or.reduce(upstream_parts) if upstream_parts else None
    assignments = [
        {"image_left": "left", "image_right": "right"},
        {"image_left": "right", "image_right": "left"},
    ]
    evaluated: list[dict[str, Any]] = []
    for assignment in assignments:
        sides: dict[str, Any] = {}
        for image_side, anatomical_side in assignment.items():
            track = track_map.get((image_side, "CCA"))
            cca_mask = labels.get(f"common_carotid_artery_{anatomical_side}")
            if track is None or cca_mask is None or upstream is None:
                sides[image_side] = {
                    "status": NOT_EVALUABLE,
                    "cca_label_status": NOT_EVALUABLE,
                    "upstream_label_status": NOT_EVALUABLE,
                    "cca_label_distance_mm": None,
                    "upstream_label_distance_mm": None,
                    "label_chain": None,
                }
                continue
            label_chain = _evaluate_label_chain(
                track,
                cca_mask,
                upstream,
                xy_scale=xy_scale,
                spacing_zyx_mm=spacing_zyx_mm,
                z_radius=z_radius,
                max_cca_distance_mm=max_cca_distance_mm,
            )
            cca_distance = _track_to_label_distance_mm(
                track,
                cca_mask,
                xy_scale=xy_scale,
                spacing_zyx_mm=spacing_zyx_mm,
                z_radius=z_radius,
            )
            upstream_distance = _track_to_label_distance_mm(
                track,
                upstream,
                xy_scale=xy_scale,
                spacing_zyx_mm=spacing_zyx_mm,
                z_radius=z_radius,
            )
            cca_ok = cca_distance <= float(max_cca_distance_mm)
            upstream_ok = upstream_distance <= float(max_upstream_distance_mm)
            sides[image_side] = {
                "status": SUPPORTING_ORIGIN_CONTINUITY if cca_ok and upstream_ok else NOT_EVALUABLE,
                "cca_label_status": PASS if cca_ok else NOT_EVALUABLE,
                "upstream_label_status": PASS if upstream_ok else NOT_EVALUABLE,
                "cca_label_distance_mm": round(cca_distance, 4) if np.isfinite(cca_distance) else None,
                "upstream_label_distance_mm": round(upstream_distance, 4) if np.isfinite(upstream_distance) else None,
                "anatomical_side_hypothesis": anatomical_side,
                "label_chain": label_chain,
            }
        passed = all(item.get("status") == SUPPORTING_ORIGIN_CONTINUITY for item in sides.values())
        score = sum(
            int(item.get("status") == SUPPORTING_ORIGIN_CONTINUITY)
            for item in sides.values()
        ) / max(len(sides), 1)
        evaluated.append({"assignment": assignment, "score": round(score, 6), "status": SUPPORTING_ORIGIN_CONTINUITY if passed else NOT_EVALUABLE, "sides": sides})
    evaluated.sort(key=lambda item: item["score"], reverse=True)
    best = evaluated[0] if evaluated else None
    second_score = evaluated[1]["score"] if len(evaluated) > 1 else 0.0
    selected = best["assignment"] if best and best["status"] == SUPPORTING_ORIGIN_CONTINUITY and best["score"] > second_score else None
    chain_ranked = sorted(
        evaluated,
        key=lambda item: sum(
            int((side.get("label_chain") or {}).get("status") == SUPPORTING_LABEL_CHAIN)
            for side in item.get("sides", {}).values()
        ) / max(len(item.get("sides", {})), 1),
        reverse=True,
    )
    chain_best = chain_ranked[0] if chain_ranked else None
    chain_score = (
        sum(
            int((side.get("label_chain") or {}).get("status") == SUPPORTING_LABEL_CHAIN)
            for side in chain_best.get("sides", {}).values()
        ) / max(len(chain_best.get("sides", {})), 1)
        if chain_best
        else 0.0
    )
    chain_second_score = (
        sum(
            int((side.get("label_chain") or {}).get("status") == SUPPORTING_LABEL_CHAIN)
            for side in chain_ranked[1].get("sides", {}).values()
        ) / max(len(chain_ranked[1].get("sides", {})), 1)
        if len(chain_ranked) > 1
        else 0.0
    )
    label_chain_hypothesis = (
        chain_best.get("assignment")
        if chain_best and chain_score >= 1.0 and chain_score - chain_second_score >= 0.1
        else None
    )
    return {
        "status": SUPPORTING_ORIGIN_CONTINUITY if selected else NOT_EVALUABLE,
        "evidence_type": "engineering_upstream_label_proximity",
        "evaluated_assignments": evaluated,
        "selected_assignment": selected,
        "sides": best.get("sides", {}) if best else {},
        "candidate_coverage": candidate_coverage,
        "best_score": best["score"] if best else 0.0,
        "assignment_margin": round((best["score"] if best else 0.0) - second_score, 6),
        "label_chain_hypothesis": label_chain_hypothesis,
        "label_chain_best_score": round(chain_score, 6),
        "label_chain_assignment_margin": round(chain_score - chain_second_score, 6),
        "label_chain_is_engineering_hypothesis": bool(label_chain_hypothesis),
        "thresholds": {
            "max_cca_label_distance_mm": float(max_cca_distance_mm),
            "max_upstream_label_distance_mm": float(max_upstream_distance_mm),
            "z_search_radius_slices": int(z_radius),
        },
        "medical_identity_confirmed": False,
        "limitation": "label chaincandidatecoveragereview,cannotnative CTA orconfirm,reviewlumenorigin.",
    }
