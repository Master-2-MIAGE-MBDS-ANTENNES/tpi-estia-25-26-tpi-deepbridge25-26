"""Run the official VMTK image-based vessel reconstruction stages.

The input is an image produced by vmtkimagereader from the original TSA
DICOM series. Candidate tracks are used only as seed coordinates because the
official VMTK level-set workflow requires user-provided initialization seeds.
No prior candidate mask or point-cloud surface is used.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import vtk
from vmtk import vmtkcenterlines, vmtkimagefeatures, vmtkimageinitialization
from vmtk import vmtklevelsetsegmentation


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_image(path: Path) -> vtk.vtkImageData:
    reader = vtk.vtkXMLImageDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    image = vtk.vtkImageData()
    image.DeepCopy(reader.GetOutput())
    if image.GetNumberOfPoints() == 0:
        raise RuntimeError(f"empty VTI image: {path}")
    cast = vtk.vtkImageCast()
    cast.SetInputData(image)
    cast.SetOutputScalarTypeToFloat()
    cast.Update()
    output = vtk.vtkImageData()
    output.DeepCopy(cast.GetOutput())
    return output


def write_image(image: vtk.vtkImageData, path: Path) -> None:
    writer = vtk.vtkXMLImageDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(image)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write image: {path}")


def write_polydata(polydata: vtk.vtkPolyData, path: Path) -> None:
    writer = vtk.vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(polydata)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write surface: {path}")


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)


def source_to_raw_ijk(point: dict[str, Any], width: int, height: int, stride: int) -> tuple[int, int, int]:
    """Map the prior downsampled axial indices into VMTK's auto-oriented IJK."""
    i = int(round((width - 1) - stride * float(point["x_px"])))
    j = int(round((height - 1) - stride * float(point["y_px"])))
    k = int(round(float(point["series_index"])))
    return i, j, k


def choose_endpoint(points: list[dict[str, Any]], from_start: bool, window: int) -> dict[str, Any]:
    subset = points[:window] if from_start else points[-window:]
    return max(
        subset,
        key=lambda item: (float(item.get("arterial_score", 0.0)), float(item.get("mean_hu", 0.0))),
    )


def collect_tracks(
    tracks_path: Path,
    source_width: int,
    source_height: int,
    source_stride: int,
    image: vtk.vtkImageData,
    endpoint_window: int,
) -> list[dict[str, Any]]:
    tracks = []
    raw_dims = image.GetDimensions()
    for track in read_json(tracks_path).get("tracks", []):
        points = track.get("points", [])
        if len(points) < 2 or track.get("role") not in {"target", "reference"}:
            continue
        start = choose_endpoint(points, True, endpoint_window)
        end = choose_endpoint(points, False, endpoint_window)
        start_ijk = source_to_raw_ijk(start, source_width, source_height, source_stride)
        end_ijk = source_to_raw_ijk(end, source_width, source_height, source_stride)
        for point in (start_ijk, end_ijk):
            if not all(0 <= point[index] < raw_dims[index] for index in range(3)):
                raise ValueError(f"seed outside image for {track.get('id')}: {point} vs {raw_dims}")
        tracks.append(
            {
                "id": str(track.get("id", "track")),
                "role": str(track.get("role", "target")),
                "segment": str(track.get("segment", "candidate")),
                "source_ijk": list(start_ijk),
                "target_ijk": list(end_ijk),
                "source_hu": float(image.GetScalarComponentAsDouble(*start_ijk, 0)),
                "target_hu": float(image.GetScalarComponentAsDouble(*end_ijk, 0)),
            }
        )
    if not tracks:
        raise RuntimeError("no usable target/reference tracks found")
    return tracks


def extract_roi(image: vtk.vtkImageData, tracks: list[dict[str, Any]], margin: tuple[int, int, int]) -> tuple[vtk.vtkImageData, tuple[int, int, int, int, int, int]]:
    dims = image.GetDimensions()
    all_points = [tuple(track[key]) for track in tracks for key in ("source_ijk", "target_ijk")]
    lower = [min(point[index] for point in all_points) - margin[index] for index in range(3)]
    upper = [max(point[index] for point in all_points) + margin[index] for index in range(3)]
    lower = [max(0, value) for value in lower]
    upper = [min(dims[index] - 1, value) for index, value in enumerate(upper)]
    voi = tuple(value for pair in zip(lower, upper) for value in pair)
    extractor = vtk.vtkExtractVOI()
    extractor.SetInputData(image)
    extractor.SetVOI(*voi)
    extractor.Update()
    roi = vtk.vtkImageData()
    roi.DeepCopy(extractor.GetOutput())
    return roi, voi


