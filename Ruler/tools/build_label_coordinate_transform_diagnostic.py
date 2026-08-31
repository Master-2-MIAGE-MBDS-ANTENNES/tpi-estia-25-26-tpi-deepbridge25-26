"""Compare candidate/label coordinate transforms without asserting anatomy."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT_ROOT = ROOT / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_ROOT))

from label_identity_audit_v1 import load_nifti_mask_zyx, track_label_support  # noqa: E402


VERSION = "label_coordinate_transform_diagnostic_v1"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _transform_track(track: dict[str, Any], *, height: int, width: int, transform: str, xy_stride: float) -> dict[str, Any]:
    copy = dict(track)
    points = []
    for point in track.get("points", []):
        item = dict(point)
        y = int(round(float(point["y_px"]) * xy_stride))
        x = int(round(float(point["x_px"]) * xy_stride))
        if transform in {"flip_x", "flip_xy"}:
            x = width - 1 - x
        if transform in {"flip_y", "flip_xy"}:
            y = height - 1 - y
        item["y_px"] = y
        item["x_px"] = x
        points.append(item)
    copy["points"] = points
    return copy


def _label_sources(result_dir: Path) -> dict[str, Path]:
    manifest = _read_json(result_dir / "08_totalsegmentator" / "run_manifest.json")
    return {
        str(name): result_dir / str(path)
        for name, path in (manifest.get("required_label_sources") or {}).items()
        if isinstance(name, str) and isinstance(path, str)
    }


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    graph = _read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    sources = _label_sources(result_dir)
    shape = tuple(int(value) for value in volume_index.get("label_mask_shape_zyx", [1230, 512, 512]))
    height, width = shape[1], shape[2]
    xy_stride = float(volume_index.get("xy_stride", 2.0))
    tracks = {
        (str(track.get("side")), str(track.get("segment"))): track
        for track in graph.get("tracks", [])
        if isinstance(track, dict)
    }
    transforms = ("direct", "flip_x", "flip_y", "flip_xy")
    assignments = (
        {"image_left": "left", "image_right": "right"},
        {"image_left": "right", "image_right": "left"},
    )
    label_cache: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for transform in transforms:
        for assignment in assignments:
            supports: dict[str, float | None] = {}
            values: list[float] = []
            for image_side, anatomical_side in assignment.items():
                for segment in ("CCA", "ICA"):
                    track = tracks.get((image_side, segment))
                    label_name = (
                        f"common_carotid_artery_{anatomical_side}"
                        if segment == "CCA"
                        else f"internal_carotid_artery_{anatomical_side}"
                    )
                    label_path = sources.get(label_name)
                    if track is None or label_path is None or not label_path.is_file():
                        support = None
                    else:
                        if label_name not in label_cache:
                            label_cache[label_name] = load_nifti_mask_zyx(label_path)
                        transformed = _transform_track(
                            track,
                            height=height,
                            width=width,
                            transform=transform,
                            xy_stride=xy_stride,
                        )
                        support = float(
                            track_label_support(
                                transformed,
                                label_cache[label_name],
                                xy_scale=(1.0, 1.0),
                                xy_radius=4,
                                z_radius=1,
                            )["support_rate"]
                        )
                    supports[f"{image_side}.{segment}"] = support
                    if support is not None:
                        values.append(support)
            rows.append(
                {
                    "transform": transform,
                    "assignment": assignment,
                    "score": round(sum(values) / len(values), 6) if values else 0.0,
                    "track_support": supports,
                    "all_target_tracks_above_0_6": bool(values) and all(value >= 0.6 for value in values),
                    "medical_identity_confirmed": False,
                }
            )
    rows.sort(key=lambda row: row["score"], reverse=True)
    best = rows[0] if rows else None
    second_score = rows[1]["score"] if len(rows) > 1 else 0.0
    stable = bool(best and best["all_target_tracks_above_0_6"] and best["score"] - second_score >= 0.1)
    payload = {
        "version": VERSION,
        "status": "SUPPORTING_TRANSFORM_ONLY" if best else "NOT_EVALUABLE",
        "best_score": best["score"] if best else 0.0,
        "assignment_margin": round((best["score"] if best else 0.0) - second_score, 6),
        "selected_engineering_transform": best["transform"] if stable else None,
        "selected_engineering_assignment": best["assignment"] if stable else None,
        "selection_is_medical_confirmation": False,
        "rows": rows,
        "limitation": "coordinatescandidate,cannotconfirm CCA/ICA reviewidentity;hasstill requiresnative CTA MPR review.",
    }
    output = (output or result_dir / "05_review" / "label_coordinate_transform_diagnostic_v1.json").resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
