# DeepBridge Project Learning Notes

The record convention is no longer maintained separately; DAG block governance is now the single rule for this file.

## R-001 Source data

The source contains many DICOM files: 10,088 CT files and one SR file. DICOM metadata auditing found nine distinct `PatientID` values and 39 CT series. The current data can therefore be described as nine anonymized imaging cases, but not as a complete cohort or a healthy/diseased control set.

## R-002 TSA selection

TSA selection has two stages. Keyword, description, and metadata rules first create a candidate-series set and record why auxiliary series are excluded. Preview images and manual or expert review then confirm the primary series. A strong `TSA` candidate has been found for `0350623919`, but final confirmation of the full dataset is not complete.

The primary series is the only core input and final source. Auxiliary series are not used as primary training or inference data. `TSA` remains the primary-series candidate until image review produces the final list.

## R-003 CTA scan and TSA primary series

The reviewed TSA series belongs to one CTA scan and one series. It contains more than 1,200 ordered slices, beginning in the chest and continuing through the lower and middle neck, skull base, and mid-head region. Although it spans several anatomical regions, it remains one scan and one series.

Across the nine patients, one high-confidence CTA series is currently available for each patient. If a 3D sample is built from the current selection, the dataset contains nine 3D cases, one TSA series per patient.

This is therefore a small-sample baseline experiment. Its purpose is to show that CTA-series selection, preprocessing, and validation can work, not to train a clinical model from a representative cohort.

## R-004 Lesion review and three label families

The next learning step is to review symptoms and image appearance so AI-assisted lesion labels can be discussed. Three label families are used: classmate-produced series candidates such as `high_confidence` and `medium_confidence` for CTA-series usability; classmate-produced weak image labels such as no clear stenosis, suspected left, or suspected right for the current CNN experiment; and manual-review labels initiated for this project, including `none`, `mild`, `moderate`, `severe`, `occlusion`, `unknown`, and laterality. The last family is intended for eventual training labels and remains subject to review.

## R-005 Source of the nine imaging patients

The source article does not directly state that there are nine patients. The nine imaging cases come from DICOM metadata auditing: nine distinct `PatientID` values can be traced through `CODES` to registration records. They form the currently usable imaging subset, not the complete Excel registration cohort and not a healthy/diseased control experiment.

## R-006 Relationship between S+ and the disease cohort

Among the nine cases with DICOM CTA images, five have `S+ = 1` and four have `S+ = 0`. Under the current field interpretation, `S+ = 1` means symptomatic carotid stenosis and `S+ = 0` means asymptomatic carotid stenosis. The nine cases can therefore be analyzed as a carotid-disease-enriched clinical or surgical cohort.

`S+` mainly represents symptom status. It does not record laterality, stenosis severity, lesion location, or the corresponding CT slice. It is case-level background information and cannot replace slice-level lesion truth.

## R-007 AI-assisted image familiarization

AI can select one available imaging case for study. A case normally contains more than 1,000 consecutive CT slices. AI first selects images that may show obvious lesion characteristics so the team can compare suspected lesion appearance with normal anatomy and ordinary contrast enhancement.

These images are teaching candidates. Patient, series, slice location, and selection reason must be recorded. They cannot become expert conclusions or formal test-set labels without manual or expert review.

## R-008 Lesion reference-set construction

The nine cases do not have slice-level lesion annotations. A single slice cannot be selected from more than 1,000 images and declared diseased. Review should consider lumen continuity, local narrowing or irregularity, persistence across adjacent slices, and exclusion of contrast distribution, scan angle, and image artifacts.

A lesion reference set should record patient, series, slice location, observed features, suspected side, suspected severity, evidence level, review status, reviewer, and notes. Before expert review it is teaching material, not medical ground truth.

## R-009 Key question: lesion judgment and 2D/3D views

The central question is which imaging appearance qualifies as a lesion and whether the judgment should use 2D images, 3D data, or both.

The aim is not to let AI guess. The aim is to reproduce the practical CTA-reading process: which structures are inspected first, how the vessel is followed across slices, which findings are suspicious, what roles axial images and 3D data play, and how the final candidate judgment is formed.

