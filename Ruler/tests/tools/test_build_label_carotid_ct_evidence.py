from pathlib import Path
import sys

import numpy as np


TOOLS = Path(__file__).parents[2] / "tools"
sys.path.insert(0, str(TOOLS))

from build_label_carotid_ct_evidence import _downsample_mask, _measure  # noqa: E402


def test_hu_evidence_is_independent_of_centerline():
    volume = np.full((4, 8, 8), -100.0, dtype=np.float32)
    mask = np.zeros_like(volume, dtype=bool)
    mask[1:4, 2:4, 2:4] = True
    volume[mask] = 500.0

    result = _measure(volume, mask, "common_carotid_artery_left", "left", "CCA")

    assert result["status"] == "SUPPORTING_CTA_HU_LABEL"
    assert result["enhanced_voxel_fraction"] == 1.0
    assert result["medical_identity_confirmed"] is False


def test_downsample_preserves_volume_shape():
    mask = np.ones((2, 8, 8), dtype=bool)
    result = _downsample_mask(mask, (2, 4, 4), 2)
    assert result.shape == (2, 4, 4)
