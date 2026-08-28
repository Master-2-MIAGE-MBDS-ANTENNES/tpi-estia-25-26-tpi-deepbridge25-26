from pathlib import Path


SOURCE = Path(__file__).parents[2] / "tools" / "build_three_route_comparison_viewer.py"


def test_viewer_keeps_structured_evaluation_mount_point():
    source = SOURCE.read_text(encoding="utf-8")

    assert 'id="evaluation-summary"' in source
    assert "target.querySelector('h1')" in source
    assert "target.innerHTML='<h1>Arterial candidate</h1>'" not in source
    assert "populateEvaluationSummary();" in source


def test_viewer_exports_explicit_cca_ica_track_selection():
    source = SOURCE.read_text(encoding="utf-8")

    assert 'id="track-review-selection"' in source
    assert 'id="export-track-selection"' in source
    assert "html-track-selection-v1" in source
    assert "selected_tracks" in source
    assert "Exports candidate track IDs only; it does not confirm vessel identity or produce a medical conclusion." in source
    assert source.count('"segment": segment') >= 2
    assert "track.side===side && track.segment===segment" in source
    assert "track.side===side.replace('image_','')" not in source
    assert "display_diameter = (" in source
    assert "(review)" in source


def test_viewer_exposes_source_bound_manual_review_form_without_auto_confirmation():
    source = SOURCE.read_text(encoding="utf-8")

    assert 'id="manual-review-form"' in source
    assert 'id="export-manual-review"' in source
    assert "manual_anatomy_review_v1" in source
    assert "sourceBinding" in source
    assert "reviewedSopUids" in source
    assert 'id="manual-reviewed-at"' in source
    assert "reviewed_at:reviewedAt.value.trim()" in source
    assert "reviewed_asset_hashes:defaults.reviewedAssetHashes" in source
    assert "cca_ica_mpr_review_manifest" in source
    assert "confirmed_carotid_anatomy" in source
    assert "validated_lumen_boundary" in source
    assert "confirmed_cca_ica_eca_labels:false" in source
    assert 'id="manual-review-details"' in source
    assert "cca_upstream_origin" in source
    assert "ica_cranial_continuity" in source
    assert "Submission binds the current case, image UIDs, and MPR image hashes" in source


def test_viewer_primary_geometry_is_the_unified_candidate_and_baseline_stays_auditable():
    source = SOURCE.read_text(encoding="utf-8")

    assert '"surface": smooth_surface' in source
    assert '"baseLabelSurface": base_surface' in source
    assert '"primarySurfaceSource": "smooth_surface_from_full_mask"' in source
    assert '"baselineSurfaceSource": "baseLabelSurface"' in source
    assert '"primary": "bounded_continuous_candidate_body_from_label_hu_centerline_union"' in source


def test_viewer_metadata_context_reuses_labels_without_building_unused_surfaces():
    source = SOURCE.read_text(encoding="utf-8")

    assert source.count("label_masks=arterial_labels") >= 2
    assert "include_surface=False" in source
    assert "include_geometry=False" in source
    assert "component_surface = (" in source
    assert "if include_geometry" in source


def test_viewer_exposes_ct_hu_calibrated_candidate_layer():
    source = SOURCE.read_text(encoding="utf-8")

    assert 'id="hu-calibrated-toggle"' in source
    assert "huCalibratedCandidateSurface" in source
    assert "ct_hu_local_cross_section_radius" in source


def test_viewer_exposes_independent_label_identity_audit():
    source = SOURCE.read_text(encoding="utf-8")

    assert '"identityAudit": label_identity_audit' in source
    assert "cta_continuity" in source
    assert "origin_continuity" in source
    assert "label_chain_hypothesis" in source
    assert "LABEL_ONLY_SUPPORT" in source
    assert "track.defaultVisible===false" in source
    assert "SUPPORTING_ORIGIN_CONTINUITY" in source


def test_viewer_exposes_independent_cca_label_baseline():
    source = SOURCE.read_text(encoding="utf-8")

    assert "label_cca_baseline_v1.json" in source
    assert "label_carotid_baseline_v2.json" in source
    assert "label_guided_carotid_candidate_v1.json" in source
    assert "label_guided_carotid_candidate_v2.json" in source
    assert "LABEL_BASELINE_SUPPORT" in source
    assert "native_label_slice_centroid_no_interpolation" in source
    assert '"defaultVisible": False' in source
    assert '"medicalIdentityConfirmed": False' in source


def test_viewer_exposes_label_boundary_blocker_without_auto_confirmation():
    source = SOURCE.read_text(encoding="utf-8")

    assert "cca_ica_label_anchor_validation_v1.json" in source
    assert "label review" in source
    assert "labelcannotreviewbifurcation point" in source
