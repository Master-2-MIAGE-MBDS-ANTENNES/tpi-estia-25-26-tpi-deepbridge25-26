# Rule Route Stage Status

## Read first: the reasoning index

This page is a short status guide for teammates, not a replacement for the reasoning record. The main rule-route index is the [continuous learning note](../../learning/project-learning-notes.md), which preserves the path from source-data understanding and CT review to vessel localization and route changes. Use this page for the current engineering result and the note for the background.

## 1. Why the rule route is used

The rule route does not train a model. It converts CTA/TSA data into a traceable and explainable geometry-processing chain. Candidate points retain source slices, SOP UIDs, patient coordinates, and measurement information whenever possible so a teammate or expert can return to the source image.

The route does not declare a structure to be a carotid artery from HU threshold alone. It first constructs possible vessel structure, spatial course, centerline, and diameter evidence, then sends the result through manual or expert anatomical confirmation.

## 2. Current processing route

```text
Complete CTA/TSA series
  -> bind and order DICOM slices
  -> select HU candidates in the target region
  -> connect adjacent candidate structures
  -> build 3D candidate centerlines and candidate graph
  -> sample orthogonal cross-sections along centerlines
  -> calculate area and equivalent-diameter curves
  -> generate HTML, review images, and JSON/CSV evidence
  -> confirm vessel identity and reference segment manually or by an expert
  -> calculate formal stenosis only after evidence is complete
```

The route has two boundaries:

- **Engineering boundary**: produce stable candidate structures and reviewable evidence from the source images.
- **Medical boundary**: confirm CCA, ICA, and ECA identity, lumen boundary, bifurcation, and normal reference segment.

Passing the engineering boundary does not mean that the medical boundary has passed.

## 3. Completed work

- Bind a target series by `SeriesInstanceUID` and order it by patient-space position.
- Generate 3D candidate structures from a complete CTA/TSA series.
- Generate a candidate graph, candidate centerlines, candidate branches, and alternative tracks.
- Calculate orthogonal cross-sections, area, and equivalent-diameter proxies along candidate centerlines.
- Compare candidate-location stability under multiple HU configurations.
- Generate 3D HTML review output, MIP/axial review images, and JSON/CSV evidence.
- Retain DICOM files, SOP UIDs, slice indices, and patient-space coordinates for each result.

Implementation is under [`Ruler/carotid-stenosis/`](../../carotid-stenosis/); learning and reasoning are under [`Ruler/learning/`](../../learning/).

## 4. Standard output

The standard rule-route output is a candidate-tree review result, not a medical diagnostic report:

| Output | Current state | Description |
| --- | --- | --- |
| Target series and source binding | Complete | Traceable to specific DICOM/SOP records |
| 3D candidate tracks and candidate forest | Complete | Shows possible vessel course and alternative paths |
| Centerlines and spatial coordinates | Candidate-level complete | Can be checked against source slices |
| Diameter and area curves | Candidate-level complete | Equivalent diameter or proxy measurement |
| HTML and review images | Complete | Supports visual and expert comparison |
| CCA/ICA/ECA medical identity | Incomplete | Structures remain candidates |
| Formal stenosis percentage | Incomplete | `stenosis_percent = null` |

Current real-case run state:

```text
release_level: L1.5_candidate_tree_review
candidate_status: PASS
formal_status: NOT_EVALUABLE
stenosis_percent: null
```

Case `0350623919` has completed the candidate-review chain. The process, provenance, and 3D HTML are reviewable, but formal measurement remains blocked by the medical gates. Cross-case conclusions may be aggregated only after retaining case-level evidence for every run.

## 5. Main limitations

1. High HU, geometric continuity, spatial symmetry, or stability across thresholds show vascular-like signal but do not alone prove CCA, ICA, or ECA identity.
2. There is no expert-confirmed CCA, bifurcation, ICA, or ECA node and interval.
3. There is no validated lumen segmentation boundary; a threshold candidate cannot be treated as a true lumen mask.
4. There is no frozen, medically reviewed normal reference segment, so a candidate minimum diameter cannot be rewritten as a formal stenosis diameter.
5. The HTML is primarily a candidate-structure review tool; a visually continuous line is not medical confirmation.

## 6. Gap from the teacher target

The interpreted final target is:

```text
locate the carotid arteries
  -> distinguish bilateral CCA, ICA, and ECA
  -> confirm bifurcation and target vessel segment
  -> obtain reliable lumen and reference diameters
  -> calculate stenosis and provide standardized results
```

The project currently provides engineering candidate localization and review preparation. Medical evidence gates, a reliable lumen boundary, reference-segment confirmation, and formal measurement validation remain outstanding.

The repository does not contain a teacher-provided per-case gold standard, formal stenosis result, or acceptance file. It is therefore not honest to report a percentage-point difference from the teacher or a medical accuracy. The confirmed difference is the release level: the project is at `L1.5_candidate_tree_review`, while the teacher target corresponds to `L2_formal_measurement` after medical confirmation.

## 7. Next work

