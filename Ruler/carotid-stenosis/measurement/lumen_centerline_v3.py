"""Clean automatic masks and extract an inspectable 3D skeleton graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize


NOT_EVALUABLE = "NOT_EVALUABLE"


@dataclass
class MaskResult:
    mask: np.ndarray
    status: str
    component_count: int
    rejected_components: list[dict[str, Any]]


@dataclass
class CenterlineResult:
    skeleton: np.ndarray
    points: list[dict[str, Any]]
    edges: list[dict[str, int | float]]
    component_count: int
    status: str


NEIGHBOR_OFFSETS = tuple(
    (dz, dy, dx)
    for dz in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dx in (-1, 0, 1)
    if (dz, dy, dx) != (0, 0, 0)
)


def clean_lumen_candidate(
    mask: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, float | int],
) -> MaskResult:
    """Remove tiny/disallowed components without joining disconnected paths."""

    if mask.ndim != 3:
        raise ValueError("mask must be a z/y/x array")
    binary = np.asarray(mask, dtype=bool)
    labels, count = ndimage.label(binary, structure=ndimage.generate_binary_structure(3, 2))
    sizes = np.bincount(labels.ravel())
    min_voxels = int(config.get("minimum_lumen_component_voxels", 20))
    max_voxels = int(config.get("maximum_lumen_component_voxels", binary.size))
    kept = np.zeros_like(binary, dtype=bool)
    rejected: list[dict[str, Any]] = []
    for label_id in range(1, count + 1):
        voxels = int(sizes[label_id])
        if voxels < min_voxels:
            rejected.append({"label": label_id, "voxels": voxels, "reason": "component_too_small"})
            continue
        if voxels > max_voxels:
            rejected.append({"label": label_id, "voxels": voxels, "reason": "component_too_large"})
            continue
        kept |= labels == label_id
    status = "PASS" if kept.any() else NOT_EVALUABLE
    return MaskResult(mask=kept, status=status, component_count=int(count), rejected_components=rejected)


def _neighbors(point: tuple[int, int, int], point_set: set[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
    z, y, x = point
    return [
        (z + dz, y + dy, x + dx)
        for dz, dy, dx in NEIGHBOR_OFFSETS
        if (z + dz, y + dy, x + dx) in point_set
    ]


def extract_centerline(
    mask: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
) -> CenterlineResult:
    """Extract a skeleton graph and preserve voxel plus physical coordinates."""

    if mask.ndim != 3:
        raise ValueError("mask must be a z/y/x array")
    skeleton = skeletonize(np.asarray(mask, dtype=bool))
    if not skeleton.any():
        return CenterlineResult(skeleton=skeleton, points=[], edges=[], component_count=0, status=NOT_EVALUABLE)
    labels, component_count = ndimage.label(skeleton, structure=ndimage.generate_binary_structure(3, 2))
    points = [tuple(int(value) for value in coordinate) for coordinate in np.argwhere(skeleton)]
    point_set = set(points)
    point_ids = {point: index for index, point in enumerate(points)}
    spacing = np.asarray(spacing_zyx_mm, dtype=np.float64)
    serialized_points = [
        {
            "point_id": point_ids[point],
            "component_id": int(labels[point]),
            "voxel_zyx": list(point),
            "physical_zyx_mm": (np.asarray(point, dtype=np.float64) * spacing).round(6).tolist(),
            "degree": len(_neighbors(point, point_set)),
        }
        for point in points
    ]
    edges: list[dict[str, int | float]] = []
    for point in points:
        for neighbor in _neighbors(point, point_set):
            first, second = point_ids[point], point_ids[neighbor]
            if first >= second:
                continue
            distance = float(np.linalg.norm((np.asarray(point) - np.asarray(neighbor)) * spacing))
            edges.append({"start": first, "end": second, "distance_mm": distance})
    return CenterlineResult(
        skeleton=skeleton,
        points=serialized_points,
        edges=edges,
        component_count=int(component_count),
        status="PASS",
    )


def extract_track_centerline(
    tracks: list[Any],
    spacing_zyx_mm: tuple[float, float, float],
    volume_shape: tuple[int, int, int] | None = None,
) -> CenterlineResult:
    """Build a source-bound graph directly from automatic 3D track centroids.

    This is used when the automatic locator has already linked components in
    ordered slices. It avoids treating anisotropic voxel skeleton artifacts as
    anatomical branches while preserving the raw mask skeleton separately.
    """

    spacing = np.asarray(spacing_zyx_mm, dtype=np.float64)
    points: list[dict[str, Any]] = []
    edges: list[dict[str, int | float]] = []
    component_count = 0
    for track in tracks:
        if track is None or not getattr(track, "points", None):
            continue
        component_id = component_count + 1
        component_count += 1
        previous_id: int | None = None
        previous_voxel: np.ndarray | None = None
        track_points = sorted(track.points, key=lambda item: int(item["series_index"]))
        for local_index, candidate in enumerate(track_points):
            point_id = len(points)
            voxel = np.asarray(
                [float(candidate["series_index"]), float(candidate["y_px"]), float(candidate["x_px"])],
                dtype=np.float64,
            )
            point = {
                "point_id": point_id,
                "component_id": component_id,
                "track_side": str(getattr(track, "side", "unknown")),
                "branch_label": candidate.get("branch_label"),
                "track_id": candidate.get("track_id"),
                "voxel_zyx": voxel.round(6).tolist(),
                "physical_zyx_mm": (voxel * spacing).round(6).tolist(),
                "degree": 1 if len(track_points) == 1 else (1 if local_index in {0, len(track_points) - 1} else 2),
                "candidate_area_px": int(candidate["area_px"]),
                "candidate_score": float(candidate["score"]),
                "candidate_mean_hu": float(candidate["mean_hu"]),
            }
            points.append(point)
            if previous_id is not None and previous_voxel is not None:
                distance = float(np.linalg.norm((voxel - previous_voxel) * spacing))
                edges.append({"start": previous_id, "end": point_id, "distance_mm": distance})
            previous_id = point_id
            previous_voxel = voxel
    shape = tuple(int(value) for value in volume_shape) if volume_shape is not None else (0, 0, 0)
    return CenterlineResult(
        skeleton=np.zeros(shape, dtype=bool),
        points=points,
        edges=edges,
        component_count=component_count,
        status="PASS" if points else NOT_EVALUABLE,
    )
