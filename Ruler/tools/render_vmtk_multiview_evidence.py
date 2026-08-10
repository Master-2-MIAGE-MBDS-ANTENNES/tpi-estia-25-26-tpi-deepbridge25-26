"""Render fixed-angle evidence views for a VMTK candidate model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import vtk


VIEWS: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
    "anterior": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "posterior": ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0)),
    "left": ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "superior": ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
    "inferior": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "oblique": ((1.25, 0.75, 1.55), (0.0, 1.0, 0.0)),
}


def read_polydata(path: Path) -> vtk.vtkPolyData:
    reader = vtk.vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    output = vtk.vtkPolyData()
    output.DeepCopy(reader.GetOutput())
    if output.GetNumberOfPoints() == 0:
        raise ValueError(f"empty polydata: {path}")
    return output


def actor_for(polydata: vtk.vtkPolyData, color: tuple[float, float, float], opacity: float, line_width: float | None = None) -> vtk.vtkActor:
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(polydata)
    mapper.ScalarVisibilityOff()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*color)
    actor.GetProperty().SetOpacity(opacity)
    if line_width is None:
        actor.GetProperty().SetAmbient(0.35)
        actor.GetProperty().SetDiffuse(0.65)
    if line_width is not None:
        actor.GetProperty().SetLineWidth(line_width)
    return actor


def render_view(
    surface: vtk.vtkPolyData,
    centerlines: vtk.vtkPolyData,
    name: str,
    direction: tuple[float, float, float],
    up: tuple[float, float, float],
    output: Path,
    size: tuple[int, int],
) -> dict[str, Any]:
    bounds = list(surface.GetBounds())
    center = (
        (bounds[0] + bounds[1]) / 2.0,
        (bounds[2] + bounds[3]) / 2.0,
        (bounds[4] + bounds[5]) / 2.0,
    )
    extent = max(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4], 20.0)
    norm = max(sum(value * value for value in direction) ** 0.5, 1.0)
    camera_position = tuple(center[index] + direction[index] / norm * extent * 2.5 for index in range(3))

    renderer = vtk.vtkRenderer()
    renderer.SetBackground(0.035, 0.06, 0.075)
    renderer.AddActor(actor_for(surface, (0.10, 0.82, 0.72), 0.82))
    renderer.AddActor(actor_for(centerlines, (1.0, 0.84, 0.20), 0.98, 3.0))
    camera = renderer.GetActiveCamera()
    camera.SetPosition(*camera_position)
    camera.SetFocalPoint(*center)
    camera.SetViewUp(*up)
    renderer.ResetCameraClippingRange()

    window = vtk.vtkRenderWindow()
    window.AddRenderer(renderer)
    window.SetSize(*size)
    window.SetMultiSamples(0)
    window.SetOffScreenRendering(1)
    window.Render()
    window_to_image = vtk.vtkWindowToImageFilter()
    window_to_image.SetInput(window)
    window_to_image.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(output))
    writer.SetInputConnection(window_to_image.GetOutputPort())
    writer.Write()
    if not output.exists() or output.stat().st_size == 0:
        raise RuntimeError(f"failed to write {output}")
    return {
        "name": name,
        "file": output.name,
        "camera_direction": list(direction),
        "surface_points": int(surface.GetNumberOfPoints()),
        "centerline_points": int(centerlines.GetNumberOfPoints()),
    }


def make_contact_sheet(paths: list[Path], output: Path, columns: int = 3) -> None:
    from PIL import Image, ImageDraw

    images = [Image.open(path).convert("RGB") for path in paths]
    if not images:
        return
    width, height = images[0].size
    label_height = 32
    rows = (len(images) + columns - 1) // columns
    sheet = Image.new("RGB", (width * columns, (height + label_height) * rows), (9, 15, 19))
    draw = ImageDraw.Draw(sheet)
    for index, (path, image) in enumerate(zip(paths, images)):
        x = (index % columns) * width
        y = (index // columns) * (height + label_height)
        sheet.paste(image, (x, y + label_height))
        draw.text((x + 12, y + 8), path.stem, fill=(185, 255, 242))
    sheet.save(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface", type=Path, required=True)
    parser.add_argument("--centerlines", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--width", type=int, default=900)
    parser.add_argument("--height", type=int, default=650)
    args = parser.parse_args()

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    surface = read_polydata(args.surface.resolve())
    centerlines = read_polydata(args.centerlines.resolve())
    views = []
    paths = []
    for name, (direction, up) in VIEWS.items():
        output = output_dir / f"{name}.png"
        views.append(render_view(surface, centerlines, name, direction, up, output, (args.width, args.height)))
        paths.append(output)
    contact = output_dir / "contact_sheet.png"
    make_contact_sheet(paths, contact)
    manifest = {
        "status": "MULTIVIEW_EVIDENCE_RENDERED",
        "medical_identity_confirmed": False,
        "surface": str(args.surface.resolve()),
        "centerlines": str(args.centerlines.resolve()),
        "view_count": len(views),
        "views": views,
        "contact_sheet": contact.name,
        "interpretation": "Cross-view geometry evidence only; requires human or expert review.",
    }
    (output_dir / "multiview_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
