import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "carotid-stenosis" / "measurement"))

from evaluate_centerline_stenosis_candidate_v1 import evaluate


def test_candidate_uses_terminal_quarter_and_keeps_formal_result_null(tmp_path):
    profile = tmp_path / "diameter_profile.csv"
    output = tmp_path / "candidate.json"
    fields = [
        "profile_index",
        "source_series_index",
        "distance_along_centerline_mm",
        "track_side",
        "equivalent_diameter_mm",
        "sampling_quality",
    ]
    with profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index in range(20):
            diameter = 4.0 if index == 10 else 8.0 + index * 0.01
            writer.writerow(
                {
                    "profile_index": index,
                    "source_series_index": 300 + index,
                    "distance_along_centerline_mm": index,
                    "track_side": "image_left",
                    "equivalent_diameter_mm": diameter,
                    "sampling_quality": "PASS",
                }
            )

    result = evaluate(profile, output)
    side = result["sides"]["image_left"]

    assert side["reference_proxy"]["sample_count"] == 5
    assert side["minimum"]["equivalent_diameter_mm"] == 4.0
    assert side["formal_stenosis_percent"] is None
    assert side["candidate_high_confidence_stenosis"] is False
    assert side["candidate_signal_band"] == "moderate_candidate_proxy"
    assert side["location_assessment"]["status"] == "NOT_EVALUABLE"
    assert result["formal_result"]["status"] == "NOT_EVALUABLE"
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "PASS_CANDIDATE_ONLY"


