from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from generate_target_mvp_v4_3d_viewer import build_payload  # noqa: E402


RESULT_DIR = (
    Path(__file__).parents[2]
    / "artifacts"
    / "target-mvp-v4"
    / "0350623919"
)


def test_viewer_payload_keeps_labeled_candidates_separate_from_other_network() -> None:
    payload = build_payload(RESULT_DIR)

    assert [track["segment"] for track in payload["tracks"]] == ["CCA", "ICA", "CCA", "ICA", "ECA", "ECA"]
    assert all(track["displayMeta"] in {"候选", "参考候选"} for track in payload["tracks"])
    assert payload["network"]["label"] == "其他动脉候选"
    assert payload["network"]["edgeCount"] > 0
    assert payload["network"]["componentCount"] > 0


def test_eca_references_use_the_same_fork_and_record_turn_symmetry() -> None:
    payload = build_payload(RESULT_DIR)
    evidence = payload["fourVessel"]["branchEvidence"]
    references = [track for track in payload["tracks"] if track["segment"] == "ECA"]

    assert [track["points"][0]["series_index"] for track in references] == [620, 620]
    assert all(evidence[side]["eca_seed_series_index"] == 620 for side in ("left", "right"))
    assert evidence["left"]["branch_turn_difference_degrees"] == 11.29
    assert evidence["right"]["branch_turn_difference_degrees"] == 15.29
