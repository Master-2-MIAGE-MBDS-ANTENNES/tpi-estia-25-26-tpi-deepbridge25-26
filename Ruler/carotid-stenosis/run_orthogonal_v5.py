"""Run the rule-route orthogonal candidate measurement stage.

The implementation is temporarily imported from the existing measurement
prototype so the route can be separated without rewriting the validated
experiment in place. Paths and output locations come from the route config.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path


ROUTE_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = ROUTE_ROOT.parents[1]
DEFAULT_CONFIG = ROUTE_ROOT / "config" / "prototype-v1.json"
MEASUREMENT_ROOT = ROUTE_ROOT / "measurement"
sys.path.insert(0, str(MEASUREMENT_ROOT))

from measure_orthogonal_candidate_v5 import build_parser as build_measurement_parser
from measure_orthogonal_candidate_v5 import run as run_measurement


def load_config(path: Path) -> dict[str, object]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def route_output_dir(config: dict[str, object], case_id: str) -> Path:
    artifacts = config["artifacts"]
    root = REPOSITORY_ROOT / str(artifacts["root"])
    case_directory = str(artifacts["case_directory"]).format(case_id=case_id)
    return root / case_directory


def build_parser() -> argparse.ArgumentParser:
    parser = build_measurement_parser()
    parser.description = "Run the DeepBridge deterministic rule-route v5 stage."
    output_action = parser._option_string_actions.get("--output-dir")
    if output_action is not None:
        output_action.required = False
        output_action.default = None
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--centerline-points", type=Path)
    parser.add_argument("--centerline-overlay", type=Path)
    return parser


def resolve_optional_input(path: Path | None) -> Path | None:
    if path is None:
        return None
    return path if path.is_absolute() else REPOSITORY_ROOT / path


def package_centerline_artifacts(args: argparse.Namespace, result: dict[str, object]) -> None:
    output_dir = Path(args.output_dir)
    artifacts = result.setdefault("artifacts", {})
    for input_path, output_name, artifact_key in (
        (args.centerline_points, "centerline_points.csv", "centerline_points_csv"),
        (args.centerline_overlay, "centerline_overlay.png", "centerline_overlay"),
    ):
        source = resolve_optional_input(input_path)
        if source is None:
            continue
        if not source.exists():
            raise FileNotFoundError(f"centerline artifact not found: {source}")
        target = output_dir / output_name
        shutil.copy2(source, target)
        artifacts[artifact_key] = str(target)

    if artifacts.get("centerline_points_csv") or artifacts.get("centerline_overlay"):
        for stage in result.get("pipeline_stages", []):
            if stage.get("stage") == "R2_candidate_centerline":
                stage.setdefault("outputs", [])
                for key in ("artifacts.centerline_points_csv", "artifacts.centerline_overlay"):
                    if key not in stage["outputs"]:
                        stage["outputs"].append(key)
        result_path = Path(artifacts["result_json"])
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    config_path = args.config if args.config.is_absolute() else REPOSITORY_ROOT / args.config
    config = load_config(config_path)
    args.output_dir = route_output_dir(config, args.case_id)
    result = run_measurement(args)
    package_centerline_artifacts(args, result)


if __name__ == "__main__":
    main()
