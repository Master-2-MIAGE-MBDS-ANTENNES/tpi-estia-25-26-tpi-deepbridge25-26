from __future__ import annotations

from pathlib import Path
import sys
import re

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_three_route_comparison_viewer import (  # noqa: E402
    _calibrated_vmtk_display_mask,
    build_cca_lead_in_replacement,
    _label_endpoint_radius_mm,
    _local_gap_path,
    _multi_dimensional_review,
    _repair_display_mask_with_label_collar,
    _replace_short_label_interface_with_tapered_candidate,
    _spatial_label_side_for_path,
    _tapered_polyline_bridge_mask,
    candidate_track_points,
    evaluation_metrics_payload,
    estimate_track_radii,
    html_page,
    _translate_delivery_text,
    interpolate_hu_profile_radii,
)
from render_target_mvp_v4_review import validate_viewer_manifest  # noqa: E402


def test_candidate_track_points_preserves_native_x_orientation() -> None:
    points = candidate_track_points(
        {"side": "image_left", "points": [{"series_index": 12, "y_px": 7, "x_px": 10}]},
        source_xy_stride=2,
        native_shape=(32, 64, 64),
    )

    assert points == [(12.0, 14.0, 20.0)]


def test_track_radius_uses_local_label_cross_section_not_full_slice() -> None:
    mask = np.zeros((5, 100, 100), dtype=bool)
    yy, xx = np.ogrid[:100, :100]
    mask[2, (yy - 50) ** 2 + (xx - 50) ** 2 <= 9] = True
    mask[2, 5:35, 5:35] = True

    radii = estimate_track_radii(
        np.asarray([(2.0, 50.0, 50.0)]),
        mask,
        (1.0, 1.0, 1.0),
        default_radius_mm=2.0,
    )

    assert 1.0 < float(radii[0]) < 3.5


def test_hu_profile_interpolates_diameter_to_radius_on_native_z() -> None:
    radii = interpolate_hu_profile_radii(
        np.asarray([(10.0, 50.0, 50.0), (15.0, 50.0, 50.0), (20.0, 50.0, 50.0)]),
        {"sourceSeriesIndex": np.asarray([10.0, 20.0]), "diameterMm": np.asarray([8.0, 6.0])},
        np.asarray([2.0, 2.0, 2.0]),
    )

    np.testing.assert_allclose(radii, [4.0, 3.5, 3.0])


def test_multidimensional_review_keeps_location_continuity_morphology_ct_and_visual_layers() -> None:
    mask = np.zeros((11, 11, 11), dtype=bool)
    mask[2:9, 5, 5] = True
    mask[2:9, 4:7, 4:7] = True
    path = np.asarray([(z, 5.0, 5.0) for z in range(2, 9)], dtype=float)
    volume = np.full(mask.shape, -700, dtype=np.int16)
    volume[mask] = 500
    baseline = np.zeros_like(mask)
    baseline[2:9, 5, 5] = True

    result = _multi_dimensional_review(
        candidate_mask=mask,
        path=path,
        volume=volume,
        baseline_mask=baseline,
        spacing=(1.0, 1.0, 1.0),
        selected_metrics={
            "centerlineCoverageFraction": 1.0,
                "firstEndpointDistanceMm": 0.0,
                "lastEndpointDistanceMm": 0.0,
                "componentCountInCorridor": 1,
                "selectedComponentFraction": 1.0,
                "selectedComponentCount": 1,
            },
        surface_point_count=24,
        surface_triangle_count=40,
    )

    assert set(result["dimensions"]) == {
        "location",
        "continuity",
        "morphology",
        "ctEvidence",
        "visual",
    }
    assert result["dimensions"]["location"]["insideVolumePassed"] is True
    assert result["dimensions"]["continuity"]["centerlineCoverageFraction"] == 1.0
    assert result["dimensions"]["continuity"]["passed"] is True
    assert result["dimensions"]["morphology"]["radiusValidFraction"] == 1.0
    assert result["dimensions"]["ctEvidence"]["enhancedFraction"] == 1.0
    assert result["dimensions"]["visual"]["status"] == "PENDING_MANUAL_REVIEW"
    assert result["mergeEligible"] is False


