"""Run the automatic v4 candidate-tree MVP without manual UID or seed input."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

MEASUREMENT_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = MEASUREMENT_ROOT.parents[2]
RULER_ROOT = MEASUREMENT_ROOT.parents[1]
TOOLS_ROOT = RULER_ROOT / "tools"
sys.path.insert(0, str(MEASUREMENT_ROOT))
sys.path.insert(0, str(TOOLS_ROOT))

from auto_carotid_locator_v3 import locate_bilateral_candidates  # noqa: E402
from candidate_graph_v4 import build_candidate_graph, candidate_graph_dict  # noqa: E402
from lumen_centerline_v3 import clean_lumen_candidate, extract_track_centerline  # noqa: E402
from stenosis_measurement_v3 import calculate_formal_stenosis, sample_orthogonal_profiles  # noqa: E402
from volume_io_v3 import read_exact_series, reconstruct_volume, volume_index_dict  # noqa: E402
from resolve_target_series_v4 import resolve  # noqa: E402
from render_target_mvp_v4_review import render  # noqa: E402
from generate_target_mvp_v4_3d_viewer import HTML_TEMPLATE, build_payload  # noqa: E402


VERSION = "target_mvp_v4"
NOT_EVALUABLE = "NOT_EVALUABLE"


def _json_default(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Object is not JSON serializable: {type(value).__name__}")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_candidate_viewer(result_dir: Path, output_path: Path) -> None:
    """Generate the review HTML from the result written by this execution."""
    payload = json.dumps(build_payload(result_dir), ensure_ascii=False, separators=(",", ":"))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(HTML_TEMPLATE.replace("__PAYLOAD__", payload), encoding="utf-8")


def _decorate_centerline(centerline: Any, records: list[Any]) -> None:
    for point in centerline.points:
        index = int(point["voxel_zyx"][0])
        if 0 <= index < len(records):
            point["source_sop_uid"] = records[index].sop_instance_uid
            point["source_file"] = records[index].path
            point["series_uid"] = records[index].series_uid
        else:
            point["source_sop_uid"] = None
            point["source_file"] = None
            point["series_uid"] = None


def _decorate_profile(profile: Any, records: list[Any]) -> None:
    for row in profile.rows:
        index = int(row["source_series_index"])
        if 0 <= index < len(records):
            row["source_sop_uid"] = records[index].sop_instance_uid
            row["source_file"] = records[index].path
            row["series_uid"] = records[index].series_uid


def _track_dict(track: Any) -> dict[str, Any] | None:
    return asdict(track) if track is not None else None


def _final_payload(final: Any) -> dict[str, Any]:
    payload = asdict(final)
    candidate_minimum = payload.pop("minimum_lumen_diameter_mm", None)
    candidate_location = payload.pop("minimum_location", None)
    payload["candidate_minimum_diameter_mm"] = candidate_minimum
    payload["candidate_minimum_location"] = candidate_location
    if payload["status"] != "PASS":
        payload["minimum_lumen_diameter_mm"] = None
        payload["minimum_location"] = None
    return payload


def _stage_dirs(output: Path) -> dict[str, Path]:
    names = ("00_source", "01_volume", "02_candidates", "03_graph", "04_measurement", "05_review", "06_final")
    directories = {name: output / name for name in names}
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)
    return directories


def _stop_at_resolution(output: Path, resolution: dict[str, Any]) -> dict[str, Any]:
    _write_json(output / "00_source" / "series_resolution.json", resolution)
    result = {
        "version": VERSION,
        "status": NOT_EVALUABLE,
        "release_level": "L0_source_ready",
        "candidate_status": NOT_EVALUABLE,
        "anatomy_status": NOT_EVALUABLE,
        "formal_status": NOT_EVALUABLE,
        "source": {"series_resolution_status": resolution.get("status")},
        "stages": [
            {"stage": "M0_source_binding", "status": resolution.get("status", NOT_EVALUABLE), "output": "00_source/series_resolution.json"},
            {"stage": "M1_full_3d_reconstruction", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M2_automatic_candidate_localization", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M3_candidate_graph", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M4_centerline_measurement", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M5_review_evidence", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M6_formal_evidence_gate", "status": NOT_EVALUABLE, "output": None},
        ],
        "required_gates_missing": ["unique_target_series"],
        "warnings": ["Series resolution did not produce one unique eligible series; processing stopped before 3D reconstruction."],
    }
    _write_json(output / "result.json", result)
    return result


def run(args: argparse.Namespace, config: dict[str, Any]) -> dict[str, Any]:
    output = Path(args.output_dir).resolve()
    stage_dirs = _stage_dirs(output)
    resolution = resolve(Path(args.scan_dir), minimum_slices=int(args.minimum_slices), minimum_score_margin=float(args.minimum_score_margin))
    if resolution["status"] != "PASS" or not resolution.get("selected"):
        return _stop_at_resolution(output, resolution)

    selected = resolution["selected"]
    series_uid = str(selected["series_uid"])
    records, counters = read_exact_series(Path(args.scan_dir), series_uid)
    source = {
        "case_id": args.case_id,
        "patient_id": records[0].patient_id,
        "series_uid": series_uid,
        "series_description": records[0].series_description,
        "ordered_series_slice_count": len(records),
        "selected_sop_uids": [record.sop_instance_uid for record in records],
        "seed_file": None,
        "manual_carotid_coordinate": None,
        "legacy_curve_csv": None,
        "localization_input": "complete_reconstructed_3d_series",
        "localization_method": "automatic_3d_bilateral_candidate_search",
        "dicom_files_seen": counters.get("dicom_files_seen", 0),
        "series_resolution_status": resolution["status"],
    }
    manifest = {
        "version": VERSION,
        "status": "PASS",
        "source": source,
        "series_resolution": resolution,
        "read_counters": counters,
        "records": [
            {
                "series_index": index,
                "sop_instance_uid": record.sop_instance_uid,
                "file": record.path,
                "position_mm": record.position_mm,
                "rows": record.rows,
                "columns": record.columns,
            }
            for index, record in enumerate(records)
        ],
    }
    _write_json(stage_dirs["00_source"] / "series_manifest.json", manifest)
    _write_json(stage_dirs["00_source"] / "series_resolution.json", resolution)

    volume, volume_index = reconstruct_volume(records, int(config["xy_stride"]))
    _write_json(stage_dirs["01_volume"] / "volume_index.json", volume_index_dict(volume_index))
    np.savez_compressed(stage_dirs["01_volume"] / "volume.npz", volume=volume)

    localization_config = {**config, "candidate_pixel_spacing_mm": float(volume_index.spacing_zyx_mm[1])}
    localization = locate_bilateral_candidates(volume, volume_index.spacing_zyx_mm, localization_config)
    automatic_tracks = [track for track in (localization.left, localization.right) if track is not None]
    candidate_track_sets = {
        "image_left": [track for track in [localization.left, *localization.alternatives.get("image_left", [])] if track is not None],
        "image_right": [track for track in [localization.right, *localization.alternatives.get("image_right", [])] if track is not None],
    }
    cleaned = clean_lumen_candidate(localization.mask, volume_index.spacing_zyx_mm, config)
    np.savez_compressed(stage_dirs["02_candidates"] / "candidate_mask.npz", mask=cleaned.mask)
    centerline = extract_track_centerline(automatic_tracks, volume_index.spacing_zyx_mm, volume.shape)
    _decorate_centerline(centerline, records)
    hypotheses_payload = {
        "version": VERSION,
        "status": localization.status,
        "source": source,
        "hypotheses": [
            {
                "hypothesis_id": f"{side}_{'primary' if index == 0 else f'alternative_{index}'}",
                "side": side,
                "track_role": "primary" if index == 0 else "alternative",
                "track": _track_dict(track),
                "status": "CANDIDATE_ONLY",
                "anatomical_label": "UNVERIFIED",
            }
            for side, tracks in candidate_track_sets.items()
            for index, track in enumerate(tracks)
        ],
        "gates": localization.gates,
        "rejected_confounds": localization.rejected_confounds,
        "mask_voxels": int(cleaned.mask.sum()),
    }
    _write_json(stage_dirs["02_candidates"] / "candidate_hypotheses.json", hypotheses_payload)
    _write_json(
        stage_dirs["02_candidates"] / "candidate_mask.json",
        {
            "version": VERSION,
            "status": cleaned.status,
            "component_count": cleaned.component_count,
            "mask_voxels": int(cleaned.mask.sum()),
            "rejected_components": cleaned.rejected_components,
            "source": source,
        },
    )

    graph = build_candidate_graph(
        centerline,
        candidate_track_sets,
        slice_spacing_mm=float(volume_index.spacing_zyx_mm[0]),
        minimum_branch_overlap_mm=float(config.get("minimum_branch_track_span_mm", 20.0)),
    )
    _write_json(stage_dirs["03_graph"] / "candidate_tree.json", candidate_graph_dict(graph))
    _write_csv(stage_dirs["04_measurement"] / "centerline_points.csv", centerline.points)
    _write_json(
        stage_dirs["04_measurement"] / "centerline_graph.json",
        {
            "version": VERSION,
            "status": centerline.status,
            "component_count": centerline.component_count,
            "point_count": len(centerline.points),
            "edge_count": len(centerline.edges),
            "edges": centerline.edges,
            "source": source,
        },
    )
    profile = sample_orthogonal_profiles(cleaned.mask, centerline, volume_index.spacing_zyx_mm, config)
    _decorate_profile(profile, records)
    _write_csv(stage_dirs["04_measurement"] / "diameter_profile.csv", profile.rows)
    _write_json(
        stage_dirs["04_measurement"] / "profile_summary.json",
        {"version": VERSION, "status": profile.status, "gates": profile.gates, "warnings": profile.warnings, "source": source},
    )

    overview_path = stage_dirs["05_review"] / "candidate_geometry_overview.png"
    axial_coverage_path = stage_dirs["05_review"] / "axial_coverage.png"
    review_images = render(output, overview_path, axial_coverage_path)
    review_manifest = {
        "version": VERSION,
        "status": "PASS" if all(Path(path).exists() for path in review_images.values()) else NOT_EVALUABLE,
        "images": review_images,
        "source": source,
        "review_scope": "candidate_geometry_only",
    }
    _write_json(stage_dirs["05_review"] / "review_manifest.json", review_manifest)

    tree_config = {**config, "slice_spacing_mm": float(volume_index.spacing_zyx_mm[0])}
    final = calculate_formal_stenosis(profile, graph, tree_config)
    final_payload = _final_payload(final)
    _write_json(stage_dirs["06_final"] / "final_measurement.json", final_payload)

    release_level = "L1.5_candidate_tree_review" if graph.status == "PASS" and review_manifest["status"] == "PASS" else "L1_candidate_geometry"
    stages = [
        {"stage": "M0_source_binding", "status": "PASS", "output": "00_source/series_manifest.json"},
        {"stage": "M1_full_3d_reconstruction", "status": "PASS", "output": "01_volume/volume_index.json"},
        {"stage": "M2_automatic_candidate_localization", "status": "PASS" if automatic_tracks else NOT_EVALUABLE, "output": "02_candidates/candidate_hypotheses.json"},
        {"stage": "M3_candidate_graph", "status": graph.status, "output": "03_graph/candidate_tree.json", "detail": graph.graph_type},
        {"stage": "M4_centerline_measurement", "status": "PASS" if centerline.status == "PASS" and profile.status == "PASS" else NOT_EVALUABLE, "output": "04_measurement/diameter_profile.csv"},
        {"stage": "M5_review_evidence", "status": review_manifest["status"], "output": "05_review/review_manifest.json"},
        {"stage": "M6_formal_evidence_gate", "status": final.status, "output": "06_final/final_measurement.json"},
    ]
    result = {
        "version": VERSION,
        "status": final.status,
        "release_level": release_level,
        "candidate_status": localization.status,
        "anatomy_status": graph.anatomy_gate_status,
        "formal_status": final.status,
        "source": source,
        "stages": stages,
        "required_gates_missing": final.required_gates_missing,
        "artifacts": {
            "series_manifest": "00_source/series_manifest.json",
            "series_resolution": "00_source/series_resolution.json",
            "volume_index": "01_volume/volume_index.json",
            "volume": "01_volume/volume.npz",
            "candidate_hypotheses": "02_candidates/candidate_hypotheses.json",
            "candidate_mask": "02_candidates/candidate_mask.npz",
            "candidate_graph": "03_graph/candidate_tree.json",
            "centerline": "04_measurement/centerline_points.csv",
            "diameter_profile": "04_measurement/diameter_profile.csv",
            "review_manifest": "05_review/review_manifest.json",
            "candidate_viewer": "05_review/candidate_3d_viewer_v3.html",
            "final_measurement": "06_final/final_measurement.json",
        },
        "warnings": final.warnings + graph.warnings + profile.warnings,
    }
    _write_json(output / "result.json", result)
    viewer_path = stage_dirs["05_review"] / "candidate_3d_viewer_v3.html"
    _write_candidate_viewer(output, viewer_path)
    review_manifest["viewer_html"] = str(viewer_path)
    review_manifest["status"] = "PASS" if viewer_path.exists() and review_manifest["status"] == "PASS" else NOT_EVALUABLE
    _write_json(stage_dirs["05_review"] / "review_manifest.json", review_manifest)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--scan-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--minimum-slices", type=int, default=100)
    parser.add_argument("--minimum-score-margin", type=float, default=5.0)
    parser.add_argument(
        "--config",
        default=str(RULER_ROOT / "carotid-stenosis" / "config" / "target-mvp-v4.json"),
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    payload = json.loads(Path(args.config).read_text(encoding="utf-8"))
    config = payload.get("defaults", payload)
    result = run(args, config)
    print(json.dumps({"status": result["status"], "release_level": result["release_level"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
