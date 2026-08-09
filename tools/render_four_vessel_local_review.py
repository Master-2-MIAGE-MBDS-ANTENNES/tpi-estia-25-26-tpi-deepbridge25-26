"""Render a zoomed axial review of vessel-like components and tracks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np


MEASUREMENT_DIR = Path(__file__).resolve().parents[1] / "rules" / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_DIR))
from four_vessel_search_v2 import _slice_components, _smooth_frames, _vertebra_frame  # noqa: E402


COLORS = {
    "left_cca_candidate": "#ffd166",
    "right_cca_candidate": "#06d6a0",
    "left_ica_candidate": "#ef476f",
    "right_ica_candidate": "#4cc9f0",
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _tracks_at(result: dict[str, Any], z: int) -> list[tuple[str, dict[str, Any]]]:
    output = []
    for track in result.get("tracks", []):
        for point in track.get("points", []):
            if int(point.get("series_index", -1)) == z:
                output.append((str(track.get("id", "track")), point))
    return output


def render_review(result_dir: Path, output: Path, slices: list[int], window: tuple[float, float]) -> None:
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    v3_result = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    result = _read_json(v3_result if v3_result.exists() else result_dir / "03_graph" / "four_vessel_candidates_v2.json")
    stride = int(result.get("parameters", {}).get("z_stride", 4))
    bone_hu = float(result.get("parameters", {}).get("bone_hu", 1400.0))
    low_hu, high_hu = [float(value) for value in result.get("parameters", {}).get("hu_range", [200.0, 1300.0])]
    frame_values = [_vertebra_frame(volume[z], bone_hu, volume.shape[2] / 2.0) for z in range(0, volume.shape[0], stride)]
    frame_values = _smooth_frames(frame_values)
    frames = {z: frame_values[i] for i, z in enumerate(range(0, volume.shape[0], stride))}

    valid = [z for z in slices if 0 <= z < volume.shape[0] and z % stride == 0]
    if not valid:
        raise ValueError("Requested slices must be valid sampled z indices")
    columns = min(4, len(valid))
    rows = int(np.ceil(len(valid) / columns))
    figure, axes = plt.subplots(rows, columns, figsize=(5.2 * columns, 5.2 * rows), squeeze=False)
    for axis, z in zip(axes.flat, valid):
        axis.imshow(volume[z], cmap="gray", vmin=window[0], vmax=window[1], interpolation="nearest")
        components = _slice_components(volume[z], z, frames[z], low_hu, high_hu, bone_hu, 3, 350)
        components = sorted(components, key=lambda component: component.component_score, reverse=True)
        for rank, component in enumerate(components[:25], start=1):
            axis.scatter(component.x_px, component.y_px, s=34, facecolors="none", edgecolors="#ff9f1c", linewidths=0.8, zorder=4)
            if rank <= 12:
                axis.annotate(
                    f"{rank}:{component.area_px}/{component.mean_hu:.0f}",
                    (component.x_px, component.y_px),
                    xytext=(3, 3),
                    textcoords="offset points",
                    fontsize=5.6,
                    color="#ffe8c2",
                    bbox={"facecolor": "#1c2229", "alpha": 0.72, "edgecolor": "none", "pad": 1},
                    zorder=5,
                )
        for track_id, point in _tracks_at(result, z):
            color = COLORS.get(track_id, "#ffffff")
            axis.scatter(float(point["x_px"]), float(point["y_px"]), s=95, c=color, edgecolors="#111820", linewidths=1.1, zorder=7)
            axis.annotate(track_id.replace("_", " "), (float(point["x_px"]), float(point["y_px"])), xytext=(5, -10), textcoords="offset points", fontsize=6.2, color=color, bbox={"facecolor": "#111820", "alpha": 0.78, "edgecolor": "none", "pad": 1.5}, zorder=8)
        axis.set_title(f"Axial slice {z} | frame x={frames[z].x_px:.1f}, y={frames[z].vertebra_y_px:.1f}")
        axis.set_xlim(60, 196)
        axis.set_ylim(174, 78)
        axis.set_xlabel("x pixel")
        axis.set_ylabel("y pixel")
        axis.grid(alpha=0.15)
    for axis in axes.flat[len(valid):]:
        axis.axis("off")
    figure.suptitle("Local vessel review | orange rings = top HU components; colored dots = current tracks", fontsize=13, y=0.995)
    figure.tight_layout(rect=(0, 0, 1, 0.97))
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=220, facecolor="white")
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--slices", type=int, nargs="+", default=[600, 640, 660, 672, 676, 680, 684, 688, 700, 720, 740, 760])
    parser.add_argument("--window-low", type=float, default=-200.0)
    parser.add_argument("--window-high", type=float, default=1200.0)
    args = parser.parse_args()
    render_review(args.result_dir.resolve(), args.output.resolve(), args.slices, (args.window_low, args.window_high))
    print(args.output.resolve())


if __name__ == "__main__":
    main()
