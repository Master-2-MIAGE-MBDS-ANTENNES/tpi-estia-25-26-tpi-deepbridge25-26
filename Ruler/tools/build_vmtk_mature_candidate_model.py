"""Build a VMTK/VTK vascular candidate surface and optional centerlines.

This is an auditable geometry stage. It uses the arterial candidate mask as
initial evidence, enhances tubular structures with VMTK vesselness, and keeps
only enhanced connected regions that overlap that evidence. It does not make
an anatomical identity claim.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage
import vtk
from vmtk import vtkvmtk
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkImageData, vtkPolyData
from vtkmodules.vtkIOXML import vtkXMLImageDataReader, vtkXMLImageDataWriter, vtkXMLPolyDataWriter


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_vti(array: np.ndarray, spacing_zyx: tuple[float, float, float], origin_xyz: tuple[float, float, float], path: Path, name: str) -> None:
    image = vtkImageData()
    z_size, y_size, x_size = (int(value) for value in array.shape)
    image.SetDimensions(x_size, y_size, z_size)
    image.SetSpacing(float(spacing_zyx[2]), float(spacing_zyx[1]), float(spacing_zyx[0]))
    image.SetOrigin(*origin_xyz)
    values = np.ascontiguousarray(array)
    scalars = numpy_to_vtk(values.ravel(order="C"), deep=True)
    scalars.SetName(name)
    image.GetPointData().SetScalars(scalars)
    writer = vtkXMLImageDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(image)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")


def raw_to_xyz(z: float, y: float, x: float, spacing_zyx: tuple[float, float, float], origin_xyz: tuple[float, float, float]) -> tuple[float, float, float]:
    spacing_z, spacing_y, spacing_x = (float(value) for value in spacing_zyx)
    origin_x, origin_y, origin_z = (float(value) for value in origin_xyz)
    return (
        origin_x + x * spacing_x,
        origin_y + y * spacing_y,
        origin_z + z * spacing_z,
    )


def extract_roi(volume: np.ndarray, mask: np.ndarray, args: argparse.Namespace) -> tuple[np.ndarray, np.ndarray, tuple[int, int, int]]:
    if volume.shape != mask.shape:
        raise ValueError(f"volume/mask shape mismatch: {volume.shape} vs {mask.shape}")
    coords = np.argwhere(mask)
    if coords.size == 0:
        raise ValueError("arterial candidate mask is empty")
    lower = coords.min(axis=0) - np.asarray([args.pad_z, args.pad_y, args.pad_x])
    upper = coords.max(axis=0) + np.asarray([args.pad_z, args.pad_y, args.pad_x]) + 1
    lower = np.maximum(lower, 0)
    upper = np.minimum(upper, np.asarray(volume.shape))
    if args.z_start is not None:
        lower[0] = max(lower[0], args.z_start)
    if args.z_end is not None:
        upper[0] = min(upper[0], args.z_end + 1)
    if np.any(upper <= lower):
        raise ValueError(f"invalid ROI bounds: {lower.tolist()} -> {upper.tolist()}")
    slices = tuple(slice(int(start), int(stop)) for start, stop in zip(lower, upper))
    return volume[slices], mask[slices], tuple(int(value) for value in lower)


def enhance_vessels(image: vtkImageData, args: argparse.Namespace) -> vtkImageData:
    cast = vtk.vtkImageCast()
    cast.SetInputData(image)
    cast.SetOutputScalarTypeToFloat()
    cast.Update()
    vesselness = vtkvmtk.vtkvmtkVesselnessMeasureImageFilter()
    vesselness.SetInputData(cast.GetOutput())
    vesselness.SetSigmaMin(float(args.sigma_min))
    vesselness.SetSigmaMax(float(args.sigma_max))
    vesselness.SetNumberOfSigmaSteps(int(args.sigma_steps))
    vesselness.SetUseScaledVesselness(1)
    vesselness.SetAlpha(0.5)
    vesselness.SetBeta(0.5)
    vesselness.SetGamma(5.0)
    vesselness.SetBrightObject(1)
    vesselness.SetSigmaStepMethodToLogarithmic()
    vesselness.Update()
    output = vtkImageData()
    output.DeepCopy(vesselness.GetOutput())
    return output


def connected_seeded_mask(vesselness: np.ndarray, raw: np.ndarray, seed_mask: np.ndarray, spacing_zyx: tuple[float, float, float], args: argparse.Namespace) -> tuple[np.ndarray, dict[str, Any]]:
    if vesselness.shape != raw.shape or raw.shape != seed_mask.shape:
        raise ValueError("enhanced image, raw image, and seed mask must have equal shapes")
    seed_distance_mm = ndimage.distance_transform_edt(~seed_mask, sampling=spacing_zyx)
    corridor = seed_distance_mm <= float(args.corridor_mm)
    vessel_mask = (vesselness >= float(args.vesselness_threshold)) & (raw >= float(args.hu_min)) & (raw <= float(args.hu_max)) & corridor
    # Close only small gaps. This preserves branch geometry while making the
    # result usable as a surface instead of a cloud of isolated voxels.
    close_structure = ndimage.generate_binary_structure(3, 1)
    vessel_mask = ndimage.binary_closing(vessel_mask, structure=close_structure, iterations=1)
    seed_contact = ndimage.binary_dilation(seed_mask, structure=ndimage.generate_binary_structure(3, 1), iterations=1)
    labels, component_count = ndimage.label(vessel_mask, structure=close_structure)
    seeded_labels = np.unique(labels[seed_contact])
    seeded_labels = seeded_labels[seeded_labels > 0]
    if seeded_labels.size == 0:
        raise RuntimeError("no vesselness component overlaps the arterial candidate seeds")
    kept = np.isin(labels, seeded_labels)
    sizes = np.bincount(labels.ravel())
    component_sizes = sorted((int(sizes[label]), int(label)) for label in seeded_labels if label < len(sizes))
    return kept.astype(bool), {
        "vesselness_threshold": float(args.vesselness_threshold),
        "hu_range": [float(args.hu_min), float(args.hu_max)],
        "corridor_mm": float(args.corridor_mm),
        "corridor_voxels": int(corridor.sum()),
        "raw_vessel_voxels": int(vessel_mask.sum()),
        "seed_voxels": int(seed_mask.sum()),
        "component_count_before_seed_filter": int(component_count),
        "seeded_component_count": int(seeded_labels.size),
        "seeded_component_sizes_voxels": [size for size, _ in sorted(component_sizes, reverse=True)[:30]],
        "kept_voxels": int(kept.sum()),
    }


def build_surface(mask: np.ndarray, spacing_zyx: tuple[float, float, float], origin_xyz: tuple[float, float, float], path: Path) -> vtkPolyData:
    image = vtkImageData()
    z_size, y_size, x_size = (int(value) for value in mask.shape)
    image.SetDimensions(x_size, y_size, z_size)
    image.SetSpacing(float(spacing_zyx[2]), float(spacing_zyx[1]), float(spacing_zyx[0]))
    image.SetOrigin(*origin_xyz)
    scalars = numpy_to_vtk(np.ascontiguousarray(mask, dtype=np.uint8).ravel(order="C"), deep=True)
    scalars.SetName("VesselMask")
    image.GetPointData().SetScalars(scalars)
    extractor = vtk.vtkFlyingEdges3D()
    extractor.SetInputData(image)
    extractor.SetValue(0, 0.5)
    extractor.Update()
    smoother = vtk.vtkWindowedSincPolyDataFilter()
    smoother.SetInputConnection(extractor.GetOutputPort())
    smoother.SetNumberOfIterations(12)
    smoother.SetPassBand(0.08)
    smoother.BoundarySmoothingOff()
    smoother.FeatureEdgeSmoothingOff()
    smoother.NonManifoldSmoothingOn()
    smoother.NormalizeCoordinatesOn()
    smoother.Update()
    clean = vtk.vtkCleanPolyData()
    clean.SetInputConnection(smoother.GetOutputPort())
    clean.Update()
    surface = vtkPolyData()
    surface.DeepCopy(clean.GetOutput())
    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(surface)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")
    return surface


def decimate_surface(surface: vtkPolyData, target_reduction: float, path: Path) -> vtkPolyData:
    decimator = vtk.vtkQuadricDecimation()
    decimator.SetInputData(surface)
    decimator.SetTargetReduction(float(max(0.0, min(0.95, target_reduction))))
    if hasattr(decimator, "VolumePreservationOn"):
        decimator.VolumePreservationOn()
    decimator.Update()
    clean = vtk.vtkCleanPolyData()
    clean.SetInputConnection(decimator.GetOutputPort())
    clean.Update()
    reduced = vtkPolyData()
    reduced.DeepCopy(clean.GetOutput())
    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(reduced)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")
    return reduced


def write_polydata(polydata: vtkPolyData, path: Path) -> vtkPolyData:
    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(polydata)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")
    return polydata


def load_surface(path: Path) -> vtkPolyData:
    reader = vtk.vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    surface = vtkPolyData()
    surface.DeepCopy(reader.GetOutput())
    return surface


def try_centerlines(surface: vtkPolyData, tracks_path: Path, spacing_zyx: tuple[float, float, float], origin_xyz: tuple[float, float, float], output_path: Path) -> dict[str, Any]:
    """Run VMTK centerline extraction with endpoint evidence when possible."""
    from vmtk import vmtkcenterlines

    tracks = read_json(tracks_path).get("tracks", [])
    target_tracks = [track for track in tracks if track.get("role") == "target" and track.get("points")]
    if not target_tracks:
        return {"status": "NOT_RUN", "reason": "no target tracks available"}
    source_points: list[float] = []
    target_points: list[float] = []
    for track in target_tracks:
        points = track["points"]
        source = points[0]
        target = points[-1]
        source_points.extend(raw_to_xyz(float(source["series_index"]), float(source["y_px"]), float(source["x_px"]), spacing_zyx, origin_xyz))
        target_points.extend(raw_to_xyz(float(target["series_index"]), float(target["y_px"]), float(target["x_px"]), spacing_zyx, origin_xyz))
    script = vmtkcenterlines.vmtkCenterlines()
    script.Surface = surface
    script.SeedSelectorName = "pointlist"
    script.SourcePoints = source_points
    script.TargetPoints = target_points
    script.AppendEndPoints = 1
    script.Resampling = 1
    script.ResamplingStepLength = 0.8
    script.CheckNonManifold = 0
    try:
        script.Execute()
    except Exception as exc:  # VMTK may reject a non-manifold candidate surface.
        return {"status": "FAILED", "reason": str(exc), "source_count": len(source_points) // 3, "target_count": len(target_points) // 3}
    centerlines = script.Centerlines
    if centerlines is None or centerlines.GetNumberOfPoints() == 0:
        return {"status": "FAILED", "reason": "VMTK returned an empty centerline set"}
    writer = vtkXMLPolyDataWriter()
    writer.SetFileName(str(output_path))
    writer.SetInputData(centerlines)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {output_path}")
    return {
        "status": "VMTK_CENTERLINES_BUILT",
        "point_count": int(centerlines.GetNumberOfPoints()),
        "cell_count": int(centerlines.GetNumberOfCells()),
        "source_count": len(source_points) // 3,
        "target_count": len(target_points) // 3,
    }


def polydata_json(polydata: vtkPolyData, include_triangles: bool) -> dict[str, Any]:
    points = polydata.GetPoints()
    point_values = [] if points is None else [round(float(value), 5) for index in range(points.GetNumberOfPoints()) for value in points.GetPoint(index)]
    cells: list[int] = []
    lines: list[list[int]] = []
    for cell_index in range(polydata.GetNumberOfCells()):
        cell = polydata.GetCell(cell_index)
        ids = [int(cell.GetPointId(index)) for index in range(cell.GetNumberOfPoints())]
        if include_triangles and len(ids) == 3:
            cells.extend(ids)
        elif not include_triangles and len(ids) >= 2:
            lines.append(ids)
    return {"points": point_values, "triangles": cells, "lines": lines}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--volume-npz", type=Path, required=True)
    parser.add_argument("--volume-index", type=Path, required=True)
    parser.add_argument("--arterial-mask", type=Path, required=True)
    parser.add_argument("--network-json", type=Path)
    parser.add_argument("--seed-source", choices=("network", "tracks", "arterial-mask"), default="network")
    parser.add_argument("--tracks-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--z-start", type=int)
    parser.add_argument("--z-end", type=int)
    parser.add_argument("--pad-z", type=int, default=24)
    parser.add_argument("--pad-y", type=int, default=24)
    parser.add_argument("--pad-x", type=int, default=24)
    parser.add_argument("--hu-min", type=float, default=180.0)
    parser.add_argument("--hu-max", type=float, default=1200.0)
    parser.add_argument("--vesselness-threshold", type=float, default=12.0)
    parser.add_argument("--corridor-mm", type=float, default=6.0)
    parser.add_argument("--surface-reduction", type=float, default=0.45)
    parser.add_argument("--sigma-min", type=float, default=1.0)
    parser.add_argument("--sigma-max", type=float, default=4.0)
    parser.add_argument("--sigma-steps", type=int, default=4)
    args = parser.parse_args()

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    volume = np.load(args.volume_npz, allow_pickle=False)["volume"]
    arterial_mask = np.load(args.arterial_mask, allow_pickle=False)["mask"].astype(bool)
    index = read_json(args.volume_index)
    spacing_zyx = tuple(float(value) for value in index["spacing_zyx_mm"])
    origin_xyz = tuple(float(value) for value in index["patient_coordinate_origin_mm"])
    raw, seed_mask, crop_offset = extract_roi(volume, arterial_mask, args)
    if args.seed_source == "tracks":
        track_data = read_json(args.tracks_json)
        seed_mask = np.zeros(raw.shape, dtype=bool)
        for track in track_data.get("tracks", []):
            if track.get("role") not in {"target", "reference"}:
                continue
            for point in track.get("points", []):
                z = int(round(float(point["series_index"]))) - crop_offset[0]
                y = int(round(float(point["y_px"]))) - crop_offset[1]
                x = int(round(float(point["x_px"]))) - crop_offset[2]
                if 0 <= z < raw.shape[0] and 0 <= y < raw.shape[1] and 0 <= x < raw.shape[2]:
                    seed_mask[z, y, x] = True
    elif args.seed_source == "network" and args.network_json and args.network_json.exists():
        network = read_json(args.network_json)
        seed_mask = np.zeros(raw.shape, dtype=bool)
        for node in network.get("nodes", []):
            z = int(round(float(node["series_index"]))) - crop_offset[0]
            y = int(round(float(node["y_px"]))) - crop_offset[1]
            x = int(round(float(node["x_px"]))) - crop_offset[2]
            if 0 <= z < raw.shape[0] and 0 <= y < raw.shape[1] and 0 <= x < raw.shape[2]:
                seed_mask[z, y, x] = True
    roi_origin = raw_to_xyz(float(crop_offset[0]), float(crop_offset[1]), float(crop_offset[2]), spacing_zyx, origin_xyz)

    raw_vti = output_dir / "vmtk_cta_roi.vti"
    write_vti(raw.astype(np.float32), spacing_zyx, roi_origin, raw_vti, "HU")
    image_reader = vtkXMLImageDataReader()
    image_reader.SetFileName(str(raw_vti))
    image_reader.Update()
    enhanced_image = enhance_vessels(image_reader.GetOutput(), args)
    enhanced_values = vtk_to_numpy(enhanced_image.GetPointData().GetScalars()).reshape(raw.shape)
    enhanced_vti = output_dir / "vmtk_vesselness_roi.vti"
    write_vti(enhanced_values.astype(np.float32), spacing_zyx, roi_origin, enhanced_vti, "Vesselness")

    mask, mask_stats = connected_seeded_mask(enhanced_values, raw, seed_mask, spacing_zyx, args)
    mask_vti = output_dir / "vmtk_vessel_mask.vti"
    write_vti(mask.astype(np.uint8), spacing_zyx, roi_origin, mask_vti, "VesselMask")
    surface_path = output_dir / "vmtk_vessel_surface.vtp"
    surface = build_surface(mask, spacing_zyx, roi_origin, surface_path)
    reduced_surface_path = output_dir / "vmtk_surface_for_centerlines.vtp"
    reduced_surface = decimate_surface(surface, args.surface_reduction, reduced_surface_path)
    centerline_path = output_dir / "vmtk_centerlines.vtp"
    centerline_stats = try_centerlines(reduced_surface, args.tracks_json, spacing_zyx, origin_xyz, centerline_path)
    render_surface_path = output_dir / "vmtk_vessel_surface_render.vtp"
    # Keep the full mesh for visual review; only the centerline input is reduced.
    render_surface = write_polydata(surface, render_surface_path)
    mature_json = {
        "surface": polydata_json(render_surface, include_triangles=True),
        "centerlines": polydata_json(load_surface(centerline_path), include_triangles=False) if centerline_path.exists() else {"points": [], "triangles": [], "lines": []},
    }
    (output_dir / "mature_model.json").write_text(json.dumps(mature_json, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    manifest = {
        "status": "CANDIDATE_GEOMETRY_ONLY",
        "medical_identity_confirmed": False,
        "toolchain": {"vmtk": "1.5.0", "vtk": "9.6.2", "vesselness": "Frangi", "surface": "vtkFlyingEdges3D + vtkWindowedSincPolyDataFilter"},
        "source_volume": str(args.volume_npz.resolve()),
        "source_arterial_mask": str(args.arterial_mask.resolve()),
        "seed_source": args.seed_source,
        "tracks_evidence": str(args.tracks_json.resolve()),
        "roi_offset_zyx": list(crop_offset),
        "roi_shape_zyx": list(raw.shape),
        "spacing_zyx_mm": list(spacing_zyx),
        "origin_xyz_mm": list(roi_origin),
        "parameters": {"hu_min": args.hu_min, "hu_max": args.hu_max, "vesselness_threshold": args.vesselness_threshold, "sigma_min": args.sigma_min, "sigma_max": args.sigma_max, "sigma_steps": args.sigma_steps},
        "mask": mask_stats,
        "surface": {"points": int(surface.GetNumberOfPoints()), "cells": int(surface.GetNumberOfCells()), "render_points": int(render_surface.GetNumberOfPoints()), "render_cells": int(render_surface.GetNumberOfCells()), "file": surface_path.name, "render_file": render_surface_path.name},
        "centerlines": {**centerline_stats, "file": centerline_path.name if centerline_path.exists() else None},
        "artifacts": {"raw_roi": raw_vti.name, "vesselness_roi": enhanced_vti.name, "mask": mask_vti.name, "surface": surface_path.name, "render_surface": render_surface_path.name, "centerline_input": reduced_surface_path.name, "centerlines": centerline_path.name if centerline_path.exists() else None, "model_json": "mature_model.json"},
    }
    (output_dir / "mature_model_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
