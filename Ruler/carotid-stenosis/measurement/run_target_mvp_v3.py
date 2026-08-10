"""Run the automatic 3D-first carotid geometry MVP and write its audit package."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

MEASUREMENT_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = MEASUREMENT_ROOT.parents[2]
RULER_ROOT = MEASUREMENT_ROOT.parents[1]
sys.path.insert(0, str(MEASUREMENT_ROOT))

from auto_carotid_locator_v3 import locate_bilateral_candidates  # noqa: E402
from carotid_tree_v3 import build_carotid_tree  # noqa: E402
from lumen_centerline_v3 import clean_lumen_candidate, extract_track_centerline  # noqa: E402
from stenosis_measurement_v3 import calculate_formal_stenosis, sample_orthogonal_profiles  # noqa: E402
from volume_io_v3 import read_exact_series, reconstruct_volume, volume_index_dict  # noqa: E402


VERSION = "target_mvp_v3"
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


def _track_dict(track: Any) -> dict[str, Any] | None:
    return asdict(track) if track is not None else None


def _localization_dict(localization: Any, source: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": VERSION,
        "status": localization.status,
        "anatomy_gate_status": localization.anatomy_gate_status,
        "identity_gate_status": localization.identity_gate_status,
        "source": source,
        "left": _track_dict(localization.left),
        "right": _track_dict(localization.right),
        "alternatives": {
            side: [_track_dict(track) for track in tracks]
            for side, tracks in localization.alternatives.items()
        },
        "rejected_confounds": localization.rejected_confounds,
        "gates": localization.gates,
        "mask_voxels": int(localization.mask.sum()),
    }


def _decorate_centerline(centerline: Any, records: list[Any]) -> None:
    for point in centerline.points:
        index = int(point["voxel_zyx"][0])
        if not 0 <= index < len(records):
            point["source_sop_uid"] = None
            point["source_file"] = None
            continue
        point["source_sop_uid"] = records[index].sop_instance_uid
        point["source_file"] = records[index].path
        point["series_uid"] = records[index].series_uid


def _decorate_profile(profile: Any, records: list[Any]) -> None:
    for row in profile.rows:
        index = int(row["source_series_index"])
        if 0 <= index < len(records):
            row["source_sop_uid"] = records[index].sop_instance_uid
            row["source_file"] = records[index].path
            row["series_uid"] = records[index].series_uid


def _tree_dict(tree: Any) -> dict[str, Any]:
    return asdict(tree)


def _final_dict(final: Any) -> dict[str, Any]:
    return asdict(final)


def run(args: argparse.Namespace, config: dict[str, Any]) -> dict[str, Any]:
    output = Path(args.output_dir).resolve()
    stage_dirs = {
        name: output / name
        for name in (
            "00_source",
            "01_volume",
            "02_localization",
            "03_lumen",
            "04_centerline",
            "05_tree",
            "06_measurement",
            "07_final",
        )
    }
    for directory in stage_dirs.values():
        directory.mkdir(parents=True, exist_ok=True)

    records, counters = read_exact_series(Path(args.cab_dir), args.series_uid)
    source = {
        "case_id": args.case_id,
        "patient_id": records[0].patient_id,
        "series_uid": args.series_uid,
        "series_description": records[0].series_description,
        "ordered_series_slice_count": len(records),
        "selected_sop_uids": [record.sop_instance_uid for record in records],
        "seed_file": None,
        "localization_input": "complete_reconstructed_3d_series",
        "localization_method": "automatic_3d_bilateral_candidate_search",
        "dicom_files_seen": counters.get("dicom_files_seen", 0),
    }
    manifest = {
        "version": VERSION,
        "status": "PASS",
        "source": source,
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

    volume, volume_index = reconstruct_volume(records, int(config["xy_stride"]))
    _write_json(stage_dirs["01_volume"] / "volume_index.json", volume_index_dict(volume_index))
    np.savez_compressed(stage_dirs["01_volume"] / "volume.npz", volume=volume)

    localization_config = {
        **config,
        "candidate_pixel_spacing_mm": float(volume_index.spacing_zyx_mm[1]),
    }
    localization = locate_bilateral_candidates(volume, volume_index.spacing_zyx_mm, localization_config)
    _write_json(stage_dirs["02_localization"] / "candidate_tracks.json", _localization_dict(localization, source))

    cleaned = clean_lumen_candidate(localization.mask, volume_index.spacing_zyx_mm, config)
    np.savez_compressed(stage_dirs["03_lumen"] / "lumen_mask.npz", mask=cleaned.mask)
    _write_json(
        stage_dirs["03_lumen"] / "lumen_mask.json",
        {
            "version": VERSION,
            "status": cleaned.status,
            "component_count": cleaned.component_count,
            "mask_voxels": int(cleaned.mask.sum()),
            "rejected_components": cleaned.rejected_components,
            "source": source,
        },
    )

    automatic_tracks = [track for track in (localization.left, localization.right) if track is not None]
    centerline = extract_track_centerline(automatic_tracks, volume_index.spacing_zyx_mm, volume.shape)
    _decorate_centerline(centerline, records)
    _write_csv(stage_dirs["04_centerline"] / "centerline_points.csv", centerline.points)
    _write_json(
        stage_dirs["04_centerline"] / "centerline_graph.json",
        {
            "version": VERSION,
            "status": centerline.status,
            "component_count": centerline.component_count,
            "point_count": len(centerline.points),
            "edge_count": len(centerline.edges),
            "method": "automatic_candidate_track_centroids",
            "mask_skeleton_diagnostic": "03_lumen/lumen_mask.npz",
            "edges": centerline.edges,
            "source": source,
        },
    )

    profile = sample_orthogonal_profiles(cleaned.mask, centerline, volume_index.spacing_zyx_mm, config)
    _decorate_profile(profile, records)
    _write_csv(stage_dirs["06_measurement"] / "diameter_profile.csv", profile.rows)
    _write_json(
        stage_dirs["06_measurement"] / "profile_summary.json",
        {"version": VERSION, "status": profile.status, "gates": profile.gates, "warnings": profile.warnings, "source": source},
    )

    candidate_track_sets = {
        "image_left": [track for track in [localization.left, *localization.alternatives.get("image_left", [])] if track is not None],
        "image_right": [track for track in [localization.right, *localization.alternatives.get("image_right", [])] if track is not None],
    }
    tree_config = {**config, "slice_spacing_mm": float(volume_index.spacing_zyx_mm[0])}
    tree = build_carotid_tree(centerline, profile, tree_config, candidate_track_sets)
    _write_json(stage_dirs["05_tree"] / "carotid_tree.json", _tree_dict(tree))
    final = calculate_formal_stenosis(profile, tree, config)
    _write_json(stage_dirs["07_final"] / "final_measurement.json", _final_dict(final))

    stages = [
        {"stage": "T0_source_binding", "status": "PASS", "output": "00_source/series_manifest.json"},
        {"stage": "T1_full_3d_reconstruction", "status": "PASS", "output": "01_volume/volume_index.json"},
        {
            "stage": "T2_automatic_bilateral_candidates",
            "status": "PASS"
            if localization.left
            and localization.right
            and localization.left.status == "PASS"
            and localization.right.status == "PASS"
            and localization.gates.get("bilateral_pair_geometry", {}).get("status") == "PASS"
            else NOT_EVALUABLE,
            "output": "02_localization/candidate_tracks.json",
        },
        {
            "stage": "T3_automatic_carotid_anatomy_gate",
            "status": localization.identity_gate_status,
            "output": "02_localization/candidate_tracks.json",
            "detail": "Automatic candidate identity gate only; it is not a clinical anatomical confirmation.",
        },
        {"stage": "T4_lumen_mask_and_centerline", "status": centerline.status, "output": "04_centerline/centerline_points.csv"},
        {"stage": "T5_tree_topology", "status": tree.status, "output": "05_tree/carotid_tree.json"},
        {"stage": "T6_orthogonal_diameter_profile", "status": profile.status, "output": "06_measurement/diameter_profile.csv"},
        {"stage": "T7_formal_reference_and_stenosis", "status": final.status, "output": "07_final/final_measurement.json"},
        {"stage": "T8_audit_package", "status": "PASS", "output": "result.json"},
    ]
    result = {
        "version": VERSION,
        "status": final.status,
        "release_level": "L1_candidate_geometry" if final.status != "PASS" else "L2_formal_measurement",
        "source": source,
        "stages": stages,
        "required_gates_missing": final.required_gates_missing,
        "artifacts": {
            "series_manifest": "00_source/series_manifest.json",
            "volume_index": "01_volume/volume_index.json",
            "volume": "01_volume/volume.npz",
            "candidate_tracks": "02_localization/candidate_tracks.json",
            "lumen_mask": "03_lumen/lumen_mask.npz",
            "centerline": "04_centerline/centerline_points.csv",
            "tree": "05_tree/carotid_tree.json",
            "diameter_profile": "06_measurement/diameter_profile.csv",
            "final_measurement": "07_final/final_measurement.json",
        },
        "warnings": final.warnings + tree.warnings + profile.warnings,
    }
    _write_json(output / "result.json", result)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--cab-dir", required=True)
    parser.add_argument("--series-uid", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--config",
        default=str(RULER_ROOT / "carotid-stenosis" / "config" / "target-mvp-v3.json"),
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    if "defaults" in config:
        config = config["defaults"]
    result = run(args, config)
    print(json.dumps({"status": result["status"], "release_level": result["release_level"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
