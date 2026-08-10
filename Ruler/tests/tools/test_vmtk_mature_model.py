from __future__ import annotations

import json
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from generate_target_mvp_v4_3d_viewer import HTML_TEMPLATE, _viewer_mature_model  # noqa: E402


def test_vmtk_patient_xyz_is_converted_to_viewer_coordinates(tmp_path: Path) -> None:
    model_dir = tmp_path / "07_mature_model" / "vmtk_target"
    model_dir.mkdir(parents=True)
    (model_dir / "mature_model.json").write_text(
        json.dumps(
            {
                "surface": {"points": [-90.0, -99.0, -190.0, -80.0, -98.0, -189.0, -70.0, -97.0, -188.0], "triangles": [0, 1, 2]},
                "centerlines": {"points": [-90.0, -99.0, -190.0, -80.0, -98.0, -189.0], "lines": [[0, 1]]},
            }
        ),
        encoding="utf-8",
    )
    (model_dir / "mature_model_manifest.json").write_text(
        json.dumps({"status": "CANDIDATE_GEOMETRY_ONLY", "centerlines": {"status": "VMTK_CENTERLINES_BUILT"}}),
        encoding="utf-8",
    )

    payload = _viewer_mature_model(
        tmp_path,
        {"patient_coordinate_origin_mm": [-100.0, -100.0, -200.0]},
        (0.0, 0.0, 0.0),
    )

    assert payload is not None
    assert payload["surface"]["points"] == [10.0, 10.0, -1.0, 20.0, 11.0, -2.0, 30.0, 12.0, -3.0]
    assert payload["centerlines"]["lines"] == [[0, 1]]
    assert payload["centerlineStatus"] == "VMTK_CENTERLINES_BUILT"


def test_html_exposes_reproducible_multiview_evidence_controls() -> None:
    for preset in ("anterior", "posterior", "left", "right", "superior", "inferior", "oblique"):
        assert f'value="{preset}"' in HTML_TEMPLATE or f"{preset}: {{ direction:" in HTML_TEMPLATE
    assert 'id="camera-preset"' in HTML_TEMPLATE
    assert 'id="capture-view"' in HTML_TEMPLATE
    assert 'toDataURL("image/png")' in HTML_TEMPLATE
    assert 'id="show-points" type="checkbox"></label>' in HTML_TEMPLATE
    assert 'id="show-candidate-hu" type="checkbox"></label>' in HTML_TEMPLATE
    assert "const matureSurfaceIsPrimary = matureSurfaceGroup.visible" in HTML_TEMPLATE
    assert "opacity: 0.62" in HTML_TEMPLATE
