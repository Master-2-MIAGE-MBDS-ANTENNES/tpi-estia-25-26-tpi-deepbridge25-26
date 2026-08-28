# Report Boundary

`Ruler/reports/` is the report boundary inside the rule-route source tree. It
contains only lightweight guidance required for delivery or manual review.

HTML pages, images, JSON summaries, and run logs generated for a case are
managed by the configured runtime output root. They are not copied into
`Ruler/`, which keeps large artifacts, stale versions, and case caches out of
the source tree. Use the `05_review/` directory and result manifest in the
corresponding runtime package to inspect a generated case.

The following do not belong here: raw DICOM, model weights, temporary run
directories, browser caches, and historical experiment copies.
