# Rule Route History Convergence and Current Inheritance

## Purpose

This page converges earlier experiments into one reviewable rule route. Experimental and failed routes remain traceable but are not new execution entries or result definitions.

## Inherited main chain

```text
Complete CTA/TSA DICOM
  -> unique series binding and patient-space reconstruction
  -> TotalSegmentator labels for aorta, brachiocephalic trunk, bilateral CCA, and bilateral ICA
  -> six-label joint surface
  -> boundary-constrained gap completion
  -> unified distance-field surface and smoothing
  -> CCA/ICA candidate centerline overlays
  -> spatial HTML review
```

Case `0350623919` can generate a continuous candidate 3D body and centerlines. Body geometry and centerlines are separate layers; the HTML is for spatial review and does not constitute medical confirmation.

## Current result boundary

- Available: label-driven candidate surfaces for the aorta, brachiocephalic trunk, bilateral CCA, and bilateral ICA.
- Available: label-gap auditing, bounded completion, continuity checks, surface smoothing, and HTML review.
- Missing: a direct ECA label or validated substitute segmentation evidence.
- Main bottleneck: constrain the trustworthy scope of gap completion and support identity with ECA or bifurcation evidence, rather than merely drawing a surface.
- Incomplete: expert confirmation, a validated lumen boundary, a normal reference segment, and a formal stenosis percentage.

Case-level `05_review/breakpoint_evidence.json` records the current high-risk gaps. The right CCA label observation ratio is about `41.43%`; the left CCA-to-ICA label gap is `23.727 mm`. Both require priority manual or expert review. ECA remains `MISSING_DIRECT_LABEL`; it is not geometrically inferred or fabricated.

The ECA open-source model audit is recorded in `05_review/eca_model_availability.json`. No plug-in model was found that simultaneously provides CTA input, an independent ECA label, complete public inference code, downloadable weights, and a verifiable license. DBF-UNet remains a research candidate without complete training instructions and verifiable weights in the repository. nnU-Net may serve as a later training framework after expert ECA masks and an independent validation set are obtained. No new model is installed in this route and ECA is not inserted into the formal geometry.

`05_review/bifurcation_node_evidence.json` records candidate CCA/ICA centerline connection nodes. The engineering graph shows the ICA start and CCA end within tolerance, so the CCA-to-ICA centerline join passes. Native CTA lumen bifurcation and cranial continuation still require manual review. These nodes are review anchors, not automatic medical conclusions.

`05_review/bifurcation_route_comparison.json` compares three routes: same-slice branch candidates from the centerline graph, a CCA-label-anchored local HU two-branch search, and an open-source 3D model audit. Both sides find same-slice candidates for CCA, ICA, and ECA reference tracks at `series_index=620`. This supports a reviewable bifurcation layer but does not replace native CTA lumen review. Routes one and two are recommended for cross-checking; route three does not replace the main route.

The current delivery level remains `L1.5_candidate_tree_review`; `stenosis_percent` must remain `null`.

## Historical route classification

| Category | Treatment | Current position |
| --- | --- | --- |
| v2/v3 entries and old configuration | Retain for regression and historical comparison | Not a new execution entry |
| YOLO label-property 3D reconstruction | Used model labels to form an arterial 3D body | Insufficient label coverage and upper-segment continuity; not the formal body source |
| Heterogeneous label repair | Used another label result to fill the original model gap in HTML | Coordinate, scale, semantic, and boundary mismatch; excluded from the main route |
| 3D Slicer pipe or inner-vessel reconstruction | Reconstructed overall vessel course from CT/TSA | Useful for manual reference but adjacent bone and enhanced structures are difficult to remove consistently |
| Spatial fragmentation and manual block removal | Hid or removed surrounding structures by spatial blocks | Unstable block isolation and entity completeness; excluded as the formal construction method |
| Legacy candidate search, HU experiments, and VMTK tools | Retain source for review | Must not automatically overwrite the current result |
| TS + HU independent route | Run as a recorded comparison | Not included in the main HTML |
| VMTK route | Reproducible validation is not complete in the current environment | Independent later experiment; do not mix with the main route |
| Temporary sync scripts and compressed experiment packs | Removed from the project directory | Not formal source; required evidence is retained in this page and case artifacts |

## Directory governance

- `carotid-stenosis/`: only formal algorithm entry, configuration, and contracts.
- `tools/`: current execution, rendering, validation, and still-tested support tools.
- `docs/`: current status, convergence, and historical archive index.
- `learning/`: one learning master note, case map, and public reference set; no duplicate notebook.
- `reports/`: external or manual-review material.
- `tests/`: automated regression and contract tests.

## Next stage

1. Review the left and right candidate nodes in `bifurcation_node_evidence.json` against the three native CTA views.
2. If a real lumen bifurcation is visible, record the manual review result; a complete ECA mask is not a prerequisite for this stage.
3. For every gap, record native label distance, HU evidence, completion method, and manual-review state.
4. Validate visual continuity, label continuity, and centerline continuity as separate gates so smoothing cannot hide uncertainty.
5. Freeze the lumen boundary and normal reference segment only after expert confirmation; then enter formal stenosis evaluation.
