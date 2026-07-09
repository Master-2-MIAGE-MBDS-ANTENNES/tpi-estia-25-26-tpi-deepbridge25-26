# DICOM Three-Slice Heuristic Experiment Results

## Goal

Check whether the weak ternary labels contain any learnable image signal in raw
DICOM data.

This is not a medical validation. The labels are still weak labels generated
from image-derived asymmetry heuristics.

This is also not a formal research baseline. The experiment uses heuristic slice
selection and reduces each scan to three axial slices, so it should be treated as
a pipeline smoke test and negative control. A proper baseline for this project
should be volume-level, multi-slice aggregation, or segmentation-first, and
should be comparable to prior carotid / CTA vessel analysis methods.

## Input

Training file:

```text
artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv
```

Target:

```text
ternary_training_label
```

Classes:

```text
0 = no_clear_lateralized_stenosis_signal
1 = suspected_left_stenosis_signal
2 = suspected_right_stenosis_signal
```

## Model

Script:

```text
ai/training/train_ternary_dicom_cnn.py
```

Input representation:

```text
selected DICOM slices -> HU conversion -> central neck ROI -> HU window [-100, 700] -> three axial slices as 3 channels
```

Model:

```text
ResNet-18, random initialization, weighted cross entropy
```

Split:

```text
patient-level stratified split by dominant weak label
```

Device:

```text
NVIDIA GeForce RTX 4060 Laptop GPU, PyTorch 2.6.0+cu124, CUDA
```

## Run 1

Output:

```text
outputs/training/ternary-dicom-cnn-full-v1
```

Command:

```powershell
.\.venv-ml\Scripts\python.exe ai\training\train_ternary_dicom_cnn.py `
  --labels-csv artifacts\image-weak-labels-v2\training_ready_ternary_labels.csv `
  --out-dir outputs\training\ternary-dicom-cnn-full-v1 `
  --epochs 8 `
  --batch-size 4 `
  --image-size 192 `
  --split-by-patient `
  --require-cuda
```

Result:

```text
train rows: 114
validation rows: 29
best validation accuracy observed during training: 0.586
final validation confusion matrix:
  true no_clear: 11 no_clear, 2 left, 1 right
  true left:     2 no_clear, 6 left, 0 right
  true right:    6 no_clear, 1 left, 0 right
```

Per-class validation accuracy:

```text
no_clear: 0.786
left:     0.750
right:    0.000
```

Feature centroid distances on validation embeddings:

```text
no_clear vs left:  4.579
no_clear vs right: 3.641
left vs right:     5.177
```

## Run 2

Output:

```text
outputs/training/ternary-dicom-cnn-full-seed7
```

Command:

```powershell
.\.venv-ml\Scripts\python.exe ai\training\train_ternary_dicom_cnn.py `
  --labels-csv artifacts\image-weak-labels-v2\training_ready_ternary_labels.csv `
  --out-dir outputs\training\ternary-dicom-cnn-full-seed7 `
  --epochs 8 `
  --batch-size 4 `
  --image-size 192 `
  --split-by-patient `
  --seed 7 `
  --require-cuda
```

Result:

```text
train rows: 114
validation rows: 29
best validation accuracy observed during training: 0.586
final validation confusion matrix:
  true no_clear: 10 no_clear, 4 left, 0 right
  true left:     2 no_clear, 6 left, 0 right
  true right:    3 no_clear, 3 left, 1 right
```

Per-class validation accuracy:

```text
no_clear: 0.714
left:     0.750
right:    0.143
```

Feature centroid distances on validation embeddings:

```text
no_clear vs left:  3.269
no_clear vs right: 1.538
left vs right:     3.334
```

## Interpretation

There is learnable signal, but it is not stable enough yet:

- The model learns the training set quickly, so the DICOM input path and GPU
  training loop work.
- Validation accuracy can exceed the majority-class baseline for these splits.
- `no_clear` and `suspected_left` are learnable in both runs.
- `suspected_right` generalizes poorly, which suggests either weak-label noise,
  insufficient localization, left/right orientation issues, or too little
  right-side evidence in the selected slice representation.

The current feature extractor is therefore useful as a first probe, but not yet
a reliable scientific model.

## Next Steps

1. Add left/right orientation checks from DICOM metadata and saved preview images.
2. Train a side-aware model with explicit left ROI and right ROI channels.
3. Replace three selected slices with a small stack, for example 9 or 15 slices.
4. Add cross-validation across multiple patient-level splits.
5. Review the right-side weak labels first, because this is the class that fails
   to generalize.

## Manual AI Visual Review Label Run

After the one-by-one visual review pass, a new training CSV was generated from:

```text
artifacts/manual-review-v1/manual_ai_review_labels.csv
```

The reproducible conversion command is:

```powershell
.\.runtime\python311-embed\python.exe ai\annotation\build_manual_training_labels.py `
  --input-csv artifacts\manual-review-v1\manual_ai_review_labels.csv `
  --output-csv artifacts\manual-review-v1\training_ready_manual_ai_labels.csv
