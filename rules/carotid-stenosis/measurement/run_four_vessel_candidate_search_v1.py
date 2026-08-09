"""Run the automatic four-vessel candidate search on an existing v4 package."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from four_vessel_candidate_search_v1 import search_four_vessel_candidates


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_points(path: Path, tracks: list[dict[str, Any]]) -> None:
    rows: list[dict[str, Any]] = []
    for track in tracks:
        for point in track.get("points", []):
            rows.append({"track_id": track["id"], "side": track["side"], "segment": track["segment"], "role": track["role"], **point})
    fields: list[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(result_dir: Path) -> dict[str, Any]:
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    volume_index = _read(result_dir / "01_volume" / "volume_index.json")
    hypotheses = _read(result_dir / "02_candidates" / "candidate_hypotheses.json")["hypotheses"]
    primary_tracks = {
        hypothesis["side"]: hypothesis["track"]["points"]
        for hypothesis in hypotheses
        if hypothesis.get("track_role") == "primary"
    }
    result = search_four_vessel_candidates(
        volume,
        tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        primary_tracks,
    )
    result["source"] = {
        "result_dir": str(result_dir.resolve()),
        "volume": "01_volume/volume.npz",
        "primary_tracks": "02_candidates/candidate_hypotheses.json",
        "manual_seed_used": False,
    }
    _write(result_dir / "03_graph" / "four_vessel_candidates.json", result)
    _write_points(result_dir / "04_measurement" / "four_vessel_points.csv", result.get("tracks", []))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.result_dir.resolve())
    print(json.dumps({"status": result["status"], "fork_series_index": result.get("fork_series_index"), "target_segments": sum(track["role"] == "target" for track in result.get("tracks", []))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