def relative_seed(track: dict[str, Any], key: str, voi: tuple[int, int, int, int, int, int]) -> list[int]:
    offsets = (voi[0], voi[2], voi[4])
    absolute = track[key]
    return [int(absolute[index] - offsets[index]) for index in range(3)]


def build_feature_image(image: vtk.vtkImageData) -> vtk.vtkImageData:
    feature_input = vtk.vtkImageData()
    feature_input.DeepCopy(image)
    features = vmtkimagefeatures.vmtkImageFeatures()
    # Keep VMTK's feature pipeline from sharing mutable input state with the
    # colliding-front initialization stage.
    features.Image = feature_input
    features.FeatureImageType = "gradient"
    features.SigmoidRemapping = 0
    features.DerivativeSigma = 0.0
    features.FeatureDerivativeSigma = 0.0
    features.Execute()
    output = vtk.vtkImageData()
    output.DeepCopy(features.FeatureImage)
    return output


def evolve_branch(
    image: vtk.vtkImageData,
    source_ijk: list[int],
    target_ijk: list[int],
    lower_threshold: float,
    upper_threshold: float,
    iterations: int,
) -> tuple[vtk.vtkImageData, vtk.vtkImageData]:
    initialization = vmtkimageinitialization.vmtkImageInitialization()
    initialization.Image = image
    initialization.Interactive = 0
    initialization.Method = "collidingfronts"
    initialization.SourcePoints = source_ijk
    initialization.TargetPoints = target_ijk
    initialization.LowerThreshold = lower_threshold
    initialization.UpperThreshold = upper_threshold
    initialization.Execute()
    feature_image = build_feature_image(image)

    evolution = vmtklevelsetsegmentation.vmtkLevelSetSegmentation()
    evolution.Image = image
    evolution.FeatureImage = feature_image
    evolution.LevelSetsType = "geodesic"
    evolution.LevelSetsInput = initialization.InitialLevelSets
    evolution.IsoSurfaceValue = 0.0
    evolution.NumberOfIterations = iterations
    evolution.PropagationScaling = 0.0
    evolution.CurvatureScaling = 0.0
    evolution.AdvectionScaling = 1.0
    evolution.FeatureDerivativeSigma = 0.0
    evolution.LevelSetEvolution()
    output = vtk.vtkImageData()
    output.DeepCopy(evolution.LevelSetsOutput)
    return output, feature_image


def merge_level_sets(level_sets: list[vtk.vtkImageData]) -> vtk.vtkImageData:
    merged = level_sets[0]
    for current in level_sets[1:]:
        minimum = vtk.vtkImageMathematics()
        minimum.SetOperationToMin()
        minimum.SetInput1Data(merged)
        minimum.SetInput2Data(current)
        minimum.Update()
        merged = vtk.vtkImageData()
        merged.DeepCopy(minimum.GetOutput())
    return merged


def extract_surface(level_sets: vtk.vtkImageData) -> vtk.vtkPolyData:
    marching = vtk.vtkMarchingCubes()
    marching.SetInputData(level_sets)
    marching.SetValue(0, 0.0)
    marching.Update()
    surface = vtk.vtkPolyData()
    surface.DeepCopy(marching.GetOutput())
    return surface