def test_evaluation_metrics_keeps_technical_gates_separate_from_medical_conclusion() -> None:
    candidate_audit = {
        "audits": [
            {
                "side": "right",
                "status": "CANDIDATE_ONLY",
                "target": {"selectedModel": "vmtk_target"},
                "mergeAllowed": False,
                "multiDimensionalReview": {
                    "autoGatePassed": True,
                    "dimensions": {
                        "location": {"alignmentPassed": True},
                        "continuity": {"passed": True},
                        "morphology": {"passed": True},
                        "ctEvidence": {"passed": True},
                        "visual": {"status": "PENDING_MANUAL_REVIEW"},
                    },
                },
            },
        ],
    }
    result = evaluation_metrics_payload(
        case_id="0350623919",
        local_candidate_audit=candidate_audit,
        continuity_gate={
            "passed": True,
            "requiredPairCount": 5,
            "auditedPairCount": 5,
            "connectedPairCount": 5,
        },
        viewer_assets_present=True,
    )

    assert result["schemaVersion"] == "html-evaluation-v1"
    assert result["automaticStatus"] == "CANDIDATE_REVIEW"
    assert result["technicalScore"] == 100.0
    assert result["gates"]["viewer"]["passed"] is True
    assert result["candidateSummaries"][0]["visualStatus"] == "PENDING_MANUAL_REVIEW"
    assert result["candidateSummaries"][0]["mergeAllowed"] is False
    assert result["manualReview"]["status"] == "PENDING"
    assert result["medicalIdentityConfirmed"] is False
    assert result["formalStenosisPercent"] is None

    review_ready = evaluation_metrics_payload(
        case_id="0350623919",
        local_candidate_audit=candidate_audit,
        continuity_gate={"passed": False},
        candidate_continuity_gate={
            "passed": True,
            "reviewReady": True,
            "requiredPairCount": 5,
            "connectedPairCount": 5,
            "synthesizedVoxelRatio": 0.05,
            "maxAllowedSynthesizedVoxelRatio": 0.10,
        },
        viewer_assets_present=True,
    )
    assert review_ready["automaticStatus"] == "READY_FOR_HUMAN_REVIEW"
    assert review_ready["reviewReadiness"]["passed"] is True
    assert review_ready["medicalIdentityConfirmed"] is False
    assert review_ready["formalStenosisPercent"] is None


def test_html_shell_loads_viewer_payload_asynchronously() -> None:
    page = _translate_delivery_text(html_page({"caseId": "test-case"}))

    assert 'src="viewer_payload.js" async' in page
    assert "function startViewer(DATA)" in page
    assert "const DATA =" not in page
    assert page.count('<button data-layer=') == 2
    assert page.count('id="continuity-toggle"') == 1
    assert 'id="continuity-body-toggle"' not in page
    assert "populateContinuityRepair" in page
    assert "populateContinuityBody" in page
    assert "continuityBodyVisible = false;" in page
    assert "viewer_optional_payload.js" in page
    assert "__rulerViewerTimeout" in page
    assert "primaryContextObject.visible=showContext && !continuityBodyVisible" in page
    assert "grid-template-columns:220px" in page
    assert "<section class=\"section\"><div class=\"section-title\"><h2>Centerlines</h2>" in page
    assert "<section class=\"section\"><div class=\"section-title\"><h2>Model</h2>" in page
    assert "<details><summary>Tools</summary>" in page
    assert not re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", page)
    assert 'id="peeling-core-toggle"' not in page
    assert 'id="repair-toggle"' not in page
    assert 'id="merge-toggle"' not in page
    assert "canvas-note" not in page
    assert "candidateReview" not in page
    assert "labelwithCenterlinesReview" not in page
    assert "populateReviewHeader" in page
    assert "ModellabelID" not in page


def _viewer_manifest_fixture() -> dict:
    return {
        "labelCatalog": [{"index": index} for index in range(1, 7)],
        "medicalIdentityConfirmed": False,
        "formalStenosisPercent": None,
        "contextLayers": [{
            "surfacePipeline": {
                "unifiedContinuityCandidate": True,
                "unifiedContinuityCandidateSource": "full_mask_single_surface_extraction",
            },
            "baseLabelSurface": {"pointCount": 10, "triangleCount": 8},
            "continuityCandidateSurface": {
                "pointCount": 12,
                "triangleCount": 10,
                "mode": "full_continuity_candidate_body",
                "defaultVisible": True,
                "candidateOnly": True,
            },
            "continuityRepairSurface": {"defaultVisible": False},
        }],
    }


