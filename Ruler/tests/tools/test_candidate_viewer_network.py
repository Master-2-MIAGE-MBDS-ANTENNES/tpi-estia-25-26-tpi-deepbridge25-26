from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from generate_target_mvp_v4_3d_viewer import _viewer_aortic_candidates, build_payload  # noqa: E402


def _point(series_index: int, x_px: float, y_px: float) -> dict[str, float | int]:
    return {
        "series_index": series_index,
        "x_px": x_px,
        "y_px": y_px,
        "area_px": 12,
        "diameter_proxy_mm": 3.0,
        "mean_hu": 500.0,
    }


def _write_fixture(result_dir: Path) -> None:
    (result_dir / "01_volume").mkdir(parents=True)
    (result_dir / "02_candidates").mkdir()
    (result_dir / "03_graph").mkdir()

    volume = np.full((2, 32, 32), -700, dtype=np.int16)
    mask = np.zeros_like(volume, dtype=np.uint8)
    np.savez_compressed(result_dir / "01_volume" / "volume.npz", volume=volume)
    np.savez_compressed(result_dir / "02_candidates" / "candidate_mask.npz", mask=mask)

    (result_dir / "result.json").write_text(
        json.dumps({"source": {"case_id": "synthetic-viewer-case"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (result_dir / "01_volume" / "volume_index.json").write_text(
        json.dumps({"spacing_zyx_mm": [1.0, 1.0, 1.0]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (result_dir / "03_graph" / "candidate_tree.json").write_text(
        json.dumps(
            {
                "hypotheses": [
                    {
                        "hypothesis_id": "image_left_primary",
                        "side": "image_left",
                        "points": [_point(620, 10, 10), _point(621, 11, 10)],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    tracks = []
    for side, x_px in (("image_left", 10), ("image_right", 22)):
        tracks.extend(
            [
                {
                    "id": f"{side}_cca_candidate",
                    "side": side,
                    "segment": "CCA",
                    "role": "target",
                    "points": [_point(620, x_px, 10), _point(621, x_px + 1, 10)],
                },
                {
                    "id": f"{side}_ica_candidate",
                    "side": side,
                    "segment": "ICA",
                    "role": "target",
                    "points": [_point(620, x_px + 1, 11), _point(621, x_px + 2, 12)],
                },
            ]
        )
    tracks.extend(
        [
            {
                "id": "image_left_eca_reference",
                "side": "image_left",
                "segment": "ECA",
                "role": "reference",
                "points": [_point(620, 9, 11), _point(621, 8, 12)],
            },
            {
                "id": "image_right_eca_reference",
                "side": "image_right",
                "segment": "ECA",
                "role": "reference",
                "points": [_point(620, 23, 11), _point(621, 24, 12)],
            },
        ]
    )
    (result_dir / "03_graph" / "four_vessel_candidates_v3.json").write_text(
        json.dumps(
            {
                "version": "four_vessel_search_v3",
                "tracks": tracks,
                "branch_evidence": {
                    "left": {"eca_seed_series_index": 620, "branch_turn_difference_degrees": 11.29},
                    "right": {"eca_seed_series_index": 620, "branch_turn_difference_degrees": 15.29},
                },
                "gates": {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (result_dir / "03_graph" / "candidate_network_v1.json").write_text(
        json.dumps(
            {
                "version": "candidate_network_v1",
                "status": "PASS",
                "component_count": 1,
                "nodes": [
                    {"node_id": "n1", "series_index": 620, "x_px": 5, "y_px": 5, "mean_hu": 450},
                    {"node_id": "n2", "series_index": 621, "x_px": 6, "y_px": 5, "mean_hu": 460},
                ],
                "edges": [{"source": "n1", "target": "n2", "gap_steps": 1}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_viewer_payload_keeps_labeled_candidates_separate_from_other_network(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    payload = build_payload(tmp_path)

    assert [track["segment"] for track in payload["tracks"]] == ["CCA", "ICA", "CCA", "ICA", "ECA", "ECA"]
    assert all(track["displayMeta"] in {"candidate", "referencecandidate"} for track in payload["tracks"])
    assert payload["network"]["label"] == "reviewArterial candidate"
    assert payload["network"]["edgeCount"] > 0
    assert payload["network"]["componentCount"] > 0


def test_eca_references_use_the_same_fork_and_record_turn_symmetry(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    payload = build_payload(tmp_path)
    evidence = payload["fourVessel"]["branchEvidence"]
    references = [track for track in payload["tracks"] if track["segment"] == "ECA"]

    assert [track["points"][0]["series_index"] for track in references] == [620, 620]
    assert all(evidence[side]["eca_seed_series_index"] == 620 for side in ("left", "right"))
    assert evidence["left"]["branch_turn_difference_degrees"] == 11.29
    assert evidence["right"]["branch_turn_difference_degrees"] == 15.29


def test_aortic_candidate_requires_independent_ct_overlap_with_bilateral_cca(tmp_path: Path) -> None:
    volume_dir = tmp_path / "01_volume"
    volume_dir.mkdir(parents=True)
    volume = np.full((12, 64, 64), -700, dtype=np.int16)
    volume[:, 12:57, 12:52] = 500
    np.savez_compressed(volume_dir / "volume.npz", volume=volume)

    def cca_point(series_index: int, x_px: float) -> dict[str, float | int]:
        return {
            "series_index": series_index,
            "x_px": x_px,
            "y_px": 34.0,
            "area_px": 500,
            "mean_hu": 500.0,
            "fill_ratio": 0.8,
        }

    four_vessel = {
        "tracks": [
            {"side": "image_left", "segment": "CCA", "role": "target", "points": [cca_point(11, 20)]},
            {"side": "image_right", "segment": "CCA", "role": "target", "points": [cca_point(11, 44)]},
        ]
    }
    payload = _viewer_aortic_candidates(
        tmp_path,
        four_vessel,
        {"spacing_zyx_mm": [1.0, 1.0, 1.0]},
        (0.0, 0.0, 0.0),
    )

    core = next(track for track in payload["tracks"] if track["kind"] == "core")
    assert core["status"] == "CANDIDATE_ONLY"
    assert core["points"]
    assert max(float(point["area_px"]) for point in core["points"]) > 1600
    assert all(item["status"] == "CANDIDATE_CONNECTED" for item in payload["connectionEvidence"])
    assert all(item["independentAorticTracePointCount"] > 0 for item in payload["connectionEvidence"])
