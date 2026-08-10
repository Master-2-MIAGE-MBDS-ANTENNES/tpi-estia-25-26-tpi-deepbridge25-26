# Carotid 3D Automatic MVP Replan Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a rule-first MVP that starts from a complete TSA DICOM series, automatically searches the reconstructed 3D volume for carotid candidates, and returns an auditable carotid-tree measurement only when every automatic evidence gate passes.

**Architecture:** Keep the existing AI route and the existing `target-mvp-v2` candidate route unchanged as comparison routes. Add a v3 orchestrator with separate modules for DICOM volume binding, automatic localization, anatomy gating, lumen/centerline extraction, tree topology, and formal measurement. The acceptance route never consumes a human seed, precomputed curve, or manually selected centerline. It returns `NOT_EVALUABLE` when automatic evidence is insufficient.

**Tech Stack:** Python 3, `pydicom`, NumPy, SciPy, scikit-image, Pillow, CSV/JSON/NPZ artifacts, pytest, Node.js mojibake checker.

---

## Scope and non-goals

This plan covers the rule-based 3D MVP for the DeepBridge carotid-stenosis
route. It does not retrain the existing AI models, change the team split, or
claim clinical validity from the nine-case dataset. It also does not use a
manual seed as an acceptance input.

The MVP has two explicit release levels:

| Level | Required output | Acceptance meaning |
| --- | --- | --- |
| L1 automatic geometry | Candidate vessel mask, patient-space centerline, candidate tree, diameter profile | Fully automatic engineering output; anatomy may still be `NOT_EVALUABLE`. |
| L2 formal measurement | Confirmed carotid branches, lumen boundary, normal reference segment, stenosis percentage | Automatic evidence gates pass; otherwise every formal field is `null`. |

The current `0350623919` run is an L1 candidate run, not an L2 result.

## File map

Create the following focused modules:

- `Ruler/carotid-stenosis/measurement/volume_io_v3.py`: exact series binding, DICOM geometry, full-volume reconstruction, and patient-coordinate transforms.
- `Ruler/carotid-stenosis/measurement/auto_carotid_locator_v3.py`: 3D candidate generation, candidate tracks, bilateral pairing, and automatic anatomy-quality gates.
- `Ruler/carotid-stenosis/measurement/lumen_centerline_v3.py`: lumen candidate mask cleanup, 3D skeleton, graph pruning, and patient-space centerline export.
- `Ruler/carotid-stenosis/measurement/carotid_tree_v3.py`: graph nodes/edges, automatic root/bifurcation/CCA/ICA/ECA labeling, and explicit failure records.
- `Ruler/carotid-stenosis/measurement/stenosis_measurement_v3.py`: orthogonal cross-sections, fixed reference-segment selection, and nullable formal output.
- `Ruler/carotid-stenosis/measurement/run_target_mvp_v3.py`: orchestration only; it must not contain image-processing implementation details.
- `Ruler/carotid-stenosis/config/target-mvp-v3.json`: versioned parameters and artifact locations.
- `Ruler/tools/validate_target_mvp_v3.py`: required artifact checks and automatic-input contract checks.
- `Ruler/tests/rules/test_volume_io_v3.py`: deterministic DICOM/coordinate tests using synthetic metadata.
- `Ruler/tests/rules/test_auto_carotid_locator_v3.py`: synthetic vessel-track, bone-confounder, gap, and bilateral-pair tests.
- `Ruler/tests/rules/test_lumen_centerline_v3.py`: mask cleanup, skeleton, and coordinate tests.
- `Ruler/tests/rules/test_carotid_tree_v3.py`: graph labeling and `NOT_EVALUABLE` tests.
- `Ruler/tests/rules/test_stenosis_measurement_v3.py`: reference segment, empty mask, and nullable result tests.
- `Ruler/tests/rules/test_run_target_mvp_v3.py`: orchestrator artifact and contract tests.

Modify only these existing files during the v3 implementation:

- `Ruler/carotid-stenosis/README.md`: document v2 comparison and v3 acceptance commands.
- `Ruler/skills/deepbridge-stenosis-measurement/SKILL.md`: point the preferred route to v3 and retain v2 as a diagnostic comparison.
- `Ruler/tools/check-mojibake.js`: no code change is expected; use it as a required gate.

## Data and acceptance contract

The v3 CLI must require:

