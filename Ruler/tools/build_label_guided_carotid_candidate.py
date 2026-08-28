"""Build a review-only label-guided raw-HU component candidate.

For every native TotalSegmentator CCA/ICA label slice, this tool selects the
nearest arterial HU component on the downsampled CT grid.  It never fills a
missing slice and never changes the primary automatic graph.  The purpose is
to test whether the current failure is component selection rather than absent
source evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT_ROOT = ROOT / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_ROOT))

from four_vessel_search_v3 import _arterial_components, _global_frames  # noqa: E402
from label_identity_audit_v1 import load_nifti_mask_zyx  # noqa: E402


VERSION = "label_guided_carotid_candidate_v2"
TARGETS = (
    ("left", "CCA", "common_carotid_artery_left"),
    ("right", "CCA", "common_carotid_artery_right"),
    ("left", "ICA", "internal_carotid_artery_left"),
    ("right", "ICA", "internal_carotid_artery_right"),
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _nearest_component(components: list[Any], cy: float, cx: float, max_distance_px: float) -> tuple[Any | None, float | None]:
    candidates = []
    for component in components:
        distance = float(np.hypot(float(component.y_px) - cy, float(component.x_px) - cx))
        if distance <= max_distance_px:
            candidates.append((distance, -float(component.component_score), component))
    if not candidates:
        return None, None
    distance, _, component = min(candidates, key=lambda item: (item[0], item[1]))
    return component, distance


def _nearest_component_to_label_mask(
    components: list[Any],
    label_yx: np.ndarray,
    max_distance_px: float,
) -> tuple[Any | None, float | None]:
    """Choose a raw component by distance to any label voxel, not its centroid."""

    if not components or label_yx.size == 0:
        return None, None
    tree = cKDTree(np.asarray(label_yx, dtype=float))
    candidates = []
    for component in components:
        distance = float(tree.query([[float(component.y_px), float(component.x_px)]], k=1)[0][0])
        if distance <= max_distance_px:
            candidates.append((distance, -float(component.component_score), component))
    if not candidates:
        return None, None
    distance, _, component = min(candidates, key=lambda item: (item[0], item[1]))
    return component, distance


def _build_track(
    volume: np.ndarray,
    label_mask: np.ndarray,
    side: str,
    segment: str,
    label_name: str,
    frames: dict[int, Any],
    components_by_z: dict[int, list[Any]],
    xy_stride: int,
    spacing_zyx_mm: tuple[float, float, float],
    max_distance_px: float,
) -> dict[str, Any]:
    spacing_z = spacing_zyx_mm[0]
    points: list[dict[str, Any]] = []
    label_z = np.flatnonzero(label_mask.any(axis=(1, 2)))
    frame_z = [int(z) for z in sorted(frames) if label_mask[z].any()]
    for z in frame_z:
        y, x = np.where(label_mask[z])
        label_yx = np.column_stack((y / xy_stride, x / xy_stride))
        component, distance = _nearest_component_to_label_mask(components_by_z.get(z, []), label_yx, max_distance_px)
        if component is None:
            continue
        points.append(
            {
                "series_index": int(z),
                "x_px": round(float(component.x_px), 6),
                "y_px": round(float(component.y_px), 6),
                "source": "raw_ct_hu_component_nearest_native_label_voxel",
                "label_anchor_distance_px": round(float(distance), 6),
                "component_score": round(float(component.component_score), 6),
                "component_area_px": int(component.area_px),
            }
        )
    first = int(label_z[0]) if len(label_z) else None
    last = int(label_z[-1]) if len(label_z) else None
    selected_z = [int(point["series_index"]) for point in points]
    missing_in_frames = int(len([z for z in frame_z if z not in selected_z]))
    return {
        "id": f"{side}_{segment.lower()}_label_guided_candidate",
        "side": f"anatomical_{side}",
        "segment": segment,
        "role": "label_guided_raw_hu_candidate",
        "status": "LABEL_GUIDED_CANDIDATE_REVIEW",
        "point_count": len(points),
        "label_series_range": [first, last],
        "candidate_series_range": [selected_z[0], selected_z[-1]] if selected_z else [None, None],
        "candidate_span_mm": round((selected_z[-1] - selected_z[0]) * spacing_z, 6) if selected_z else 0.0,
        "frame_count_with_label": len(frame_z),
        "missing_candidate_frames": missing_in_frames,
        "points": points,
        "source_label": label_name,
        "medical_identity_confirmed": False,
    }


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    manifest = _read_json(result_dir / "08_totalsegmentator" / "run_manifest.json")
    source_map = manifest.get("required_label_sources", {})
    config = _read_json(ROOT / "carotid-stenosis" / "config" / "four-vessel-search-v3.json")
    xy_stride = int(volume_index.get("xy_stride", 1))
    spacing = tuple(float(value) for value in volume_index["spacing_zyx_mm"])
    stride = max(1, int(config.get("z_stride", 4)))
    frames = _global_frames(volume, stride, float(config.get("bone_hu", 1400.0)))
    components_by_z = {
        z: _arterial_components(volume[z], z, frames[z], {**config, "volume_length": volume.shape[0], "spacing_z_mm": spacing[0]})
        for z in frames
    }
    max_distance_px = float(config.get("label_guided_max_distance_px", 8.0))
    tracks = []
    for side, segment, label_name in TARGETS:
        relative = source_map.get(label_name)
        if not relative:
            raise ValueError(f"Missing source mapping for {label_name}")
        label_mask = load_nifti_mask_zyx(result_dir / relative)
        tracks.append(
            _build_track(
                volume,
                label_mask,
                side,
                segment,
                label_name,
                frames,
                components_by_z,
                xy_stride,
                spacing,
                max_distance_px,
            )
        )
    return {
        "version": VERSION,
        "status": "SUPPORTING_ONLY",
        "case_id": result_dir.name,
        "method": {
            "name": "nearest_raw_hu_component_to_any_native_label_voxel",
            "candidate_centerline_used": False,
            "interpolation_used": False,
            "primary_candidate_replaced": False,
            "max_label_anchor_distance_px": max_distance_px,
            "z_stride": stride,
            "xy_stride": xy_stride,
        },
        "tracks": tracks,
        "limitations": [
            "label review,A label candidate cannot independently establish medical identity.",
            "hasreviewslicereviewmissing,baselineorreview.",
            "reviewslicesonlyreviewcomponentSelectreview,reviewcoverage 03_graph/four_vessel_candidates_v3.json.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build(args.result_dir, args.output)
    output = (args.output or args.result_dir / "05_review" / "label_guided_carotid_candidate_v2.json").resolve()
    _write_json(output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