```

Training rows after excluding non-reviewable series:

```text
total:    142
no_clear: 66
left:     38
right:    38
```

Run:

```text
outputs/training/manual-ai-dicom-cnn-full-v1
```

Command:

```powershell
.\.runtime\python311-embed\python.exe ai\training\train_ternary_dicom_cnn.py `
  --labels-csv artifacts\manual-review-v1\training_ready_manual_ai_labels.csv `
  --out-dir outputs\training\manual-ai-dicom-cnn-full-v1 `
  --epochs 8 `
  --batch-size 4 `
  --image-size 224 `
  --split-by-patient `
  --require-cuda
```

Result:

```text
train rows: 113
validation rows: 29
final train accuracy: 0.858
final validation accuracy: 0.586
```

Monitoring:

```text
epochs completed: 8
early stopping: no
best validation accuracy: 0.586 at epoch 8
best validation loss: 1.141 at epoch 8
train loss: 1.277 -> 0.343
validation loss: 1.912 -> 1.141
train accuracy: 0.319 -> 0.858
validation accuracy: 0.448 -> 0.586
final loss gap val-train: 0.798
final accuracy gap train-val: 0.272
```

Final validation confusion matrix:

```text
true no_clear: 8 no_clear, 0 left, 5 right
true left:     2 no_clear, 4 left, 2 right
true right:    3 no_clear, 0 left, 5 right
```

Per-class validation accuracy:

```text
no_clear: 0.615
left:     0.500
right:    0.625
```

Feature centroid distances on validation embeddings:

```text
no_clear vs left:  4.120
no_clear vs right: 2.669
left vs right:     2.876
```

Compared with the earlier programmatic weak-label run, total validation accuracy
is similar, but the right class is no longer collapsed to zero accuracy. This is
evidence that the manual visual-review labels contain a more balanced side
signal. The result is still not a medical validation because the labels remain
non-expert weak labels.

### Longer Run with Early Stopping

Output:

```text
outputs/training/manual-ai-dicom-cnn-long-v3
```

This run used 30 configured epochs, `patience=8`, and `ReduceLROnPlateau`.

Monitoring:

```text
epochs completed: 10
early stopping: yes, stopped at epoch 10
best validation accuracy: 0.552 at epoch 2
best validation loss: 1.125 at epoch 2
train loss: 1.273 -> 0.129
validation loss: 2.004 -> 1.774
train accuracy: 0.310 -> 0.982
validation accuracy: 0.448 -> 0.483
final loss gap val-train: 1.645
final accuracy gap train-val: 0.500
```

Final validation confusion matrix from the best checkpoint:

```text
true no_clear: 9 no_clear, 1 left, 3 right
true left:     4 no_clear, 2 left, 2 right
true right:    3 no_clear, 0 left, 5 right
```

Per-class validation accuracy:

```text
no_clear: 0.692
left:     0.250
right:    0.625
```

Interpretation:

- Longer training does not improve the current triplet baseline.
- The best validation checkpoint appears very early, then the model memorizes
  the training set.
- The bottleneck is likely input representation and label quality, not epoch
  count.

## Volume Baseline: 3D ResNet-18

To avoid the overly manual "choose three axial slices" design, a volume-level
baseline was added:

```text
ai/training/train_ternary_dicom_volume_resnet.py
```

It uses `torchvision.models.video.r3d_18`, adapted to one-channel CT volumes.
Each sample is represented as:

```text
usable DICOM slice stack -> HU conversion -> central neck ROI -> HU window [-100, 700] -> fixed volume tensor
```

Run:

```text
outputs/training/ternary-dicom-volume-r3d18-full-v1
```

Configuration:

```text
depth: 16
image_size: 128
max_source_slices: 24
batch_size: 2
epochs: 8
device: CUDA
```

Convergence log:

```text
epoch,train_loss,train_accuracy,val_loss,val_accuracy
1,1.245,0.412,3.430,0.276
2,1.150,0.421,1.203,0.448
3,1.055,0.482,1.086,0.241
4,1.077,0.474,1.114,0.448
5,1.076,0.421,1.411,0.310
6,1.005,0.526,1.984,0.310
7,0.988,0.561,1.585,0.448
8,0.950,0.596,1.147,0.552
```

Final validation confusion matrix:

```text
true no_clear: 13 no_clear, 1 left, 0 right
true left:     5 no_clear, 3 left, 0 right
true right:    7 no_clear, 0 left, 0 right
```

