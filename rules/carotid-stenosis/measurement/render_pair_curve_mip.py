"""Render 3D projection overlays for a candidate pair curve."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from carotid_geometry_prototype import read_hu, read_series_records, window_image


def read_curve(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def draw_projection(
    projection: np.ndarray,
    rows: list[dict[str, str]],
    axis: str,
    title: str,
    output_size: tuple[int, int],
) -> Image.Image:
    image = Image.fromarray(projection, mode="L").convert("RGB")
    image = image.resize(output_size, Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(image)
    z_count = max(1, len(rows))
    points_by_side: dict[str, list[tuple[float, float]]] = {}
    for side, color in (("image_left", "red"), ("image_right", "cyan")):
        points: list[tuple[float, float]] = []
        for row in rows:
            z = int(row["slice_index"]) / max(1, z_count - 1)
            coordinate = float(row[f"{side}_{axis}_original_px"]) / 512.0
            points.append((coordinate * output_size[0], z * output_size[1]))
        points_by_side[side] = points
        if len(points) > 1:
            draw.line(points, fill=color, width=2)
        for x, y in points[:: max(1, len(points) // 20)]:
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), outline=color, width=2)
    draw.rectangle((0, 0, output_size[0], 30), fill="black")
    draw.text((8, 8), title, fill="white")
    return image


def run(args: argparse.Namespace) -> None:
    all_records, _ = read_series_records(args.cab_dir, args.series_uid)
    records = [
        record
        for record in all_records
        if args.focus_position_min_mm <= record.position_mm <= args.focus_position_max_mm
    ]
    if not records:
        raise SystemExit("No ordered slices found in the focus window")
    images = []
    for index, record in enumerate(records):
        hu = read_hu(Path(record.path))
        images.append(window_image(hu)[:: args.xy_stride, :: args.xy_stride])
        if index % 100 == 0 or index == len(records) - 1:
            print(f"loaded {index + 1}/{len(records)} slices", flush=True)
    volume = np.stack(images, axis=0)
    rows = read_curve(args.curve_csv)
    width, height = args.panel_width, args.panel_height
    coronal = draw_projection(
        volume.max(axis=1),
        rows,
        "x",
        "coronal MIP: x-z, image-left red / image-right cyan",
        (width, height),
    )
    sagittal = draw_projection(
        volume.max(axis=2),
        rows,
        "y",
        "sagittal MIP: y-z, image-left red / image-right cyan",
        (width, height),
    )
    canvas = Image.new("RGB", (width * 2, height), "black")
    canvas.paste(coronal, (0, 0))
    canvas.paste(sagittal, (width, 0))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(args.output)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cab-dir", type=Path, required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--curve-csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--focus-position-min-mm", type=float, required=True)
    parser.add_argument("--focus-position-max-mm", type=float, required=True)
    parser.add_argument("--xy-stride", type=int, default=2)
    parser.add_argument("--panel-width", type=int, default=640)
    parser.add_argument("--panel-height", type=int, default=800)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.xy_stride <= 0:
        raise SystemExit("--xy-stride must be positive")
    run(args)


if __name__ == "__main__":
    main()
