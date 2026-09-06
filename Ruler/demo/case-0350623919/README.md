# Ruler HTML demonstration case

This directory contains one locally runnable demonstration package for the
rule route.

- Input case: `input/SF103E8_10.241.3.232_20210118173900817_CT/`
- HTML entry point: `viewer/candidate_3d_viewer_v3.html`
- Displayed evidence: TotalSegmentator label geometry, CCA/ICA candidate
  tracks, and the continuity/breakpoint-repair candidate layer.

The HTML viewer reads the generated viewer payload and renders the case-level
three-dimensional result. It does not independently perform TotalSegmentator
inference in the browser. The DICOM input is retained for reproducible
re-execution through the Ruler measurement route.

The DICOM input is local demonstration data and should not be committed to the
remote repository without a separate data-storage and privacy decision.
