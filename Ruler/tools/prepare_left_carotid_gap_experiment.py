"""Prepare a bounded left CCA-to-ICA gap experiment.

The experiment deliberately uses only the left CCA/ICA label endpoints and
their recorded candidate tracks. It does not alter the production artifacts.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import ndimage

from build_three_route_comparison_viewer import (
    LABEL_GEOMETRY_SOURCES,
    candidate_track_points,
    nearest_mask_points,
    read_json,
    required_label_geometry,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result_dir = args.result_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    volume_path = result_dir / "01_volume_highres" / "volume_fullres.npz"
    volume_index_path = result_dir / "01_volume_highres" / "volume_fullres_index.json"
    volume = np.load(volume_path, allow_pickle=False)["volume"]
    volume_index = read_json(volume_index_path)
    source_xy_stride = int(read_json(result_dir / "01_volume" / "volume_index.json").get("xy_stride", 1))
    spacing = tuple(float(value) for value in volume_index["spacing_zyx_mm"])
    labels, _ = required_label_geometry(result_dir, volume.shape)
    cca = labels["common_carotid_artery_left"]
    ica = labels["internal_carotid_artery_left"]
    cca_point, ica_point = nearest_mask_points(cca, ica, spacing)
    gap_mm = float(np.linalg.norm((cca_point - ica_point) * np.asarray(spacing)))

    graph = read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    source_tracks = [
        track
        for track in graph.get("tracks", [])
        if track.get("id") in {"left_cca_candidate", "left_ica_candidate"}
    ]
    if len(source_tracks) != 2:
        raise RuntimeError("left CCA/ICA tracks are required for the bounded experiment")
    tracks = []
    for source_track in source_tracks:
        track = json.loads(json.dumps(source_track))
        for point in track.get("points", []):
            point["x_px"] = float(point["x_px"]) * source_xy_stride
            point["y_px"] = float(point["y_px"]) * source_xy_stride
        tracks.append(track)

    # Use the recorded tracks as a narrow seed corridor. The mask is only an
    # experiment ROI anchor; the repair candidates still require CTA evidence.
    corridor = np.zeros(volume.shape, dtype=bool)
    for track in tracks:
        points = np.asarray(
            [
                [
                    float(point["series_index"]),
                    float(point["y_px"]),
                    float(point["x_px"]),
                ]
                for point in track.get("points", [])
            ],
            dtype=float,
        )
        if points.size == 0:
            continue
        # Keep the full recorded CCA/ICA tracks, then expand only a small
        # physical corridor around them for the local vesselness experiment.
        indices = np.rint(points).astype(int)
        valid = np.all((indices >= 0) & (indices < np.asarray(volume.shape)), axis=1)
        corridor[indices[valid, 0], indices[valid, 1], indices[valid, 2]] = True
    corridor = ndimage.binary_dilation(
        corridor,
        iterations=1,
        structure=ndimage.generate_binary_structure(3, 1),
    )
    # Ensure the two label endpoints remain inside the ROI anchor.
    for point in (cca_point, ica_point):
        index = np.rint(point).astype(int)
        if np.all(index >= 0) and np.all(index < np.asarray(volume.shape)):
            corridor[tuple(index)] = True

    tracks_path = output_dir / "left_cca_ica_tracks.json"
    tracks_path.write_text(json.dumps({"tracks": tracks}, ensure_ascii=False, indent=2), encoding="utf-8")
    np.savez_compressed(output_dir / "left_gap_arterial_mask.npz", mask=corridor)
    metadata = {
        "status": "PREPARED",
        "scope": "left_CCA_to_ICA_gap_only",
        "gapMm": round(gap_mm, 3),
        "ccaEndpointZyx": [round(float(value), 4) for value in cca_point],
        "icaEndpointZyx": [round(float(value), 4) for value in ica_point],
        "spacingZyxMm": list(spacing),
        "volumeShapeZyx": list(volume.shape),
        "trackIds": [track["id"] for track in tracks],
        "sourceLabels": {
            "cca": LABEL_GEOMETRY_SOURCES["common_carotid_artery_left"],
            "ica": LABEL_GEOMETRY_SOURCES["internal_carotid_artery_left"],
        },
        "artifacts": {
            "tracks": tracks_path.name,
            "arterialMask": "left_gap_arterial_mask.npz",
            "volume": str(volume_path),
            "volumeIndex": str(volume_index_path),
        },
    }
    (output_dir / "experiment_input_manifest.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