```text
--case-id
--cab-dir
--series-uid
--output-dir
```

It must not expose `--seed-json` on the acceptance command. If a comparison
runner is needed, it must be a separate diagnostic entry point with a name that
contains `comparison`, and its output cannot pass the v3 validator.

The source contract is:

```json
{
  "case_id": "0350623919",
  "patient_id": "0350623919",
  "series_uid": "<exact SeriesInstanceUID>",
  "ordered_series_slice_count": 1230,
  "seed_file": null,
  "localization_input": "complete_reconstructed_3d_series",
  "localization_method": "automatic_3d_bilateral_candidate_search"
}
```

The formal measurement contract remains:

```text
stenosis_percent =
  (1 - minimum_lumen_diameter_mm / reference_diameter_mm) * 100
```

If any of these values cannot be established automatically, write
`stenosis_percent: null`, `status: NOT_EVALUABLE`, and a machine-readable
`required_gates_missing` list.

### Task 1: Freeze the v3 contract before implementation

**Files:**
- Create: `Ruler/carotid-stenosis/config/target-mvp-v3.json`
- Create: `Ruler/carotid-stenosis/mvp-v3.md`
- Modify: `Ruler/carotid-stenosis/README.md`

- [ ] **Step 1: Write the v3 configuration.**

Use these fixed defaults so the rerun is reproducible:

```json
{
  "version": "target_mvp_v3",
  "xy_stride": 2,
  "low_hu": 250.0,
  "high_hu": 1200.0,
  "bone_hu": 1400.0,
  "candidate_scan_stride_slices": 4,
  "candidate_min_area_px": 20,
  "candidate_max_area_px": 350,
  "max_track_gap_slices": 16,
  "max_track_motion_px": 18.0,
  "minimum_track_span_mm": 30.0,
  "minimum_bilateral_track_span_mm": 30.0,
  "minimum_pair_distance_px": 20.0,
  "maximum_pair_distance_px": 240.0,
  "formal_reference_window_mm": 20.0,
  "formal_min_reference_samples": 12
}
```

- [ ] **Step 2: Write the stage table in `mvp-v3.md`.**

The table must define these gates in order:

```text
T0 exact source binding -> PASS/FAIL
T1 full 3D reconstruction -> PASS/FAIL
T2 automatic bilateral vessel candidates -> PASS/NOT_EVALUABLE
T3 automatic carotid anatomy gate -> PASS/NOT_EVALUABLE
T4 lumen mask and 3D centerline -> PASS/NOT_EVALUABLE
T5 root/bifurcation/CCA/ICA/ECA graph -> PASS/NOT_EVALUABLE
T6 orthogonal diameter profile -> PASS/NOT_EVALUABLE
T7 formal reference and stenosis -> PASS/NOT_EVALUABLE
T8 audit package -> PASS/FAIL
```

- [ ] **Step 3: Run the documentation checks.**

Run:

```powershell
node Ruler/tools/check-mojibake.js Ruler/carotid-stenosis/mvp-v3.md Ruler/carotid-stenosis/config/target-mvp-v3.json
git diff --check
```

Expected: both commands exit with code `0`.

### Task 2: Isolate exact DICOM volume reconstruction

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/volume_io_v3.py`
- Test: `Ruler/tests/rules/test_volume_io_v3.py`

- [ ] **Step 1: Write failing coordinate tests.**

The test must construct three synthetic records with a known origin,
orientation, pixel spacing, and slice positions, then assert that the transform
preserves millimetre coordinates:

```python
def test_patient_coordinate_round_trip():
    geometry = Geometry(
        origin_patient_mm=np.array([10.0, 20.0, 30.0]),
        row_direction=np.array([1.0, 0.0, 0.0]),
        column_direction=np.array([0.0, 1.0, 0.0]),
        normal_direction=np.array([0.0, 0.0, 1.0]),
        pixel_spacing_row_mm=0.5,
        pixel_spacing_col_mm=0.5,
    )
    point = voxel_to_patient(2, 4.0, 6.0, [0.0, 0.3, 0.6], geometry)
    assert np.allclose(point, [13.0, 22.0, 30.6])
