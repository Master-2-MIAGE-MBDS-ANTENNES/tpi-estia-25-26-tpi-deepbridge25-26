"""Render v4 candidate geometry and axial coverage review images."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from build_three_route_comparison_viewer import (
    _translate_delivery_text,
    _translate_delivery_value,
    build_viewer,
)
from validate_cca_ica_review_matrix import validate_matrix

try:  # The canonical Harness injects this module through PYTHONPATH.
    from formal_entry_guard import require_harness_formal_entry
except ImportError:  # pragma: no cover - explicit temporary runs may use the repository alone.
    require_harness_formal_entry = None


def _copy_teacher_text_asset(source: Path, target: Path) -> None:
    """Copy a teacher-facing text asset after applying the delivery language policy."""
    target.parent.mkdir(parents=True, exist_ok=True)
    suffix = source.suffix.lower()
    if suffix == ".json":
        try:
            value = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            target.write_text(_translate_delivery_text(source.read_text(encoding="utf-8")), encoding="utf-8")
            return
        target.write_text(
            json.dumps(_translate_delivery_value(value), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return
    target.write_text(
        _translate_delivery_text(source.read_text(encoding="utf-8")),
        encoding="utf-8",
    )


def validate_viewer_manifest(manifest_path: Path) -> dict[str, object]:
    """Fail closed unless the HTML payload follows the registered DAG contract."""
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"BLOCKED_RENDERER_CONSTRAINT_GATE: invalid viewer manifest: {manifest_path}") from exc

    failures: list[str] = []
    label_catalog = manifest.get("labelCatalog")
    if not isinstance(label_catalog, list) or len(label_catalog) != 6:
        failures.append("labelCatalog must contain exactly six registered labels")
    if manifest.get("medicalIdentityConfirmed") is not False:
        failures.append("medicalIdentityConfirmed must remain false")
    if manifest.get("formalStenosisPercent") is not None:
        failures.append("formalStenosisPercent must remain null")

    layers = manifest.get("contextLayers")
    layer = layers[0] if isinstance(layers, list) and layers else None
    if not isinstance(layer, dict):
        failures.append("contextLayers must contain one primary arterial layer")
    else:
        pipeline = layer.get("surfacePipeline")
        if not isinstance(pipeline, dict) or pipeline.get("unifiedContinuityCandidate") is not True:
            failures.append("surfacePipeline.unifiedContinuityCandidate must be true")
        if not isinstance(pipeline, dict) or pipeline.get("unifiedContinuityCandidateSource") != "full_mask_single_surface_extraction":
            failures.append("unified continuity candidate must declare full-mask single-surface extraction")

        base = layer.get("baseLabelSurface")
        candidate = layer.get("continuityCandidateSurface")
        repair = layer.get("continuityRepairSurface")
        for name, surface in (("baseLabelSurface", base), ("continuityCandidateSurface", candidate)):
            if not isinstance(surface, dict) or int(surface.get("pointCount", 0)) <= 0 or int(surface.get("triangleCount", 0)) <= 0:
                failures.append(f"{name} must contain non-empty geometry")
        if not isinstance(candidate, dict) or candidate.get("mode") != "full_continuity_candidate_body":
            failures.append("continuityCandidateSurface.mode must be full_continuity_candidate_body")
        if not isinstance(candidate, dict) or candidate.get("defaultVisible") is not True:
            failures.append("continuityCandidateSurface.defaultVisible must be true")
        if not isinstance(candidate, dict) or candidate.get("candidateOnly") is not True:
            failures.append("continuityCandidateSurface.candidateOnly must be true")
        if not isinstance(repair, dict) or repair.get("defaultVisible") is not False:
            failures.append("continuityRepairSurface.defaultVisible must be false")

    if failures:
        raise RuntimeError("BLOCKED_RENDERER_CONSTRAINT_GATE: " + "; ".join(failures))
    return {
        "status": "passed",
        "contract": "html-dag-render-v1",
        "checks": [
            "six_label_catalog",
            "unified_continuity_candidate",
            "full_mask_single_surface_extraction",
            "base_and_candidate_geometry_non_empty",
            "repair_layer_hidden_by_default",
            "medical_identity_not_confirmed",
        ],
    }


def _gray(array: np.ndarray, low: float = -200.0, high: float = 800.0) -> Image.Image:
    clipped = np.clip(np.asarray(array, dtype=np.float32), low, high)
    values = ((clipped - low) / max(high - low, 1.0) * 255.0).astype(np.uint8)
    return Image.fromarray(values, mode="L").convert("RGB")


def _mask_overlay(image: Image.Image, mask: np.ndarray, color: tuple[int, int, int]) -> Image.Image:
    overlay = image.copy()
    resized_mask = Image.fromarray((np.asarray(mask, dtype=np.uint8) * 255), mode="L").resize(image.size, Image.Resampling.NEAREST)
    pixels = np.asarray(overlay).copy()
    active = np.asarray(resized_mask) > 0
    pixels[active] = (0.55 * pixels[active] + 0.45 * np.asarray(color)).astype(np.uint8)
    return Image.fromarray(pixels, mode="RGB")


def _hypothesis_color(hypothesis: dict, index: int) -> tuple[int, int, int]:
    if hypothesis.get("side") == "image_left":
        return (40, 210, 90) if hypothesis.get("track_role") == "primary" else (20, 150, 60)
    if hypothesis.get("side") == "image_right":
        return (60, 145, 255) if hypothesis.get("track_role") == "primary" else (35, 90, 190)
    palette = ((220, 90, 40), (180, 50, 170), (20, 170, 180))
    return palette[index % len(palette)]


def _hypothesis_points(hypothesis: dict) -> list[dict]:
    points = hypothesis.get("points")
    if isinstance(points, list):
        return points
    track = hypothesis.get("track")
    if isinstance(track, dict) and isinstance(track.get("points"), list):
        return track["points"]
    return []


def _draw_hypothesis(draw: ImageDraw.ImageDraw, points: list[dict], shape: tuple[int, int, int], mode: str, color: tuple[int, int, int], scale: int = 600) -> None:
    depth, height, width = shape
    for point in points:
        z = float(point["series_index"]) / max(depth - 1, 1)
        coordinate = float(point["x_px"] if mode == "coronal" else point["y_px"])
        extent = width if mode == "coronal" else height
        x = int(round(coordinate / max(extent - 1, 1) * (scale - 1)))
        y = int(round(z * (scale - 1)))
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color)


def _resize_axial(volume: np.ndarray, mask: np.ndarray, index: int, size: int = 360) -> Image.Image:
    image = _gray(volume[index]).resize((size, size))
    return _mask_overlay(image, mask[index], (235, 70, 70))


def render(result_dir: Path, overview_path: Path, axial_coverage_path: Path) -> dict[str, str]:
    volume = np.load(result_dir / "01_volume" / "volume.npz")["volume"]
    mask = np.load(result_dir / "02_candidates" / "candidate_mask.npz")["mask"].astype(bool)
    hypotheses_payload = json.loads((result_dir / "02_candidates" / "candidate_hypotheses.json").read_text(encoding="utf-8"))
    hypotheses = hypotheses_payload.get("hypotheses", [])

    axial_index = volume.shape[0] // 2
    axial = _resize_axial(volume, mask, axial_index, 600)
    coronal = _mask_overlay(_gray(np.max(volume, axis=1)).resize((600, 600)), np.max(mask, axis=1), (235, 70, 70))
    sagittal = _mask_overlay(_gray(np.max(volume, axis=2)).resize((600, 600)), np.max(mask, axis=2), (235, 70, 70))
    for image, mode in ((coronal, "coronal"), (sagittal, "sagittal")):
        draw = ImageDraw.Draw(image)
        for index, hypothesis in enumerate(hypotheses):
            _draw_hypothesis(draw, _hypothesis_points(hypothesis), volume.shape, mode, _hypothesis_color(hypothesis, index))
    canvas = Image.new("RGB", (1200, 1200), "white")
    canvas.paste(axial, (0, 0))
    canvas.paste(coronal, (600, 0))
    canvas.paste(sagittal, (0, 600))
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 12), f"axial z={axial_index}", fill=(255, 255, 0))
    draw.text((612, 12), "coronal MIP + candidate hypotheses", fill=(255, 255, 0))
    draw.text((12, 612), "sagittal MIP + candidate hypotheses", fill=(255, 255, 0))
    draw.text((612, 612), "red=mask; green=image-left; blue=image-right", fill=(20, 20, 20))
    overview_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(overview_path)

    depth = volume.shape[0]
    indices = sorted({0, max(0, depth // 4), depth // 2, min(depth - 1, (depth * 3) // 4), depth - 1})
    tile_size = 360
    coverage = Image.new("RGB", (tile_size * 3, tile_size * 2), "white")
    draw = ImageDraw.Draw(coverage)
    for tile, index in enumerate(indices[:6]):
        x = (tile % 3) * tile_size
        y = (tile // 3) * tile_size
        coverage.paste(_resize_axial(volume, mask, index, tile_size), (x, y))
        draw.text((x + 8, y + 8), f"z={index}", fill=(255, 255, 0))
    axial_coverage_path.parent.mkdir(parents=True, exist_ok=True)
    coverage.save(axial_coverage_path)
    return {"overview": str(overview_path), "axial_coverage": str(axial_coverage_path)}


def validate_review_matrix_if_present(result_dir: Path) -> dict[str, object]:
    """Fail closed when a generated review matrix exists but violates its contract."""

    matrix_path = result_dir / "05_review" / "cca_ica_review_matrix_v1.json"
    if not matrix_path.is_file():
        return {"status": "NOT_PRESENT", "path": str(matrix_path)}
    try:
        payload = json.loads(matrix_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"BLOCKED_REVIEW_MATRIX_CONTRACT: invalid matrix: {matrix_path}") from exc
    errors = validate_matrix(payload)
    if errors:
        raise RuntimeError("BLOCKED_REVIEW_MATRIX_CONTRACT: " + "; ".join(errors))
    return {"status": "passed", "path": str(matrix_path)}


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _case_measurements(result_dir: Path) -> dict[str, object]:
    result = _read_json(result_dir / "result.json")
    candidate = _read_json(result_dir / "05_review" / "candidate_stenosis_measurement.json")
    final = _read_json(result_dir / "06_final" / "final_measurement.json")
    sides: dict[str, object] = {}
    for side, payload in (candidate.get("sides") or {}).items():
        if not isinstance(payload, dict):
            continue
        minimum = payload.get("minimum") or {}
        reference = payload.get("reference_proxy") or {}
        sides[side] = {
            "candidate_status": payload.get("status"),
            "candidate_minimum_diameter_mm": minimum.get("equivalent_diameter_mm"),
            "candidate_reference_diameter_mm": reference.get("diameter_mm"),
            "candidate_stenosis_percent": payload.get("candidate_stenosis_percent"),
            "candidate_minimum_location": {
                "branch_label": minimum.get("branch_label"),
                "source_series_index": minimum.get("source_series_index"),
                "distance_along_centerline_mm": minimum.get("distance_along_centerline_mm"),
                "target_site": (payload.get("location_assessment") or {}).get("target_site"),
            },
            "formal_stenosis_percent": payload.get("formal_stenosis_percent"),
        }
    source = result.get("source") if isinstance(result.get("source"), dict) else {}
    return {
        "execution_status": "COMPLETED",
        "result_status": result.get("status"),
        "candidate_status": result.get("candidate_status"),
        "anatomy_status": result.get("anatomy_status"),
        "formal_status": result.get("formal_status"),
        "required_gates_missing": result.get("required_gates_missing") or [],
        "source": {
            "series_uid": source.get("series_uid"),
            "series_description": source.get("series_description"),
            "ordered_series_slice_count": source.get("ordered_series_slice_count"),
        },
        "sides": sides,
        "formal_measurement": {
            "stenosis_percent": final.get("stenosis_percent"),
            "reference_diameter_mm": final.get("reference_diameter_mm"),
            "minimum_lumen_diameter_mm": final.get("minimum_lumen_diameter_mm"),
            "minimum_location": final.get("minimum_location"),
        },
        "evidence": {
            "result": f"artifacts/target-mvp-v4/{result_dir.name}/result.json",
            "candidate_measurement": f"artifacts/target-mvp-v4/{result_dir.name}/05_review/candidate_stenosis_measurement.json",
            "final_measurement": f"artifacts/target-mvp-v4/{result_dir.name}/06_final/final_measurement.json",
            "viewer": f"reports/final-review/{result_dir.name}/candidate_3d_viewer_v3.html",
        },
    }


def build_cohort_result(cohort_root: Path, split_manifest: Path, output_path: Path, html_path: Path, csv_path: Path) -> dict[str, object]:
    manifest = _read_json(split_manifest)
    cases = list(manifest.get("development_cases") or []) + list(manifest.get("test_cases") or [])
    if len(cases) != 9:
        raise RuntimeError(f"BLOCKED_COHORT_CONTRACT: expected exactly 9 cases, found {len(cases)}")
    rows: list[dict[str, object]] = []
    for case in cases:
        case_id = str(case.get("case_id") or "")
        result_dir = cohort_root / case_id
        if (result_dir / "result.json").is_file():
            record = _case_measurements(result_dir)
        else:
            record = {
                "execution_status": "NOT_RUN",
                "result_status": "NOT_RUN",
                "candidate_status": None,
                "anatomy_status": None,
                "formal_status": None,
                "required_gates_missing": ["case_not_run"],
                "source": {},
                "sides": {},
                "formal_measurement": {},
                "evidence": {},
            }
        rows.append({
            "case_id": case_id,
            "patient_id": case.get("patient_id"),
            "split": "development" if case in (manifest.get("development_cases") or []) else "test",
            "scan_dir_name": case.get("scan_dir_name"),
            "target_series_uid": case.get("target_series_uid"),
            **record,
        })
    completed = [row for row in rows if row["execution_status"] == "COMPLETED"]
    formal = [row for row in rows if row["formal_status"] == "PASS"]
    payload = {
        "schema_version": "cohort_final_result_v1",
        "cohort_id": manifest.get("version", "mvp-patient-split-v1"),
        "purpose": "Unified candidate identification and stenosis review for nine cases",
        "medical_boundary": "Candidate values are not diagnoses; a formal stenosis percentage is allowed only after anatomy, lumen boundary, and normal reference gates pass.",
        "expected_case_count": 9,
        "generated_case_count": len(completed),
        "status": "READY_FOR_REVIEW" if len(completed) == 9 else "PARTIAL_PENDING_CASE_RUNS",
        "counts": {
            "total": len(rows),
            "completed": len(completed),
            "not_run": sum(row["execution_status"] == "NOT_RUN" for row in rows),
            "formal_pass": len(formal),
            "not_evaluable": sum(row["result_status"] == "NOT_EVALUABLE" for row in rows),
        },
        "cases": rows,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["case_id", "patient_id", "split", "execution_status", "result_status", "anatomy_status", "formal_status", "required_gates_missing", "left_candidate_stenosis_percent", "right_candidate_stenosis_percent"], extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **row,
                "required_gates_missing": ";".join(str(value) for value in row.get("required_gates_missing", [])),
                "left_candidate_stenosis_percent": (row.get("sides") or {}).get("image_left", {}).get("candidate_stenosis_percent"),
                "right_candidate_stenosis_percent": (row.get("sides") or {}).get("image_right", {}).get("candidate_stenosis_percent"),
            })
    html_rows = []
    for row in rows:
        left = (row.get("sides") or {}).get("image_left", {})
        right = (row.get("sides") or {}).get("image_right", {})
        html_rows.append("<tr>" + "".join(f"<td>{str(value) if value not in (None, []) else ''}</td>" for value in [row["case_id"], row["execution_status"], row["result_status"], row["anatomy_status"], left.get("candidate_stenosis_percent"), right.get("candidate_stenosis_percent"), row["formal_status"]]) + "</tr>")
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text("""<!doctype html><meta charset='utf-8'><title>Nine-Case Unified review</title><style>body{font:14px system-ui;margin:24px;color:#15202b}table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccd6df;padding:8px;text-align:left}th{background:#edf3f7}.note{padding:12px;background:#fff7d6}</style><h1>Nine-Case Unified Candidate review</h1><div class='note'>Candidate stenosis percentages are for review only. The formal stenosis percentage remains empty until the anatomy and reference-segment gates pass.</div><table><thead><tr><th>Case</th><th>Execution</th><th>Result</th><th>Anatomy status</th><th>Image-left candidate %</th><th>Image-right candidate %</th><th>Formal status</th></tr></thead><tbody>""" + "".join(html_rows) + "</tbody></table>", encoding="utf-8")
    return {"status": payload["status"], "output": str(output_path), "csv": str(csv_path), "html": str(html_path), "counts": payload["counts"]}


def main() -> None:
    if require_harness_formal_entry is not None:
        require_harness_formal_entry(__file__, "renderer")
    elif os.environ.get("DATAFLOW_EXECUTION_MODE") != "temporary":
        raise RuntimeError("FORMAL_EXECUTION_REQUIRES_HARNESS")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--overview", type=Path, required=True)
    parser.add_argument("--axial-coverage", type=Path, required=True)
    parser.add_argument("--cohort-root", type=Path)
    parser.add_argument("--cohort-manifest", type=Path)
    parser.add_argument("--cohort-output", type=Path)
    parser.add_argument("--cohort-html", type=Path)
    parser.add_argument("--cohort-csv", type=Path)
    args = parser.parse_args()
    images = render(args.result_dir, args.overview, args.axial_coverage)
    review_matrix = validate_review_matrix_if_present(args.result_dir)
    viewer = build_viewer(args.result_dir, args.result_dir / "05_review" / "candidate_3d_viewer_v3.html")
    viewer_constraints = validate_viewer_manifest(Path(viewer["manifest"]))
    review_dir = args.overview.parent
    review_dir.mkdir(parents=True, exist_ok=True)
    published_viewer = review_dir / "candidate_3d_viewer_v3.html"
    published_manifest = review_dir / "three_route_comparison_manifest.json"
    if published_viewer.resolve() != Path(viewer["output"]).resolve():
        shutil.copy2(viewer["output"], published_viewer)
    if published_manifest.resolve() != Path(viewer["manifest"]).resolve():
        shutil.copy2(viewer["manifest"], published_manifest)
    # Publish the complete browser runtime for this renderer invocation.  The
    # HTML shell references the payloads and current decision files locally;
    # copying only the shell would make a teacher preview silently reuse stale
    # assets from an earlier case run.
    for asset_name in (
        "three.min.js",
        "TrackballControls.js",
        "viewer_payload.js",
        "viewer_optional_payload.js",
        "evaluation_metrics.json",
        "review_decision.json",
    ):
        source = args.result_dir / "05_review" / asset_name
        if source.exists() and source.resolve() != (review_dir / asset_name).resolve():
            shutil.copy2(source, review_dir / asset_name)
    # Keep the teacher-facing audit links self-contained and language-clean.
    teacher_review_files = (
        "cca_ica_identity_validation_protocol_v1.md",
        "cca_ica_review_matrix_v1.json",
        "cca_ica_preexpert_validation_report_v1.json",
        "cca_ica_label_anchor_validation_v1.json",
        "label_coordinate_transform_diagnostic_v1.json",
        "label_carotid_baseline_v2.json",
        "label_carotid_ct_evidence_v1.json",
        "label_guided_carotid_candidate_v2.json",
        "cca_ica_engineering_candidate_validation_v1.json",
        "cca_ica_automatic_validation_decision_v1.json",
        "label_origin_chain_evidence_v1.json",
    )
    teacher_delivery_docs = []
    delivery_source_root = Path(__file__).resolve().parents[1] / "delivery"
    delivery_target_root = review_dir / "delivery"
    for asset_name in (
        "README.md",
        "submission-overview.md",
        "submission-conclusion.md",
        "route-status.md",
        "mvp-contract.md",
        "evaluation-status.md",
        "history-and-limitations.md",
    ):
        source = delivery_source_root / asset_name
        target = delivery_target_root / asset_name
        if not source.exists():
            raise FileNotFoundError(f"Missing teacher delivery document: {source}")
        _copy_teacher_text_asset(source, target)
        teacher_delivery_docs.append(str(target))
    review_source_root = args.result_dir / "05_review"
    for asset_name in teacher_review_files:
        source = review_source_root / asset_name
        target = review_dir / asset_name
        if source.exists() and source.resolve() != target.resolve():
            _copy_teacher_text_asset(source, target)
    mpr_source_root = review_source_root / "cca_ica_mpr_review_v1"
    if mpr_source_root.exists():
        for source in mpr_source_root.rglob("*"):
            if not source.is_file():
                continue
            target = review_dir / source.relative_to(review_source_root)
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.resolve() != target.resolve():
                if source.suffix.lower() in {".json", ".html", ".md", ".txt", ".csv"}:
                    _copy_teacher_text_asset(source, target)
                else:
                    shutil.copy2(source, target)
    payload = {
        **images,
        "candidate_viewer": str(published_viewer),
        "viewer_manifest": str(published_manifest),
        "candidate_segments": viewer["candidate_segments"],
        "viewer_constraints": viewer_constraints,
        "review_matrix_contract": review_matrix,
        "teacher_delivery_docs": teacher_delivery_docs,
    }
    if all((args.cohort_root, args.cohort_manifest, args.cohort_output, args.cohort_html, args.cohort_csv)):
        payload["cohort_result"] = build_cohort_result(args.cohort_root, args.cohort_manifest, args.cohort_output, args.cohort_html, args.cohort_csv)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
