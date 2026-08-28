"""Build a source-bound CCA/ICA tree candidate from explicit manual selections.

This tool never guesses an anatomical label. It only promotes track IDs that a
reviewer explicitly selected in a confirmed review file and keeps the
automatic candidate graph untouched.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


VERSION = "reviewed_tree_candidate_v1"
PENDING = "PENDING_MANUAL_REVIEW"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _require_review_confirmation(review: dict[str, Any]) -> dict[str, dict[str, str]]:
    required_flags = (
        "confirmed_carotid_anatomy",
        "confirmed_cca_ica_labels",
        "validated_lumen_boundary",
        "validated_normal_reference_segment",
    )
    if review.get("review_status") != "CONFIRMED":
        raise ValueError("manual review must have review_status=CONFIRMED")
    missing = [field for field in required_flags if review.get(field) is not True]
    if missing:
        raise ValueError(f"manual review gates are incomplete: {', '.join(missing)}")

    selected = review.get("selected_tracks")
    if not isinstance(selected, dict):
        raise ValueError("manual review must contain selected_tracks")
    normalized: dict[str, dict[str, str]] = {}
    for side in ("image_left", "image_right"):
        side_selection = selected.get(side)
        if not isinstance(side_selection, dict):
            raise ValueError(f"selected_tracks.{side} is missing")
        normalized[side] = {}
        for segment in ("CCA", "ICA"):
            track_id = side_selection.get(segment)
            if not isinstance(track_id, str) or not track_id.strip() or track_id == PENDING:
                raise ValueError(f"selected_tracks.{side}.{segment} is not a concrete track ID")
            normalized[side][segment] = track_id
    return normalized


def _track_index(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    tracks = payload.get("tracks")
    if not isinstance(tracks, list):
        raise ValueError("four_vessel_candidates_v3.json has no tracks list")
    result: dict[str, dict[str, Any]] = {}
    for track in tracks:
        if not isinstance(track, dict) or not isinstance(track.get("id"), str):
            continue
        result[str(track["id"])] = track
    return result


def _endpoint(point: dict[str, Any]) -> dict[str, Any]:
    return {
        "series_index": int(point["series_index"]),
        "x_px": float(point["x_px"]),
        "y_px": float(point["y_px"]),
        "diameter_proxy_mm": float(point.get("diameter_proxy_mm", 0.0)),
    }


def build(result_dir: Path, review_file: Path, output_file: Path | None = None) -> Path:
    result_dir = result_dir.resolve()
    review_file = review_file.resolve()
    result = _read_json(result_dir / "result.json")
    review = _read_json(review_file)
    source = result.get("source") or {}
    if review.get("case_id") != source.get("case_id"):
        raise ValueError("manual review case_id does not match result source")
    if review.get("series_uid") != source.get("series_uid"):
        raise ValueError("manual review series_uid does not match result source")
    selections = _require_review_confirmation(review)
    tracks = _track_index(_read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json"))

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    selected_track_records: list[dict[str, Any]] = []
    for side in ("image_left", "image_right"):
        selected = selections[side]
        side_tracks: dict[str, dict[str, Any]] = {}
        for segment in ("CCA", "ICA"):
            track_id = selected[segment]
            track = tracks.get(track_id)
            if track is None:
                raise ValueError(f"selected track does not exist: {track_id}")
            if track.get("side") != side or track.get("segment") != segment or track.get("role") != "target":
                raise ValueError(f"selected track metadata mismatch: {track_id}")
            points = track.get("points")
            if not isinstance(points, list) or len(points) < 2:
                raise ValueError(f"selected track has insufficient points: {track_id}")
            side_tracks[segment] = track

        cca = side_tracks["CCA"]
        ica = side_tracks["ICA"]
        cca_points = cca["points"]
        ica_points = ica["points"]
        bifurcation = _endpoint(cca_points[-1])
        ica_start = _endpoint(ica_points[0])
        if bifurcation["series_index"] != ica_start["series_index"]:
            raise ValueError(f"CCA/ICA tracks are not joined at a common slice: {side}")

        prefix = side.replace("image_", "")
        nodes.extend(
            [
                {
                    "node_id": f"{prefix}_cca_start",
                    "tree_role": "root",
                    "anatomical_label": "CCA",
                    "track_id": cca["id"],
                    "source_centerline_sample": _endpoint(cca_points[0]),
                },
                {
                    "node_id": f"{prefix}_bifurcation",
                    "tree_role": "bifurcation_candidate",
                    "anatomical_label": "carotid_bifurcation_candidate",
                    "track_id": cca["id"],
                    "source_centerline_sample": bifurcation,
                },
                {
                    "node_id": f"{prefix}_ica_end",
                    "tree_role": "branch_endpoint",
                    "anatomical_label": "ICA",
                    "track_id": ica["id"],
                    "source_centerline_sample": _endpoint(ica_points[-1]),
                },
            ]
        )
        edges.extend(
            [
                {
                    "edge_id": f"{prefix}_cca_to_bifurcation",
                    "start_node": f"{prefix}_cca_start",
                    "end_node": f"{prefix}_bifurcation",
                    "track_id": cca["id"],
                    "point_count": len(cca_points),
                    "length_mm": float(cca.get("span_mm_proxy", 0.0)),
                    "status": "REVIEW_SELECTED",
                },
                {
                    "edge_id": f"{prefix}_bifurcation_to_ica",
                    "start_node": f"{prefix}_bifurcation",
                    "end_node": f"{prefix}_ica_end",
                    "track_id": ica["id"],
                    "point_count": len(ica_points),
                    "length_mm": float(ica.get("span_mm_proxy", 0.0)),
                    "status": "REVIEW_SELECTED",
                },
            ]
        )
        selected_track_records.extend(
            {
                "side": side,
                "segment": segment,
                "track_id": side_tracks[segment]["id"],
                "point_count": len(side_tracks[segment]["points"]),
            }
            for segment in ("CCA", "ICA")
        )

    try:
        review_ref = review_file.relative_to(result_dir).as_posix()
    except ValueError as exc:
        raise ValueError("manual review must be inside result_dir") from exc
    payload = {
        "version": VERSION,
        "status": "PASS",
        "graph_type": "tree_candidate",
        "topology": "bilateral_cca_ica_tree_candidate",
        "anatomy_gate_status": "PASS",
        "source_binding": {
            "case_id": source.get("case_id"),
            "series_uid": source.get("series_uid"),
            "selected_sop_count": len(source.get("selected_sop_uids", [])),
        },
        "review_provenance": {
            "review_file": review_ref,
            "reviewer_ref": review.get("reviewer_ref"),
            "review_status": review.get("review_status"),
        },
        "selected_tracks": selected_track_records,
        "nodes": nodes,
        "edges": edges,
        "gates": {
            "manual_carotid_anatomy": {"status": "PASS"},
            "manual_cca_ica_labels": {"status": "PASS"},
            "selected_track_provenance": {"status": "PASS"},
            "bilateral_cca_ica_topology": {"status": "PASS"},
        },
        "warnings": [
            "This is a reviewer-selected candidate tree, not an independent medical diagnosis.",
            "ECA is intentionally not required for this promotion path.",
        ],
    }
    output_file = (output_file or result_dir / "03_graph" / "reviewed_tree_candidate.json").resolve()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--review-file", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(build(args.result_dir, args.review_file, args.output))


if __name__ == "__main__":
    main()
