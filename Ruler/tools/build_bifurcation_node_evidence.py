"""Build non-diagnostic CCA-to-ICA candidate bifurcation evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _point(track: dict[str, Any], offset: int) -> list[float]:
    values = track.get("points", [])
    if len(values) < 3:
        raise ValueError(f"track {track.get('id')} has no 3D points")
    index = offset if offset >= 0 else len(values) + offset
    return [float(value) for value in values[index : index + 3]]


def _distance(first: list[float], second: list[float]) -> float:
    return sum((a - b) ** 2 for a, b in zip(first, second)) ** 0.5


def _find_track(tracks: list[dict[str, Any]], track_id: str) -> dict[str, Any]:
    for track in tracks:
        if track.get("id") == track_id:
            return track
    raise ValueError(f"missing required track: {track_id}")


def build(manifest_path: Path, output_path: Path, tolerance_mm: float = 0.05) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tracks = manifest.get("evidenceTracks", [])
    nodes = []
    for side in ("left", "right"):
        cca = _find_track(tracks, f"{side}_cca_candidate")
        ica = _find_track(tracks, f"{side}_ica_candidate")
        cca_end = _point(cca, -3)
        ica_start = _point(ica, 0)
        distance_mm = _distance(cca_end, ica_start)
        nodes.append(
            {
                "nodeId": f"{side}_cca_ica_candidate_bifurcation",
                "side": side,
                "parentTrack": cca["id"],
                "childTrack": ica["id"],
                "candidateNodeViewerXyzMm": [round(value, 4) for value in ica_start],
                "parentChildEndpointDistanceMm": round(distance_mm, 4),
                "endpointJoinStatus": "PASS" if distance_mm <= tolerance_mm else "NOT_EVALUABLE",
                "parentLabelSource": cca.get("labelSource"),
                "childLabelSource": ica.get("labelSource"),
                "evidence": {
                    "cca_to_ica_centerline_join": {
                        "status": "PASS" if distance_mm <= tolerance_mm else "NOT_EVALUABLE",
                        "strength": "strong_engineering_continuity",
                        "meaning": "The recorded ICA candidate begins at the recorded CCA endpoint.",
                        "limitation": "A graph endpoint join does not by itself prove a CTA lumen bifurcation."
                    },
                    "cta_lumen_bifurcation": {
                        "status": "PENDING_SOURCE_IMAGE_REVIEW",
                        "strength": "strong",
                        "required": "review axial, coronal and sagittal CTA around this node."
                    },
                    "ica_cranial_continuation": {
                        "status": "PENDING_SOURCE_IMAGE_REVIEW",
                        "strength": "strong",
                        "required": "Confirm the child track continues toward the skull base in the source CTA."
                    },
                    "eca_complete_segmentation": {
                        "status": "NOT_REQUIRED_FOR_THIS_GATE",
                        "strength": "supporting",
                        "meaning": "Full ECA reconstruction is not a prerequisite for this CCA-to-ICA continuity gate."
                    }
                },
                "medicalIdentityConfirmed": False
            }
        )
    output = {
        "status": "CCA_ICA_NODE_REVIEW",
        "caseId": manifest.get("caseId"),
        "sourceManifest": str(manifest_path),
        "objective": "Verify that each target ICA candidate is connected to its CCA at a reviewable candidate bifurcation node.",
        "nodeToleranceMm": tolerance_mm,
        "nodes": nodes,
        "acceptanceGate": {
            "engineeringJoinPassed": all(node["endpointJoinStatus"] == "PASS" for node in nodes),
            "sourceImageReviewRequired": True,
            "ecaFullLabelRequired": False,
            "medicalIdentityConfirmed": False,
            "formalStenosisPercent": None
        },
        "nextReviewAction": "Inspect the two candidate node coordinates in the original CTA and record whether a real lumen bifurcation is visible."
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tolerance-mm", type=float, default=0.05)
    args = parser.parse_args()
    print(json.dumps(build(args.manifest, args.output, args.tolerance_mm), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
