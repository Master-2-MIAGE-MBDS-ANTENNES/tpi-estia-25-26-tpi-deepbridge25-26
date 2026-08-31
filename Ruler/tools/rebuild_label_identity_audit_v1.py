"""Rebuild the case-local label identity audit after audit logic changes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT_ROOT = ROOT / "carotid-stenosis" / "measurement"
sys.path.insert(0, str(MEASUREMENT_ROOT))

from label_identity_audit_v1 import build_label_identity_audit  # noqa: E402


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build(result_dir: Path, output: Path | None = None) -> dict[str, Any]:
    result_dir = result_dir.resolve()
    graph = _read_json(result_dir / "03_graph" / "four_vessel_candidates_v3.json")
    volume_index = _read_json(result_dir / "01_volume" / "volume_index.json")
    config_path = ROOT / "carotid-stenosis" / "config" / "target-mvp-v4.json"
    config = _read_json(config_path) if config_path.is_file() else {}
    report = build_label_identity_audit(result_dir, graph, volume_index, config)
    output = (output or result_dir / "03_graph" / "label_identity_audit_v1.json").resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
