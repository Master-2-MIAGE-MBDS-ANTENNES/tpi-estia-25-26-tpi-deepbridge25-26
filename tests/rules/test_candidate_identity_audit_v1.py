from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "rules" / "carotid-stenosis" / "measurement"))

import candidate_identity_audit_v1 as audit


def _volume_and_result() -> tuple[np.ndarray, dict[str, object]]:
    volume = np.full((32, 64, 64), -900, dtype=np.int16)
    yy, xx = np.ogrid[:64, :64]
    for z in range(2, 30):
        volume[z][(xx - 32) ** 2 + (yy - 44) ** 2 <= 36] = 1500
        for x in (25, 39):
            volume[z, 28:33, x - 2 : x + 3] = 500

    points = {
        "image_left": [{"series_index": z, "x_px": 25.0, "y_px": 30.0, "candidate_score": 0.8, "bone_context_fraction": 0.0} for z in range(8, 18, 2)],
        "image_right": [{"series_index": z, "x_px": 39.0, "y_px": 30.0, "candidate_score": 0.8, "bone_context_fraction": 0.0} for z in range(8, 18, 2)],
    }
    tracks = []
    for side in ("image_left", "image_right"):
        tracks.extend([
            {"id": f"{side}_cca_candidate", "side": side, "segment": "CCA", "role": "target", "status": "CANDIDATE_FOUND", "points": points[side]},
            {"id": f"{side}_ica_candidate", "side": side, "segment": "ICA", "role": "target", "status": "CANDIDATE_FOUND", "points": points[side]},
        ])
    return volume, {
        "tracks": tracks,
        "gates": {"arterial_corridor_pair": {"status": "PASS"}},
        "parameters": {"z_stride": 2, "hu_range": [180.0, 1050.0], "bone_hu": 1400.0},
    }


def test_audit_records_scope_and_keeps_anatomy_unconfirmed(monkeypatch) -> None:
    volume, result = _volume_and_result()
    monkeypatch.setattr(audit, "_parameter_stability", lambda *args: {"status": audit.NOT_EVALUABLE})

    report = audit.build_candidate_identity_audit(volume, (0.3, 1.0, 1.0), result, {"z_stride": 2})

    assert report["status"] == "AUDIT_COMPLETE"
    assert report["scope"]["raw_component_count"] > 0
    assert report["scope"]["exclusion_counts"]["bone_adjacent"] == 0
    assert len(report["candidate_tracks"]) == 4
    assert report["engineering_evidence"]["medical_identity_confirmation"] == audit.NOT_EVALUABLE
    assert report["engineering_evidence"]["score"] < report["engineering_evidence"]["maximum"]


def test_track_competition_requires_a_cross_slice_competitor() -> None:
    volume, result = _volume_and_result()
    accepted_by_z, _, frame_x_by_z = audit._raw_and_accepted_components(
        volume,
        {
            "z_stride": 2,
            "arterial_max_offset_px": 20.0,
            "arterial_target_offset_px": 14.0,
        },
    )
    selected = result["tracks"][2]

    competition = audit._track_competition(
        selected,
        accepted_by_z,
        frame_x_by_z,
        spacing_z_mm=0.3,
        config={"z_stride": 2, "competitor_distance_px": 4.0},
    )

    assert competition["status"] == audit.NOT_EVALUABLE
    assert competition["competitor_path"]["point_count"] == 0


def test_track_competition_rejects_a_stronger_stable_competitor() -> None:
    volume, result = _volume_and_result()
    for z in range(8, 18, 2):
        volume[z, 28:34, 44:50] = 650

    accepted_by_z, _, frame_x_by_z = audit._raw_and_accepted_components(
        volume,
        {
            "z_stride": 2,
            "arterial_max_offset_px": 20.0,
            "arterial_target_offset_px": 14.0,
        },
    )
    selected = result["tracks"][2]
    competition = audit._track_competition(
        selected,
        accepted_by_z,
        frame_x_by_z,
        spacing_z_mm=0.3,
        config={"z_stride": 2, "competitor_distance_px": 4.0},
    )

    assert competition["competitor_path"]["point_count"] >= 4
    assert competition["status"] == audit.NOT_EVALUABLE


def test_branch_topology_requires_an_independent_child_path() -> None:
    volume, result = _volume_and_result()
    result["branch_evidence"] = {"fork_series_index": 16}
    result["bifurcations"] = {
        "image_left": {"source_components": [{"series_index": 16, "x_px": 17.0, "y_px": 30.0, "area_px": 25, "mean_hu": 500.0, "max_hu": 500.0, "fill_ratio": 1.0, "aspect_ratio": 1.0, "candidate_score": 0.8}]},
        "image_right": {"source_components": [{"series_index": 16, "x_px": 47.0, "y_px": 30.0, "area_px": 25, "mean_hu": 500.0, "max_hu": 500.0, "fill_ratio": 1.0, "aspect_ratio": 1.0, "candidate_score": 0.8}]},
    }
    accepted_by_z, _, frame_x_by_z = audit._raw_and_accepted_components(
        volume,
        {"z_stride": 2},
    )
    topology = audit._branch_topology_audit(
        result,
        accepted_by_z,
        frame_x_by_z,
        spacing_z_mm=0.3,
        config={"z_stride": 2},
    )

    assert topology["status"] == audit.NOT_EVALUABLE
    assert topology["sides"]["image_left"]["status"] == audit.NOT_EVALUABLE


def test_anatomy_evidence_matrix_keeps_missing_strong_proof_unresolved(monkeypatch) -> None:
    volume, result = _volume_and_result()
    monkeypatch.setattr(audit, "_parameter_stability", lambda *args: {"status": audit.NOT_EVALUABLE})

    report = audit.build_candidate_identity_audit(volume, (0.3, 1.0, 1.0), result, {"z_stride": 2})
    matrix = report["anatomy_evidence_matrix"]

    assert matrix["criteria"]["bilateral_symmetry"]["status"] == audit.PASS
    assert matrix["criteria"]["cca_origin_continuity"]["status"] == audit.NOT_EVALUABLE
    assert matrix["criteria"]["ijv_exclusion"]["status"] == audit.NOT_EVALUABLE
    assert matrix["criteria"]["geometric_intersection"]["status"] == audit.NOT_EVALUABLE
    assert matrix["hard_identity_gate"]["status"] == audit.NOT_EVALUABLE
    assert all(item["status"] == audit.NOT_EVALUABLE for item in matrix["structure_reviews"].values())
