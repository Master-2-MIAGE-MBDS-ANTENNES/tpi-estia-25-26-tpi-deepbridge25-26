"""Run the full-volume four-vessel candidate search v2."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from four_vessel_search_v2 import search_four_vessels_v2


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_points(path: Path, tracks: list[dict[str, Any]]) -> None:
    rows: list[dict[str, Any]] = []
    for track in tracks:
        for point in track.get("points", []):
            rows.append({"track_id": track["id"], "side": track["side"], **point})
    fields: list[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or ["track_id"])
        writer.writeheader()
        writer.writerows(rows)


def _write_track_mask(path: Path, shape: tuple[int, int, int], tracks: list[dict[str, Any]]) -> None:
    """Write a small visual mask around v2 tracks for the review viewer."""

    mask = np.zeros(shape, dtype=bool)
    yy, xx = np.ogrid[-4:5, -4:5]
    disk = (xx * xx + yy * yy) <= 16
    for track in tracks:
        for point in track.get("points", []):
            z = int(point["series_index"])
            y = int(round(point["y_px"]))
            x = int(round(point["x_px"]))
            for current_z in range(max(0, z - 1), min(shape[0], z + 2)):
                y0 = max(0, y - 4)
                y1 = min(shape[1], y + 5)
                x0 = max(0, x - 4)
                x1 = min(shape[2], x + 5)
                mask[current_z, y0:y1, x0:x1] |= disk[: y1 - y0, : x1 - x0]
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, mask=mask)


def run(result_dir: Path, config: dict[str, Any] | None = None) -> dict[str, Any]:
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    result = search_four_vessels_v2(
        volume,
        tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        config,
    )
    result["source"] = {
        "result_dir": str(result_dir.resolve()),
        "volume": "01_volume/volume.npz",
        "candidate_hypotheses": "not used",
        "manual_seed_used": False,
    }
    _write_json(result_dir / "03_graph" / "four_vessel_candidates_v2.json", result)
    _write_points(result_dir / "04_measurement" / "four_vessel_points_v2.csv", result.get("tracks", []))
    _write_track_mask(result_dir / "03_graph" / "candidate_mask_v2.npz", volume.shape, result.get("tracks", []))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    config = _read_json(args.config) if args.config else None
    result = run(args.result_dir.resolve(), config)
    print(json.dumps({
        "status": result["status"],
        "anatomy_status": result["anatomy_status"],
        "target_segments": result["gates"]["four_target_segments"],
        "cca_path": result["cca_path_evidence"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