def build_centerlines(
    surface: vtk.vtkPolyData,
    image: vtk.vtkImageData,
    tracks: list[dict[str, Any]],
    voi: tuple[int, int, int, int, int, int],
) -> tuple[vtk.vtkPolyData | None, str | None]:
    source_points: list[float] = []
    target_points: list[float] = []
    for track in tracks:
        for key, collection in (("source_ijk", source_points), ("target_ijk", target_points)):
            ijk = relative_seed(track, key, voi)
            point_id = image.ComputePointId(ijk)
            point = image.GetPoint(point_id)
            collection.extend(float(value) for value in point)
    centerlines = vmtkcenterlines.vmtkCenterlines()
    centerlines.Surface = surface
    centerlines.SeedSelectorName = "pointlist"
    centerlines.SourcePoints = source_points
    centerlines.TargetPoints = target_points
    centerlines.AppendEndPoints = 1
    centerlines.Resampling = 1
    centerlines.ResamplingStepLength = 0.8
    centerlines.CheckNonManifold = 0
    try:
        centerlines.Execute()
    except Exception as exc:  # VMTK rejects some merged surfaces by design.
        return None, str(exc)
    output = centerlines.Centerlines
    if output is None or output.GetNumberOfPoints() == 0:
        return None, "VMTK returned an empty centerline set"
    result = vtk.vtkPolyData()
    result.DeepCopy(output)
    return result, None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--tracks-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-width", type=int, default=512)
    parser.add_argument("--source-height", type=int, default=512)
    parser.add_argument("--source-stride", type=int, default=2)
    parser.add_argument("--margin-x", type=int, default=48)
    parser.add_argument("--margin-y", type=int, default=48)
    parser.add_argument("--margin-z", type=int, default=24)
    parser.add_argument("--endpoint-window", type=int, default=6)
    parser.add_argument("--lower-threshold", type=float, default=80.0)
    parser.add_argument("--upper-threshold", type=float, default=1200.0)
    parser.add_argument("--iterations", type=int, default=300)
    args = parser.parse_args()

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    image = read_image(args.image.resolve())
    tracks = collect_tracks(
        args.tracks_json.resolve(),
        args.source_width,
        args.source_height,
        args.source_stride,
        image,
        args.endpoint_window,
    )
    roi, voi = extract_roi(image, tracks, (args.margin_x, args.margin_y, args.margin_z))
    write_image(roi, output_dir / "official_cta_roi.vti")

    branch_level_sets: list[vtk.vtkImageData] = []
    branch_status: list[dict[str, Any]] = []
    feature_written = False
    for track in tracks:
        source = relative_seed(track, "source_ijk", voi)
        target = relative_seed(track, "target_ijk", voi)
        try:
            level_sets, feature_image = evolve_branch(
                roi,
                source,
                target,
                args.lower_threshold,
                args.upper_threshold,
                args.iterations,
            )
            branch_level_sets.append(level_sets)
            if not feature_written:
                write_image(feature_image, output_dir / "official_feature_image.vti")
                feature_written = True
            write_image(level_sets, output_dir / f"level_sets_{safe_name(track['id'])}.vti")
            branch_status.append({"id": track["id"], "status": "LEVEL_SET_BUILT", "source": source, "target": target})
        except Exception as exc:
            branch_status.append({"id": track["id"], "status": "FAILED", "reason": str(exc), "source": source, "target": target})

    if not branch_level_sets:
        raise RuntimeError("all official VMTK level-set branches failed")
    merged = merge_level_sets(branch_level_sets)
    write_image(merged, output_dir / "official_level_sets.vti")
    surface = extract_surface(merged)
    write_polydata(surface, output_dir / "official_surface_from_levelsets.vtp")
    centerlines, centerline_error = build_centerlines(surface, roi, tracks, voi)
    if centerlines is not None:
        write_polydata(centerlines, output_dir / "official_centerlines.vtp")

    manifest = {
        "status": "OFFICIAL_VMTK_LEVELSET_PIPELINE",
        "source_image": str(args.image.resolve()),
        "tracks_seed_source": str(args.tracks_json.resolve()),
        "toolchain": {"vmtk": "official classes", "initialization": "collidingfronts", "levelsets": "geodesic", "surface": "marching_cubes"},
        "parameters": {"lower_threshold": args.lower_threshold, "upper_threshold": args.upper_threshold, "iterations": args.iterations, "voi": list(voi)},
        "tracks": tracks,
        "branches": branch_status,
        "surface": {"points": int(surface.GetNumberOfPoints()), "cells": int(surface.GetNumberOfCells())},
        "centerlines": {"status": "BUILT" if centerlines is not None else "FAILED", "points": int(centerlines.GetNumberOfPoints()) if centerlines is not None else 0, "cells": int(centerlines.GetNumberOfCells()) if centerlines is not None else 0, "error": centerline_error},
        "artifacts": {"roi": "official_cta_roi.vti", "features": "official_feature_image.vti", "levelsets": "official_level_sets.vti", "surface": "official_surface_from_levelsets.vtp", "centerlines": "official_centerlines.vtp" if centerlines is not None else None},
    }
    (output_dir / "official_vmtk_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
