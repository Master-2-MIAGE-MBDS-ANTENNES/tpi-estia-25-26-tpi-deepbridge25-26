# Route Status

## Current Pipeline

1. Ingest a complete CTA/TSA DICOM series and preserve source geometry.
2. Generate the registered six-label baseline masks.
3. Build the primary arterial surface from those masks.
4. Keep centerlines as an independent review layer.
5. Compute candidate diameters at source-bound positions.
6. Render the HTML review package and machine-readable records.
7. Hold formal stenosis output behind manual identity and measurement gates.

## Current Result

The baseline route can show the main arterial geometry, the CCA/ICA candidate
tracks, and the review locations in one source-bound coordinate system. It is
usable as an engineering review artifact.

The engineering result is separate from the clinical conclusion. Formal release
uses expert confirmation of vessel identity, lumen boundary, normal reference,
and measurement position as its evidence conditions.

## Acceptance Boundary

The route is accepted for engineering review when the HTML and JSON outputs are
source-bound, coordinate checks pass, the geometry and centerlines are visible,
and the review state is explicit. Formal stenosis release is enabled only after
all medical evidence gates pass.