## R-010 Carotid stenosis localization path

Stenosis should not be located from a single image. Trace `CCA -> bifurcation -> ICA`, with priority on the bifurcation and the ICA origin.

This is a review search order, not confirmation that the current case has a lesion. It must be combined with consecutive slices, 3D views, and manual review.

## R-011 CCA tree and diameter sequence

If CCA, the bifurcation, and ICA centerlines can be found, record diameter or cross-sectional area along each centerline. A sustained local reduction can then be compared with a normal reference segment of the same vessel.

In short, 2D views show local anatomy, 3D views show course, and the diameter sequence shows change. The result is supporting evidence, not a diagnosis.

## R-012 Vessel-tree and diameter assistance

Ideally the tree includes bilateral CCA, ICA, ECA, and both bifurcations. The current MVP first covers bilateral CCA and ICA, four main vessel segments; ECA remains bifurcation reference evidence.

The purpose is to help a reviewer see and measure. Formal stenosis requires reviewed vessel identity, lumen boundary, and reference segment.

## R-013 First centerline and width-data test

The first test uses one CTA/TSA series to find candidate vessels, extract centerlines, record width along them, and project the result back onto 2D/3D views.

The initial check is whether vessel, centerline, width, and source slices agree. Stenosis is not judged yet. Breaks, missed segments, and wrong branches are recorded for later work.

## R-014 Target vessel scope

The ideal scope contains bilateral CCA, ICA, ECA, and both bifurcations. The current MVP first covers bilateral CCA and ICA, four main vessel segments, with bifurcations as connection and location references.

This is a structural extraction scope, not completed stenosis recognition. Centerline continuity, diameter change, and minimum location still require validation.

## R-015 Current 3D review and medical software

The HTML viewer can place candidate vessels in 3D, but AI cannot reliably confirm which track is CCA, ICA, or ECA. The current state is candidate review.

The software and HTML help a reviewer inspect slices, location, and course. Identity cannot be decided by automatic AI output alone.

## R-016 3D Slicer loading and synchronized views

3D Slicer can load TSA data and synchronize its three views with `Shift`. The synchronized views can be used to compare CCA, ICA, and bifurcation positions against the original CT.

## R-017 Willis circle and symptom status [to be confirmed]

Teaching material suggests that symptom status may relate to collateral compensation through the circle of Willis. This interpretation has not been verified. It is background context and cannot replace lesion assessment on the current CT.

## R-018 Candidate lesion location [to be confirmed]

The current search priority is the common-carotid bifurcation and the ICA origin. This is a reading-order hypothesis that must be checked against consecutive slices and medical references.

## R-019 Image and AI capability boundary

Image data and AI alone do not stably confirm CCA, ICA, and ECA identity or upstream/downstream relationships at the required reliability.

HTML presents candidate courses, the algorithm supplies traceable candidates, and manual or expert review remains necessary.

## R-020 AI-route strengths, limits, and teacher target

The AI route is a technical baseline: it can read raw DICOM, convert HU, train, cross-validate, and predict. The best `target_side_half` ResNet18 slice-level MIL version reached positive F1 `0.620`, balanced accuracy `0.717`, and ROC AUC `0.778` in five-fold evaluation.

These metrics show learnable signal but are not medical accuracy. With expert labels, the route could support screening, candidate ranking, and review. Its current labels are not physician gold standard, and its output is not CCA/ICA/ECA identity, a centerline, or a lumen measurement.

The AI route therefore satisfies reproducible technical experimentation, not confirmed vessel identity and stenosis output. The rule/geometry route constructs candidates; manual or expert review confirms them. Bifurcation, lumen boundary, and normal reference evidence remain to be added.

## R-021 Open-source comparison and manual review

HTML now serves result display and manual comparison rather than core recognition. All candidates should come from the same CTA/TSA data and retain surface, centerline, coordinates, and parameters in one patient coordinate system.

The current page retains two bifurcation evidence types: a centerline algorithm route and label/HU local two-branch evidence. Both are candidate evidence and cannot be written as medical confirmation. Earlier VMTK, 3D Slicer, and ITK/Frangi comparisons are judged by surface, centerline, bifurcation, and source-slice consistency in the same patient coordinate system.

