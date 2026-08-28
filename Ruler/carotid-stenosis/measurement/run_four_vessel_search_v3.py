"""Run the automatic v3 arterial four-vessel search."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from candidate_network_v1 import (
    build_network_mask,
    extract_candidate_network,
    filter_arterial_candidate_network,
)
from four_vessel_search_v3 import search_four_vessels_v3
from candidate_identity_audit_v1 import build_candidate_identity_audit
from label_identity_audit_v1 import build_label_identity_audit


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


def _write_network_points(path: Path, network: dict[str, Any]) -> None:
    rows: list[dict[str, Any]] = []
    for track in network.get("tracks", []):
        for point in track.get("points", []):
            rows.append({"network_track_id": track["id"], **point})
    fields: list[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or ["network_track_id"])
        writer.writeheader()
        writer.writerows(rows)


def _write_track_mask(path: Path, shape: tuple[int, int, int], tracks: list[dict[str, Any]]) -> None:
    mask = np.zeros(shape, dtype=bool)
    yy, xx = np.ogrid[-5:6, -5:6]
    disk = (xx * xx + yy * yy) <= 25
    for track in tracks:
        for point in track.get("points", []):
            z = int(point["series_index"])
            y = int(round(point["y_px"]))
            x = int(round(point["x_px"]))
            for current_z in range(max(0, z - 1), min(shape[0], z + 2)):
                y0, y1 = max(0, y - 5), min(shape[1], y + 6)
                x0, x1 = max(0, x - 5), min(shape[2], x + 6)
                mask[current_z, y0:y1, x0:x1] |= disk[: y1 - y0, : x1 - x0]
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, mask=mask)


def _network_config(result: dict[str, Any], volume: np.ndarray, config: dict[str, Any] | None) -> dict[str, Any]:
    """Bound the broad network search from the automatically found tracks."""

    network_config = dict(config or {})
    target_points = [
        point
        for track in result.get("tracks", [])
        if track.get("role") == "target"
        for point in track.get("points", [])
    ]
    padding = int(network_config.get("network_z_padding_slices", 80))
    if bool(network_config.get("network_full_scan", False)):
        network_config["network_z_start"] = 0
        network_config["network_z_end"] = volume.shape[0] - 1
    elif target_points:
        series = [int(point["series_index"]) for point in target_points]
        network_config["network_z_start"] = max(0, min(series) - padding)
        network_config["network_z_end"] = min(volume.shape[0] - 1, max(series) + padding)
    else:
        network_config["network_z_start"] = 0
        network_config["network_z_end"] = volume.shape[0] - 1
    network_config.setdefault("network_min_component_score", 0.15)
    network_config.setdefault("network_max_components_per_slice", 24)
    network_config.setdefault("network_max_motion_px", 12.0)
    network_config.setdefault("network_gap_motion_px", 3.0)
    network_config.setdefault("network_max_area_ratio", 8.0)
    network_config.setdefault("network_max_gap_steps", 2)
    network_config.setdefault("network_max_neighbors_per_node", 2)
    network_config.setdefault("network_min_track_nodes", 8)
    network_config.setdefault("network_min_span_mm", 10.0)
    network_config.setdefault("network_max_area_px", max(240, int(volume.shape[1] * volume.shape[2] * 0.25)))
    return network_config


def run(result_dir: Path, config: dict[str, Any] | None = None) -> dict[str, Any]:
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    result = search_four_vessels_v3(
        volume,
        tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        config,
    )
    network_config = _network_config(result, volume, config)
    network = extract_candidate_network(
        volume,
        tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        network_config,
    )
    arterial_network = filter_arterial_candidate_network(
        network,
        volume,
        [
            point
            for track in result.get("tracks", [])
            if track.get("role") == "target"
            for point in track.get("points", [])
        ],
        network_config,
    )
    result["candidate_network"] = {
        "version": network["version"],
        "status": network["status"],
        "z_range": network["z_range"],
        "node_count": network["node_count"],
        "edge_count": network["edge_count"],
        "component_count": network["component_count"],
        "artifact": "03_graph/candidate_network_v1.json",
        "mask_artifact": "03_graph/candidate_network_mask_v1.npz",
        "points_artifact": "04_measurement/candidate_network_points_v1.csv",
    }
    result["arterial_candidate_network"] = {
        "version": arterial_network["version"],
        "status": arterial_network["status"],
        "z_range": arterial_network["z_range"],
        "node_count": arterial_network["node_count"],
        "edge_count": arterial_network["edge_count"],
        "component_count": arterial_network["component_count"],
        "artifact": "03_graph/arterial_candidate_network_v1.json",
        "mask_artifact": "03_graph/arterial_candidate_network_mask_v1.npz",
        "points_artifact": "04_measurement/arterial_candidate_network_points_v1.csv",
    }
    result["source"] = {
        "result_dir": str(result_dir.resolve()),
        "volume": "01_volume/volume.npz",
        "candidate_hypotheses": "not used",
        "manual_seed_used": False,
    }
    _write_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json", result)
    _write_json(result_dir / "03_graph" / "candidate_network_v1.json", network)
    _write_network_points(result_dir / "04_measurement" / "candidate_network_points_v1.csv", network)
    _write_json(result_dir / "03_graph" / "arterial_candidate_network_v1.json", arterial_network)
    _write_network_points(result_dir / "04_measurement" / "arterial_candidate_network_points_v1.csv", arterial_network)
    np.savez_compressed(
        result_dir / "03_graph" / "candidate_network_mask_v1.npz",
        mask=build_network_mask(volume.shape, network),
    )
    np.savez_compressed(
        result_dir / "03_graph" / "arterial_candidate_network_mask_v1.npz",
        mask=build_network_mask(volume.shape, arterial_network),
    )
    audit = build_candidate_identity_audit(
        volume,
        tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        result,
        config,
    )
    audit["source"] = {
        "result_dir": str(result_dir.resolve()),
        "base_result": "03_graph/four_vessel_candidates_v3.json",
        "volume": "01_volume/volume.npz",
        "volume_index": "01_volume/volume_index.json",
    }
    _write_json(result_dir / "03_graph" / "candidate_identity_audit_v1.json", audit)
    label_audit = build_label_identity_audit(result_dir, result, volume_index, config)
    label_audit["source"] = {
        "result_dir": str(result_dir.resolve()),
        "base_result": "03_graph/four_vessel_candidates_v3.json",
        "totalsegmentator_manifest": "08_totalsegmentator/run_manifest.json",
        "volume_index": "01_volume/volume_index.json",
    }
    result["label_identity_audit"] = {
        "version": label_audit["version"],
        "status": label_audit["status"],
        "artifact": "03_graph/label_identity_audit_v1.json",
        "selected_assignment": label_audit.get("selected_assignment"),
        "best_score": label_audit.get("best_score"),
        "assignment_margin": label_audit.get("assignment_margin"),
        "cta_continuity_status": label_audit.get("cta_continuity", {}).get("status"),
        "origin_continuity_status": label_audit.get("origin_continuity", {}).get("status"),
        "medical_identity_confirmed": False,
    }
    _write_json(result_dir / "03_graph" / "label_identity_audit_v1.json", label_audit)
    _write_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json", result)
    _write_points(result_dir / "04_measurement" / "four_vessel_points_v3.csv", result.get("tracks", []))
    _write_track_mask(result_dir / "03_graph" / "candidate_mask_v3.npz", volume.shape, result.get("tracks", []))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    config = _read_json(args.config) if args.config else None
    result = run(args.result_dir.resolve(), config)
    print(json.dumps({
        "version": result["version"],
        "status": result["status"],
        "gates": result.get("gates", {}),
        "cca_path": result.get("cca_path_evidence", {}),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
