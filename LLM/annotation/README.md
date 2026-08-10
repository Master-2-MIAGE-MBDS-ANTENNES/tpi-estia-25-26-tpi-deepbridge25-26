# DeepBridge Annotation Tools

## Full-Scan Review

`render_full_scan_review.py` creates a review package that makes every DICOM
slice in a series reachable through paged PNG sheets and an `index.html` file.

This is different from the older candidate-sheet review:

- candidate-sheet review showed only program-selected slices;
- full-scan review renders the complete ordered series into pages;
- a reviewer may still make a targeted decision after seeing enough evidence;
- the important requirement is that the reviewer can navigate the full scan,
  not that every page must be used for every label.

Training labels should come from full-scan review rows with:

```text
full_scan_review_accessible = yes
full_scan_review_scope      = targeted_with_full_scan_available | reviewed_relevant_range | reviewed_all_pages | reviewed_all_slices
full_scan_selected_slice_indices = one or more evidence slice indices
full_scan_review_confidence = high | very_high | certain | sure | confident
```

The older candidate-sheet-only labels are kept for traceability, but they should
not be used as training labels unless explicitly running a legacy experiment.

## Full-Scan AI Review

`full_scan_ai_review_labels.py` performs a programmatic, non-physician review
pass over candidate series. It reopens each original DICOM series, scores every
readable slice, and writes:

```text
full_scan_slice_count
reviewed_slice_count
usable_slice_count
full_scan_selected_slice_indices
full_scan_review_label
full_scan_review_reason_zh
```

This is useful for replacing the older candidate-sheet-only labels with a
traceable full-scan project label. It is still AI-generated and must not be
described as expert medical annotation.

## Side-Aware Training Labels

`build_side_aware_training_labels.py` converts the older lateralized three-label
format into left/right side-aware labels.

Input:

```text
artifacts/full-scan-ai-review-v1/full_scan_ai_review_labels.csv
```

Output:

```text
artifacts/side-aware-labels-v1/side_aware_labels.csv
artifacts/side-aware-labels-v1/side_binary_long_labels.csv
artifacts/side-aware-labels-v1/left_binary_training_labels.csv
artifacts/side-aware-labels-v1/right_binary_training_labels.csv
```

Run:

```powershell
.\.runtime\python311-embed\python.exe LLM\annotation\build_side_aware_training_labels.py `
  --input-csv artifacts\full-scan-ai-review-v1\full_scan_ai_review_labels.csv `
  --out-dir artifacts\side-aware-labels-v1 `
  --include-unclear-as-negative
```

Current full-scan distribution:

```text
source labels:
  suspected_left_stenosis_signal: 46
  suspected_right_stenosis_signal: 50
  no_clear_lateralized_stenosis_signal: 56

left binary:
  positive: 46
  negative: 106

right binary:
  positive: 50
  negative: 102
```

A stricter high-confidence subset is also generated from
`training_ready_full_scan_ai_labels.csv`:

```text
artifacts/side-aware-labels-v1-high-confidence/
```

This subset contains 58 rows and is balanced for side-binary smoke experiments:

```text
left binary:  positive 30, negative 28
right binary: positive 28, negative 30
```

Important: the side-binary negative class does not mean healthy. It only means
that the target side was not selected as the lateralized suspected side, or was
unclear when `--include-unclear-as-negative` is used.