def test_renderer_constraint_gate_accepts_registered_surface_contract(tmp_path: Path) -> None:
    manifest_path = tmp_path / "three_route_comparison_manifest.json"
    manifest_path.write_text(__import__("json").dumps(_viewer_manifest_fixture()), encoding="utf-8")

    result = validate_viewer_manifest(manifest_path)

    assert result["status"] == "passed"
    assert result["contract"] == "html-dag-render-v1"


def test_renderer_constraint_gate_rejects_repair_layer_as_default_surface(tmp_path: Path) -> None:
    manifest = _viewer_manifest_fixture()
    manifest["contextLayers"][0]["continuityRepairSurface"]["defaultVisible"] = True
    manifest_path = tmp_path / "invalid_manifest.json"
    manifest_path.write_text(__import__("json").dumps(manifest), encoding="utf-8")

    import pytest

    with pytest.raises(RuntimeError, match="BLOCKED_RENDERER_CONSTRAINT_GATE"):
        validate_viewer_manifest(manifest_path)


def test_tapered_bridge_preserves_both_source_endpoint_calibers() -> None:
    bridge = _tapered_polyline_bridge_mask(
        shape=(15, 21, 21),
        points_zyx=np.asarray([[3.0, 10.0, 10.0], [11.0, 10.0, 10.0]]),
        spacing=(1.0, 1.0, 1.0),
        start_radius_mm=3.0,
        end_radius_mm=1.2,
    )
    # The repair must preserve both endpoint scales and transition gradually;
    # it must not collapse the entire bridge to the narrower endpoint.
    radius_field = __import__("scipy").ndimage.distance_transform_edt(bridge)
    assert radius_field[3, 10, 10] >= 2.5
    assert radius_field[4, 10, 10] > radius_field[8, 10, 10] > radius_field[10, 10, 10]
    assert radius_field[10, 10, 10] >= 1.0
    assert not bool(bridge[10, 12, 10])


def test_interface_candidate_overlays_a_short_parent_child_caliber_transition() -> None:
    shape = (25, 41, 41)
    parent = np.zeros(shape, dtype=bool)
    child = np.zeros(shape, dtype=bool)
    yy, xx = np.ogrid[:41, :41]
    parent[:12, (yy - 20) ** 2 + (xx - 20) ** 2 <= 7.0**2] = True
    child[13:, (yy - 20) ** 2 + (xx - 20) ** 2 <= 4.0**2] = True
    base = parent | child

    candidate, audits = _replace_short_label_interface_with_tapered_candidate(
        base,
        {"parent": parent, "child": child},
        spacing=(1.0, 1.0, 1.0),
        pairs=[("parent", "child")],
        blend_length_mm=4.0,
    )

    assert len(audits) == 1
    assert audits[0]["candidateOnly"] is True
    assert audits[0]["removedCorridorVoxels"] == 0
    assert audits[0]["removedOwningLabelVoxels"] > 0
    assert audits[0]["pathSource"] == "label_centroid_axis_tangent_guided_loft"
    # The candidate must carry a continuous center column through the
    # interface while leaving the source masks themselves untouched.
    assert candidate[12, 20, 20]
    assert candidate[12].sum() >= candidate[13].sum() >= candidate[14].sum() > 0
    assert not bool(base[12, 20, 20])


def test_label_endpoint_radius_keeps_a_thick_source_label() -> None:
    mask = np.zeros((9, 51, 51), dtype=bool)
    yy, xx = np.ogrid[:51, :51]
    mask[:, (yy - 25) ** 2 + (xx - 25) ** 2 <= 10.0**2] = True

    radius = _label_endpoint_radius_mm(
        mask,
        np.asarray([4.0, 25.0, 25.0]),
        spacing=(1.0, 1.0, 1.0),
        fallback_radius_mm=2.4,
    )

    assert radius > 8.0


def test_cca_lead_in_replacement_uses_ct_component_for_undersegmented_label() -> None:
    shape = (30, 61, 61)
    volume = np.full(shape, -700, dtype=np.int16)
    label = np.zeros(shape, dtype=bool)
    yy, xx = np.ogrid[:61, :61]
    cta_radius = 5.0
    for z in range(shape[0]):
        distance = np.sqrt((yy - 30) ** 2 + (xx - 30) ** 2)
        volume[z][distance <= cta_radius] = 500
        label[z][distance <= (2.0 if z < 5 else 4.0)] = True

    audit, exclusion, replacement = build_cca_lead_in_replacement(
        volume,
        label,
        spacing=(1.0, 1.0, 1.0),
        window_mm=8.0,
    )

    assert audit["status"] == "PASS_CTA_LEAD_IN_CANDIDATE"
    assert exclusion.any()
    assert replacement.any()
    assert replacement[2].sum() > label[2].sum()