```

- [ ] **Step 2: Run the test and verify it fails because v3 functions do not exist.**

Run:

```powershell
pytest Ruler/tests/rules/test_volume_io_v3.py -q
```

Expected: FAIL with an import error for `volume_io_v3`.

- [ ] **Step 3: Implement the minimum volume module.**

Expose these exact functions:

```python
def read_exact_series(cab_dir: Path, series_uid: str) -> tuple[list[SliceRecord], dict[str, int]]: ...
def reconstruct_volume(records: list[SliceRecord], xy_stride: int) -> tuple[np.ndarray, VolumeIndex]: ...
def voxel_to_patient(index: int, y_px: float, x_px: float, positions: list[float], geometry: Geometry) -> np.ndarray: ...
def patient_to_voxel(point: np.ndarray, records: list[SliceRecord], geometry: Geometry) -> tuple[int, float, float]: ...
```

The module must fail when a requested series has missing patient-space
positions, inconsistent matrices, duplicate SOP identifiers, or unreadable
pixels. It must never silently fill a failed slice with zero.

- [ ] **Step 4: Run the unit tests and the real-series smoke test.**

Run:

```powershell
pytest Ruler/tests/rules/test_volume_io_v3.py -q
python -m py_compile Ruler/carotid-stenosis/measurement/volume_io_v3.py
```

Expected: all tests pass and compilation exits `0`.

### Task 3: Replace single-anchor localization with automatic bilateral 3D search

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/auto_carotid_locator_v3.py`
- Test: `Ruler/tests/rules/test_auto_carotid_locator_v3.py`

- [ ] **Step 1: Write synthetic candidate-track tests.**

The test data must include two smooth bilateral tracks, a high-density bone
track, a one-slice noise candidate, and a gap larger than the allowed motion.
The expected result is that the bilateral smooth tracks are retained, the bone
track is rejected, and the gap splits the track:

```python
def test_locator_prefers_bilateral_smooth_tracks_over_bone_confuser():
    result = locate_bilateral_candidates(volume, spacing, config)
    assert result.status == "PASS"
    assert result.left.track_span_mm >= 30.0
    assert result.right.track_span_mm >= 30.0
    assert result.rejected_confounds[0].reason == "bone_context_gate"
```

- [ ] **Step 2: Run the locator tests and verify they fail.**

Run:

```powershell
pytest Ruler/tests/rules/test_auto_carotid_locator_v3.py -q
```

Expected: FAIL because the v3 locator is not implemented.

- [ ] **Step 3: Implement automatic candidate generation.**

Expose these exact types/functions:

```python
@dataclass
class CandidateTrack:
    side: str
    points: list[dict[str, float | int]]
    track_span_mm: float
    mean_score: float
    status: str

def locate_bilateral_candidates(
    volume: np.ndarray,
    spacing_zyx_mm: tuple[float, float, float],
    config: dict[str, float | int],
) -> LocalizationResult: ...
```

The implementation must:

1. Generate contrast candidates from the complete volume, not one manually
   selected slice.
2. Score circularity, size, contrast, and local high-density bone context.
3. Link candidates only when physical motion and area-ratio limits pass.
4. Require a minimum physical track span.
5. Search both image sides and keep their labels as image coordinates until
   `ImageOrientationPatient` mapping is recorded.
6. Return all rejected candidates and their rejection reason.

- [ ] **Step 4: Add the automatic carotid identity gate.**

The identity gate is deterministic and must check:

```text
bilateral candidate tracks exist
tracks have plausible physical length
tracks remain inside the body/neck mask
candidate components are not dominated by bone context
candidate calibre changes are continuous except at a branch event
the paired tracks are spatially plausible in the same neck interval
```

The gate must return `NOT_EVALUABLE` instead of selecting the highest score
when any required check fails. A high score alone is never an anatomical label.

- [ ] **Step 5: Run the synthetic tests and the real case.**

Run:

```powershell
pytest Ruler/tests/rules/test_auto_carotid_locator_v3.py -q
python Ruler/carotid-stenosis/measurement/run_target_mvp_v3.py `
  --case-id 0350623919 `
  --cab-dir D:/AAA_Code_Centre/LLM_COTE_DA_ZUR/工程文件/原始文件/dataset_chu_nice_2020_2021/scan/SF103E8_10.241.3.232_20210118173900817_CT `
  --series-uid 2.16.840.1.113669.632.21.1401581570.2685747106.18791947372579301 `
  --output-dir artifacts/target-mvp-v3/0350623919
```

