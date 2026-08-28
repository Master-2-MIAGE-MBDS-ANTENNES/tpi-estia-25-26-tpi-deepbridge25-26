"""Build a structured, non-diagnostic breakpoint evidence summary."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def classify_gap(gap_mm: float, method: str) -> tuple[str, str]:
    if gap_mm <= 1.0:
        return "label_connected_or_near_connected", "strong_label_continuity"
    if gap_mm <= 5.0:
        return "short_bounded_bridge", "local_hu_endpoint_evidence"
    if method == "centerline_tangent_extrapolated_tube":
        return "long_centerline_guided_repair", "centerline_guidance_only_pending_review"
    return "long_bounded_repair", "requires_manual_review"


def build(manifest_path: Path, output_path: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    context = manifest["contextLayers"][0]
    continuity = context["continuityRepair"]
    repairs = []
    for item in continuity["repairs"]:
        category, evidence = classify_gap(float(item["gapMm"]), item["method"])
        repairs.append(
            {
                "from": item["from"],
                "to": item["to"],
                "gapMm": item["gapMm"],
                "category": category,
                "method": item["method"],
                "evidenceLevel": evidence,
                "addedVoxels": item["addedVoxels"],
                "postRepairConnected": item["postRepairConnected"],
                "medicalIdentityConfirmed": False,
            }
        )
    centerline = []
    for item in continuity["centerlineCoverage"]:
        observed = float(item["observedCenterlineFraction"])
        centerline.append(
            {
                "trackId": item["trackId"],
                "observedCenterlineFraction": observed,
                "finalCenterlineFraction": item["finalCenterlineFraction"],
                "category": "observed_label_supported" if observed >= 0.8 else "large_unobserved_segment",
                "repairMethod": item["method"],
                "medicalIdentityConfirmed": False,
            }
        )
    output = {
        "status": "BREAKPOINT_EVIDENCE_REVIEW",
        "caseId": manifest["caseId"],
        "sourceManifest": str(manifest_path),
        "continuityGate": continuity["continuityGate"],
        "summary": {
            "rawLabelVoxelCount": continuity["rawLabelVoxelCount"],
            "repairedBodyVoxelCount": continuity["repairedBodyVoxelCount"],
            "synthesizedVoxelRatio": continuity["synthesizedVoxelRatio"],
            "maxGapBeforeRepairMm": continuity["maxEndpointGapBeforeRepairMm"],
        },
        "breakpoints": repairs,
        "centerlineCoverage": centerline,
        "eca": {
            "status": "MISSING_DIRECT_LABEL",
            "labelSourceSearched": context["allLabelSources"],
            "includedInGeometry": False,
            "inferredFromGeometry": False,
            "nextEvidence": "external carotid label, bifurcation annotation, or expert-reviewed candidate mask",
        },
        "medicalIdentityConfirmed": False,
        "formalStenosisPercent": None,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.manifest, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
