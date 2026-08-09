"""Render axial slice evidence for the automatic four-vessel candidate search."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np


TARGET_COLORS = {
    "left_cca_candidate": "#ffd166",
    "left_ica_candidate": "#ef476f",
    "right_cca_candidate": "#06d6a0",
    "right_ica_candidate": "#4cc9f0",
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _points_at_slice(track: dict[str, Any], series_index: int) -> list[dict[str, Any]]:
    return [
        point
        for point in track.get("points", [])
        if int(point.get("series_index", -1)) == series_index
    ]


def _draw_track_point(axis: Any, track: dict[str, Any], point: dict[str, Any]) -> None:
    track_id = str(track.get("id", "track"))
    role = str(track.get("role", "target"))
    if role == "reference":
        color = "#a7adb2"
        marker = "x"
        size = 52
        label = track_id.replace("_", " ")
    else:
        color = TARGET_COLORS.get(track_id, "#ffffff")
        marker = "o"
        size = 70
        label = track_id.replace("_", " ")
    scatter_kwargs = {
        "s": size,
        "c": color,
        "marker": marker,
        "linewidths": 1.1,
        "zorder": 5,
    }
    if marker == "o":
        scatter_kwargs["edgecolors"] = "#111820"
    axis.scatter([float(point["x_px"])], [float(point["y_px"])], **scatter_kwargs)
    axis.annotate(
        f"{label}\nD~{float(point.get('diameter_proxy_mm', 0.0)):.1f} mm",
        (float(point["x_px"]), float(point["y_px"])),
        xytext=(6, -12),
        textcoords="offset points",
        fontsize=6.5,
        color=color,
        bbox={"facecolor": "#111820", "alpha": 0.72, "edgecolor": "none", "pad": 1.5},
        zorder=6,
    )


def render_review(
    result_dir: Path,
    output: Path,
    slice_indices: list[int],
    window: tuple[float, float],
) -> None:
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    v3_result = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    result = _read_json(v3_result if v3_result.exists() else result_dir / "03_graph" / "four_vessel_candidates_v2.json")
    tracks = result.get("tracks", [])
    valid_slices = [index for index in slice_indices if 0 <= index < volume.shape[0]]
    if not valid_slices:
        raise ValueError("No requested slice index is inside the volume")

    columns = 4
    rows = int(np.ceil(len(valid_slices) / columns))
    figure, axes = plt.subplots(rows, columns, figsize=(18, 4.7 * rows), squeeze=False)
    axes_flat = list(axes.flat)
    for axis, series_index in zip(axes_flat, valid_slices):
        axis.imshow(volume[series_index], cmap="gray", vmin=window[0], vmax=window[1])
        axis.set_title(f"Axial slice {series_index}")
        axis.set_xlim(0, volume.shape[2] - 1)
        axis.set_ylim(volume.shape[1] - 1, 0)
        axis.set_xlabel("x pixel")
        axis.set_ylabel("y pixel")
        for track in tracks:
            for point in _points_at_slice(track, series_index):
                _draw_track_point(axis, track, point)

    for axis in axes_flat[len(valid_slices) :]:
        axis.axis("off")

    figure.suptitle(
        "Four-vessel automatic arterial candidate review | target tracks are candidates, not medical confirmation",
        fontsize=14,
        y=0.995,
    )
    figure.text(
        0.01,
        0.01,
        "Target: colored markers = automatic CCA/ICA arterial candidates. "
        "D is equivalent-area diameter proxy, not orthogonal lumen diameter.",
        fontsize=9,
    )
    figure.tight_layout(rect=(0, 0.03, 1, 0.97))
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=180, facecolor="white")
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--slices",
        type=int,
        nargs="+",
        default=[640, 676, 684, 700, 720, 740, 760],
    )
    parser.add_argument("--window-low", type=float, default=-200.0)
    parser.add_argument("--window-high", type=float, default=1200.0)
    args = parser.parse_args()
    render_review(
        args.result_dir.resolve(),
        args.output.resolve(),
        args.slices,
        (args.window_low, args.window_high),
    )
    print(args.output.resolve())


if __name__ == "__main__":
    main()
