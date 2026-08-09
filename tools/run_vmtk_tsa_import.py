"""Convert the reconstructed TSA volume into VMTK-readable image files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.vtkIOXML import vtkXMLImageDataWriter


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_vti(
    volume: np.ndarray,
    spacing_zyx: tuple[float, float, float],
    origin_xyz: tuple[float, float, float],
    path: Path,
) -> None:
    if volume.ndim != 3:
        raise ValueError("volume must be a z/y/x array")
    image = vtkImageData()
    z_size, y_size, x_size = (int(value) for value in volume.shape)
    image.SetDimensions(x_size, y_size, z_size)
    image.SetSpacing(float(spacing_zyx[2]), float(spacing_zyx[1]), float(spacing_zyx[0]))
    image.SetOrigin(*origin_xyz)
    scalars = numpy_to_vtk(np.ascontiguousarray(volume).ravel(order="C"), deep=True)
    scalars.SetName("HU")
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
    parser.add_argument("--z-start", type=int, default=0)
    parser.add_argument("--z-end", type=int)
    args = parser.parse_args()

    index = _read_json(args.volume_index)
    volume = np.load(args.volume_npz, allow_pickle=False)["volume"]
    spacing = tuple(float(value) for value in index["spacing_zyx_mm"])
    origin = tuple(float(value) for value in index["patient_coordinate_origin_mm"])
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    z_start = max(0, min(volume.shape[0] - 1, int(args.z_start)))
    z_end = volume.shape[0] - 1 if args.z_end is None else max(z_start, min(volume.shape[0] - 1, int(args.z_end)))
    full_path = output_dir / "tsa_volume.vti"
    roi_path = output_dir / "tsa_neck_roi.vti"
    _write_vti(volume, spacing, origin, full_path)
    roi_origin = (origin[0], origin[1], origin[2] + z_start * spacing[0])
    _write_vti(volume[z_start : z_end + 1], spacing, roi_origin, roi_path)
    manifest = {
        "source_volume": str(args.volume_npz.resolve()),
        "source_index": str(args.volume_index.resolve()),
        "volume_shape_zyx": [int(value) for value in volume.shape],
        "spacing_zyx_mm": list(spacing),
        "patient_coordinate_origin_mm": list(origin),
        "roi_z_range": [z_start, z_end],
        "full_image": full_path.name,
        "roi_image": roi_path.name,
        "tool": "VMTK",
        "status": "IMPORTED",
    }
    (output_dir / "import_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
