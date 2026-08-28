from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "carotid-stenosis" / "measurement"))

import label_identity_audit_v1 as audit


def _track(track_id: str, side: str, segment: str, x: float) -> dict[str, object]:
    return {
        "id": track_id,
        "side": side,
        "segment": segment,
        "points": [
            {"series_index": z, "x_px": x, "y_px": 12.0}
            for z in range(4, 12, 2)
        ],
    }


def _labels() -> dict[str, np.ndarray]:
    labels = {}
    for name, x in (
        ("common_carotid_artery_left", 20),
        ("internal_carotid_artery_left", 20),
        ("common_carotid_artery_right", 44),
        ("internal_carotid_artery_right", 44),
    ):
        mask = np.zeros((16, 64, 64), dtype=bool)
        mask[4:12, 24:27, x - 1 : x + 2] = True
        labels[name] = mask
    return labels


def test_evaluates_both_side_assignments_and_selects_supported_mapping() -> None:
    tracks = [
        _track("image_left_cca_candidate", "image_left", "CCA", 10),
        _track("image_left_ica_candidate", "image_left", "ICA", 10),
        _track("image_right_cca_candidate", "image_right", "CCA", 22),
        _track("image_right_ica_candidate", "image_right", "ICA", 22),
    ]
    labels = _labels()
    # Candidate image_left is intentionally aligned with anatomical right.
    for mask in labels.values():
        mask.fill(False)
    labels["common_carotid_artery_right"][:, 24:27, 20:23] = True
    labels["internal_carotid_artery_right"][:, 24:27, 20:23] = True
    labels["common_carotid_artery_left"][:, 24:27, 44:47] = True
    labels["internal_carotid_artery_left"][:, 24:27, 44:47] = True

    report = audit.evaluate_side_assignments(
        tracks,
        labels,
        xy_scale=(2.0, 2.0),
        xy_radius=2,
        z_radius=0,
    )

    assert report["status"] == audit.SUPPORTING_LABEL_ALIGNMENT
    assert report["selected_assignment"] == {
        "image_left": "right",
        "image_right": "left",
    }
    assert report["assignment_margin"] > 0.5
    assert report["medical_identity_confirmed"] is False


def test_keeps_identity_not_evaluable_when_labels_do_not_support_tracks() -> None:
    tracks = [
        _track("image_left_cca_candidate", "image_left", "CCA", 10),
        _track("image_left_ica_candidate", "image_left", "ICA", 10),
        _track("image_right_cca_candidate", "image_right", "CCA", 22),
        _track("image_right_ica_candidate", "image_right", "ICA", 22),
    ]

    labels = {name: np.zeros_like(mask) for name, mask in _labels().items()}
    report = audit.evaluate_side_assignments(
        tracks,
        labels,
        xy_scale=(2.0, 2.0),
        xy_radius=1,
        z_radius=0,
        min_track_support=0.8,
        min_assignment_margin=0.2,
    )

    assert report["status"] == audit.NOT_EVALUABLE
    assert report["selected_assignment"] is None
    assert report["medical_identity_confirmed"] is False


def test_support_is_not_a_medical_probability() -> None:
    report = audit.evaluate_side_assignments([], _labels())

    assert report["status"] == audit.NOT_EVALUABLE
    assert report["evidence_type"] == "engineering_label_alignment"
    assert "probability" not in report
    assert "review" in " ".join(report["required_next_checks"])


def test_cta_continuity_is_reported_separately_from_label_identity() -> None:
    volume = np.full((16, 64, 64), -900, dtype=np.int16)
    for z in range(4, 12):
        volume[z, 11:14, 9:12] = 500
    tracks = [
        _track("image_left_cca_candidate", "image_left", "CCA", 10),
        {
            "id": "image_left_ica_candidate",
            "side": "image_left",
            "segment": "ICA",
            "points": [
                {"series_index": z, "x_px": 10.0, "y_px": 12.0}
                for z in range(10, 12, 2)
            ],
        },
    ]

    report = audit.evaluate_candidate_cta_continuity(
        volume,
        tracks,
        spacing_zyx_mm=(0.3, 1.0, 1.0),
        xy_radius=1,
        z_radius=0,
    )

    assert report["sides"]["image_left"]["status"] == audit.SUPPORTING_CTA_CONTINUITY
    assert report["sides"]["image_left"]["cca"]["support_rate"] == 1.0
    assert report["sides"]["image_left"]["ica"]["support_rate"] == 1.0
    assert report["sides"]["image_left"]["junction"]["endpoint_distance_mm"] == 0.0
    assert report["medical_identity_confirmed"] is False


def test_origin_continuity_requires_both_cca_and_upstream_label_support() -> None:
    tracks = [
        _track("image_left_cca_candidate", "image_left", "CCA", 10),
        _track("image_right_cca_candidate", "image_right", "CCA", 22),
    ]
    labels = {
        "common_carotid_artery_left": np.zeros((16, 64, 64), dtype=bool),
        "common_carotid_artery_right": np.zeros((16, 64, 64), dtype=bool),
        "aorta": np.zeros((16, 64, 64), dtype=bool),
        "brachiocephalic_trunk": np.zeros((16, 64, 64), dtype=bool),
    }
    labels["common_carotid_artery_left"][4:12, 24:27, 20:23] = True
    labels["common_carotid_artery_right"][4:12, 24:27, 44:47] = True
    labels["aorta"][3:6, 24:27, 20:23] = True
    labels["brachiocephalic_trunk"][3:6, 24:27, 44:47] = True

    report = audit.evaluate_origin_continuity(
        tracks,
        labels,
        xy_scale=(2.0, 2.0),
        spacing_zyx_mm=(1.0, 1.0, 1.0),
        max_cca_distance_mm=2.0,
        max_upstream_distance_mm=2.0,
    )

    assert report["status"] == audit.SUPPORTING_ORIGIN_CONTINUITY
    assert report["selected_assignment"] == {
        "image_left": "left",
        "image_right": "right",
    }
    assert report["candidate_coverage"]["image_left"]["upstream_extension_required"] is True
    assert report["candidate_coverage"]["image_left"]["series_range"] == [4, 10]
    chain = report["sides"]["image_left"]["label_chain"]
    assert chain["candidate_series_range"] == [4, 10]
    assert chain["cca_label_series_range"] == [4, 11]
    assert chain["status"] == audit.SUPPORTING_LABEL_CHAIN
    assert report["label_chain_hypothesis"] == {
        "image_left": "left",
        "image_right": "right",
    }
    assert report["medical_identity_confirmed"] is False


def test_origin_continuity_does_not_pass_from_cca_label_alone() -> None:
    tracks = [_track("image_left_cca_candidate", "image_left", "CCA", 10)]
    labels = {
        "common_carotid_artery_left": np.zeros((16, 64, 64), dtype=bool),
        "aorta": np.zeros((16, 64, 64), dtype=bool),
        "brachiocephalic_trunk": np.zeros((16, 64, 64), dtype=bool),
    }
    labels["common_carotid_artery_left"][4:12, 24:27, 20:23] = True

    report = audit.evaluate_origin_continuity(
        tracks,
        labels,
        xy_scale=(2.0, 2.0),
        spacing_zyx_mm=(1.0, 1.0, 1.0),
        max_cca_distance_mm=2.0,
        max_upstream_distance_mm=2.0,
    )

    assert report["status"] == audit.NOT_EVALUABLE
    assert report["sides"]["image_left"]["upstream_label_status"] == audit.NOT_EVALUABLE
    assert report["medical_identity_confirmed"] is False