def test_repair_display_adds_only_nearby_baseline_interface_collar() -> None:
    shape = (15, 25, 25)
    base = np.zeros(shape, dtype=bool)
    base[3, 10:15, 10:15] = True
    base[11, 10:15, 10:15] = True
    base[0, 10:15, 10:15] = True
    delta = np.zeros(shape, dtype=bool)
    delta[4:11, 12, 12] = True

    display, collar_count = _repair_display_mask_with_label_collar(
        delta,
        base,
        spacing=(1.0, 1.0, 1.0),
        collar_radius_mm=3.0,
    )

    assert collar_count > 0
    assert display[3, 10, 10]
    assert display[11, 14, 14]
    assert not display[0, 10, 10]
    assert int(display.sum()) > int(delta.sum())


def test_vmtk_display_restores_ct_caliber_without_changing_gate_mask() -> None:
    shape = (13, 41, 41)
    volume = np.full(shape, -800, dtype=np.int16)
    selected = np.zeros(shape, dtype=bool)
    label = np.zeros(shape, dtype=bool)
    for z in range(2, 11):
        yy, xx = np.ogrid[:41, :41]
        distance = np.sqrt((yy - 20) ** 2 + (xx - 20) ** 2)
        volume[z][distance <= 4.0] = 500
        selected[z][distance <= 1.0] = True
        label[z][distance <= 4.0] = True

    display, metrics = _calibrated_vmtk_display_mask(
        selected_vmtk_mask=selected,
        volume=volume,
        path=np.asarray([(z, 20.0, 20.0) for z in range(2, 11)], dtype=float),
        labels={
            "common_carotid_artery_left": label,
            "internal_carotid_artery_left": label,
        },
        spacing=(1.0, 1.0, 1.0),
        path_meta={"ccaPointCount": 9},
        gap_meta={"pathStartIndex": 0, "pathEndIndex": 8},
        side="left",
    )

    assert display.sum() > selected.sum()
    assert metrics["displayMethod"] == (
        "vmtk_core_union_native_ct_hu_component_label_caliber_envelope"
        "_and_label_interface_collar"
    )
    assert metrics["displayCaliberEnvelopeVoxelCount"] > selected.sum()
    assert metrics["displayExpansionRatio"] > 2.0
    assert metrics["displayUsesLabelCaliberEnvelope"] is True
    assert metrics["displayUsesLabelInterfaceCollar"] is True
    assert metrics["displayInterfaceCollarVoxelCount"] > 0
    assert metrics["displayOnly"] is True


def test_local_gap_path_ends_on_observed_label_anchors() -> None:
    path = np.asarray([(z, 5.0, 5.0) for z in range(9)], dtype=float)
    label_union = np.zeros((9, 11, 11), dtype=bool)
    label_union[[0, 1, 2, 6, 7, 8], 5, 5] = True

    local_path, gap = _local_gap_path(
        path,
        {"cumulativeMm": list(range(9)), "ccaPointCount": 9},
        label_union,
        (1.0, 1.0, 1.0),
        max_window_mm=48.0,
    )

    assert gap["gapStartPointIndex"] == 3
    assert gap["gapEndPointIndex"] == 5
    assert gap["pathStartIndex"] == 2
    assert gap["pathEndIndex"] == 6
    assert gap["leftInterfaceAnchorObserved"] is True
    assert gap["rightInterfaceAnchorObserved"] is True
    assert len(local_path) == 5


def test_spatial_label_side_uses_voxel_hits_not_track_name() -> None:
    labels = {
        "common_carotid_artery_left": np.zeros((5, 9, 9), dtype=bool),
        "common_carotid_artery_right": np.zeros((5, 9, 9), dtype=bool),
        "internal_carotid_artery_left": np.zeros((5, 9, 9), dtype=bool),
        "internal_carotid_artery_right": np.zeros((5, 9, 9), dtype=bool),
    }
    labels["common_carotid_artery_right"][:, 4, 4] = True
    labels["internal_carotid_artery_right"][:, 4, 4] = True

    path = np.asarray([(z, 4.0, 4.0) for z in range(5)], dtype=float)

    assert _spatial_label_side_for_path(path, labels) == "right"

