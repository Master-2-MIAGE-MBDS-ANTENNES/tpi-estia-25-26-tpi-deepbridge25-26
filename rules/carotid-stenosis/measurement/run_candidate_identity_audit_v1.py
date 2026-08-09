"""Run the candidate identity exclusion and stability audit for one case."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

MEASUREMENT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(MEASUREMENT_ROOT))

from candidate_identity_audit_v1 import build_candidate_identity_audit  # noqa: E402


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _config_from_result(result: dict[str, Any]) -> dict[str, Any]:
    params = result.get("parameters", {})
    hu_range = params.get("hu_range", [180.0, 1050.0])
    return {
        "z_stride": int(params.get("z_stride", 4)),
        "low_hu": float(hu_range[0]),
        "high_hu": float(hu_range[1]),
        "bone_hu": float(params.get("bone_hu", 1400.0)),
        "cca_z_ratio": params.get("cca_z_ratio", [0.28, 0.58]),
        "branch_z_ratio": params.get("branch_z_ratio", [0.50, 0.70]),
    }


def run(result_dir: Path) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    volume = np.load(result_dir / "01_volume" / "volume.npz", allow_pickle=False)["volume"]
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    base_result = _read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    audit = build_candidate_identity_audit(
        volume,
        tuple(float(value) for value in volume_index["spacing_zyx_mm"]),
        base_result,
        _config_from_result(base_result),
    )
    audit["source"] = {
        "result_dir": str(result_dir),
        "base_result": "03_graph/four_vessel_candidates_v3.json",
        "volume": "01_volume/volume.npz",
        "volume_index": "01_volume/volume_index.json",
    }
    output = result_dir / "03_graph" / "candidate_identity_audit_v1.json"
    _write_json(output, audit)
    return audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    args = parser.parse_args()
    audit = run(args.result_dir)
    print(json.dumps({
        "status": audit["status"],
        "engineering_score": audit["engineering_evidence"]["score"],
        "engineering_status": audit["engineering_evidence"]["status"],
        "stability_status": audit["parameter_stability"]["status"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
