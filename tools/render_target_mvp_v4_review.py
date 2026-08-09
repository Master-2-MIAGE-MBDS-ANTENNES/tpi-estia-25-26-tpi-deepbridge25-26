"""Render v4 candidate geometry and axial coverage review images."""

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


def _hypothesis_color(hypothesis: dict, index: int) -> tuple[int, int, int]:
    if hypothesis.get("side") == "image_left":
        return (40, 210, 90) if hypothesis.get("track_role") == "primary" else (20, 150, 60)
    if hypothesis.get("side") == "image_right":
        return (60, 145, 255) if hypothesis.get("track_role") == "primary" else (35, 90, 190)
    palette = ((220, 90, 40), (180, 50, 170), (20, 170, 180))
    return palette[index % len(palette)]


def _hypothesis_points(hypothesis: dict) -> list[dict]:
    points = hypothesis.get("points")
    if isinstance(points, list):
        return points
    track = hypothesis.get("track")
    if isinstance(track, dict) and isinstance(track.get("points"), list):
        return track["points"]
    return []


def _draw_hypothesis(draw: ImageDraw.ImageDraw, points: list[dict], shape: tuple[int, int, int], mode: str, color: tuple[int, int, int], scale: int = 600) -> None:
    depth, height, width = shape
    for point in points:
        z = float(point["series_index"]) / max(depth - 1, 1)
        coordinate = float(point["x_px"] if mode == "coronal" else point["y_px"])
        extent = width if mode == "coronal" else height
        x = int(round(coordinate / max(extent - 1, 1) * (scale - 1)))
        y = int(round(z * (scale - 1)))
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color)


def _resize_axial(volume: np.ndarray, mask: np.ndarray, index: int, size: int = 360) -> Image.Image:
    image = _gray(volume[index]).resize((size, size))
    return _mask_overlay(image, mask[index], (235, 70, 70))


def render(result_dir: Path, overview_path: Path, axial_coverage_path: Path) -> dict[str, str]:
    volume = np.load(result_dir / "01_volume" / "volume.npz")["volume"]
    mask = np.load(result_dir / "02_candidates" / "candidate_mask.npz")["mask"].astype(bool)
    hypotheses_payload = json.loads((result_dir / "02_candidates" / "candidate_hypotheses.json").read_text(encoding="utf-8"))
    hypotheses = hypotheses_payload.get("hypotheses", [])

    axial_index = volume.shape[0] // 2
    axial = _resize_axial(volume, mask, axial_index, 600)
    coronal = _mask_overlay(_gray(np.max(volume, axis=1)).resize((600, 600)), np.max(mask, axis=1), (235, 70, 70))
    sagittal = _mask_overlay(_gray(np.max(volume, axis=2)).resize((600, 600)), np.max(mask, axis=2), (235, 70, 70))
    for image, mode in ((coronal, "coronal"), (sagittal, "sagittal")):
        draw = ImageDraw.Draw(image)
        for index, hypothesis in enumerate(hypotheses):
            _draw_hypothesis(draw, _hypothesis_points(hypothesis), volume.shape, mode, _hypothesis_color(hypothesis, index))
    canvas = Image.new("RGB", (1200, 1200), "white")
    canvas.paste(axial, (0, 0))
    canvas.paste(coronal, (600, 0))
    canvas.paste(sagittal, (0, 600))
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 12), f"axial z={axial_index}", fill=(255, 255, 0))
    draw.text((612, 12), "coronal MIP + candidate hypotheses", fill=(255, 255, 0))
    draw.text((12, 612), "sagittal MIP + candidate hypotheses", fill=(255, 255, 0))
    draw.text((612, 612), "red=mask; green=image-left; blue=image-right", fill=(20, 20, 20))
    overview_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(overview_path)

    depth = volume.shape[0]
    indices = sorted({0, max(0, depth // 4), depth // 2, min(depth - 1, (depth * 3) // 4), depth - 1})
    tile_size = 360
    coverage = Image.new("RGB", (tile_size * 3, tile_size * 2), "white")
    draw = ImageDraw.Draw(coverage)
    for tile, index in enumerate(indices[:6]):
        x = (tile % 3) * tile_size
        y = (tile // 3) * tile_size
        coverage.paste(_resize_axial(volume, mask, index, tile_size), (x, y))
        draw.text((x + 8, y + 8), f"z={index}", fill=(255, 255, 0))
    axial_coverage_path.parent.mkdir(parents=True, exist_ok=True)
    coverage.save(axial_coverage_path)
    return {"overview": str(overview_path), "axial_coverage": str(axial_coverage_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--overview", type=Path, required=True)
    parser.add_argument("--axial-coverage", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(render(args.result_dir, args.overview, args.axial_coverage), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