def test_track_location_gate_rejects_minimum_far_from_bifurcation(tmp_path):
    profile = tmp_path / "diameter_profile.csv"
    output = tmp_path / "candidate.json"
    tracks_path = tmp_path / "tracks.json"
    fields = [
        "profile_index",
        "source_series_index",
        "distance_along_centerline_mm",
        "track_side",
        "equivalent_diameter_mm",
        "sampling_quality",
    ]
    with profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index in range(20):
            writer.writerow(
                {
                    "profile_index": index,
                    "source_series_index": 300 + index,
                    "distance_along_centerline_mm": index,
                    "track_side": "image_left",
                    "equivalent_diameter_mm": 8.0 if index != 10 else 5.0,
                    "sampling_quality": "PASS",
                }
            )
    tracks_path.write_text(
        json.dumps(
            {
                "tracks": [
                    {
                        "id": "left_cca_candidate",
                        "side": "image_left",
                        "segment": "CCA",
                        "role": "target",
                        "start_series_index": 300,
                        "end_series_index": 400,
                    },
                    {
                        "id": "left_ica_candidate",
                        "side": "image_left",
                        "segment": "ICA",
                        "role": "target",
                        "start_series_index": 400,
                        "end_series_index": 500,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    result = evaluate(profile, output, tracks_path)
    location = result["sides"]["image_left"]["location_assessment"]

    assert location["status"] == "OUTSIDE_COMMON_SITE"
    assert location["bifurcation_source_series_index"] == 400
    assert location["distance_to_bifurcation_source_slices"] == 90


def test_site_window_is_primary_when_global_minimum_is_remote(tmp_path):
    profile = tmp_path / "diameter_profile.csv"
    output = tmp_path / "candidate.json"
    tracks_path = tmp_path / "tracks.json"
    fields = [
        "profile_index",
        "source_series_index",
        "distance_along_centerline_mm",
        "track_side",
        "branch_label",
        "equivalent_diameter_mm",
        "sampling_quality",
    ]
    with profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index in range(30):
            source_index = 300 + index * 4
            writer.writerow(
                {
                    "profile_index": index,
                    "source_series_index": source_index,
                    "distance_along_centerline_mm": index,
                    "track_side": "image_left",
                    "branch_label": "CCA" if source_index < 400 else "ICA",
                    "equivalent_diameter_mm": 3.5 if source_index == 320 else (5.0 if 380 <= source_index <= 420 else 8.0),
                    "sampling_quality": "PASS",
                }
            )
    tracks_path.write_text(
        json.dumps(
            {
                "tracks": [
                    {
                        "id": "left_cca_candidate",
                        "side": "image_left",
                        "segment": "CCA",
                        "role": "target",
                        "start_series_index": 300,
                        "end_series_index": 400,
                    },
                    {
                        "id": "left_ica_candidate",
                        "side": "image_left",
                        "segment": "ICA",
                        "role": "target",
                        "start_series_index": 400,
                        "end_series_index": 500,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    result = evaluate(profile, output, tracks_path)
    side = result["sides"]["image_left"]

    assert side["global_minimum"]["source_series_index"] == 320
    assert side["minimum"]["source_series_index"] == 380
    assert side["measurement_scope"] == "bifurcation_proximal_window"
    assert side["location_assessment"]["status"] == "POTENTIAL_COMMON_SITE_NEEDS_REVIEW"


def test_cca_minimum_is_not_screened_as_ica_stenosis(tmp_path):
    profile = tmp_path / "diameter_profile.csv"
    output = tmp_path / "candidate.json"
    tracks_path = tmp_path / "tracks.json"
    fields = [
        "profile_index",
        "source_series_index",
        "distance_along_centerline_mm",
        "track_side",
        "branch_label",
        "equivalent_diameter_mm",
        "sampling_quality",
    ]
    with profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index in range(30):
            source_index = 300 + index * 4
            writer.writerow(
                {
                    "profile_index": index,
                    "source_series_index": source_index,
                    "distance_along_centerline_mm": index,
                    "track_side": "image_right",
                    "branch_label": "CCA" if source_index < 400 else "ICA",
                    "equivalent_diameter_mm": 4.0 if source_index == 396 else 8.0,
                    "sampling_quality": "PASS",
                }
            )
    tracks_path.write_text(
        json.dumps(
            {
                "tracks": [
                    {
                        "id": "right_cca_candidate",
                        "side": "image_right",
                        "segment": "CCA",
                        "role": "target",
                        "start_series_index": 300,
                        "end_series_index": 400,
                    },
                    {
                        "id": "right_ica_candidate",
                        "side": "image_right",
                        "segment": "ICA",
                        "role": "target",
                        "start_series_index": 400,
                        "end_series_index": 500,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    result = evaluate(profile, output, tracks_path)
    side = result["sides"]["image_right"]

    assert side["minimum"]["branch_label"] == "CCA"
    assert side["location_assessment"]["status"] == "POTENTIAL_COMMON_SITE_NEEDS_REVIEW"
    assert side["candidate_screening"]["status"] == "SCREEN_NEGATIVE_OR_INSUFFICIENT_CANDIDATE_ONLY"
    assert side["candidate_screening"]["near_common_site"] is True
    assert side["candidate_screening"]["reference_segment_compatible"] is False
    assert "MINIMUM_ON_CCA_NOT_ICA_REFERENCE_SEGMENT" in side["candidate_screening"]["reason_codes"]
    assert side["reference_proxy"]["compatible_with_ica_style_reference"] is False


def test_ica_segment_is_selected_over_smaller_cca_segment(tmp_path):
    profile = tmp_path / "diameter_profile.csv"
    output = tmp_path / "candidate.json"
    tracks_path = tmp_path / "tracks.json"
    fields = [
        "profile_index",
        "source_series_index",
        "distance_along_centerline_mm",
        "track_side",
        "branch_label",
        "equivalent_diameter_mm",
        "sampling_quality",
    ]
    with profile.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index in range(40):
            source_index = 300 + index * 4
            diameter = 4.0 if source_index == 396 else (6.0 if source_index == 420 else 8.0)
            writer.writerow(
                {
                    "profile_index": index,
                    "source_series_index": source_index,
                    "distance_along_centerline_mm": index,
                    "track_side": "image_left",
                    "branch_label": "CCA" if source_index < 400 else "ICA",
                    "equivalent_diameter_mm": diameter,
                    "sampling_quality": "PASS",
                }
            )
    tracks_path.write_text(
        json.dumps(
            {
                "tracks": [
                    {
                        "id": "left_cca_candidate",
                        "side": "image_left",
                        "segment": "CCA",
                        "role": "target",
                        "start_series_index": 300,
                        "end_series_index": 400,
                    },
                    {
                        "id": "left_ica_candidate",
                        "side": "image_left",
                        "segment": "ICA",
                        "role": "target",
                        "start_series_index": 400,
                        "end_series_index": 500,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    result = evaluate(profile, output, tracks_path)
    side = result["sides"]["image_left"]

    assert side["site_minimum_all_segments"]["branch_label"] == "CCA"
    assert side["site_minimum_all_segments"]["equivalent_diameter_mm"] == 4.0
    assert side["minimum"]["branch_label"] == "ICA"
    assert side["minimum"]["equivalent_diameter_mm"] == 6.0
    assert side["minimum_selection"] == "ica_first_near_bifurcation"
    assert side["reference_proxy"]["compatible_with_ica_style_reference"] is True
    assert side["reference_proxy"]["source_branch"] == "ICA"
    assert side["reference_proxy"]["rule"] == "terminal_ica_profile_segment_median"
