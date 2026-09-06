"""Build a compact CT HU-layer asset for the local HTML viewer.

The asset is an observation aid only. It does not identify vessels, approve a
candidate, or calculate a medical stenosis percentage.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage
from skimage.measure import marching_cubes


LAYER_SPECS = (
    ("skin", "Peau / contour externe", -500.0, "#e6b3a3", 0.20, "outer contour proxy"),
    ("soft_tissue", "Tissus mous", 80.0, "#d6b6a2", 0.25, "soft-tissue threshold proxy"),
    ("bone", "Os", 300.0, "#f1d27a", 0.58, "bone-density threshold proxy"),
)

# Keep a denser browser point cloud than the previous delivery.  The
# resulting asset targets roughly 1.5x the previous visible particle count.
BROWSER_MESH_REDUCTION = 0.60


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_dicom_series(series_dir: Path) -> tuple[np.ndarray, dict]:
    """Read one complete DICOM series while preserving physical geometry."""
    files = sorted(series_dir.glob("*.dcm"), key=lambda path: int(path.stem.split(".")[-1]))
    if not files:
        raise ValueError(f"No DICOM slices found in {series_dir}")
    reader = sitk.ImageSeriesReader()
    reader.SetFileNames([str(path) for path in files])
    image = reader.Execute()
    volume = sitk.GetArrayFromImage(image)
    spacing_xyz = np.asarray(image.GetSpacing(), dtype=float)
    return volume, {
        "spacing_zyx_mm": [spacing_xyz[2], spacing_xyz[1], spacing_xyz[0]],
        "patient_coordinate_origin_mm": list(image.GetOrigin()),
        "source_slice_count": len(files),
    }


def head_neck_bounds(volume: np.ndarray, index: dict, skull_path: Path, margin_mm: float) -> tuple[np.ndarray, np.ndarray]:
    skull_image = sitk.ReadImage(str(skull_path))
    skull = sitk.GetArrayFromImage(skull_image) > 0
    coords = np.argwhere(skull)
    if not coords.size:
        raise ValueError("The skull mask is empty")
    z0, y0, x0 = coords.min(axis=0)
    z1, y1, x1 = coords.max(axis=0)
    corners = []
    for x in (int(x0), int(x1)):
        for y in (int(y0), int(y1)):
            for z in (int(z0), int(z1)):
                corners.append(skull_image.TransformIndexToPhysicalPoint((x, y, z)))
    physical_min = np.min(np.asarray(corners, dtype=float), axis=0)
    physical_max = np.max(np.asarray(corners, dtype=float), axis=0)
    origin_xyz = np.asarray(index["patient_coordinate_origin_mm"], dtype=float)
    spacing_zyx = np.asarray(index["spacing_zyx_mm"], dtype=float)
    spacing_xyz = np.asarray((spacing_zyx[2], spacing_zyx[1], spacing_zyx[0]))
    lower_xyz = np.floor((physical_min - origin_xyz) / spacing_xyz).astype(int)
    upper_xyz = np.ceil((physical_max - origin_xyz) / spacing_xyz).astype(int) + 1
    margin_zyx = np.ceil(margin_mm / spacing_zyx).astype(int)
    lower = np.asarray((lower_xyz[2], lower_xyz[1], lower_xyz[0])) - margin_zyx
    upper = np.asarray((upper_xyz[2], upper_xyz[1], upper_xyz[0])) + margin_zyx
    lower = np.maximum(lower, 0)
    upper = np.minimum(upper, np.asarray(volume.shape))
    if np.any(lower >= upper):
        raise ValueError(f"Invalid head/neck bounds: {lower} -> {upper}")
    return lower, upper


def keep_components(mask: np.ndarray, mode: str) -> np.ndarray:
    labels, count = ndimage.label(mask)
    if count == 0:
        return mask
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    if mode in {"skin", "soft_tissue"}:
        return labels == int(sizes.argmax())
    minimum = max(64, int(mask.size * 0.00001))
    keep = np.flatnonzero(sizes >= minimum)
    return np.isin(labels, keep)


def decimate_mesh(vertices: np.ndarray, faces: np.ndarray, reduction: float) -> tuple[np.ndarray, np.ndarray]:
    """Use a deterministic vertex-grid quantization to keep the browser asset small."""
    if reduction <= 0 or len(vertices) < 2:
        return vertices, faces
    target_vertices = max(18000, int(len(vertices) * (1.0 - reduction)))
    if len(vertices) <= target_vertices:
        return vertices, faces
    extent = np.ptp(vertices, axis=0)
    cell = max(float(np.max(extent)) / max(target_vertices ** (1.0 / 3.0), 1.0), 0.35)
    keys = np.floor(vertices / cell).astype(np.int64)
    _, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    sums = np.zeros((len(counts), 3), dtype=np.float64)
    np.add.at(sums, inverse, vertices)
    reduced_vertices = (sums / counts[:, None]).astype(np.float32)
    reduced_faces = inverse[faces]
    valid = (
        (reduced_faces[:, 0] != reduced_faces[:, 1])
        & (reduced_faces[:, 1] != reduced_faces[:, 2])
        & (reduced_faces[:, 0] != reduced_faces[:, 2])
    )
    reduced_faces = reduced_faces[valid]
    if len(reduced_faces):
        reduced_faces = np.unique(np.sort(reduced_faces, axis=1), axis=0)
    return reduced_vertices, reduced_faces.astype(np.int32)


def build_layer(
    volume: np.ndarray,
    lower: np.ndarray,
    spacing: np.ndarray,
    origin_xyz: np.ndarray,
    center_xyz: np.ndarray,
    spec: tuple,
    sample_step: int,
) -> dict:
    layer_id, name, threshold, color, opacity, method = spec
    crop = volume[lower[0]:, lower[1]:, lower[2]:]
    # A coarse native-voxel sample keeps the standalone browser asset responsive.
    sampled = crop[::sample_step, ::sample_step, ::sample_step]
    sampled_spacing = spacing * float(sample_step)
    mask = keep_components(sampled >= threshold, layer_id)
    if int(mask.sum()) < 64:
        raise ValueError(f"HU layer is empty: {layer_id}")
    vertices, faces, _, _ = marching_cubes(mask.astype(np.float32), 0.5, spacing=sampled_spacing)
    vertices[:, 0] += lower[0] * spacing[0]
    vertices[:, 1] += lower[1] * spacing[1]
    vertices[:, 2] += lower[2] * spacing[2]
    patient_xyz = np.column_stack((
        origin_xyz[0] + vertices[:, 2],
        origin_xyz[1] + vertices[:, 1],
        origin_xyz[2] + vertices[:, 0],
    ))
    viewer_vertices = np.column_stack((
        patient_xyz[:, 0] - center_xyz[0],
        patient_xyz[:, 2] - center_xyz[2],
        -(patient_xyz[:, 1] - center_xyz[1]),
    ))
    viewer_vertices, faces = decimate_mesh(viewer_vertices, faces, BROWSER_MESH_REDUCTION)
    return {
        "id": layer_id,
        "displayName": name,
        "thresholdHu": threshold,
        "color": color,
        "opacity": opacity,
        "method": method,
        "candidateOnly": True,
        "points": np.round(viewer_vertices, 3).astype(float).ravel().tolist(),
        "triangles": faces.astype(int).ravel().tolist(),
        "pointCount": int(len(viewer_vertices)),
        "triangleCount": int(len(faces)),
    }


def write_asset(args: argparse.Namespace) -> None:
    if args.dicom_dir:
        volume, volume_index = read_dicom_series(args.dicom_dir)
    else:
        if not args.volume_npz or not args.volume_index:
            raise ValueError("--volume-npz and --volume-index are required without --dicom-dir")
        volume_index = read_json(args.volume_index)
        volume = np.load(args.volume_npz, allow_pickle=False)["volume"]
    source_slice_count = int(volume_index.get("source_slice_count", volume.shape[0]))
    spacing = np.asarray(volume_index["spacing_zyx_mm"], dtype=float)
    origin_xyz = np.asarray(volume_index["patient_coordinate_origin_mm"], dtype=float)
    shape = np.asarray(volume.shape, dtype=float)
    center_xyz = np.asarray((
        origin_xyz[0] + (shape[2] - 1) * spacing[2] / 2.0,
        origin_xyz[1] + (shape[1] - 1) * spacing[1] / 2.0,
        origin_xyz[2] + (shape[0] - 1) * spacing[0] / 2.0,
    ))
    if args.full_volume or args.dicom_dir:
        lower = np.zeros(3, dtype=int)
        upper = np.asarray(volume.shape, dtype=int)
    else:
        if not args.skull_mask:
            raise ValueError("--skull-mask is required for head/neck mode")
        lower, upper = head_neck_bounds(volume, volume_index, args.skull_mask, args.margin_mm)
    clipped = volume[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]]
    layers = []
    for spec in LAYER_SPECS:
        layers.append(build_layer(clipped, np.zeros(3, dtype=int), spacing, origin_xyz + np.asarray((lower[2] * spacing[2], lower[1] * spacing[1], lower[0] * spacing[0])), center_xyz, spec, args.sample_step))
    payload = {
        "schemaVersion": "ruler-ct-hu-layers-v2",
        "caseId": args.case_id,
        "scope": "complete_ct_observation_only",
        "source": "complete native CT series without superior or inferior cropping",
        "roiBoundsZyx": [lower.tolist(), upper.tolist()],
        "spacingZyxMm": spacing.tolist(),
        "sourceSliceCount": source_slice_count,
        "thresholdPolicy": "HU threshold proxies are for visual exploration; they are not anatomical labels.",
        "layers": layers,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    args.output.write_text("window.__RULER_HEAD_HU_LAYERS__ = " + serialized + ";\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "roiBoundsZyx": payload["roiBoundsZyx"], "layers": [{"id": item["id"], "points": item["pointCount"], "triangles": item["triangleCount"]} for item in layers]}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--volume-npz", type=Path)
    parser.add_argument("--volume-index", type=Path)
    parser.add_argument("--skull-mask", type=Path)
    parser.add_argument("--dicom-dir", type=Path, help="Complete DICOM series directory")
    parser.add_argument("--full-volume", action="store_true", help="Keep the complete volume instead of the skull ROI")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--margin-mm", type=float, default=40.0)
    parser.add_argument("--sample-step", type=int, default=3)
    arguments = parser.parse_args()
    if arguments.sample_step < 1:
        parser.error("--sample-step must be >= 1")
    write_asset(arguments)


if __name__ == "__main__":
    main()
