"""Convert a VMTK binary vessel mask into an auditable centerline candidate."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkIntArray, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkLine, vtkPolyData
from vtkmodules.vtkIOXML import vtkXMLImageDataReader, vtkXMLPolyDataWriter


MEASUREMENT_DIR = Path(__file__).resolve().parents[1] / "rules" / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_DIR))

from lumen_centerline_v3 import extract_centerline  # noqa: E402


def _read_mask(path: Path) -> tuple[np.ndarray, tuple[float, float, float], tuple[float, float, float]]:
    reader = vtkXMLImageDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    image = reader.GetOutput()
    if image is None or image.GetNumberOfPoints() == 0:
        raise ValueError(f"empty VTI image: {path}")
    dimensions = image.GetDimensions()
    values = vtk_to_numpy(image.GetPointData().GetScalars())
    mask = values.reshape((dimensions[2], dimensions[1], dimensions[0])) > 0
    spacing_xyz = tuple(float(value) for value in image.GetSpacing())
    origin_xyz = tuple(float(value) for value in image.GetOrigin())
    return mask, (spacing_xyz[2], spacing_xyz[1], spacing_xyz[0]), origin_xyz


def _crop_mask(mask: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int]]:
    coordinates = np.argwhere(mask)
    if coordinates.size == 0:
        return mask, (0, 0, 0)
    lower = np.maximum(coordinates.min(axis=0) - 1, 0)
    upper = np.minimum(coordinates.max(axis=0) + 2, np.asarray(mask.shape))
    slices = tuple(slice(int(start), int(stop)) for start, stop in zip(lower, upper))
    return mask[slices], tuple(int(value) for value in lower)


def _write_centerline_vtp(
    result: object,
    radius: np.ndarray,
    spacing_zyx: tuple[float, float, float],
    origin_xyz: tuple[float, float, float],
    crop_offset_zyx: tuple[int, int, int],
    path: Path,
) -> None:
    points = vtkPoints()
    point_components = vtkIntArray()
    point_components.SetName("ComponentId")
    point_degrees = vtkIntArray()
    point_degrees.SetName("Degree")
    point_radius = vtkDoubleArray()
    point_radius.SetName("RadiusMm")
    point_diameter = vtkDoubleArray()
    point_diameter.SetName("DiameterMm")

    crop_offset = np.asarray(crop_offset_zyx, dtype=np.float64)
    spacing = np.asarray(spacing_zyx, dtype=np.float64)
    origin = np.asarray(origin_xyz, dtype=np.float64)
    for item in result.points:
        voxel_zyx = np.asarray(item["voxel_zyx"], dtype=np.float64) + crop_offset
        physical_zyx = voxel_zyx * spacing
        physical_xyz = origin + physical_zyx[::-1]
        points.InsertNextPoint(*physical_xyz.tolist())
        point_components.InsertNextValue(int(item["component_id"]))
        point_degrees.InsertNextValue(int(item["degree"]))
        point_radius.InsertNextValue(float(radius[int(item["point_id"])]))
        point_diameter.InsertNextValue(float(radius[int(item["point_id"])] * 2.0))

    lines = vtkPolyData()
    lines.SetPoints(points)
    line_cells = lines.GetLines()
    for edge in result.edges:
        line = vtkLine()
        line.GetPointIds().SetId(0, int(edge["start"]))
        line.GetPointIds().SetId(1, int(edge["end"]))
        line_cells.InsertNextCell(line)
    lines.GetPointData().AddArray(point_components)
    lines.GetPointData().AddArray(point_degrees)
    lines.GetPointData().AddArray(point_radius)
    lines.GetPointData().AddArray(point_diameter)

    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(lines)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mask-vti", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    mask, spacing_zyx, origin_xyz = _read_mask(args.mask_vti)
    cropped_mask, crop_offset = _crop_mask(mask)
    if not cropped_mask.any():
        raise ValueError("VMTK mask contains no positive voxels")

    result = extract_centerline(cropped_mask, spacing_zyx)
    distance = distance_transform_edt(cropped_mask, sampling=spacing_zyx)
    radii = np.asarray(
        [float(distance[tuple(int(value) for value in item["voxel_zyx"])]) for item in result.points],
        dtype=np.float64,
    )

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    points_csv = output_dir / "vmtk_candidate_centerline_points.csv"
    with points_csv.open("w", encoding="utf-8", newline="") as handle:
        fieldnames = [
            "point_id",
            "component_id",
            "degree",
            "z_voxel",
            "y_voxel",
            "x_voxel",
            "x_mm",
            "y_mm",
            "z_mm",
            "radius_mm_proxy",
            "diameter_mm_proxy",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        crop = np.asarray(crop_offset, dtype=np.float64)
        spacing = np.asarray(spacing_zyx, dtype=np.float64)
        origin = np.asarray(origin_xyz, dtype=np.float64)
        for item, item_radius in zip(result.points, radii):
            voxel = np.asarray(item["voxel_zyx"], dtype=np.float64) + crop
            physical = origin + (voxel * spacing)[::-1]
            writer.writerow(
                {
                    "point_id": item["point_id"],
                    "component_id": item["component_id"],
                    "degree": item["degree"],
                    "z_voxel": round(float(voxel[0]), 3),
                    "y_voxel": round(float(voxel[1]), 3),
                    "x_voxel": round(float(voxel[2]), 3),
                    "x_mm": round(float(physical[0]), 6),
                    "y_mm": round(float(physical[1]), 6),
                    "z_mm": round(float(physical[2]), 6),
                    "radius_mm_proxy": round(float(item_radius), 6),
                    "diameter_mm_proxy": round(float(item_radius * 2.0), 6),
                }
            )

    vtp_path = output_dir / "vmtk_candidate_centerline.vtp"
    _write_centerline_vtp(result, radii, spacing_zyx, origin_xyz, crop_offset, vtp_path)
    manifest = {
        "source_mask": str(args.mask_vti.resolve()),
        "output_centerline": vtp_path.name,
        "output_points": points_csv.name,
        "spacing_zyx_mm": list(spacing_zyx),
        "origin_xyz_mm": list(origin_xyz),
        "mask_shape_zyx": [int(value) for value in mask.shape],
        "cropped_shape_zyx": [int(value) for value in cropped_mask.shape],
        "crop_offset_zyx": list(crop_offset),
        "positive_voxels": int(mask.sum()),
        "centerline_points": len(result.points),
        "centerline_edges": len(result.edges),
        "component_count": int(result.component_count),
        "radius_range_mm_proxy": [float(radii.min()), float(radii.max())] if radii.size else [],
        "status": "CANDIDATE_REVIEW_ONLY" if result.points else "NOT_EVALUABLE",
        "medical_identity_confirmed": False,
    }
    (output_dir / "vmtk_candidate_centerline_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
