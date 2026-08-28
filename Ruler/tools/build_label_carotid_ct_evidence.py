"""Measure raw CTA/HU support for the independent CCA/ICA label baselines.

This check is independent of the candidate centerlines.  It only asks whether
the voxels covered by each TotalSegmentator label are present in the source CT
with arterial-range intensity and slice continuity.  It does not identify a
vessel and does not create a medical diagnosis.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np


TARGETS = (
    ("left", "CCA", "common_carotid_artery_left"),
    ("right", "CCA", "common_carotid_artery_right"),
    ("left", "ICA", "internal_carotid_artery_left"),
    ("right", "ICA", "internal_carotid_artery_right"),
)
VERSION = "label_carotid_ct_evidence_v1"
LOW_HU = 180.0
HIGH_HU = 1200.0


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_mask(path: Path) -> np.ndarray:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "carotid-stenosis" / "measurement"))
    from label_identity_audit_v1 import load_nifti_mask_zyx

    return load_nifti_mask_zyx(path)


def _downsample_mask(mask: np.ndarray, shape: tuple[int, int, int], xy_stride: int) -> np.ndarray:
    if mask.shape[0] != shape[0]:
        raise ValueError(f"z shape mismatch: label={mask.shape}, volume={shape}")
    sampled = mask[:, ::xy_stride, ::xy_stride]
    if sampled.shape[1:] != shape[1:]:
        sampled = sampled[:, : shape[1], : shape[2]]
    if sampled.shape != shape:
        raise ValueError(f"xy shape mismatch after downsample: label={mask.shape}, volume={shape}, stride={xy_stride}")
    return sampled


def _measure(volume: np.ndarray, mask: np.ndarray, label_name: str, side: str, segment: str) -> dict[str, Any]:
    counts = mask.sum(axis=(1, 2)).astype(int)
    valid_slices = np.flatnonzero(counts >= 3)
    values = volume[mask]
    enhanced = values[(values >= LOW_HU) & (values <= HIGH_HU)]
    if len(valid_slices):
        first, last = int(valid_slices[0]), int(valid_slices[-1])
        expected = last - first + 1
        gap_slices = int(expected - len(valid_slices))
        slice_enhanced_fraction = []
        for z in valid_slices:
            slice_values = volume[z][mask[z]]
            slice_enhanced_fraction.append(float(np.mean((slice_values >= LOW_HU) & (slice_values <= HIGH_HU))))
    else:
        first = last = None
        gap_slices = 0
        slice_enhanced_fraction = []
    enhanced_fraction = float(len(enhanced) / max(len(values), 1))
    gap_fraction = float(gap_slices / max(last - first + 1, 1)) if first is not None else 1.0
    # This is an image-support status only; it is intentionally not an identity gate.
    status = "SUPPORTING_CTA_HU_LABEL" if enhanced_fraction >= 0.5 and gap_fraction <= 0.2 else "WEAK_CTA_HU_LABEL_SUPPORT"
    return {
        "id": f"{side}_{segment.lower()}_label_ct_evidence",
        "side": side,
        "segment": segment,
        "source_label": label_name,
        "status": status,
        "slice_range": [first, last],
        "valid_slice_count": int(len(valid_slices)),
        "gap_slice_count_inside_range": gap_slices,
        "gap_fraction_inside_range": round(gap_fraction, 6),
        "label_voxel_count": int(len(values)),
        "enhanced_hu_range": [LOW_HU, HIGH_HU],
        "enhanced_voxel_fraction": round(enhanced_fraction, 6),
        "enhanced_hu_median": round(float(np.median(enhanced)), 3) if len(enhanced) else None,
        "source_hu_median": round(float(np.median(values)), 3) if len(values) else None,
        "slice_enhanced_fraction_p10": round(float(np.percentile(slice_enhanced_fraction, 10)), 6) if slice_enhanced_fraction else None,
        "medical_identity_confirmed": False,
    }


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    manifest = _read_json(result_dir / "08_totalsegmentator" / "run_manifest.json")
    source_map = manifest.get("required_label_sources", {})
    xy_stride = int(volume_index.get("xy_stride", 1))
    evidence = []
    for side, segment, label_name in TARGETS:
        relative = source_map.get(label_name)
        if not relative:
            raise ValueError(f"Missing source mapping for {label_name}")
        mask = _downsample_mask(_load_mask(result_dir / relative), volume.shape, xy_stride)
        evidence.append(_measure(volume, mask, label_name, side, segment))
    return {
        "version": VERSION,
        "status": "SUPPORTING_ONLY",
        "case_id": result_dir.name,
        "method": {
            "name": "raw_ct_hu_statistics_inside_native_totalsegmentator_label_masks",
            "volume": "01_volume/volume.npz",
            "xy_stride": xy_stride,
            "candidate_centerline_used": False,
            "interpolation_used": False,
        },
        "thresholds": {
            "low_hu": LOW_HU,
            "high_hu": HIGH_HU,
            "minimum_enhanced_fraction_for_support": 0.5,
            "maximum_internal_gap_fraction_for_support": 0.2,
        },
        "evidence": evidence,
        "medical_identity_confirmed": False,
        "limitation": "CT/HU compatibility supports label plausibility only; it cannot prove CCA/ICA identity or replace MPR expert review.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build(args.result_dir, args.output)
    output = (args.output or args.result_dir / "05_review" / "label_carotid_ct_evidence_v1.json").resolve()
    _write_json(output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
