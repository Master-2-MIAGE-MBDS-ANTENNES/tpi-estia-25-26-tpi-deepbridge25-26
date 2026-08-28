"""Compare centerline and label/HU evidence for a carotid fork."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_three_route_comparison_viewer import native_split_upper, required_label_geometry  # noqa: E402


def _distance_2d(first: dict[str, Any], second: dict[str, Any]) -> float:
    return float(((float(first["x_px"]) - float(second["x_px"])) ** 2 + (float(first["y_px"]) - float(second["y_px"])) ** 2) ** 0.5)


def centerline_route(graph: dict[str, Any]) -> dict[str, Any]:
    tracks = {str(item["id"]): item for item in graph.get("tracks", [])}
    sides = []
    for side in ("left", "right"):
        cca = tracks[f"{side}_cca_candidate"]
        ica = tracks[f"{side}_ica_candidate"]
        eca = tracks[f"{side}_eca_reference"]
        fork_index = int(graph["bifurcations"][f"image_{side}"]["series_index"])
        cca_at_fork = [item for item in cca["points"] if int(item["series_index"]) == fork_index][-1]
        ica_at_fork = [item for item in ica["points"] if int(item["series_index"]) == fork_index][0]
        eca_at_fork = [item for item in eca["points"] if int(item["series_index"]) == fork_index][0]
        sides.append({
            "side": side,
            "forkSeriesIndex": fork_index,
            "tracksAtFork": [cca["id"], ica["id"], eca["id"]],
            "ccaToIcaEndpointDistancePx": round(_distance_2d(cca_at_fork, ica_at_fork), 4),
            "ccaToEcaReferenceDistancePx": round(_distance_2d(cca_at_fork, eca_at_fork), 4),
            "ccaIcaJoin": "PASS" if _distance_2d(cca_at_fork, ica_at_fork) <= 0.01 else "NOT_EVALUABLE",
            "ecaStatus": "REFERENCE_ONLY",
            "meaning": "Three candidate tracks are represented on the same candidate fork slice.",
            "limitation": "Same-slice candidate tracks do not prove a 3D CTA lumen bifurcation."
        })
    return {
        "status": "CANDIDATE_FORK_SLICE_FOUND",
        "method": "recorded_centerline_graph_and_fork_slice",
        "sides": sides,
        "medicalIdentityConfirmed": False,
    }


def volume_route(result_dir: Path) -> dict[str, Any]:
    volume = np.load(result_dir / "01_volume_highres" / "volume_fullres.npz", allow_pickle=False)["volume"]
    index = json.loads((result_dir / "01_volume_highres" / "volume_fullres_index.json").read_text(encoding="utf-8"))
    spacing = tuple(float(value) for value in index["spacing_zyx_mm"])
    labels, sources = required_label_geometry(result_dir, volume.shape)
    sides = []
    for side in ("left", "right"):
        _, _, evidence = native_split_upper(volume, labels[f"common_carotid_artery_{side}"], spacing)
        sides.append({
            "side": side,
            "ccaLabel": f"common_carotid_artery_{side}",
            "labelSource": next(source for source in sources if f"common_carotid_artery_{side}" in source),
            "splitEvidence": evidence,
            "medicalIdentityConfirmed": False,
        })
    return {
        "status": "LABEL_HU_SPLIT_REVIEW",
        "method": "CCA_label_anchored_local_HU_two_branch_search",
        "sides": sides,
        "requiredreview": "review the returned split region in the original CTA; branch masks remain unnamed candidates.",
        "medicalIdentityConfirmed": False,
    }


def build(result_dir: Path, output: Path) -> dict[str, Any]:
    graph_path = result_dir / "03_graph" / "four_vessel_candidates_v3.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    payload = {
        "status": "TWO_EVIDENCE_BIFURCATION_REVIEW",
        "caseId": result_dir.name,
        "objective": "Provide two reviewable evidence paths for the candidate CCA-to-ICA bifurcation point.",
        "routes": {
            "route1_centerline": centerline_route(graph),
            "route2_label_hu_geometry": volume_route(result_dir),
        },
        "comparison": {
            "evidenceCombination": "centerline_plus_label_hu_cross_check",
            "why": "The centerline evidence identifies candidate fork slices while the label/HU evidence checks whether a local two-branch enhanced region exists.",
            "notAcceptedAsProof": [
                "centerline-only endpoint coincidence",
                "same-slice ECA reference line alone",
                "smooth 3D appearance alone",
                "unverified external model output"
            ],
            "medicalIdentityConfirmed": False,
            "formalStenosisPercent": None,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.result_dir, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
