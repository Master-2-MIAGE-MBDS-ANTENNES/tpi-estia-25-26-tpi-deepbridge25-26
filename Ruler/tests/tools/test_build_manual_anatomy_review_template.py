from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from build_manual_anatomy_review_template import build


def test_template_is_source_bound_and_incomplete(tmp_path: Path) -> None:
    result_dir = tmp_path
    (result_dir / "05_review").mkdir()
    (result_dir / "result.json").write_text(
        json.dumps(
            {
                "source": {
                    "case_id": "case-1",
                    "series_uid": "series-1",
                    "selected_sop_uids": ["sop-1", "sop-2"],
                }
            }
        ),
        encoding="utf-8",
    )

    output = build(result_dir)
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert payload["case_id"] == "case-1"
    assert payload["series_uid"] == "series-1"
    assert payload["review_status"] == "INCOMPLETE"
    assert payload["reviewed_sop_uids"] == ["sop-1", "sop-2"]
    assert payload["confirmed_cca_ica_labels"] is False
    assert payload["confirmed_cca_ica_eca_labels"] is False
    assert payload["review_details"]["image_left"]["cca_upstream_origin"] == "UNABLE"
    assert payload["review_details"]["image_right"]["lumen_boundary"] == "UNABLE"

    with pytest.raises(FileExistsError):
        build(result_dir)
