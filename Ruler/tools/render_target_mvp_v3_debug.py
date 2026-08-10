"""Render a compact visual audit of v3 candidate geometry."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def _gray(array: np.ndarray, low: float = -200.0, high: float = 800.0) -> Image.Image:
    clipped = np.clip(np.asarray(array, dtype=np.float32), low, high)
    values = ((clipped - low) / max(high - low, 1.0) * 255.0).astype(np.uint8)
    return Image.fromarray(values, mode="L").convert("RGB")


def _mask_overlay(image: Image.Image, mask: np.ndarray, color: tuple[int, int, int]) -> Image.Image:
    overlay = image.copy()
    resized_mask = Image.fromarray((np.asarray(mask, dtype=np.uint8) * 255), mode="L").resize(image.size, Image.Resampling.NEAREST)
    pixels = np.asarray(overlay).copy()
    active = np.asarray(resized_mask) > 0
    pixels[active] = (0.55 * pixels[active] + 0.45 * np.asarray(color)).astype(np.uint8)
    return Image.fromarray(pixels, mode="RGB")


def _draw_track(draw: ImageDraw.ImageDraw, points: list[dict], shape: tuple[int, int, int], mode: str, color: tuple[int, int, int]) -> None:
    depth, height, width = shape
    for point in points:
        z = float(point["series_index"]) / max(depth - 1, 1)
        coordinate = float(point["x_px"] if mode == "coronal" else point["y_px"])
        extent = width if mode == "coronal" else height
        x = int(round(coordinate / max(extent - 1, 1) * 599))
        y = int(round(z * 599))
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color)


def render(result_dir: Path, output_path: Path) -> None:
    volume = np.load(result_dir / "01_volume" / "volume.npz")["volume"]
    mask = np.load(result_dir / "03_lumen" / "lumen_mask.npz")["mask"].astype(bool)
    localization = json.loads((result_dir / "02_localization" / "candidate_tracks.json").read_text(encoding="utf-8"))
    axial_index = volume.shape[0] // 2
    axial = _mask_overlay(_gray(volume[axial_index]).resize((600, 600)), mask[axial_index], (255, 60, 60))
    coronal_volume = np.max(volume, axis=1)
    sagittal_volume = np.max(volume, axis=2)
    coronal_mask = np.max(mask, axis=1)
    sagittal_mask = np.max(mask, axis=2)
    coronal = _mask_overlay(_gray(coronal_volume).resize((600, 600)), coronal_mask, (255, 60, 60))
    sagittal = _mask_overlay(_gray(sagittal_volume).resize((600, 600)), sagittal_mask, (255, 60, 60))
    for image, mode in ((coronal, "coronal"), (sagittal, "sagittal")):
        draw = ImageDraw.Draw(image)
        for side, color in (("left", (40, 220, 80)), ("right", (60, 150, 255))):
            track = localization.get(side)
            if track:
                _draw_track(draw, track.get("points", []), volume.shape, mode, color)
    canvas = Image.new("RGB", (1200, 1200), "white")
    canvas.paste(axial, (0, 0))
    canvas.paste(coronal, (600, 0))
    canvas.paste(sagittal, (0, 600))
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 12), f"axial z={axial_index}", fill=(255, 255, 0))
    draw.text((612, 12), "coronal MIP + candidates", fill=(255, 255, 0))
    draw.text((12, 612), "sagittal MIP + candidates", fill=(255, 255, 0))
    draw.text((612, 612), "red=automatic mask; green=image-left; blue=image-right", fill=(20, 20, 20))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(args.result_dir, args.output)


if __name__ == "__main__":
    main()
