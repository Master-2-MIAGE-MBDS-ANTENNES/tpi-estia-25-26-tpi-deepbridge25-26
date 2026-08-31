"""Build real body-surface parameter variants and a switchable review page."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from build_three_route_comparison_viewer import (
    cropped_surface_payload,
    read_json,
    required_label_geometry,
    surface_policy,
)


MORPHOLOGY_PARAMETERS = (
    ("CCA continuityreview", "RULER_CCA_CONTINUITY_MM", ("0", "0.5", "1.0", "1.5", "2.0")),
    ("ICA continuityreview", "RULER_ICA_CONTINUITY_MM", ("0", "0.5", "1.0", "1.5", "2.0")),
    ("CCA morphologyreview", "RULER_CCA_EXPANSION_MM", ("0", "0.5", "1.0", "1.5", "2.0")),
    ("ICA morphologyreview", "RULER_ICA_EXPANSION_MM", ("0", "0.5", "1.0", "1.5", "2.0")),
    ("CCA/ICA review", "RULER_CAROTID_FUSION_MM", ("0", "0.5", "1.0", "1.5", "2.0")),
)
CONSTRUCTION_VERSION = 3

VARIANTS: dict[str, dict[str, str]] = {"baseline": {}}
for _, key, values in MORPHOLOGY_PARAMETERS:
    prefix = key.removeprefix("RULER_").lower()
    for index, value in enumerate(values[1:], start=1):
        VARIANTS[f"{prefix}_{index}"] = {key: value}


def geometry_fingerprint(surface: dict) -> str:
    """Hash quantized vertices independent of VTK point ordering."""
    points = np.asarray(surface["points"], dtype=np.float32).reshape(-1, 3)
    quantized = np.rint(points * 1000.0).astype(np.int32)
    order = np.lexsort((quantized[:, 2], quantized[:, 1], quantized[:, 0]))
    return hashlib.sha256(quantized[order].tobytes()).hexdigest()


def geometry_validation(surface: dict, baseline: dict, sample_limit: int = 12000) -> dict:
    """Measure a variant against baseline without assuming matching vertex order."""
    points = np.asarray(surface["points"], dtype=np.float32).reshape(-1, 3)
    baseline_points = np.asarray(baseline["points"], dtype=np.float32).reshape(-1, 3)
    triangles = np.asarray(surface["triangles"], dtype=np.int64).reshape(-1, 3)
    baseline_triangles = np.asarray(baseline["triangles"], dtype=np.int64).reshape(-1, 3)

    def sample(values: np.ndarray) -> np.ndarray:
        if len(values) <= sample_limit:
            return values
        return values[np.linspace(0, len(values) - 1, sample_limit, dtype=np.int64)]

    sampled = sample(points)
    sampled_baseline = sample(baseline_points)
    # Query sampled points against the complete opposite surface. Building the
    # trees from sampled clouds would measure sampling sparsity as geometry
    # displacement and systematically overstate the difference.
    forward = cKDTree(baseline_points).query(sampled, workers=-1)[0]
    backward = cKDTree(points).query(sampled_baseline, workers=-1)[0]
    distances = np.concatenate((forward, backward))
    extent = np.ptp(points, axis=0)
    baseline_extent = np.ptp(baseline_points, axis=0)
    fingerprint = geometry_fingerprint(surface)
    baseline_fingerprint = geometry_fingerprint(baseline)
    point_delta_pct = 100.0 * (len(points) - len(baseline_points)) / len(baseline_points)
    triangle_delta_pct = 100.0 * (len(triangles) - len(baseline_triangles)) / len(baseline_triangles)
    p95_mm = float(np.percentile(distances, 95))
    different = fingerprint != baseline_fingerprint
    passed = different and (
        abs(point_delta_pct) >= 0.25
        or abs(triangle_delta_pct) >= 0.25
        or p95_mm >= 0.02
        or float(np.max(np.abs(extent - baseline_extent))) >= 0.02
    )
    return {
        "status": "PASS" if passed else "FAIL",
        "differentFromBaseline": different,
        "geometryFingerprint": fingerprint,
        "pointCount": int(len(points)),
        "triangleCount": int(len(triangles)),
        "pointCountDeltaPct": round(point_delta_pct, 3),
        "triangleCountDeltaPct": round(triangle_delta_pct, 3),
        "symmetricNearestP95Mm": round(p95_mm, 4),
        "bboxExtentMm": [round(float(value), 4) for value in extent],
        "maxBboxExtentDeltaMm": round(float(np.max(np.abs(extent - baseline_extent))), 4),
    }


def read_variant(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    prefix = "window.__rulerBodyVariant="
    if not text.startswith(prefix) or not text.endswith(";"):
        raise ValueError(f"invalid body variant payload: {path}")
    return json.loads(text[len(prefix) : -1])


def write_variant(path: Path, payload: dict) -> None:
    path.write_text(
        "window.__rulerBodyVariant="
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";",
        encoding="utf-8",
    )


def physical_ball(radius_mm: float, spacing: tuple[float, float, float]) -> np.ndarray | None:
    if radius_mm <= 0:
        return None
    radii = np.ceil(radius_mm / np.asarray(spacing)).astype(int)
    grid = np.ogrid[
        -radii[0] : radii[0] + 1,
        -radii[1] : radii[1] + 1,
        -radii[2] : radii[2] + 1,
    ]
    distance = (
        (grid[0] * spacing[0]) ** 2
        + (grid[1] * spacing[1]) ** 2
        + (grid[2] * spacing[2]) ** 2
    )
    return distance <= radius_mm**2


def physical_axis_line(radius_mm: float, spacing: tuple[float, float, float]) -> np.ndarray | None:
    """Create a z-axis line for directional continuity, not radial expansion."""
    if radius_mm <= 0:
        return None
    half_length = max(1, int(np.ceil(radius_mm / float(spacing[0]))))
    return np.ones((2 * half_length + 1, 1, 1), dtype=bool)


def local_morphology(mask: np.ndarray, structure: np.ndarray, operation: str) -> np.ndarray:
    """Run morphology in a padded label ROI instead of the whole CT volume."""
    coords = np.argwhere(mask)
    if coords.size == 0:
        return mask.copy()
    padding = np.asarray(structure.shape, dtype=int) // 2
    lower = np.maximum(coords.min(axis=0) - padding, 0)
    upper = np.minimum(coords.max(axis=0) + padding + 1, np.asarray(mask.shape))
    slices = tuple(slice(int(start), int(stop)) for start, stop in zip(lower, upper))
    local = mask[slices]
    if operation == "closing":
        transformed = ndimage.binary_closing(local, structure=structure)
    elif operation == "dilation":
        transformed = ndimage.binary_dilation(local, structure=structure)
    else:
        raise ValueError(f"unsupported morphology operation: {operation}")
    result = mask.copy()
    result[slices] = transformed
    return result


def apply_label_morphology(
    labels: dict[str, np.ndarray],
    spacing: tuple[float, float, float],
    settings: dict[str, str],
) -> np.ndarray:
    """Apply candidate-only CCA/ICA morphology before surface extraction.

    This is deliberately label based: it does not use centerlines, HU bridges,
    or the old repair layer. The output remains a candidate geometry and needs
    expert review before any medical interpretation.
    """
    masks = {name: mask.copy() for name, mask in labels.items()}

    def value(key: str) -> float:
        return float(settings.get(key, "0"))

    for side in ("left", "right"):
        cca_name = f"common_carotid_artery_{side}"
        ica_name = f"internal_carotid_artery_{side}"
        for name, continuity_key, expansion_key in (
            (cca_name, "RULER_CCA_CONTINUITY_MM", "RULER_CCA_EXPANSION_MM"),
            (ica_name, "RULER_ICA_CONTINUITY_MM", "RULER_ICA_EXPANSION_MM"),
        ):
            continuity = physical_axis_line(value(continuity_key), spacing)
            expansion = physical_ball(value(expansion_key), spacing)
            if continuity is not None:
                masks[name] = local_morphology(masks[name], continuity, "closing")
                # Closing alone can be a no-op when the label gap is smaller
                # than the current voxel grid. The paired local expansion
                # makes each numeric candidate an actual, inspectable body
                # geometry while remaining label-driven.
                masks[name] = local_morphology(masks[name], continuity, "dilation")
            if expansion is not None:
                masks[name] = local_morphology(masks[name], expansion, "dilation")

    fusion = physical_ball(value("RULER_CAROTID_FUSION_MM"), spacing)
    carotid_names = [
        "common_carotid_artery_left",
        "common_carotid_artery_right",
        "internal_carotid_artery_left",
        "internal_carotid_artery_right",
    ]
    carotid_mask = np.logical_or.reduce([masks[name] for name in carotid_names])
    if fusion is not None:
        carotid_mask = local_morphology(carotid_mask, fusion, "closing")
        carotid_mask = local_morphology(carotid_mask, fusion, "dilation")

    fixed_names = ["aorta", "brachiocephalic_trunk"]
    return np.logical_or.reduce([masks[name] for name in fixed_names] + [carotid_mask])


def build_variant(labels: dict[str, np.ndarray], spacing, origin, center, settings: dict[str, str]) -> dict:
    original = {key: os.environ.get(key) for key in settings}
    try:
        for key, value in settings.items():
            os.environ[key] = value
        policy = surface_policy()
        full_mask = apply_label_morphology(labels, spacing, settings)
        surface = cropped_surface_payload(full_mask, spacing, origin, center)
        return {
            "surface": surface,
            "policy": policy,
            "constructionMode": "TotalSegmentator labels + CCA/ICA candidate morphology",
            "constructionVersion": CONSTRUCTION_VERSION,
        }
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result_dir = args.result_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    volume = np.load(result_dir / "01_volume_highres" / "volume_fullres.npz", allow_pickle=False)["volume"]
    index = read_json(result_dir / "01_volume_highres" / "volume_fullres_index.json")
    spacing = tuple(float(value) for value in index["spacing_zyx_mm"])
    origin = tuple(float(value) for value in index["patient_coordinate_origin_mm"])
    center = (
        origin[0] + (volume.shape[2] - 1) * spacing[2] / 2,
        origin[1] + (volume.shape[1] - 1) * spacing[1] / 2,
        origin[2] + (volume.shape[0] - 1) * spacing[0] / 2,
    )
    labels, _ = required_label_geometry(result_dir, volume.shape)
    # Parameter experiments start from the same TotalSegmentator labels. Only
    # the selected CCA/ICA morphology changes; no centerline or repair layer is
    # allowed to enter the primary body.
    for name, settings in VARIANTS.items():
        path = output_dir / f"body_variant_{name}.js"
        payload = read_variant(path) if path.exists() else None
        if (
            payload is None
            or payload.get("constructionSettings") != settings
            or payload.get("constructionMode") != "TotalSegmentator labels + CCA/ICA candidate morphology"
            or payload.get("constructionVersion") != CONSTRUCTION_VERSION
        ):
            payload = build_variant(labels, spacing, origin, center, settings)
            payload["constructionSettings"] = settings
            write_variant(path, payload)

    baseline_surface = read_variant(output_dir / "body_variant_baseline.js")["surface"]
    manifest = {
        "source": "TotalSegmentator labels with isolated CCA/ICA candidate morphology",
        "variants": {},
    }
    for name in VARIANTS:
        path = output_dir / f"body_variant_{name}.js"
        payload = read_variant(path)
        validation = geometry_validation(payload["surface"], baseline_surface)
        if name == "baseline":
            validation["status"] = "BASELINE"
        payload["validation"] = validation
        path = output_dir / f"body_variant_{name}.js"
        write_variant(path, payload)
        manifest["variants"][name] = {
            "file": path.name,
            "settings": VARIANTS[name],
            "policy": payload["policy"],
            "validation": validation,
        }

    failed = [
        name
        for name, row in manifest["variants"].items()
        if name != "baseline" and row["validation"]["status"] != "PASS"
    ]
    if failed:
        raise RuntimeError("BODY_GEOMETRY_VARIANT_GATE_FAILED: " + ", ".join(failed))

    main_html = result_dir / "05_review" / "candidate_3d_viewer_v3.html"
    html = main_html.read_text(encoding="utf-8")
    html = re.sub(r'<section class="section" id="body-parameter-panel">.*?</section>', '', html, flags=re.S)
    html = re.sub(r'<script data-body-parameter-controller>.*?</script>', '', html, flags=re.S)
    controls = []
    for label, key, values in MORPHOLOGY_PARAMETERS:
        prefix = key.removeprefix("RULER_").lower()
        variants = ["baseline"] + [f"{prefix}_{index}" for index in range(1, len(values))]
        controls.append(
            f'<label>{label}:<input class="body-parameter" data-name="{label}" '
            f'data-values="{"|".join(values)}" data-variants="{",".join(variants)}" '
            f'type="range" min="0" max="{len(values) - 1}" step="1" value="0">'
            f'<span>{" -> ".join(values)} mm</span></label>'
        )
    panel = (
        '<section class="section" id="body-parameter-panel">'
        '<div class="section-title"><h2>Modelreviewparameterexperiment</h2></div>'
        '<p class="parameter-note">review CCA/ICA label reviewcontinuitycandidateparameter;review itemsreviewgeneratedModelreview.'
        'review,centerline revieworpointsrepair;resultstill requiresManual review.</p>'
        + ''.join(controls)
        + '<div id="body-variant-status" class="parameter-value">Current:baseline TotalSegmentator Model</div>'
        '</section>'
    )
    html = html.replace('</div></aside>', panel + '</div></aside>')
    script = '''<script data-body-parameter-controller>(function(){const root=location.pathname.replace(/[^\\/]*$/,'');const status=document.getElementById('body-variant-status');const sliders=[...document.querySelectorAll('.body-parameter')];if(!status||!window.__rulerViewerApi)return;let loading=false;let pending=null;let current='baseline';function selection(slider){const index=Number(slider.value);const values=slider.dataset.values.split('|');const variants=slider.dataset.variants.split(',');return {variant:variants[index],value:values[index],label:index===0?'baseline':'candidate review '+index};}function describe(slider){const selected=selection(slider);return slider.dataset.name+':'+selected.value+' mm('+selected.label+')';}function metrics(payload){const v=payload?.validation;if(!v)return 'validation data missing  /  FAIL';if(v.status==='BASELINE')return 'baselineModel';return 'reviewgate '+v.status+'  /  points '+v.pointCount.toLocaleString()+'('+v.pointCountDeltaPct+'%)  /  triangles '+v.triangleCount.toLocaleString()+'('+v.triangleCountDeltaPct+'%)  /  surface P95 '+v.symmetricNearestP95Mm+' mm';}function loadVariant(name,slider){if(loading){pending={name,slider};return;}loading=true;status.dataset.validation='LOADING';status.textContent='Loading reviewvalidationModelreview...';const tag=document.createElement('script');tag.src=root+'body_variant_'+name+'.js?v='+Date.now();tag.onload=()=>{const payload=window.__rulerBodyVariant;const ok=window.__rulerViewerApi.setPrimarySurface(payload.surface);current=name;status.textContent=ok?(slider?describe(slider)+'  /  ':'')+metrics(payload):'Modelreviewfailed  /  FAIL';status.dataset.validation=ok?(payload?.validation?.status||'FAIL'):'FAIL';tag.remove();loading=false;if(pending){const next=pending;pending=null;if(next.name!==current)loadVariant(next.name,next.slider);}};tag.onerror=()=>{status.textContent='Modelreview loadingfailed  /  FAIL';status.dataset.validation='FAIL';tag.remove();loading=false;pending=null;};document.head.appendChild(tag);}sliders.forEach(slider=>{slider.addEventListener('input',()=>{status.dataset.validation='PENDING';status.textContent=describe(slider)+';review loadingindependent review';});slider.addEventListener('change',()=>{sliders.forEach(other=>{if(other!==slider)other.value='0';});const selected=selection(slider);if(selected.variant===current){status.textContent=describe(slider)+'  /  current reviewLoaded';status.dataset.validation=selected.variant==='baseline'?'BASELINE':'PASS';return;}loadVariant(selected.variant,slider);});});})();</script>'''
    html = html.replace('</body>', script + '</body>')
    output_html = output_dir / "body_geometry_parameter_experiment.html"
    output_html.write_text(html, encoding="utf-8")
    (output_dir / "body_geometry_parameter_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for asset in ("three.min.js", "TrackballControls.js"):
        shutil.copy2(result_dir / "05_review" / asset, output_dir / asset)
    print(json.dumps({"output": str(output_html), "variants": list(VARIANTS)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