The algorithm outputs candidates. Manual review records laterality, CCA/ICA/ECA or `unconfirmed`, bifurcation location, and evidence slices. Use `0350623919` as the baseline before extending to other cases; compare coverage, connectivity, mixed structures, and review cost. Formal stenosis remains `null` before expert confirmation.

## R-022 CCA-to-ICA bifurcation evidence HTML

Case `0350623919` has an HTML review page with four CCA/ICA centerlines and two CCA-to-ICA bifurcation evidence types: centerline evidence and label/HU evidence. Route three was removed from the current page.

The page is for candidate location, course, and bifurcation review. It is not medical confirmation, and formal stenosis has not been released.

## R-023 Current carotid candidate progress

The current case has a reviewable CCA candidate and partial ICA course. ECA is not a primary MVP output. These are recognition candidates, not expert confirmation.

The immediate focus is alignment between body, centerline, bifurcation, and source CT. Label absence, surface-reconstruction breaks, and real image gaps must be separated before bounded completion. Lumen boundary, reference segment, and stenosis testing follow review.

## R-024 Earlier 3D reconstruction attempts and route convergence

This entry preserves the main attempts to build a complete arterial 3D model from CT/TSA. It explains route changes and is not a current formal input or medical conclusion.

### Route 1: YOLO label-property 3D model

The first attempt used YOLO label output or label properties to locate target artery regions and build 3D geometry. It converted 2D recognition into a visible 3D object and made the vessel course easy to inspect.

Label coverage and structural expression were not sufficient for a stable complete arterial tree. Upper segments, bifurcation areas, and continuous regions had gaps, and labels did not guarantee a complete target boundary. This route remains an early recognition and display experiment, not the reliable formal body source.

### Route 2: repair with another label source

The second attempt used other labels or segmentation results to fill the original 3D gap and displayed source and repaired geometry in HTML.

It exposed compatibility problems. Label semantics, coordinate mapping, voxel scale, boundary range, and geometry-generation methods differed. Even with the same CT, junctions could show breaks, sudden diameter reduction, coordinate offsets, or surface discontinuity. Different geometry sources cannot be joined directly as if they were one model.

The repair HTML is useful for reviewing gaps and junctions, but the repair failed current continuity, coordinate-alignment, and diameter-transition requirements. It is excluded from the formal primary model.

### Route 3: 3D Slicer pipe or inner-vessel reconstruction

The third attempt used 3D Slicer to reconstruct a pipe or inner-vessel surface from CT/TSA, seeking a more complete and smooth arterial model.

It showed a broadly complete arterial course, confirming that the source CT contains usable vessel signal. However, the reconstruction also contained bone, nearby tissue, or other enhanced structures that were difficult to remove consistently. It is useful for manual observation and overall-course validation, not as the direct automatic pure-vessel output.

### Route 4: spatial fragmentation and manual block removal

The fourth attempt split the target region into spatially isolated blocks and used manual hide, delete, or restore actions to remove extra structures.

Block boundaries, entity completeness, and isolation were unstable. Hiding a local block could hide only part of an entity or affect a neighbor; block surfaces also introduced breaks and corners. The process was difficult to reproduce and did not satisfy complete body, smooth surface, and traceable-rule requirements. It is excluded from formal construction.

### Convergence conclusion

The attempts show that model quality depends on label source, coordinate system, voxel scale, geometry-generation method, and junction rules, not only on display. With no expert masks and limited time, the project does not continue mixing model sources or training a private label model.

The current rule route uses traceable labels and CT/TSA data, one coordinate system, and a unified rule-based candidate body. Centerlines and measurement evidence are generated as separate layers and reviewed in HTML. Gap completion is explicitly marked as candidate output and never disguised as source-label geometry. Formal stenosis and vessel identity remain under medical gates with state `NOT_EVALUABLE` until expert or manual gold-standard review is available.

These four routes remain here to document the sequence of attempt, issue, exclusion, and convergence. Their code and results are not current formal execution entries.
