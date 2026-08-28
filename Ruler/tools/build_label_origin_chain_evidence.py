"""Audit the native CCA-to-upstream label chain against candidate track anchors.

This is an engineering alignment audit only. It never names a candidate as a
medical artery and never releases a stenosis result.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np
from scipy.spatial import cKDTree


VERSION = "label_origin_chain_evidence_v1"
MAX_CHAIN_DISTANCE_MM = 5.0


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _sample_points(points: np.ndarray, limit: int = 100_000) -> np.ndarray:
    if len(points) <= limit:
        return points
    return points[np.linspace(0, len(points) - 1, limit, dtype=int)]


def _load_label_points(label_dir: Path, name: str) -> np.ndarray:
    image = nib.load(str(label_dir / f"{name}.nii.gz"))
    voxels = np.argwhere(np.asanyarray(image.dataobj) > 0)
    return nib.affines.apply_affine(image.affine, voxels)


def _nearest_distance(point: np.ndarray, points: np.ndarray) -> dict[str, Any]:
    sampled = _sample_points(points)
    distances, indices = cKDTree(sampled).query(point, k=1)
    index = int(np.asarray(indices).reshape(-1)[0])
    distance = float(np.asarray(distances).reshape(-1)[0])
    return {
        "distance_mm": round(distance, 4),
        "candidate_point_xyz_mm": np.round(point, 4).tolist(),
        "nearest_label_point_xyz_mm": np.round(sampled[index], 4).tolist(),
        "status": "PASS" if distance <= MAX_CHAIN_DISTANCE_MM else "FAIL",
        "threshold_mm": MAX_CHAIN_DISTANCE_MM,
    }


def _set_to_set_distance(points_a: np.ndarray, points_b: np.ndarray) -> dict[str, Any]:
    sampled_a = _sample_points(points_a)
    sampled_b = _sample_points(points_b)
    distances, indices = cKDTree(sampled_b).query(sampled_a, k=1)
    index_a = int(np.argmin(distances))
    index_b = int(indices[index_a])
    distance = float(distances[index_a])
    return {
        "distance_mm": round(distance, 4),
        "label_a_point_xyz_mm": np.round(sampled_a[index_a], 4).tolist(),
        "label_b_point_xyz_mm": np.round(sampled_b[index_b], 4).tolist(),
        "status": "PASS" if distance <= MAX_CHAIN_DISTANCE_MM else "FAIL",
        "threshold_mm": MAX_CHAIN_DISTANCE_MM,
    }


def _best_assignment(result_dir: Path) -> dict[str, str]:
    path = result_dir / "05_review" / "label_carotid_baseline_v2.json"
    if path.is_file():
        payload = _read_json(path)
        comparison = payload.get("candidate_comparison", {})
        assignment = comparison.get("best_engineering_assignment")
        if isinstance(assignment, dict) and assignment:
            return {str(key): str(value) for key, value in assignment.items()}
    return {"image_left": "right", "image_right": "left"}


def _candidate_point_xyz(point: dict[str, Any], index: dict[str, Any]) -> np.ndarray:
    """Convert the candidate's volume-space LPS point to label-space RAS.

    The reconstructed CT index stores the patient origin in LPS, while the
    TotalSegmentator NIfTI produced by the RAS input uses the corresponding
    RAS affine. Comparing the two directly mirrors x/y and creates a false
    large displacement.
    """
    origin = np.asarray(index["patient_coordinate_origin_mm"], dtype=float)
    spacing_z, spacing_y, spacing_x = (float(value) for value in index["spacing_zyx_mm"])
    lps_point = np.asarray(
        [
            origin[0] + float(point["x_px"]) * spacing_x,
            origin[1] + float(point["y_px"]) * spacing_y,
            origin[2] + float(point["series_index"]) * spacing_z,
        ],
        dtype=float,
    )
    return lps_point * np.asarray([-1.0, -1.0, 1.0], dtype=float)


def build_evidence(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    label_dir = result_dir / "08_totalsegmentator" / "output" / "full_total"
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    candidates = _read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    assignment = _best_assignment(result_dir)
    target_tracks = {
        str(track.get("id")): track
        for track in candidates.get("tracks", [])
        if track.get("role") == "target"
    }
    names = [
        "aorta",
        "brachiocephalic_trunk",
        "common_carotid_artery_left",
        "common_carotid_artery_right",
    ]
    label_points = {name: _load_label_points(label_dir, name) for name in names}
    sides: dict[str, Any] = {}
    for image_side in ("image_left", "image_right"):
        anatomical_side = assignment.get(image_side)
        track = target_tracks.get(f"{'left' if image_side == 'image_left' else 'right'}_cca_candidate", {})
        points = track.get("points", [])
        if not anatomical_side or not points:
            sides[image_side] = {"status": "NOT_EVALUABLE", "medical_identity_confirmed": False}
            continue
        cca_label = f"common_carotid_artery_{anatomical_side}"
        candidate_start = _candidate_point_xyz(points[0], volume_index)
        cca_to_aorta = _set_to_set_distance(label_points[cca_label], label_points["aorta"])
        cca_to_trunk = _set_to_set_distance(label_points[cca_label], label_points["brachiocephalic_trunk"])
        candidate_to_cca = _nearest_distance(candidate_start, label_points[cca_label])
        candidate_to_aorta = _nearest_distance(candidate_start, label_points["aorta"])
        candidate_to_trunk = _nearest_distance(candidate_start, label_points["brachiocephalic_trunk"])
        native_chain_pass = (
            cca_to_aorta["status"] == "PASS"
            or cca_to_trunk["status"] == "PASS"
        )
        anchor_pass = candidate_to_cca["status"] == "PASS"
        sides[image_side] = {
            "status": "SUPPORTING_ONLY" if native_chain_pass else "NOT_EVALUABLE",
            "engineering_anatomical_side_hypothesis": anatomical_side,
            "candidate_track": track.get("id"),
            "candidate_start_series_index": points[0].get("series_index"),
            "native_label_chain": {
                "cca_to_aorta": cca_to_aorta,
                "cca_to_brachiocephalic_trunk": cca_to_trunk,
                "status": "PASS" if native_chain_pass else "NOT_EVALUABLE",
            },
            "candidate_anchor_alignment": {
                "candidate_to_native_cca": candidate_to_cca,
                "candidate_to_aorta": candidate_to_aorta,
                "candidate_to_brachiocephalic_trunk": candidate_to_trunk,
                "status": "PASS" if anchor_pass else "FAIL",
            },
            "medical_identity_confirmed": False,
        }
    native_ok = all(item.get("native_label_chain", {}).get("status") == "PASS" for item in sides.values())
    anchor_ok = all(item.get("candidate_anchor_alignment", {}).get("status") == "PASS" for item in sides.values())
    status = "SUPPORTING_ONLY" if native_ok else "NOT_EVALUABLE"
    return {
        "version": VERSION,
        "status": status,
        "method": "aorta/brachiocephalic trunk/CCA label chain + candidate CCA startreviewdistance",
        "threshold_mm": MAX_CHAIN_DISTANCE_MM,
        "selected_engineering_assignment": assignment,
        "sides": sides,
        "native_label_chain_passed": native_ok,
        "candidate_anchor_alignment_passed": anchor_ok,
        "medical_identity_confirmed": False,
        "formal_stenosis_allowed": False,
        "limitation": "Label chain candidatelinestartreview;candidate start pointreview CCA baselinereviewupstreamorigin.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.result_dir / "05_review" / "label_origin_chain_evidence_v1.json"
    payload = build_evidence(args.result_dir, output)
    _write_json(output, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