Expected for the current case: T0/T1 pass; T2 may pass as candidate tracks;
T3 remains `NOT_EVALUABLE` unless the automatic anatomy gates pass. No manual
coordinates may appear in the source contract.

### Task 4: Build a lumen candidate and centerline from the automatic mask

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/lumen_centerline_v3.py`
- Test: `Ruler/tests/rules/test_lumen_centerline_v3.py`

- [ ] **Step 1: Write tests for cleanup and graph safety.**

The tests must cover an empty mask, a disconnected mask, a mask with a bone
component, and a synthetic curved tube. The curved tube test must assert that
the exported points include patient coordinates and that a disconnected
component is not joined by interpolation.

- [ ] **Step 2: Implement mask cleanup and skeleton extraction.**

Expose:

```python
def clean_lumen_candidate(mask: np.ndarray, spacing_zyx_mm: tuple[float, float, float], config: dict) -> MaskResult: ...
def extract_centerline(mask: np.ndarray, spacing_zyx_mm: tuple[float, float, float]) -> CenterlineResult: ...
```

Use physical spacing for minimum component size, remove components that do not
belong to a selected automatic track, and preserve the source voxel indices
for every centerline point. No fallback to the old `curve_csv` path is allowed.

- [ ] **Step 3: Run the tests.**

Run:

```powershell
pytest Ruler/tests/rules/test_lumen_centerline_v3.py -q
```

Expected: all synthetic mask and centerline tests pass.

### Task 5: Infer carotid tree topology only from the automatic centerline graph

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/carotid_tree_v3.py`
- Test: `Ruler/tests/rules/test_carotid_tree_v3.py`

- [ ] **Step 1: Write graph tests.**

Test a trunk with two branches, a trunk without a bifurcation, and a noisy
graph. The first must label root/bifurcation/CCA/ICA/ECA only when calibre and
branch geometry checks pass. The other two must return explicit
`NOT_EVALUABLE` labels and a failure reason.

- [ ] **Step 2: Implement graph pruning and labels.**

Expose:

```python
def build_carotid_tree(centerline: CenterlineResult, profile: ProfileResult, config: dict) -> TreeResult: ...
```

The algorithm must select the root from the longest continuous trunk, identify
candidate branch points by graph degree, and label ICA/ECA only when branch
length, direction, and calibre constraints agree. Otherwise write:

```json
{
  "anatomical_label": "NOT_EVALUABLE",
  "reason": "branch_identity_gate_failed"
}
```

- [ ] **Step 3: Run the graph tests.**

Run:

```powershell
pytest Ruler/tests/rules/test_carotid_tree_v3.py -q
```

Expected: all topology tests pass without any manual landmarks.