Per-class validation accuracy:

```text
no_clear: 0.929
left:     0.375
right:    0.000
```

Interpretation:

- The volume model converges more smoothly than the three-slice baseline.
- It reaches validation accuracy above the majority baseline, but mostly by
  learning the `no_clear` class.
- Left/right lateralization remains weak.
- The right class still fails, so the bottleneck is likely not just "too few
  slices"; the representation probably needs explicit side-aware left/right ROI
  modeling and label review.

## Side-Aware Binary Experiment: Left Side

After the teacher's feedback that both sides may be affected, the lateralized
three-label output was expanded into side-aware binary labels.

Generated files:

```text
ai/annotation/build_side_aware_training_labels.py
artifacts/side-aware-labels-v1/side_aware_labels.csv
artifacts/side-aware-labels-v1/side_binary_long_labels.csv
artifacts/side-aware-labels-v1/left_binary_training_labels.csv
artifacts/side-aware-labels-v1/right_binary_training_labels.csv
artifacts/side-aware-labels-v1-high-confidence/
```

The conversion is intentionally conservative: a side-binary `negative` label
does not mean healthy. It only means the target side was not selected as the
lateralized suspected side, or was unclear when the full 152-row dataset is
built with `--include-unclear-as-negative`.

Full 152-row side-aware distribution:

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

High-confidence subset distribution:

```text
left binary:
  positive: 30
  negative: 28

right binary:
  positive: 28
  negative: 30
```

Training script:

```text
ai/training/train_side_binary_dicom_cnn.py
```

Left-side high-confidence smoke:

```text
outputs/training/side-binary-left-smoke-v1
```

Result:

```text
device: cuda / NVIDIA GeForce RTX 4060 Laptop GPU
total rows: 58
train rows: 46
validation rows: 12
validation accuracy after 1 epoch: 0.417
```

Left-side high-confidence 8-epoch run:

```text
outputs/training/side-binary-left-highconf-v1
```

Monitoring:

```text
early stopping: yes, stopped at epoch 5
best validation accuracy: 0.500 at epoch 1
train accuracy: 0.587 -> 0.848
validation accuracy: 0.500 -> 0.333
```

Best-checkpoint validation confusion matrix:

```text
true negative: 6 negative, 0 positive
true positive: 6 negative, 0 positive
```

Left-side full 152-row run:

```text
outputs/training/side-binary-left-full-v1
```

Monitoring:

```text
early stopping: yes, stopped at epoch 7
best validation accuracy: 0.655 at epoch 3
train rows: 123
validation rows: 29
train label counts: negative 86, positive 37
validation label counts: negative 20, positive 9
train accuracy: 0.512 -> 0.943
validation accuracy: 0.276 -> 0.586
```

Best-checkpoint validation confusion matrix:

```text
true negative: 19 negative, 1 positive
true positive:  9 negative, 0 positive
```

Interpretation:

- The side-aware binary data and training path are now usable.
- Total validation accuracy is not enough because the full dataset is
  imbalanced toward negative.
- The left-positive class is still not recovered in validation by the current
  triplet representation.
- This supports the next planned step: replace the triplet representation with
  a stronger volume-level or explicit left/right ROI baseline before claiming
  useful side-specific representation extraction.

## Side-Aware Volume Baseline: 3D ResNet-18

Based on the literature review, the first formal side-aware baseline is a
volume-level 3D CNN:

```text
ai/training/train_side_binary_dicom_volume_resnet.py
```

This baseline is more appropriate than the triplet CNN because it uses a
resampled DICOM volume:

```text
usable DICOM slices -> HU conversion -> central neck ROI -> HU window [-100, 700] -> D x H x W tensor
```

High-confidence left-side run:

```text
outputs/training/side-binary-volume-left-highconf-v1
```

Configuration:

```text
depth: 16
image_size: 128
max_source_slices: 24
batch_size: 2
epochs: 8
patience: 4
device: CUDA
```

Monitoring:

```text
early stopping: yes, stopped at epoch 5
best validation accuracy: 0.750 at epoch 1
train rows: 46
validation rows: 12
train label counts: negative 22, positive 24
validation label counts: negative 6, positive 6
train accuracy: 0.543 -> 0.783
validation accuracy: 0.750 -> 0.500
```

Best-checkpoint validation confusion matrix:

```text
true negative: 3 negative, 3 positive
true positive: 0 negative, 6 positive
```

Interpretation:

- The volume baseline is now trainable on GPU and does not collapse on the
  left-positive class in this high-confidence split.
- The validation set is only 12 rows, so the 0.750 score must be treated as a
  feasibility signal, not a final result.
- This is the current best candidate for the first proper baseline to extend
  before moving to side-specific ROI or segmentation-first models.
