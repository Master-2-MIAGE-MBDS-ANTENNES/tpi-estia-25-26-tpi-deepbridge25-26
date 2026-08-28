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

The current result is not a completed clinical conclusion. The main unresolved
items are expert confirmation of vessel identity, lumen-boundary confirmation,
normal-reference selection, and validation of the measurement position.

## Acceptance Boundary

The route is accepted for engineering review when the HTML and JSON outputs are
source-bound, coordinate checks pass, the geometry and centerlines are visible,
and the review state is explicit. It is not accepted for a formal stenosis
percentage until all medical review gates pass.
