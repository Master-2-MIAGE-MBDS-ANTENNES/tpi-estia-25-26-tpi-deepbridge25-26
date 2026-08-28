import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "carotid-stenosis" / "measurement"))

from bind_branch_labeled_profile import bind_profile_rows, write_bound_profile


def _row(branch: str, side: str, index: int) -> dict[str, str]:
    return {
        "profile_index": str(index),
        "centerline_point_id": str(index),
        "source_series_index": str(100 + index),
        "branch_label": branch,
        "track_side": side,
        "equivalent_diameter_mm": "6.0",
    }


def test_bind_profile_rows_preserves_source_and_adds_explicit_track_ids():
    rows, audit = bind_profile_rows([
        _row("CCA", "image_left", 0),
        _row("ICA", "image_left", 1),
        _row("CCA", "image_right", 2),
        _row("ICA", "image_right", 3),
    ])

    assert [row["track_id"] for row in rows] == [
        "left_cca_candidate",
        "left_ica_candidate",
        "right_cca_candidate",
        "right_ica_candidate",
    ]
    assert all(row["branch_binding_status"] == "SOURCE_CENTERLINE_BRANCH_BOUND" for row in rows)
    assert audit["row_count"] == 4
    assert audit["medical_identity_confirmed"] is False


def test_bind_profile_rows_blocks_unbound_branch_without_fabricating_identity():
    rows, audit = bind_profile_rows([_row("ECA", "image_left", 0)])

    assert rows[0]["track_id"] == ""
    assert rows[0]["branch_binding_status"] == "UNBOUND_REQUIRES_MANUAL_TRACK_SELECTION"
    assert audit["status"] == "BLOCKED_BRANCH_BINDING"
    assert audit["bound_row_count"] == 0


def test_write_bound_profile_writes_audit(tmp_path):
    source = tmp_path / "diameter_profile.csv"
    output = tmp_path / "branch_labeled_diameter_profile.csv"
    audit_path = tmp_path / "branch_labeled_diameter_profile.audit.json"
    rows = [_row("CCA", "image_left", 0)]
    with source.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    audit = write_bound_profile(source, output, audit_path)

    assert output.exists()
    assert json.loads(audit_path.read_text(encoding="utf-8"))["status"] == audit["status"]
    with output.open(newline="", encoding="utf-8") as handle:
        written = list(csv.DictReader(handle))
    assert written[0]["branch_id"] == "left_cca"
