# History and Limitations

## Main Approaches Tested

The project first tested a label-driven reconstruction route using model label
attributes. It produced a usable arterial body, but missing or inconsistent
upper-segment labels caused gaps and diameter mismatches.

A heterogeneous-label repair route was then tested. It combined the primary
label body with a separately generated repair candidate. The transition could
be displayed, but mixed source models introduced alignment, radius, and surface
continuity problems. It is therefore review-only and must remain visibly
separate from the baseline.

An interactive 3D reconstruction route was also tested with open-source
visualization and vessel-processing tools. It showed the overall arterial trend,
but surrounding bone and other structures made reliable automatic isolation
difficult. Manual block removal was not sufficiently stable for the formal
route.

## Current Choice

The current MVP keeps the source-bound six-label primary body and independent
centerline evidence. This is the most reproducible baseline available without
expert-labeled training data.

## Known Limitations

- The six-label baseline does not provide a stable direct ECA label.
- A label surface is not the same as a lumen-wall segmentation.
- A gap-free centerline does not prove that the corresponding surface is
  anatomically correct.
- Repair geometry can improve visual continuity but cannot create medical truth.
- Nine unreviewed cases are insufficient to claim clinical accuracy.
- Expert-labeled cases are required for supervised model training and reliable
  vessel-identity validation.
