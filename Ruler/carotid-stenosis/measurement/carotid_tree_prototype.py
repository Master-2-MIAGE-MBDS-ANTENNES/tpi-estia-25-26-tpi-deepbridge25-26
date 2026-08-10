"""Build a 3D candidate vascular graph from one DICOM CTA series.

This is the first 3D implementation milestone. It creates a spatially indexed
volume, a high-HU candidate mask, and a skeleton graph with radius proxies. It
does not establish that the graph is the carotid tree and must not be used as
a clinical measurement.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage.morphology import skeletonize

from carotid_geometry_prototype import read_hu, read_series_records, window_image


TREE_STATUS = "tree_candidate_only"
MEDICAL_STATUS = "not_medical_annotation"
VERSION = "carotid_tree_prototype_v1"
NEIGHBOR_OFFSETS = tuple(
    (dz, dy, dx)
    for dz in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dx in (-1, 0, 1)
    if (dz, dy, dx) != (0, 0, 0)
)


def parse_float_list(value: Any) -> list[float] | None:
    if value is None:
        return None
    try:
        return [float(item) for item in value]
    except (TypeError, ValueError):
        return None


def as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_geometry(record_path: Path) -> dict[str, Any]:
    import pydicom

    ds = pydicom.dcmread(
        str(record_path),
        stop_before_pixels=True,
        specific_tags=["ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing"],
    )
    position = parse_float_list(getattr(ds, "ImagePositionPatient", None)) or [0.0, 0.0, 0.0]
    orientation = parse_float_list(getattr(ds, "ImageOrientationPatient", None)) or [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    spacing = parse_float_list(getattr(ds, "PixelSpacing", None)) or [1.0, 1.0]
    row_direction = np.asarray(orientation[:3], dtype=np.float64)
    column_direction = np.asarray(orientation[3:6], dtype=np.float64)
    normal_direction = np.cross(row_direction, column_direction)
    normal_norm = np.linalg.norm(normal_direction)
    if normal_norm == 0:
        normal_direction = np.asarray([0.0, 0.0, 1.0], dtype=np.float64)
    else:
        normal_direction = normal_direction / normal_norm
    return {
        "origin_patient_mm": np.asarray(position[:3], dtype=np.float64),
        "row_direction": row_direction,
        "column_direction": column_direction,
        "normal_direction": normal_direction,
        "pixel_spacing_row_mm": float(spacing[0]),
        "pixel_spacing_col_mm": float(spacing[1]),
    }


def voxel_to_patient(
    voxel: tuple[int, int, int],
    geometry: dict[str, Any],
    z_step_mm: float,
    xy_stride: int,
) -> np.ndarray:
    z_index, row_index, col_index = voxel
    return (
        geometry["origin_patient_mm"]
        + row_index * xy_stride * geometry["pixel_spacing_row_mm"] * geometry["column_direction"]
        + col_index * xy_stride * geometry["pixel_spacing_col_mm"] * geometry["row_direction"]
        + z_index * z_step_mm * geometry["normal_direction"]
    )


def build_volume(records: list[Any], xy_stride: int) -> tuple[np.ndarray, list[int]]:
    first = read_hu(Path(records[0].path))
    if first.ndim != 2:
        raise RuntimeError("The target series contains non-2D pixel data")
    sample = first[::xy_stride, ::xy_stride]
    volume = np.empty((len(records), sample.shape[0], sample.shape[1]), dtype=np.int16)
    failed: list[int] = []
    for index, record in enumerate(records):
        try:
            hu = read_hu(Path(record.path))
            if hu.shape != first.shape:
                raise ValueError(f"inconsistent matrix: {hu.shape} != {first.shape}")
            volume[index] = np.clip(hu[::xy_stride, ::xy_stride], -1024, 2000).astype(np.int16)
        except Exception:
            failed.append(index)
            volume[index] = 0
    return volume, failed


def select_focus(records: list[Any], minimum: float | None, maximum: float | None) -> list[Any]:
    if minimum is None and maximum is None:
        return records
    if minimum is None or maximum is None or minimum >= maximum:
        raise SystemExit("Both focus bounds are required and minimum must be smaller than maximum")
    selected = [
        record
        for record in records
        if record.position_mm is not None and minimum <= record.position_mm <= maximum
    ]
    if not selected:
        raise SystemExit("The focus window did not contain any ordered slices")
    return selected


def make_candidate_mask(
    volume: np.ndarray,
    low_hu: float,
    high_hu: float,
    min_component_voxels: int,
    max_components: int,
) -> tuple[np.ndarray, dict[str, Any]]:
    mask = (volume >= low_hu) & (volume <= high_hu)
    depth, height, width = mask.shape
    mask[:, : round(height * 0.08), :] = False
    mask[:, round(height * 0.92) :, :] = False
    mask[:, :, : round(width * 0.12)] = False
    mask[:, :, round(width * 0.88) :] = False

    structure = ndimage.generate_binary_structure(3, 2)
    labels, count = ndimage.label(mask, structure=structure)
    sizes = np.bincount(labels.ravel())
    component_ids = [
        int(label_id)
        for label_id in np.argsort(sizes[1:])[::-1] + 1
        if sizes[label_id] >= min_component_voxels
    ]
    kept = component_ids[:max_components]
    filtered = np.isin(labels, kept)
    return filtered, {
        "threshold_hu": [low_hu, high_hu],
        "raw_voxels": int(mask.sum()),
        "raw_component_count": int(count),
        "kept_component_count": len(kept),
        "kept_component_voxels": int(filtered.sum()),
        "kept_component_sizes": [int(sizes[label_id]) for label_id in kept],
    }


def skeleton_graph(skeleton: np.ndarray) -> tuple[list[tuple[int, int, int]], list[dict[str, Any]], dict[tuple[int, int, int], float]]:
    coords = [tuple(int(item) for item in coord) for coord in np.argwhere(skeleton)]
    point_set = set(coords)
    if not point_set:
        return [], [], {}

    def neighbors(point: tuple[int, int, int]) -> list[tuple[int, int, int]]:
        z, y, x = point
        return [(z + dz, y + dy, x + dx) for dz, dy, dx in NEIGHBOR_OFFSETS if (z + dz, y + dy, x + dx) in point_set]

    degree = {point: len(neighbors(point)) for point in point_set}
    node_points = {point for point, value in degree.items() if value != 2}
    if not node_points:
        node_points = {min(point_set), max(point_set)}
    node_points_list = sorted(node_points)
    visited_steps: set[tuple[tuple[int, int, int], tuple[int, int, int]]] = set()
    edges: list[dict[str, Any]] = []

    def step_key(first: tuple[int, int, int], second: tuple[int, int, int]) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        return tuple(sorted((first, second)))

    for start in node_points_list:
        for first_neighbor in neighbors(start):
            if step_key(start, first_neighbor) in visited_steps:
                continue
            path = [start, first_neighbor]
            visited_steps.add(step_key(start, first_neighbor))
            previous = start
            current = first_neighbor
            while current not in node_points:
                next_points = [point for point in neighbors(current) if point != previous]
                if not next_points:
                    break
                next_point = next_points[0]
                path.append(next_point)
                visited_steps.add(step_key(current, next_point))
                previous, current = current, next_point
            if len(path) >= 2:
                edges.append({"start": start, "end": current, "path": path})
    return node_points_list, edges, {point: float(degree[point]) for point in point_set}


def choose_main_skeleton(skeleton: np.ndarray) -> tuple[np.ndarray, int, list[int]]:
    labels, count = ndimage.label(skeleton, structure=ndimage.generate_binary_structure(3, 2))
    if count == 0:
        return skeleton, 0, []
    sizes = np.bincount(labels.ravel())
    main_label = int(np.argmax(sizes[1:]) + 1)
    main = labels == main_label
    return main, main_label, [int(size) for size in sizes[1:] if size > 0]


def save_overlay(volume: np.ndarray, mask: np.ndarray, skeleton: np.ndarray, path: Path) -> None:
    base = window_image(np.max(volume, axis=0), -100, 700)
    rgb = np.stack([base, base, base], axis=-1)
    mask_projection = np.max(mask, axis=0)
    skeleton_projection = np.max(skeleton, axis=0)
    rgb[mask_projection] = np.asarray([210, 80, 50], dtype=np.uint8)
    rgb[skeleton_projection] = np.asarray([40, 240, 100], dtype=np.uint8)
    Image.fromarray(rgb).save(path)


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    all_records, counters = read_series_records(Path(args.cab_dir), args.series_uid)
    records = select_focus(all_records, args.focus_position_min_mm, args.focus_position_max_mm)
    geometry = load_geometry(Path(records[0].path))
    volume, failed_reads = build_volume(records, args.xy_stride)
    positions = [record.position_mm for record in records if record.position_mm is not None]
    position_diffs = np.abs(np.diff(positions)) if len(positions) > 1 else np.asarray([])
    z_step = float(np.median(position_diffs)) if len(position_diffs) else 1.0

    mask, mask_stats = make_candidate_mask(
        volume,
        low_hu=args.mask_low_hu,
        high_hu=args.mask_high_hu,
        min_component_voxels=args.min_component_voxels,
        max_components=args.max_components,
    )
    skeleton = skeletonize(mask, method="lee") if mask.any() else np.zeros_like(mask, dtype=bool)
    main_skeleton, main_label, skeleton_sizes = choose_main_skeleton(skeleton)
    node_points, raw_edges, degrees = skeleton_graph(main_skeleton)
    distance = ndimage.distance_transform_edt(
        mask,
        sampling=(z_step, geometry["pixel_spacing_row_mm"] * args.xy_stride, geometry["pixel_spacing_col_mm"] * args.xy_stride),
    )

    node_ids = {point: f"node_{index:04d}" for index, point in enumerate(node_points, 1)}
    node_rows: list[dict[str, Any]] = []
    for point in node_points:
        patient = voxel_to_patient(point, geometry, z_step, args.xy_stride)
        degree_value = int(degrees.get(point, 0))
        node_rows.append(
            {
                "node_id": node_ids[point],
                "voxel_z": point[0],
                "voxel_y": point[1],
                "voxel_x": point[2],
                "x_mm": round(float(patient[0]), 4),
                "y_mm": round(float(patient[1]), 4),
                "z_mm": round(float(patient[2]), 4),
                "node_type": "bifurcation_candidate" if degree_value > 2 else "endpoint_candidate",
                "degree": degree_value,
                "radius_mm": round(float(distance[point]), 4),
                "diameter_mm": round(float(2.0 * distance[point]), 4),
                "anatomical_label": "unknown_requires_review",
            }
        )

    edge_rows: list[dict[str, Any]] = []
    centerline_rows: list[dict[str, Any]] = []
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in node_ids.values()}
    for edge_index, raw_edge in enumerate(raw_edges, 1):
        path = raw_edge["path"]
        start_id = node_ids.get(raw_edge["start"], "unknown")
        end_id = node_ids.get(raw_edge["end"], "unknown")
        if start_id == "unknown" or end_id == "unknown":
            continue
        edge_id = f"edge_{edge_index:04d}"
        adjacency[start_id].append(end_id)
        adjacency[end_id].append(start_id)
        patient_points = [voxel_to_patient(point, geometry, z_step, args.xy_stride) for point in path]
        distances = [float(distance[point]) for point in path]
        length = sum(float(np.linalg.norm(patient_points[i] - patient_points[i - 1])) for i in range(1, len(patient_points)))
        diameters = [2.0 * value for value in distances]
        for sample_index, (point, patient, radius) in enumerate(zip(path, patient_points, distances)):
            centerline_rows.append(
                {
                    "edge_id": edge_id,
                    "sample_index": sample_index,
                    "voxel_z": point[0],
                    "voxel_y": point[1],
                    "voxel_x": point[2],
                    "x_mm": round(float(patient[0]), 4),
                    "y_mm": round(float(patient[1]), 4),
                    "z_mm": round(float(patient[2]), 4),
                    "radius_mm": round(radius, 4),
                    "diameter_mm": round(2.0 * radius, 4),
                }
            )
        edge_rows.append(
            {
                "edge_id": edge_id,
                "start_node": start_id,
                "end_node": end_id,
                "sample_count": len(path),
                "length_mm": round(length, 4),
                "min_diameter_mm": round(float(min(diameters)), 4) if diameters else None,
                "mean_diameter_mm": round(float(np.mean(diameters)), 4) if diameters else None,
                "branch_label": "unknown_requires_review",
            }
        )

    root_id = None
    if node_rows:
        root_id = min(node_rows, key=lambda row: row["z_mm"])["node_id"]
        for row in node_rows:
            row["tree_role"] = "root_candidate_unverified" if row["node_id"] == root_id else row["node_type"]

    tree = {
        "version": VERSION,
        "status": TREE_STATUS,
        "medical_annotation_status": MEDICAL_STATUS,
        "patient_id": records[0].patient_id,
        "series_uid": args.series_uid,
        "root_node": root_id,
        "root_assignment": "inferior_patient_coordinate_heuristic_only",
        "nodes": node_rows,
        "edges": edge_rows,
        "warnings": [
            "The mask is high-HU candidate segmentation, not a validated carotid lumen mask.",
            "Anatomical artery/vein/bone identity is unknown and branch labels are not assigned.",
            "Radius comes from a 3D distance transform of the candidate mask, not a validated orthogonal lumen measurement.",
        ],
    }
    tree_path = out_dir / "arterial_tree_candidate.json"
    tree_path.write_text(json.dumps(tree, ensure_ascii=False, indent=2), encoding="utf-8")

    node_path = out_dir / "arterial_nodes.csv"
    edge_path = out_dir / "arterial_edges.csv"
    centerline_path = out_dir / "centerline_points.csv"
    write_csv(node_path, node_rows, list(node_rows[0].keys()) if node_rows else ["node_id"])
    write_csv(edge_path, edge_rows, list(edge_rows[0].keys()) if edge_rows else ["edge_id"])
    write_csv(
        centerline_path,
        centerline_rows,
        [
            "edge_id",
            "sample_index",
            "voxel_z",
            "voxel_y",
            "voxel_x",
            "x_mm",
            "y_mm",
            "z_mm",
            "radius_mm",
            "diameter_mm",
        ],
    )

    volume_index = {
        "status": TREE_STATUS,
        "volume_shape_zyx": list(volume.shape),
        "xy_stride": args.xy_stride,
        "z_step_mm": z_step,
        "patient_coordinate_origin_mm": [round(float(value), 6) for value in geometry["origin_patient_mm"]],
        "row_direction": [round(float(value), 6) for value in geometry["row_direction"]],
        "column_direction": [round(float(value), 6) for value in geometry["column_direction"]],
        "normal_direction": [round(float(value), 6) for value in geometry["normal_direction"]],
        "pixel_spacing_row_mm": geometry["pixel_spacing_row_mm"],
        "pixel_spacing_col_mm": geometry["pixel_spacing_col_mm"],
        "focus_position_min_mm": args.focus_position_min_mm,
        "focus_position_max_mm": args.focus_position_max_mm,
        "source_slice_count": len(records),
        "source_series_slice_count": len(all_records),
    }
    volume_index_path = out_dir / "volume_index.json"
    volume_index_path.write_text(json.dumps(volume_index, ensure_ascii=False, indent=2), encoding="utf-8")
    volume_path = out_dir / "volume_preview.npz"
    np.savez_compressed(volume_path, volume=volume)

    overlay_path = out_dir / "tree_candidate_mip_overlay.png"
    save_overlay(volume, mask, main_skeleton, overlay_path)

    checks = [
        {
            "name": "exact_series_match",
            "status": "PASS" if len(records) else "FAIL",
            "detail": f"{len(records)} ordered slices selected from SeriesInstanceUID",
        },
        {
            "name": "3d_volume_index",
            "status": "PASS" if volume.ndim == 3 and len(failed_reads) == 0 else "FAIL",
            "detail": f"shape={list(volume.shape)}, pixel_read_failures={len(failed_reads)}",
        },
        {
            "name": "candidate_mask",
            "status": "PASS" if mask.any() else "FAIL",
            "detail": f"voxels={int(mask.sum())}, components_kept={mask_stats['kept_component_count']}",
        },
        {
            "name": "skeleton_graph_constructed",
            "status": "PASS" if len(node_rows) >= 2 and len(edge_rows) >= 1 else "FAIL",
            "detail": f"main_skeleton_voxels={int(main_skeleton.sum())}, nodes={len(node_rows)}, edges={len(edge_rows)}",
        },
        {
            "name": "skeleton_graph_complexity",
            "status": "PASS" if len(node_rows) <= 500 and len(edge_rows) <= 1000 else "FAIL",
            "detail": (
                f"nodes={len(node_rows)}, edges={len(edge_rows)}; "
                "a useful carotid candidate tree should not be dominated by voxel-level micro-branches"
            ),
        },
        {
            "name": "carotid_anatomical_identity",
            "status": "NOT_EVALUABLE",
            "detail": "No expert segmentation or anatomical ground truth is available",
        },
        {
            "name": "diameter_accuracy",
            "status": "NOT_EVALUABLE",
            "detail": "No validated lumen boundary or reference diameter is available",
        },
    ]
    evaluation = {
        "version": VERSION,
        "overall_status": "partial_engineering_success_not_medically_validated",
        "checks": checks,
        "source": {
            "cab_dir": str(args.cab_dir),
            "dicom_files_seen": counters["dicom_files_seen"],
            "series_slices": len(all_records),
            "focus_slices": len(records),
            "metadata_read_failures": counters["metadata_read_failures"],
        },
        "candidate_mask_statistics": mask_stats,
        "graph_statistics": {
            "main_skeleton_label": main_label,
            "main_skeleton_voxels": int(main_skeleton.sum()),
            "node_count": len(node_rows),
            "edge_count": len(edge_rows),
            "quality_gate": {"max_nodes": 500, "max_edges": 1000},
        },
        "outputs": {
            "tree": str(tree_path),
            "nodes": str(node_path),
            "edges": str(edge_path),
            "centerline_points": str(centerline_path),
            "volume_index": str(volume_index_path),
            "volume_preview": str(volume_path),
            "overlay": str(overlay_path),
        },
        "next_required_validation": [
            "Review the 3D mask and graph against the CTA in a medical imaging viewer",
            "Replace high-HU candidate mask with a validated carotid lumen segmentation",
            "Assign anatomical labels and re-run centerline and diameter extraction",
        ],
    }
    evaluation_path = out_dir / "evaluation.json"
    evaluation_path.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tree": tree, "evaluation": evaluation}, ensure_ascii=False, indent=2))
    return evaluation


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--focus-position-min-mm", type=float, default=None)
    parser.add_argument("--focus-position-max-mm", type=float, default=None)
    parser.add_argument("--xy-stride", type=int, default=2)
    parser.add_argument("--mask-low-hu", type=float, default=180.0)
    parser.add_argument("--mask-high-hu", type=float, default=800.0)
    parser.add_argument("--min-component-voxels", type=int, default=100)
    parser.add_argument("--max-components", type=int, default=12)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.xy_stride <= 0:
        raise SystemExit("--xy-stride must be positive")
    run(args)


if __name__ == "__main__":
    main()