### Task 6: Measure physical diameters and formal stenosis only after gates pass

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/stenosis_measurement_v3.py`
- Test: `Ruler/tests/rules/test_stenosis_measurement_v3.py`

- [ ] **Step 1: Write measurement tests.**

Tests must cover a known-radius synthetic tube, a narrow segment, an empty
lumen, and a missing normal reference. The missing-reference test must assert
that the result has `stenosis_percent is None`.

- [ ] **Step 2: Implement orthogonal sampling.**

Expose:

```python
def sample_orthogonal_profiles(mask: np.ndarray, centerline: CenterlineResult, spacing_zyx_mm: tuple[float, float, float], config: dict) -> ProfileResult: ...
def calculate_formal_stenosis(profile: ProfileResult, tree: TreeResult, config: dict) -> FinalMeasurement: ...
```

Each row must include patient-space location, source series index, SOP UID,
lumen area, equivalent diameter, and sampling quality. The normal reference
segment must be a fixed physical interval on a confirmed ICA/CCA branch; a
75th-percentile candidate value is not acceptable as a formal reference.

- [ ] **Step 3: Run the measurement tests.**

Run:

```powershell
pytest Ruler/tests/rules/test_stenosis_measurement_v3.py -q
```

Expected: synthetic geometry passes and missing evidence remains nullable.

### Task 7: Add the v3 orchestrator and audit package

**Files:**
- Create: `Ruler/carotid-stenosis/measurement/run_target_mvp_v3.py`
- Create: `Ruler/tools/validate_target_mvp_v3.py`
- Modify: `Ruler/carotid-stenosis/README.md`
- Modify: `Ruler/skills/deepbridge-stenosis-measurement/SKILL.md`

- [ ] **Step 1: Write the orchestrator contract test.**

The test must run against a small synthetic study and assert that the output
contains these directories and files:

```text
00_source/series_manifest.json
01_volume/volume_index.json
02_localization/candidate_tracks.json
03_lumen/lumen_mask.npz
04_centerline/centerline_points.csv
05_tree/carotid_tree.json
06_measurement/diameter_profile.csv
07_final/final_measurement.json
result.json
```

- [ ] **Step 2: Implement the orchestration order.**

The orchestrator must call modules in this exact sequence:

```python
records = read_exact_series(args.cab_dir, args.series_uid)
volume, volume_index = reconstruct_volume(records, config["xy_stride"])
localization = locate_bilateral_candidates(volume, volume_index.spacing_zyx_mm, config)
mask = clean_lumen_candidate(localization.mask, volume_index.spacing_zyx_mm, config)
centerline = extract_centerline(mask.mask, volume_index.spacing_zyx_mm)
profile = sample_orthogonal_profiles(mask.mask, centerline, volume_index.spacing_zyx_mm, config)
tree = build_carotid_tree(centerline, profile, config)
final = calculate_formal_stenosis(profile, tree, config)
write_audit_package(...)
```

If the anatomy gate fails, the orchestrator still writes L1 artifacts but skips
formal promotion and writes `NOT_EVALUABLE` fields.

- [ ] **Step 3: Implement v3 validation.**

`Ruler/tools/validate_target_mvp_v3.py` must fail when:

```text
seed_file is not null
localization_input is not complete_reconstructed_3d_series
source slice count is less than the exact selected series count
any source SOP UID is missing from the centerline/profile provenance
stenosis_percent is non-null while a formal gate is not PASS
```

- [ ] **Step 4: Run the complete unit and contract suite.**

Run:

```powershell
pytest Ruler/tests/rules -q
python Ruler/tools/validate_target_mvp_v3.py --result-dir artifacts/target-mvp-v3/0350623919
node Ruler/tools/check-mojibake.js --all
git diff --check
```

Expected: tests pass, the current case is accepted as L1 if its automatic
candidate gates pass, and formal output remains nullable until L2 evidence is
actually available.

### Task 8: Evaluate on development and held-out cases

**Files:**
- Create: `Ruler/docs/mvp-v3-evaluation-0350623919.md`
- Create: `Ruler/docs/mvp-v3-evaluation-summary.md`
- Modify: `Ruler/carotid-stenosis/config/mvp-patient-split-v1.json` only if the existing split is proven inconsistent with the source table.

- [ ] **Step 1: Run the v3 route on the development case.**

Use `0350623919` only for debugging and parameter selection. Record every
parameter and every gate result in the case report.

- [ ] **Step 2: Run the frozen configuration on the held-out cases.**

Use the existing patient-level split as the source of truth. Do not tune
thresholds after reading held-out results. Report per-case statuses for T0-T8,
not only a mean percentage.

- [ ] **Step 3: Apply the release rule.**

Release v3 as an automatic L1 geometry MVP only if all held-out cases preserve
source traceability and no route uses manual seeds. Release L2 formal
measurement only if every formal field is either evidence-backed or explicitly
`NOT_EVALUABLE`; a numeric proxy percentage never counts as L2 success.

## Verification checklist

- [ ] No acceptance command accepts a human seed.
- [ ] Full ordered TSA volume is reconstructed before localization.
- [ ] Automatic localization returns both candidate tracks and rejected-confound reasons.
- [ ] Bone, venous, and unrelated enhanced candidates are not silently promoted.
- [ ] Centerline points retain patient coordinates and SOP provenance.
- [ ] Tree labels are algorithmic or `NOT_EVALUABLE`; no manual landmark is serialized as truth.
- [ ] Formal reference segment is physical and branch-specific.
- [ ] `stenosis_percent` is `null` whenever any formal gate is missing.
- [ ] v2 artifacts remain available as comparison evidence and are not used by v3.

## Self-review

The plan covers the user's requirements: automatic 3D localization, no human
carotid position, explicit separation between candidate geometry and formal
measurement, auditable intermediate outputs, and evaluation on development and
held-out patients. It does not promise that a nine-case rule-only pipeline is
clinically reliable; the gates intentionally expose that limitation.