1. Use the learning notes and teaching material to align the team on CTA views, carotid bifurcation, and CCA/ICA/ECA terminology.
2. Review candidate images case by case and record vessel identity, laterality, bifurcation, and confidence interval.
3. Freeze a reviewed lumen mask or lumen boundary.
4. Freeze the normal-reference selection rule and rerun orthogonal diameter measurement.
5. Compare rule output with teacher or expert results by case, side, segment, and stenosis percentage.

Until steps 2 through 4 are complete, do not call a candidate line a confirmed carotid and do not write a proxy diameter or geometric stability as formal stenosis.

## 8. 3D geometry convergence

The current 3D body is the combination of a six-label TotalSegmentator entity, boundary-constrained gap completion, and one unified smoothing surface. It can construct candidate geometry for the aorta, brachiocephalic trunk, bilateral CCA, and bilateral ICA and overlay candidate centerlines in HTML.

The key remaining gaps are not more display layers:

- reliable ECA or bifurcation supporting evidence;
- fine-grained control of completion scope and confidence;
- an expert-confirmed lumen boundary and normal reference segment.

The result is a stage-level engineering deliverable: reviewable 3D geometry, not medical identity confirmation. See [history convergence](history-convergence.md) for the historical route and current inheritance.

## 9. Open-source cross-check: TotalSegmentator

TotalSegmentator was tested on case `0350623919` as read-only evidence for route cross-checking. It used the open-source `total` task with the `--fast` 3 mm setting and did not change the rule-route conclusion.

The rule candidate and TotalSegmentator were compared in the same volume-index coordinate system (`z,y,x`):

| Method | Left CCA z interval | Right CCA z interval | Left CCA x/y centroid | Right CCA x/y centroid |
| --- | --- | --- | --- | --- |
| Rule route candidate | 436-620 | 436-620 | x about 99-115 / y about 115-132 | x about 137-159 / y about 119-133 |
| TotalSegmentator CCA | 136-397 | 237-387 | x about 99-115 / y about 120-133 | x about 149-158 / y about 131-135 |

The two CCA results agree in x/y height but differ in z by about 60-70 mm. Measured CT HU supports enhancement in the rule-route CCA interval (`z436-596`, p90 about 259-559). The TotalSegmentator interval is strongest in its lower segment and weakens in the upper segment, suggesting conservative upper-segment detection rather than proving either method correct.

Engineering conclusions:

1. TotalSegmentator can automatically locate and segment bilateral CCA and can serve as an independent CCA landmark for rule or threshold cross-checking.
2. It does not provide ICA/ECA in this use, so it cannot replace the full CCA/ICA/ECA, bifurcation, and reference-segment target.
3. The x/y agreement and z disagreement must be checked against axial CT slices; neither method is declared correct from this comparison alone.
4. Merging TotalSegmentator CCA into the rule gate remains a separate decision after manual axial-slice review.

Artifacts are under `artifacts/target-mvp-v4/0350623919/05_review/overlineline_totalsegmentator_evidence/`.

## 10. Thoracic aortic-arch to CCA provenance review

The requested extension from a neck candidate to a thoracic aortic arch and CCA was reviewed as read-only evidence. It did not change the rule-route conclusion.

The volume has `patient_coordinate_origin_mm=[-129.5,-118.6,-231.75]` and `spacing_zyx=[0.3,1.0117,1.0117]`; z increases from `-231.75 mm` at the head side to `+136.95 mm` at the foot side. The TotalSegmentator NIfTI and `volume.npz` were checked to have the same affine and z order.

Key findings:

1. The old displayed aortic arch position was wrong. A TotalSegmentator `aorta` object at z 0-196 (`-232` to `-173 mm`, upper head/neck) was not the thoracic arch. The actual thoracic segment is around z 780-935 and was not covered by a vascular structure in the TotalSegmentator output; only brain/skull structures were present there.
2. The actual thoracic arch is within the volume field of view around z 780-935 and has clear contrast enhancement, with maxima about 1300-2000 HU.
3. Automatic isolation of a unique arch is not reliable in this case. The thoracic region is a connected contrast-enhanced mediastinal network containing aorta, superior vena cava, cardiac chambers, and related structures. HU plus largest-component selection produced a large connected block; blob tracking and a coarse Frangi corridor did not isolate the arch.
4. Multi-angle visual review of the VMTK thoracic reconstruction did not show a reliable thick main trunk or a clear arch shape, and its relation to CCA could not be confirmed. This agrees with the quantitative analysis.

Engineering conclusion: unique arch separation requires an anatomical semantic seed or prior, such as ascending aorta, arch top, or proximal descending aorta, or a dedicated thoracic-aorta segmentation task followed by expert review. HU, connected components, one Frangi pass, and circular-lumen assumptions are insufficient for this case.

The current volume and rule output do not support automatic aortic-arch-to-CCA provenance labeling. Visual and VMTK artifacts are under `artifacts/target-mvp-v4/0350623919/05_review/chest_trace_vision/`.

## 11. Related entries

- [Learning and reasoning index](../../learning/README.md)
- [MVP solution](../../carotid-stenosis/mvp-plan.md)
- [MVP evaluation status](../mvp-evaluation-status.md)
- [Report materials](../../reports/README.md): case 3D HTML is managed by the run output root.
