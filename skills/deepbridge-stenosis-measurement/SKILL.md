---
name: deepbridge-stenosis-measurement
description: Design, implement, or review carotid stenosis measurement logic for DeepBridge. Use when converting segmentation masks into lumen areas, diameters, centerlines, left/right stenosis percentages, NASCET-like measurements, confidence scores, or clinically explainable API/viewer outputs.
---

# DeepBridge Stenosis Measurement

## Overview

Treat stenosis measurement as a geometric and clinical measurement problem, not just a segmentation score. Outputs must be explainable and marked as research assistance, not diagnosis.

## Preferred Measurement Flow

1. Start from a validated lumen segmentation mask for left and right carotids.
2. Extract or approximate a centerline for each side.
3. Sample cross-sections orthogonal to the centerline.
4. Compute lumen area and equivalent diameter per cross-section.
5. Identify the minimal lumen diameter region.
6. Select a normal reference segment using an explicit rule.
7. Compute a NASCET-like estimate:

```text
stenosis_percent = (1 - minimal_lumen_diameter / reference_diameter) * 100
```

8. Return measurement provenance: slices/positions used, model version, preprocessing version, and failure warnings.

## Avoid

- Do not present `area / max_area` alone as clinically final.
- Do not use pixel counts without pixel spacing when physical dimensions matter.
- Do not hide failed side detection behind a numeric zero.
- Do not average all slices without explaining how the reference region was chosen.

## Fallback For Early Prototypes

If centerlines are not implemented yet, a temporary area-based estimate is acceptable only if:

- The API response says it is a prototype estimate.
- The result includes the slice range and area list used.
- The code path is named accordingly, for example `prototype_area_estimate`.
- The roadmap still points to centerline/cross-section measurement.

## API Output Guidelines

Include enough detail for viewer inspection:

- left and right stenosis percentages, nullable on failure
- selected minimal-lumen location
- selected reference location
- confidence or quality flags
- model and measurement versions
- warnings such as incomplete series, poor segmentation, or missing spacing

## Review Checklist

- Are left and right sides handled independently?
- Are units clear: pixels, millimeters, or percent?
- Are invalid masks and missing metadata handled explicitly?
- Is the reference segment selection deterministic and documented?
- Can a viewer highlight the measurement locations?
- Is the wording research/assistive rather than diagnostic?

## Done Criteria

- Measurement code returns nullable or flagged outputs on failure.
- Result structure supports future OHIF overlay/review.
- Limitations are visible in API and documentation.
- Tests cover at least normal, missing-side, empty-mask, and missing-spacing cases.
