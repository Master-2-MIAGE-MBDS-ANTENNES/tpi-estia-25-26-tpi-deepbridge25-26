"""Build a reproducible CTA MPR packet for CCA/ICA identity review."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


MEASUREMENT_ROOT = Path(__file__).resolve().parents[1] / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_ROOT))

from label_identity_audit_v1 import load_nifti_mask_zyx  # noqa: E402


VERSION = "cca_ica_mpr_review_v1"
PLANES = ("axial", "coronal", "sagittal")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _point_source(
    point: dict[str, Any],
    *,
    xy_stride: float,
    volume_shape_zyx: tuple[int, int, int],
) -> list[int]:
    z = int(round(float(point["series_index"])))
    y = int(round(float(point["y_px"]) * xy_stride))
    x = int(round(float(point["x_px"]) * xy_stride))
    depth, height, width = volume_shape_zyx
    return [
        max(0, min(depth - 1, z)),
        max(0, min(height - 1, y)),
        max(0, min(width - 1, x)),
    ]


def _track_map(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(track.get("id")): track
        for track in graph.get("tracks", [])
        if isinstance(track, dict) and track.get("id")
    }


def _window(center: list[int], shape: tuple[int, int, int], half: tuple[int, int, int]) -> dict[str, list[int]]:
    result = {}
    for name, value, size, radius in zip(("z", "y", "x"), center, shape, half):
        result[name] = [max(0, value - radius), min(size, value + radius + 1)]
    return result


def build_review_manifest(
    graph: dict[str, Any],
    audit: dict[str, Any],
    *,
    volume_shape_zyx: tuple[int, int, int],
    spacing_zyx_mm: tuple[float, float, float],
    xy_stride: float = 1.0,
    case_id: str | None = None,
) -> dict[str, Any]:
    """Create node coordinates and review windows without asserting anatomy."""

    tracks = _track_map(graph)
    nodes: list[dict[str, Any]] = []
    origin_status = (audit.get("origin_continuity") or {}).get("status")
    upstream_origin_status = (
        origin_status
        if origin_status == "SUPPORTING_ORIGIN_CONTINUITY"
        else "NOT_EVALUABLE"
    )
    for side in ("left", "right"):
        cca = tracks.get(f"{side}_cca_candidate")
        ica = tracks.get(f"{side}_ica_candidate")
        if not cca or not ica or not cca.get("points") or not ica.get("points"):
            continue
        side_audit = ((audit.get("origin_continuity") or {}).get("sides") or {}).get(f"image_{side}") or {}
        label_chain = side_audit.get("label_chain") if isinstance(side_audit, dict) else {}
        upstream_direction = label_chain.get("upstream_direction_hypothesis") if isinstance(label_chain, dict) else None
        origin = _point_source(cca["points"][0], xy_stride=xy_stride, volume_shape_zyx=volume_shape_zyx)
        bifurcation = _point_source(cca["points"][-1], xy_stride=xy_stride, volume_shape_zyx=volume_shape_zyx)
        nodes.append(
            {
                "nodeId": f"{side}_cca_ica_identity_review",
                "side": side,
                "origin": {
                    "candidate_track": cca["id"],
                    "source_zyx": origin,
                    "series_index": int(origin[0]),
                    "role": "candidate_lower_anchor",
                    "label": "CCA Candidate lower anchor(origin)",
                    "is_true_anatomical_origin": False,
                },
                "bifurcation": {
                    "parent_track": cca["id"],
                    "child_track": ica["id"],
                    "source_zyx": bifurcation,
                    "series_index": int(bifurcation[0]),
                },
                "coverage": {
                    "candidate_track_series_range": [
                        int(cca["points"][0]["series_index"]),
                        int(cca["points"][-1]["series_index"]),
                    ],
                    "upstream_origin_status": upstream_origin_status,
                    "requires_upstream_extension": True,
                    "upstream_direction_hypothesis": upstream_direction or "UNKNOWN",
                    "note": "CurrentCandidate trackreviewcoverageaortareview/brachiocephalic trunk,pointspoints.",
                },
                "mpr": {
                    "planes": list(PLANES),
                    "origin_window_zyx": _window(origin, volume_shape_zyx, (24, 48, 48)),
                    "bifurcation_window_zyx": _window(bifurcation, volume_shape_zyx, (24, 48, 48)),
                    "upstream_coverage_required": True,
                    "display_window": "vascular_bone_suppressed",
                    "spacing_zyx_mm": [float(value) for value in spacing_zyx_mm],
                },
                "review_questions": [
                    "native CTA isaortareview/brachiocephalic trunkcontinuousreview CCA candidate reviewlumen？current reviewpointsispoints,notoriginpoints.",
                    "review CCA with ICA startisreviewlumenbifurcation？",
                    "ICA candidateisreviewcranialreviewlumenreview？",
                ],
                "review_requirements": [
                    {"key": "cca_upstream_origin", "status": "PENDING", "evidence": "upstream coverage MPR + origin MPR"},
                    {"key": "cca_ica_bifurcation", "status": "PENDING", "evidence": "bifurcation MPR"},
                    {"key": "ica_cranial_continuity", "status": "PENDING", "evidence": "bifurcation MPR + cranial CTA continuation"},
                    {"key": "lumen_boundary", "status": "PENDING", "evidence": "source CTA window"},
                ],
                "medical_identity_confirmed": False,
            }
        )
    return {
        "version": VERSION,
        "status": "PENDING_SOURCE_IMAGE_REVIEW" if nodes else "NOT_EVALUABLE",
        "case_id": case_id or graph.get("caseId"),
        "nodes": nodes,
        "source_grid": {
            "volume_shape_zyx": [int(value) for value in volume_shape_zyx],
            "candidate_to_volume_xy_scale": float(xy_stride),
            "volume_to_label_xy_scale": 2.0,
            "mapping": "candidate and volume x/y share the 256x256 grid; label masks use a separate 2x mapping",
        },
        "identity_audit_status": audit.get("status"),
        "medical_identity_confirmed": False,
        "formal_result": None,
        "limitation": "MPR images are review aids. The CCA first point is a candidate lower anchor, not a confirmed anatomical origin; an upstream extension review is required before anatomy confirmation.",
    }


def _gray(array: np.ndarray, low: float = -200.0, high: float = 900.0) -> Image.Image:
    values = np.clip(np.asarray(array, dtype=np.float32), low, high)
    values = ((values - low) / max(high - low, 1.0) * 255.0).astype(np.uint8)
    return Image.fromarray(values, mode="L").convert("RGB")


def _resize(array: np.ndarray, size: tuple[int, int]) -> Image.Image:
    return _gray(array).resize(size, Image.Resampling.BILINEAR)


def _vascular_gray(array: np.ndarray, low: float = 120.0, high: float = 1050.0, bone_cutoff: float = 1100.0) -> Image.Image:
    """Render CTA lumen contrast while suppressing the highest bone values."""

    values = np.asarray(array, dtype=np.float32)
    values = np.where(values >= bone_cutoff, low, values)
    values = np.clip(values, low, high)
    values = ((values - low) / max(high - low, 1.0) * 255.0).astype(np.uint8)
    return Image.fromarray(values, mode="L").convert("RGB")


def _resize_vascular(array: np.ndarray, size: tuple[int, int]) -> Image.Image:
    return _vascular_gray(array).resize(size, Image.Resampling.BILINEAR)


def _vascular_mip(array: np.ndarray, axis: int, bone_cutoff: float = 1100.0, background: float = 120.0) -> np.ndarray:
    """Suppress bone before projection; suppressing after MIP is too late."""

    values = np.asarray(array, dtype=np.float32)
    values = np.where(values >= bone_cutoff, background, values)
    return np.max(values, axis=axis)


def _draw_crosshair(image: Image.Image, x: int, y: int, color: tuple[int, int, int] = (255, 220, 30)) -> None:
    draw = ImageDraw.Draw(image)
    draw.line((x, 0, x, image.height - 1), fill=color, width=2)
    draw.line((0, y, image.width - 1, y), fill=color, width=2)


def _to_volume_grid(mask: np.ndarray, shape: tuple[int, int, int]) -> np.ndarray:
    """Map a native label mask onto the 256x256 CTA grid without interpolation."""

    if tuple(mask.shape) == tuple(shape):
        return mask.astype(bool, copy=False)
    if mask.shape[0] != shape[0] or mask.shape[1] % shape[1] or mask.shape[2] % shape[2]:
        raise ValueError(f"label mask shape {mask.shape} cannot map to volume shape {shape}")
    y_factor = mask.shape[1] // shape[1]
    x_factor = mask.shape[2] // shape[2]
    reshaped = mask.reshape(shape[0], shape[1], y_factor, shape[2], x_factor)
    return reshaped.any(axis=(2, 4))


def _overlay_mask(image: Image.Image, mask: np.ndarray, color: tuple[int, int, int], alpha: float = 0.72) -> Image.Image:
    """Overlay a nearest-neighbour label projection while preserving CTA context."""

    base = np.asarray(image.convert("RGB"), dtype=np.float32)
    overlay = np.asarray(color, dtype=np.float32)
    mask_array = np.asarray(mask, dtype=bool)
    if mask_array.shape != base.shape[:2]:
        mask_image = Image.fromarray((mask_array.astype(np.uint8) * 255), mode="L").resize(
            (base.shape[1], base.shape[0]), Image.Resampling.NEAREST
        )
        mask_array = np.asarray(mask_image, dtype=np.uint8) > 0
    base[mask_array] = base[mask_array] * (1.0 - alpha) + overlay * alpha
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")


def _overlay_labels(
    image: Image.Image,
    projections: list[tuple[np.ndarray, tuple[int, int, int]]],
    tile: tuple[int, int],
) -> Image.Image:
    for projection, color in projections:
        image = _overlay_mask(image, projection, color)
    return image


def _draw_legend(canvas: Image.Image, labels: list[tuple[str, tuple[int, int, int]]], x: int, y: int) -> None:
    draw = ImageDraw.Draw(canvas)
    for offset, (label, color) in enumerate(labels):
        y0 = y + offset * 16
        draw.rectangle((x, y0, x + 10, y0 + 10), fill=color)
        draw.text((x + 15, y0 - 2), label, fill=(240, 248, 250))


def _project_candidate_path(
    image: Image.Image,
    points: np.ndarray,
    *,
    plane: str,
    center: tuple[int, int, int],
    bounds: tuple[int, int, int, int, int, int],
    color: tuple[int, int, int],
    tile: tuple[int, int],
) -> Image.Image:
    """Project a candidate path onto one MPR tile in the source volume grid."""
    if points.size == 0:
        return image
    z, y, x = center
    z0, z1, y0, y1, x0, x1 = bounds
    points = np.asarray(points, dtype=float)
    if plane == "axial":
        visible = points[np.abs(points[:, 0] - z) <= 1.0]
        coords = [(point[2], point[1]) for point in visible]
        x_min, x_max, y_min, y_max = x0, x1 - 1, y0, y1 - 1
    elif plane == "coronal":
        visible = points[(points[:, 0] >= z0) & (points[:, 0] < z1) & (points[:, 1] >= y0) & (points[:, 1] < y1)]
        coords = [(point[1], point[0]) for point in visible]
        x_min, x_max, y_min, y_max = y0, y1 - 1, z0, z1 - 1
    else:
        visible = points[(points[:, 0] >= z0) & (points[:, 0] < z1) & (points[:, 2] >= x0) & (points[:, 2] < x1)]
        coords = [(point[2], point[0]) for point in visible]
        x_min, x_max, y_min, y_max = x0, x1 - 1, z0, z1 - 1
    if len(coords) == 0:
        return image
    width, height = tile
    projected = [
        (
            int(round((u - x_min) / max(x_max - x_min, 1) * (width - 1))),
            int(round((v - y_min) / max(y_max - y_min, 1) * (height - 1))),
        )
        for u, v in coords
    ]
    draw = ImageDraw.Draw(image)
    if len(projected) >= 2:
        draw.line(projected, fill=color, width=3, joint="curve")
    for point in projected:
        draw.ellipse((point[0] - 3, point[1] - 3, point[0] + 3, point[1] + 3), fill=color)
    return image


def _render_node_image(
    volume: np.ndarray,
    node: dict[str, Any],
    kind: str,
    output_path: Path,
    label_masks: dict[str, np.ndarray] | None = None,
    candidate_paths: dict[str, np.ndarray] | None = None,
) -> None:
    center = node[kind]["source_zyx"]
    z, y, x = center
    depth, height, width = volume.shape
    z0, z1 = max(0, z - 24), min(depth, z + 25)
    y0, y1 = max(0, y - 48), min(height, y + 49)
    x0, x1 = max(0, x - 48), min(width, x + 49)
    tile = (360, 320)
    axial = _resize_vascular(volume[z, y0:y1, x0:x1], tile)
    coronal = _resize_vascular(_vascular_mip(volume[z0:z1, y0:y1, max(0, x - 1):min(width, x + 2)], axis=2), tile)
    sagittal = _resize_vascular(_vascular_mip(volume[z0:z1, max(0, y - 1):min(height, y + 2), x0:x1], axis=1), tile)
    labels = label_masks or {}
    visible_labels = ["CCA"] if kind == "origin" else ["CCA", "ICA"]
    colors = {"CCA": (52, 220, 255), "ICA": (255, 105, 190)}
    axial_projections = []
    coronal_projections = []
    sagittal_projections = []
    for segment in visible_labels:
        mask = labels.get(segment)
        if mask is None:
            continue
        axial_projections.append((mask[z, y0:y1, x0:x1], colors[segment]))
        coronal_projections.append((mask[z0:z1, y0:y1, max(0, x - 1):min(width, x + 2)].any(axis=2), colors[segment]))
        sagittal_projections.append((mask[z0:z1, max(0, y - 1):min(height, y + 2), x0:x1].any(axis=1), colors[segment]))
    axial = _overlay_labels(axial, axial_projections, tile)
    coronal = _overlay_labels(coronal, coronal_projections, tile)
    sagittal = _overlay_labels(sagittal, sagittal_projections, tile)
    path_colors = {"CCA": (255, 170, 40), "ICA": (245, 125, 255)}
    path_bounds = (z0, z1, y0, y1, x0, x1)
    for segment, path in (candidate_paths or {}).items():
        if segment not in path_colors:
            continue
        axial = _project_candidate_path(axial, path, plane="axial", center=(z, y, x), bounds=path_bounds, color=path_colors[segment], tile=tile)
        coronal = _project_candidate_path(coronal, path, plane="coronal", center=(z, y, x), bounds=path_bounds, color=path_colors[segment], tile=tile)
        sagittal = _project_candidate_path(sagittal, path, plane="sagittal", center=(z, y, x), bounds=path_bounds, color=path_colors[segment], tile=tile)
    axial_x = int(round((x - x0) / max(x1 - x0 - 1, 1) * (tile[0] - 1)))
    axial_y = int(round((y - y0) / max(y1 - y0 - 1, 1) * (tile[1] - 1)))
    coronal_x = int(round((y - y0) / max(y1 - y0 - 1, 1) * (tile[0] - 1)))
    coronal_y = int(round((z - z0) / max(z1 - z0 - 1, 1) * (tile[1] - 1)))
    sagittal_x = int(round((x - x0) / max(x1 - x0 - 1, 1) * (tile[0] - 1)))
    sagittal_y = int(round((z - z0) / max(z1 - z0 - 1, 1) * (tile[1] - 1)))
    _draw_crosshair(axial, axial_x, axial_y)
    _draw_crosshair(coronal, coronal_x, coronal_y)
    _draw_crosshair(sagittal, sagittal_x, sagittal_y)
    canvas = Image.new("RGB", (tile[0] * 3, tile[1] + 28), (10, 20, 28))
    canvas.paste(axial, (0, 28))
    canvas.paste(coronal, (tile[0], 28))
    canvas.paste(sagittal, (tile[0] * 2, 28))
    draw = ImageDraw.Draw(canvas)
    kind_label = "candidate_lower_anchor" if kind == "origin" else kind
    draw.text((8, 7), f"{node['side']} {kind_label}  z/y/x={center}", fill=(240, 248, 250))
    for index, label in enumerate(("axial", "coronal", "sagittal")):
        draw.text((index * tile[0] + 8, 30), label, fill=(255, 220, 30))
    _draw_legend(
        canvas,
        [(f"{segment} label", colors[segment]) for segment in visible_labels]
        + [("CCA/ICA Candidate track", (255, 170, 40))],
        8,
        tile[1] - 48,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)


def _render_upstream_coverage_image(
    volume: np.ndarray,
    node: dict[str, Any],
    output_path: Path,
    label_masks: dict[str, np.ndarray] | None = None,
) -> dict[str, list[int]]:
    """Render a wide MIP window so the CCA lower anchor is not mistaken for origin."""

    z, y, x = (int(value) for value in node["origin"]["source_zyx"])
    depth, height, width = volume.shape
    # The current case runs from the neck candidate toward decreasing series
    # indices. Keep the fallback symmetric if a future case has the reverse order.
    direction = str((node.get("coverage") or {}).get("upstream_direction_hypothesis") or "UNKNOWN")
    if direction == "toward_decreasing_series":
        z0, z1 = 0, min(depth, z + 25)
    elif direction == "toward_increasing_series":
        z0, z1 = max(0, z - 25), depth
    else:
        # Do not silently claim full upstream coverage when direction is unknown.
        z0, z1 = max(0, z - 256), min(depth, z + 257)
    y0, y1 = max(0, y - 112), min(height, y + 113)
    x0, x1 = max(0, x - 112), min(width, x + 113)
    tile = (520, 320)
    axial = _resize_vascular(volume[z, y0:y1, x0:x1], tile)
    coronal = _resize_vascular(_vascular_mip(volume[z0:z1, y0:y1, :], axis=2), tile)
    sagittal = _resize_vascular(_vascular_mip(volume[z0:z1, :, x0:x1], axis=1), tile)
    cca_mask = (label_masks or {}).get("CCA")
    if cca_mask is not None:
        axial = _overlay_mask(axial, cca_mask[z, y0:y1, x0:x1], (52, 220, 255))
        coronal = _overlay_mask(coronal, cca_mask[z0:z1, y0:y1, :].any(axis=2), (52, 220, 255))
        sagittal = _overlay_mask(sagittal, cca_mask[z0:z1, :, x0:x1].any(axis=1), (52, 220, 255))
    axial_x = int(round((x - x0) / max(x1 - x0 - 1, 1) * (tile[0] - 1)))
    axial_y = int(round((y - y0) / max(y1 - y0 - 1, 1) * (tile[1] - 1)))
    coronal_x = int(round((y - y0) / max(y1 - y0 - 1, 1) * (tile[0] - 1)))
    coronal_y = int(round((z - z0) / max(z1 - z0 - 1, 1) * (tile[1] - 1)))
    sagittal_x = int(round((x - x0) / max(x1 - x0 - 1, 1) * (tile[0] - 1)))
    sagittal_y = int(round((z - z0) / max(z1 - z0 - 1, 1) * (tile[1] - 1)))
    for image, cross_x, cross_y in (
        (axial, axial_x, axial_y),
        (coronal, coronal_x, coronal_y),
        (sagittal, sagittal_x, sagittal_y),
    ):
        _draw_crosshair(image, cross_x, cross_y, color=(255, 120, 40))
    canvas = Image.new("RGB", (tile[0] * 3, tile[1] + 34), (10, 20, 28))
    canvas.paste(axial, (0, 34))
    canvas.paste(coronal, (tile[0], 34))
    canvas.paste(sagittal, (tile[0] * 2, 34))
    draw = ImageDraw.Draw(canvas)
    draw.text((8, 7), f"{node['side']} upstream coverage  z={z}  range={z0}:{z1}  {direction}  orange=lower anchor", fill=(240, 248, 250))
    for index, label in enumerate(("axial anchor", "coronal MIP", "sagittal MIP")):
        draw.text((index * tile[0] + 8, 36), label, fill=(255, 160, 60))
    _draw_legend(canvas, [("CCA label", (52, 220, 255))], 8, tile[1] - 32)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)
    return {"z": [int(z0), int(z1)], "y": [int(y0), int(y1)], "x": [int(x0), int(x1)]}


def render_packet(
    result_dir: Path,
    output_dir: Path,
    *,
    graph: dict[str, Any],
    audit: dict[str, Any],
    volume_index: dict[str, Any],
) -> dict[str, Any]:
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    spacing = tuple(float(value) for value in volume_index["spacing_zyx_mm"])
    volume_xy_scale = 1.0
    packet = build_review_manifest(
        graph,
        audit,
        volume_shape_zyx=tuple(int(value) for value in volume.shape),
        spacing_zyx_mm=spacing,
        xy_stride=volume_xy_scale,
        case_id=result_dir.name,
    )
    source_map = json.loads((result_dir / "08_totalsegmentator" / "run_manifest.json").read_text(encoding="utf-8")).get("required_label_sources", {})
    label_masks_by_side: dict[str, dict[str, np.ndarray]] = {}
    for side in ("left", "right"):
        label_masks_by_side[side] = {}
        for segment, label_name in (("CCA", f"common_carotid_artery_{side}"), ("ICA", f"internal_carotid_artery_{side}")):
            relative = source_map.get(label_name)
            if not relative:
                continue
            label_masks_by_side[side][segment] = _to_volume_grid(
                load_nifti_mask_zyx(result_dir / relative),
                tuple(int(value) for value in volume.shape),
            )
    for node in packet["nodes"]:
        side_masks = label_masks_by_side.get(str(node.get("side")), {})
        side_name = str(node.get("side"))
        candidate_paths = {}
        for segment, track_id in (("CCA", f"{side_name}_cca_candidate"), ("ICA", f"{side_name}_ica_candidate")):
            track = _track_map(graph).get(track_id)
            if not track:
                continue
            candidate_paths[segment] = np.asarray(
                [
                    [
                        float(point["series_index"]),
                        float(point["y_px"]) * volume_xy_scale,
                        float(point["x_px"]) * volume_xy_scale,
                    ]
                    for point in track.get("points", [])
                ],
                dtype=float,
            )
        for kind in ("origin", "bifurcation"):
            image_path = output_dir / f"{node['side']}_{kind}_mpr.png"
            _render_node_image(volume, node, kind, image_path, side_masks, candidate_paths)
            node.setdefault("images", {})[kind] = image_path.name
        upstream_path = output_dir / f"{node['side']}_upstream_coverage_mpr.png"
        upstream_window = _render_upstream_coverage_image(volume, node, upstream_path, side_masks)
        node.setdefault("mpr", {})["upstream_coverage_window_zyx"] = upstream_window
        node.setdefault("images", {})["upstream_coverage"] = upstream_path.name
    asset_integrity = {
        "algorithm": "sha256",
        "files": {
            path.name: {
                "sha256": _sha256(path),
                "bytes": path.stat().st_size,
            }
            for path in sorted(output_dir.glob("*_mpr.png"))
            if path.is_file()
        },
    }
    packet["asset_integrity"] = asset_integrity
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "review_manifest.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
    return packet


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result_dir = args.result_dir
    graph = json.loads((result_dir / "03_graph" / "four_vessel_candidates_v3.json").read_text(encoding="utf-8"))
    audit = json.loads((result_dir / "03_graph" / "label_identity_audit_v1.json").read_text(encoding="utf-8"))
    volume_index = json.loads((result_dir / "01_volume" / "volume_index.json").read_text(encoding="utf-8"))
    print(json.dumps(render_packet(result_dir, args.output_dir, graph=graph, audit=audit, volume_index=volume_index), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
