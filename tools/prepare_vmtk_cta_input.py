"""Prepare a contrast-enhanced CT window for VMTK vessel enhancement."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.vtkIOXML import vtkXMLImageDataWriter


def _write_vti(
    volume: np.ndarray,
    spacing_zyx: tuple[float, float, float],
    origin_xyz: tuple[float, float, float],
    path: Path,
) -> None:
    z_size, y_size, x_size = (int(value) for value in volume.shape)
    image = vtkImageData()
    image.SetDimensions(x_size, y_size, z_size)
    image.SetSpacing(float(spacing_zyx[2]), float(spacing_zyx[1]), float(spacing_zyx[0]))
    image.SetOrigin(*origin_xyz)
    scalars = numpy_to_vtk(np.ascontiguousarray(volume, dtype=np.float32).ravel(order="C"), deep=True)
    scalars.SetName("CTAWindowHU")
    image.GetPointData().SetScalars(scalars)
    writer = vtkXMLImageDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(image)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    if writer.Write() != 1:
        raise RuntimeError(f"failed to write {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--volume-npz", type=Path, required=True)
    parser.add_argument("--volume-index", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--z-start", type=int, required=True)
    parser.add_argument("--z-end", type=int, required=True)
    parser.add_argument("--hu-min", type=float, default=80.0)
    parser.add_argument("--hu-max", type=float, default=900.0)
    args = parser.parse_args()
    if args.hu_min >= args.hu_max:
        raise ValueError("hu-min must be lower than hu-max")

    volume = np.load(args.volume_npz, allow_pickle=False)["volume"]
    index = json.loads(args.volume_index.read_text(encoding="utf-8"))
    spacing = tuple(float(value) for value in index["spacing_zyx_mm"])
    origin = tuple(float(value) for value in index["patient_coordinate_origin_mm"])
    z_start = max(0, min(volume.shape[0] - 1, int(args.z_start)))
    z_end = max(z_start, min(volume.shape[0] - 1, int(args.z_end)))
    roi = volume[z_start : z_end + 1].astype(np.float32, copy=False)

    # Keep the contrast range and suppress air, soft-tissue background, and bone.
    windowed = np.where((roi >= args.hu_min) & (roi <= args.hu_max), roi, 0.0).astype(np.float32)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_name = f"tsa_neck_cta_window_{int(args.hu_min)}_{int(args.hu_max)}.vti"
    output_path = output_dir / output_name
    roi_origin = (origin[0], origin[1], origin[2] + z_start * spacing[0])
    _write_vti(windowed, spacing, roi_origin, output_path)
    manifest = {
        "source_volume": str(args.volume_npz.resolve()),
        "source_index": str(args.volume_index.resolve()),
        "roi_z_range": [z_start, z_end],
        "shape_zyx": [int(value) for value in windowed.shape],
        "spacing_zyx_mm": list(spacing),
        "origin_xyz_mm": list(roi_origin),
        "hu_window": [float(args.hu_min), float(args.hu_max)],
        "kept_voxels": int(np.count_nonzero(windowed)),
        "total_voxels": int(windowed.size),
        "output": output_path.name,
        "status": "PREPARED_FOR_VMTK_VESSEL_ENHANCEMENT",
    }
    (output_dir / "cta_window_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
