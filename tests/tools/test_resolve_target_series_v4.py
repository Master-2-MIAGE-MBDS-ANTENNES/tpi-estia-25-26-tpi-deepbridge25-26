from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from resolve_target_series_v4 import _score_series, _select_series


def _series(uid: str, description: str, score_override: float | None = None) -> dict:
    record = {
        "series_uid": uid,
        "series_descriptions": [description],
        "patient_ids": ["patient-1"],
        "file_count": 120,
        "sop_uid_count": 120,
        "position_count": 120,
        "matrices": ["512x512"],
    }
    scored = _score_series(record, minimum_slices=100)
    if score_override is not None:
        scored["score"] = score_override
    return scored


def test_unique_highest_score_is_selected() -> None:
    status, selected, error = _select_series([_series("series-1", "TSA", 120), _series("series-2", "TSAO", 100)])
    assert status == "PASS"
    assert selected is not None
    assert selected["series_uid"] == "series-1"
    assert error is None


def test_close_scores_are_ambiguous() -> None:
    status, selected, error = _select_series([_series("series-1", "TSA", 120), _series("series-2", "CTA", 117)])
    assert status == "AMBIGUOUS"
    assert selected is None
    assert error == "top_series_score_margin_below_threshold"


def test_non_cta_series_is_excluded() -> None:
    scored = _score_series(
        {
            "series_uid": "series-1",
            "series_descriptions": ["Dose report"],
            "patient_ids": ["patient-1"],
            "file_count": 120,
            "sop_uid_count": 120,
            "position_count": 120,
            "matrices": ["512x512"],
        },
        minimum_slices=100,
    )
    assert scored["eligible"] is False
    assert scored["exclusion_reason"] == "description_not_cta_like"
