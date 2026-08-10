"""Physical cross-section profiles and evidence-gated stenosis measurement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from carotid_tree_v3 import NOT_EVALUABLE, TreeResult
from lumen_centerline_v3 import CenterlineResult


@dataclass
class ProfileResult:
    status: str
    rows: list[dict[str, Any]]
    gates: dict[str, dict[str, Any]]
    warnings: list[str]


@dataclass
class FinalMeasurement:
    status: str
    stenosis_percent: float | None
    minimum_lumen_diameter_mm: float | None
    reference_diameter_mm: float | None
    minimum_location: dict[str, Any] | None
    reference_location: dict[str, Any] | None
    required_gates_missing: list[str]
    warnings: list[str]


def _point_voxel(point: dict[str, Any]) -> np.ndarray:
    if "voxel_zyx" not in point:
        raise ValueError("centerline point has no voxel_zyx provenance")
    return np.asarray(point["voxel_zyx"], dtype=np.float64)


def _tangent(
    points: list[dict[str, Any]],
    index: int,
    spacing: np.ndarray,
    previous_index: int | None = None,
    following_index: int | None = None,
) -> np.ndarray | None:
    current = _point_voxel(points[index]) * spacing
    previous = _point_voxel(points[previous_index]) * spacing if previous_index is not None else None
    following = _point_voxel(points[following_index]) * spacing if following_index is not None else None
    if previous is not None and following is not None:
        vector = following - previous
    elif following is not None:
        vector = following - current
    elif previous is not None:
        vector = current - previous
    else:
        return None
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm > 1e-8 else None


def _plane_basis(tangent: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    reference = np.array([1.0, 0.0, 0.0])
    if abs(float(np.dot(reference, tangent))) > 0.9:
        reference = np.array([0.0, 1.0, 0.0])
    first = reference - np.dot(reference, tangent) * tangent
    first_norm = float(np.linalg.norm(first))
    if first_norm <= 1e-8:
        return None
    first /= first_norm
    second = np.cross(tangent, first)
    second_norm = float(np.linalg.norm(second))
    if second_norm <= 1e-8:
        return None
    return first, second / second_norm


def _sample_disk(
    mask: np.ndarray,
    center: np.ndarray,
    tangent: np.ndarray,
    spacing: np.ndarray,
    radius_mm: float,
    step_mm: float,
) -> tuple[float, float, int]:
    basis = _plane_basis(tangent)
    if basis is None:
        return 0.0, 0.0, 0
    first, second = basis
    samples = max(3, int(np.ceil(radius_mm / max(step_mm, 1e-6))))
    offsets = np.linspace(-radius_mm, radius_mm, samples * 2 + 1)
    inside = 0
    valid = 0
    for offset_a in offsets:
        for offset_b in offsets:
            if offset_a * offset_a + offset_b * offset_b > radius_mm * radius_mm:
                continue
            physical_point = center + offset_a * first + offset_b * second
            voxel = physical_point / spacing
            if np.any(voxel < 0) or np.any(voxel >= np.asarray(mask.shape) - 1):
                continue
            valid += 1
            nearest = tuple(np.rint(voxel).astype(int))
            if mask[nearest]:
                inside += 1
    if valid == 0:
        return 0.0, 0.0, 0
    pixel_area = (offsets[1] - offsets[0]) ** 2 if len(offsets) > 1 else step_mm**2
    area = float(inside * pixel_area)
    diameter = 2.0 * np.sqrt(area / np.pi) if area > 0 else 0.0
    return area, float(diameter), valid


def sample_orthogonal_profiles(
    mask: np.ndarray,
    centerline: CenterlineResult,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, Any],
) -> ProfileResult:
    """Sample a physical disk orthogonal to each ordered centerline point.

    The profile is a geometry candidate. It is not a lumen annotation until
    the source mask and anatomy gate have been independently accepted.
    """

    if mask.ndim != 3:
        raise ValueError("mask must be a z/y/x array")
    spacing = np.asarray(spacing_zyx_mm, dtype=np.float64)
    radius = float(config.get("profile_radius_mm", 8.0))
    step = float(config.get("profile_step_mm", min(spacing)))
    rows: list[dict[str, Any]] = []
    points = centerline.points
    groups: dict[int, list[int]] = {}
    for point_index, point in enumerate(points):
        groups.setdefault(int(point.get("component_id", 0)), []).append(point_index)
    for component_indices in groups.values():
        distances: dict[int, float] = {component_indices[0]: 0.0} if component_indices else {}
        for first_index, second_index in zip(component_indices, component_indices[1:]):
            first_voxel = _point_voxel(points[first_index]) * spacing
            second_voxel = _point_voxel(points[second_index]) * spacing
            distances[second_index] = distances[first_index] + float(np.linalg.norm(second_voxel - first_voxel))
        for local_index, point_index in enumerate(component_indices):
            point = points[point_index]
            previous_index = component_indices[local_index - 1] if local_index else None
            following_index = component_indices[local_index + 1] if local_index + 1 < len(component_indices) else None
            tangent = _tangent(points, point_index, spacing, previous_index, following_index)
            if tangent is None:
                continue
            center = _point_voxel(point) * spacing
            area, diameter, valid_samples = _sample_disk(mask, center, tangent, spacing, radius, step)
            quality = "PASS" if valid_samples > 0 and area > 0 else NOT_EVALUABLE
            rows.append(
                {
                    "profile_index": len(rows),
                    "centerline_point_id": int(point["point_id"]),
                    "component_id": int(point.get("component_id", 0)),
                    "source_series_index": int(point["voxel_zyx"][0]),
                    "source_sop_uid": point.get("source_sop_uid"),
                    "voxel_zyx": [round(float(value), 6) for value in point["voxel_zyx"]],
                    "physical_zyx_mm": [round(float(value), 6) for value in center],
                    "distance_along_centerline_mm": round(distances[point_index], 6),
                    "branch_label": point.get("branch_label"),
                    "track_side": point.get("track_side"),
                    "lumen_area_mm2": round(area, 6) if area else None,
                    "equivalent_diameter_mm": round(diameter, 6) if diameter else None,
                    "valid_samples": valid_samples,
                    "sampling_quality": quality,
                }
            )
    good = [row for row in rows if row["sampling_quality"] == "PASS"]
    gates = {
        "centerline_samples": {"status": "PASS" if good else NOT_EVALUABLE, "count": len(good)},
        "physical_diameter": {"status": "PASS" if good else NOT_EVALUABLE},
    }
    return ProfileResult(
        status="PASS" if good else NOT_EVALUABLE,
        rows=rows,
        gates=gates,
        warnings=[] if good else ["No valid orthogonal lumen samples were generated."],
    )


def _candidate_minimum(rows: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any] | None:
    usable = [row for row in rows if row.get("equivalent_diameter_mm") is not None]
    edge_count = max(2, int(config.get("candidate_edge_exclusion_points", 5)))
    interior: list[dict[str, Any]] = []
    components = sorted({int(row.get("component_id", 0)) for row in usable})
    for component_id in components:
        component_rows = [row for row in usable if int(row.get("component_id", 0)) == component_id]
        component_rows.sort(key=lambda row: float(row.get("distance_along_centerline_mm") or 0.0))
        if len(component_rows) > edge_count * 2:
            interior.extend(component_rows[edge_count:-edge_count])
        else:
            interior.extend(component_rows)
    usable = interior or usable
    return min(usable, key=lambda row: float(row["equivalent_diameter_mm"])) if usable else None


def calculate_formal_stenosis(
    profile: ProfileResult,
    tree: TreeResult,
    config: dict[str, Any],
) -> FinalMeasurement:
    """Return a nullable formal result unless every clinical gate is passed."""

    missing: list[str] = []
    if profile.status != "PASS":
        missing.append("orthogonal_profile")
    if tree.status != "PASS":
        missing.append("tree_topology")
    if tree.anatomy_gate_status != "PASS":
        missing.append("confirmed_carotid_anatomy")
    labels = {str(node.get("anatomical_label")) for node in tree.nodes}
    if not {"CCA", "ICA", "ECA"}.issubset(labels):
        missing.append("confirmed_cca_ica_eca_labels")
    usable = [row for row in profile.rows if row.get("equivalent_diameter_mm") is not None]
    if not usable:
        missing.append("validated_lumen_boundary")
    minimum = _candidate_minimum(profile.rows, config)
    if minimum is None:
        missing.append("minimum_lumen_diameter")

    reference = None
    reference_window = float(config.get("formal_reference_window_mm", 20.0))
    minimum_distance = float(minimum.get("distance_along_centerline_mm") or 0.0) if minimum else 0.0
    if minimum is not None:
        branch_rows = [
            row
            for row in usable
            if row.get("branch_label") in {"ICA", "CCA"}
            and abs(float(row.get("distance_along_centerline_mm") or 0.0) - minimum_distance) >= reference_window
        ]
        if len(branch_rows) >= int(config.get("formal_min_reference_samples", 12)):
            reference = {
                "diameter_mm": float(np.median([float(row["equivalent_diameter_mm"]) for row in branch_rows])),
                "sample_count": len(branch_rows),
                "branch_label": str(branch_rows[0]["branch_label"]),
                "start_distance_mm": min(float(row.get("distance_along_centerline_mm") or 0.0) for row in branch_rows),
                "end_distance_mm": max(float(row.get("distance_along_centerline_mm") or 0.0) for row in branch_rows),
            }
        else:
            missing.append("validated_normal_reference_segment")
    if reference is None and "validated_normal_reference_segment" not in missing:
        missing.append("validated_normal_reference_segment")

    if missing:
        warnings = [
            "Candidate minima and candidate reference values are retained for review only.",
            "No formal stenosis percentage is emitted without anatomy and reference evidence.",
        ]
        return FinalMeasurement(
            status=NOT_EVALUABLE,
            stenosis_percent=None,
            minimum_lumen_diameter_mm=float(minimum["equivalent_diameter_mm"]) if minimum else None,
            reference_diameter_mm=None,
            minimum_location=minimum,
            reference_location=None,
            required_gates_missing=sorted(set(missing)),
            warnings=warnings,
        )

    minimum_diameter = float(minimum["equivalent_diameter_mm"])
    reference_diameter = float(reference["diameter_mm"])
    if reference_diameter <= 0:
        return FinalMeasurement(
            status=NOT_EVALUABLE,
            stenosis_percent=None,
            minimum_lumen_diameter_mm=minimum_diameter,
            reference_diameter_mm=None,
            minimum_location=minimum,
            reference_location=reference,
            required_gates_missing=["positive_reference_diameter"],
            warnings=["The reference diameter is not positive."],
        )
    percentage = max(0.0, min(100.0, (1.0 - minimum_diameter / reference_diameter) * 100.0))
    return FinalMeasurement(
        status="PASS",
        stenosis_percent=round(float(percentage), 4),
        minimum_lumen_diameter_mm=minimum_diameter,
        reference_diameter_mm=reference_diameter,
        minimum_location=minimum,
        reference_location=reference,
        required_gates_missing=[],
        warnings=[],
    )
