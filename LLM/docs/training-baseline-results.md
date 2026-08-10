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
LLM/training/train_ternary_dicom_cnn.py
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
.\.venv-ml\Scripts\python.exe LLM\training\train_ternary_dicom_cnn.py `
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
.\.venv-ml\Scripts\python.exe LLM\training\train_ternary_dicom_cnn.py `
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
.\.runtime\python311-embed\python.exe LLM\annotation\build_manual_training_labels.py `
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
.\.runtime\python311-embed\python.exe LLM\training\train_ternary_dicom_cnn.py `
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
LLM/training/train_ternary_dicom_volume_resnet.py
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
LLM/annotation/build_side_aware_training_labels.py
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
LLM/training/train_side_binary_dicom_cnn.py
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
LLM/training/train_side_binary_dicom_volume_resnet.py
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

## Side-Aware Volume Baseline: Full 152-Row 3-Fold CV

The high-confidence run above used only 58 rows, so a patient-level 3-fold
cross-validation was added for the full medium+high side-aware label set:

```text
LLM/training/run_side_binary_volume_kfold.py
artifacts/side-aware-labels-v1/side_binary_long_labels.csv
```

This uses all 152 rows:

```text
left binary:  positive 46, negative 106
right binary: positive 50, negative 102
```

Each fold keeps patients grouped, so the same patient does not appear in both
training and validation for that fold.

### Left Side

Run:

```text
outputs/training/side-binary-volume-left-full-3fold-v1
```

Fold sizes:

```text
fold 1: train 96, val 56, val labels negative 40 / positive 16
fold 2: train 104, val 48, val labels negative 33 / positive 15
fold 3: train 104, val 48, val labels negative 33 / positive 15
```

Per-fold best validation accuracy:

```text
fold 1: 0.714
fold 2: 0.688
fold 3: 0.688
mean:   0.696
```

Aggregate validation confusion matrix:

```text
true negative: 106 negative, 0 positive
true positive:  46 negative, 0 positive
```

Aggregate metrics:

```text
negative accuracy: 1.000
positive accuracy: 0.000
balanced accuracy: 0.500
```

Interpretation: the apparent mean accuracy is only the majority-class effect.
Across 3 folds, the model never recovers the left-positive class.

### Right Side

Run:

```text
outputs/training/side-binary-volume-right-full-3fold-v1
```

Fold sizes:

```text
fold 1: train 101, val 51, val labels negative 34 / positive 17
fold 2: train 99,  val 53, val labels negative 36 / positive 17
fold 3: train 104, val 48, val labels negative 32 / positive 16
```

Per-fold best validation accuracy:

```text
fold 1: 0.667
fold 2: 0.698
fold 3: 0.438
mean:   0.601
std:    0.116
```

Aggregate validation confusion matrix:

```text
true negative: 75 negative, 27 positive
true positive: 33 negative, 17 positive
```

Aggregate metrics:

```text
negative accuracy: 0.735
positive accuracy: 0.340
balanced accuracy: 0.538
```

Interpretation: right-side prediction has some non-zero positive signal, but it
is unstable across folds. The full 152-row 3-fold result is much less optimistic
than the single 58-row high-confidence split, so future reports should use this
cross-validation result as the current baseline evidence.

## Pretrained End-to-End Baselines

The from-scratch 3D ResNet baseline is too weak for the current sample size, so
two pretrained baselines were added.

### Models Genesis 3D CT Encoder

`Models Genesis` is an official 3D medical self-supervised pretraining method
with Hugging Face weights:

```text
repo: .deepbridge_refs/ModelsGenesis
weights: artifacts/pretrained/modelsgenesis/Genesis_Chest_CT.pt
script: LLM/training/train_side_binary_dicom_volume_resnet.py --backbone models_genesis_unet3d
```

Frozen encoder, right side:

```text
outputs/training/modelsgenesis-right-full-3fold-frozen-v1

aggregate confusion matrix:
  true negative: 102 negative, 0 positive
  true positive:  50 negative, 0 positive

balanced accuracy: 0.500
positive F1 mean: 0.000
ROC AUC mean: 0.505
```

Fine-tuned encoder, right side:

```text
outputs/training/modelsgenesis-right-full-3fold-finetune-v1

aggregate confusion matrix:
  true negative: 99 negative, 3 positive
  true positive: 47 negative, 3 positive

negative accuracy: 0.971
positive accuracy: 0.060
balanced accuracy: 0.515
positive F1 mean: 0.091
ROC AUC mean: 0.547
```

Interpretation: the pretrained 3D medical encoder is technically integrated and
fine-tunes end-to-end, but it still does not produce a useful right-positive
classifier on the current labels.

### ImageNet ResNet-18 Slice Attention MIL

Attention MIL is a better fit for the current label structure because the model
receives a bag of slices and learns how to aggregate evidence without slice-level
labels.

```text
script: LLM/training/train_side_binary_slice_mil.py
kfold:  LLM/training/run_side_binary_slice_mil_kfold.py
encoder: torchvision ResNet-18 ImageNet pretrained weights
```

Frozen slice encoder, right side:

```text
outputs/training/slice-mil-right-full-3fold-frozen-v1

aggregate confusion matrix:
  true negative: 98 negative, 4 positive
  true positive: 46 negative, 4 positive

negative accuracy: 0.961
positive accuracy: 0.080
balanced accuracy: 0.520
positive F1 mean: 0.130
ROC AUC mean: 0.523
```

Fine-tuned slice encoder, right side:

```text
outputs/training/slice-mil-right-full-3fold-finetune-v1

aggregate confusion matrix:
  true negative: 87 negative, 15 positive
  true positive: 37 negative, 13 positive

negative accuracy: 0.853
positive accuracy: 0.260
balanced accuracy: 0.556
positive F1 mean: 0.291
ROC AUC mean: 0.535
```

Thresholds selected from each fold's training predictions were also tested:

```text
threshold objective: positive F1
aggregate confusion matrix:
  true negative: 59 negative, 43 positive
  true positive: 32 negative, 18 positive

accuracy: 0.507
positive precision: 0.295
positive recall: 0.360
positive F1: 0.324
balanced accuracy: 0.469
```

Interpretation:

- Among tested pretrained baselines, fine-tuned slice Attention MIL is currently
  the strongest.
- It is still not strong enough to be called an effective clinical or final
  project model.
- The low ROC AUC and unstable fold behavior suggest that the bottleneck is
  likely label quality/noise and dataset size, not only the architecture.

High-confidence right-side Attention MIL was also tested to check whether medium
confidence labels were the main issue:

```text
outputs/training/slice-mil-right-highconf-3fold-finetune-v1

total rows: 58
aggregate confusion matrix:
  true negative: 22 negative, 8 positive
  true positive: 17 negative, 11 positive

negative accuracy: 0.733
positive accuracy: 0.393
balanced accuracy: 0.563
positive F1 mean: 0.412
ROC AUC mean: 0.417
```

Interpretation: the high-confidence subset improves positive recall but does
not improve ROC AUC. This suggests that the observed signal is not yet a stable
ranked representation.

### Top-Asymmetry Slice Selection Probe

A fine-tuned Attention MIL run was also tested with `--slice-selection
top_asymmetry`, which chooses slices using the full-scan asymmetry score before
training:

```text
outputs/training/slice-mil-right-full-3fold-topasym-finetune-v1

aggregate confusion matrix:
  true negative: 87 negative, 15 positive
  true positive: 38 negative, 12 positive

negative accuracy: 0.853
positive accuracy: 0.240
balanced accuracy: 0.546
positive F1 mean: 0.278
ROC AUC mean: 0.566
```

Interpretation: using score-guided slice selection slightly improved ROC AUC
over uniform Attention MIL, but did not improve F1 or balanced accuracy. Because
the slice selection uses review-derived score features, this should be treated
as a probe rather than the clean end-to-end baseline.

### ImageNet ResNet-18 Slice Mean MIL

Mean-pooling MIL was added as a simpler scan-level pretrained baseline. It
still reads raw DICOM slices and does not require manual ROI or slice-level
labels, but it replaces learned attention with average pooling over slice
features.

Right side, full medium+high labels, 5-fold patient-level CV:

```text
outputs/training/slice-mil-right-full-5fold-mean-finetune-v1

aggregate confusion matrix:
  true negative: 81 negative, 21 positive
  true positive: 26 negative, 24 positive

negative accuracy: 0.794
positive accuracy / recall: 0.480
positive precision: 0.533
positive F1: 0.505
balanced accuracy: 0.637
ROC AUC mean: 0.647
```

Right side, high-confidence-only labels, 5-fold patient-level CV:

```text
outputs/training/slice-mil-right-highconf-5fold-mean-finetune-v1

total rows: 58
label counts: negative 30, positive 28
aggregate confusion matrix:
  true negative: 14 negative, 16 positive
  true positive: 11 negative, 17 positive

positive F1: 0.557
balanced accuracy: 0.537
ROC AUC mean: 0.457
train-selected balanced threshold positive F1: 0.545
train-selected balanced threshold balanced accuracy: 0.568
```

Interpretation: high-confidence filtering increases positive recall and default
positive F1, but the folds are only 11-12 validation rows each and behave
unstably. The lower balanced accuracy and low ROC AUC show that this subset does
not produce a more reliable baseline than the full medium+high run.

Left side, full medium+high labels, 5-fold patient-level CV:

```text
outputs/training/slice-mil-left-full-5fold-mean-finetune-v1

aggregate confusion matrix:
  true negative: 92 negative, 14 positive
  true positive: 32 negative, 14 positive

negative accuracy: 0.868
positive accuracy / recall: 0.304
positive precision: 0.500
positive F1: 0.378
balanced accuracy: 0.586
ROC AUC mean: 0.596
```

Interpretation:

- This is the strongest clean end-to-end pretrained baseline so far.
- The right-side model shows measurable signal above majority-class behavior.
- The left-side model remains weaker, especially on positive recall.
- The gap between strong training accuracy and modest validation metrics still
  points to a small-data / noisy-label setting rather than a finished model.
- Every fold writes `history.csv`, `loss_accuracy_curves.svg`,
  `training_monitoring_report.md`, `val_predictions.csv`, `val_roc_curve.csv`,
  and `val_roc_curve.svg`.

Thresholds selected from each fold's training predictions were tested after the
5-fold mean-MIL run:

```text
right, objective=f1_positive:
  aggregate positive F1: 0.405
  aggregate balanced accuracy: 0.587

right, objective=balanced_accuracy:
  aggregate positive F1: 0.421
  aggregate balanced accuracy: 0.577

left, objective=f1_positive or balanced_accuracy:
  aggregate positive F1: 0.257
  aggregate balanced accuracy: 0.527
```

Interpretation: threshold calibration does not improve the validation result,
so the current bottleneck is more likely representation quality, label noise, or
sample size rather than an incorrectly chosen probability threshold.

### Slice MIL Ablations

Three additional right-side 5-fold ablations were run to check whether the
current mean-MIL result was an artifact of a weak encoder or missing ImageNet
normalization:

```text
resnet18, mean, no normalization:
  output: outputs/training/slice-mil-right-full-5fold-mean-finetune-v1
  aggregate confusion matrix: [[81, 21], [26, 24]]
  positive F1: 0.505
  balanced accuracy: 0.637
  ROC AUC mean: 0.647

resnet18, mean, no normalization, high-confidence labels only:
  output: outputs/training/slice-mil-right-highconf-5fold-mean-finetune-v1
  aggregate confusion matrix: [[14, 16], [11, 17]]
  positive F1: 0.557
  balanced accuracy: 0.537
  ROC AUC mean: 0.457
  train-selected balanced threshold positive F1: 0.545
  train-selected balanced threshold balanced accuracy: 0.568

resnet18, mean, no normalization, 32 uniform slices:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-mean-32slices-v1
  aggregate confusion matrix: [[93, 9], [37, 13]]
  positive F1: 0.361
  balanced accuracy: 0.586
  ROC AUC mean: 0.653
  train-selected balanced threshold positive F1: 0.516
  train-selected balanced threshold balanced accuracy: 0.609

resnet18, mean, no normalization, last block only:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-mean-lastblock-v1
  aggregate confusion matrix: [[80, 22], [26, 24]]
  positive F1: 0.500
  balanced accuracy: 0.632
  ROC AUC mean: 0.636

resnet18, mean, no normalization, frozen encoder:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-mean-frozen-v1
  default-threshold aggregate confusion matrix: [[101, 1], [46, 4]]
  default-threshold positive F1: 0.145
  default-threshold balanced accuracy: 0.535
  train-selected balanced-threshold aggregate confusion matrix: [[47, 55], [14, 36]]
  train-selected balanced-threshold positive F1: 0.511
  train-selected balanced-threshold balanced accuracy: 0.590

resnet18, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-mean-imagenetnorm-v1
  aggregate confusion matrix: [[88, 14], [38, 12]]
  positive F1: 0.316
  balanced accuracy: 0.551
  ROC AUC mean: 0.630

resnet18, max, no normalization:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-max-v1
  aggregate confusion matrix: [[85, 17], [33, 17]]
  positive F1: 0.405
  balanced accuracy: 0.587
  ROC AUC mean: 0.608

resnet50, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-resnet50-mean-imagenetnorm-v1
  aggregate confusion matrix: [[100, 2], [48, 2]]
  positive F1: 0.074
  balanced accuracy: 0.510
  ROC AUC mean: 0.536

densenet121, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-densenet121-mean-v1
  aggregate confusion matrix: [[89, 13], [42, 8]]
  positive F1: 0.225
  balanced accuracy: 0.516
  ROC AUC mean: 0.498
  train-selected threshold positive F1: 0.347
  train-selected threshold balanced accuracy: 0.465

radimagenet_resnet50, mean, RadImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-radimagenet-resnet50-mean-v1
  aggregate confusion matrix: [[102, 0], [48, 2]]
  positive F1: 0.077
  balanced accuracy: 0.520
  ROC AUC mean: 0.537
  train-selected F1 threshold positive F1: 0.469
  train-selected F1 threshold balanced accuracy: 0.498
  train-selected balanced threshold positive F1: 0.422
  train-selected balanced threshold balanced accuracy: 0.520

radimagenet_densenet121, mean, RadImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-radimagenet-densenet121-mean-v1
  aggregate confusion matrix: [[99, 3], [47, 3]]
  positive F1: 0.107
  balanced accuracy: 0.515
  ROC AUC mean: 0.549
  train-selected F1 threshold positive F1: 0.492
  train-selected F1 threshold balanced accuracy: 0.505
  train-selected balanced threshold positive F1: 0.311
  train-selected balanced threshold balanced accuracy: 0.513

efficientnet_b0, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-efficientnet-b0-mean-v1
  aggregate confusion matrix: [[91, 11], [36, 14]]
  positive F1: 0.373
  balanced accuracy: 0.586
  ROC AUC mean: 0.533
  train-selected threshold positive F1: 0.418
  train-selected threshold balanced accuracy: 0.549

convnext_tiny, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-convnext-tiny-mean-v1
  aggregate confusion matrix: [[101, 1], [48, 2]]
  positive F1: 0.075
  balanced accuracy: 0.515
  ROC AUC mean: 0.484
  train-selected threshold positive F1: 0.403
  train-selected threshold balanced accuracy: 0.500
```

Threshold calibration selected on the training folds did not improve these
ablations enough to beat the selected baseline. The strongest current
end-to-end baseline remains fully fine-tuned `resnet18 + mean pooling + no
normalization` with a uniform 16-slice bag.

The ablation is useful despite the negative result:

- `resnet50` mostly collapses to the negative class, so larger ImageNet
  backbones do not automatically help this small medical dataset.
- Increasing the bag from 16 to 32 uniform slices slightly improves ROC AUC but
  worsens the default-threshold F1 and balanced accuracy; train-selected
  thresholds recover recall but add false positives, so 32 slices is not a
  cleaner selected baseline.
- Filtering to high-confidence labels only improves positive recall and F1 but
  produces very small validation folds, lower balanced accuracy, and low ROC
  AUC; it is not a more stable baseline.
- `densenet121`, despite being a common medical-imaging transfer-learning
  backbone, does not improve the current side-label task and has near-random
  ROC AUC.
- RadImageNet medical-imaging pretrained ResNet-50 and DenseNet-121 are now
  runnable in the MIL pipeline, but both mostly collapse to negative at the
  default threshold. Threshold calibration recovers recall only by adding many
  false positives, so neither replaces the selected baseline.
- `efficientnet_b0` is trainable but remains below ResNet-18 mean-MIL; threshold
  calibration improves positive F1 slightly but hurts balanced accuracy.
- `convnext_tiny` mostly collapses to the negative class at the default
  threshold; lowering the threshold recovers positives at the cost of many false
  positives and does not improve balanced accuracy.
- ImageNet normalization hurts the current HU-windowed grayscale input,
  probably because the replicated CT channel distribution is far from natural
  RGB images.
- `max` pooling overfits training folds quickly, which is consistent with the
  small-data setting.
- Freezing the encoder needs a much lower threshold to recover positives, but
  loses too much specificity.
- Last-block-only fine-tuning is close to full fine-tuning, but still slightly
  below it.
- The next meaningful improvement should use a medical/CT-specific pretrained
  feature extractor or improve labels/series selection, not simply increase
  2D backbone size.

### Official Kinetics 3D ResNet Volume Baseline

To test a cleaner volume-level pretrained baseline, `torchvision`'s official
Kinetics-400 pretrained 3D ResNet-18 was added:

```text
script: LLM/training/train_side_binary_dicom_volume_resnet.py
backbone: r3d18_kinetics400
weights: torchvision R3D_18_Weights.DEFAULT
input: full DICOM volume resampled to D x H x W
```

Right side, full medium+high labels, 5-fold patient-level CV:

```text
outputs/training/side-binary-volume-right-full-5fold-r3d18-kinetics-v1

aggregate confusion matrix:
  true negative: 71 negative, 31 positive
  true positive: 26 negative, 24 positive

positive F1: 0.457
balanced accuracy: 0.588
positive recall: 0.480
negative specificity: 0.696
ROC AUC mean: 0.555
```

Thresholds selected on each fold's training predictions did not improve the
validation result:

```text
objective=f1_positive or balanced_accuracy:
  aggregate positive F1: 0.306
  aggregate balanced accuracy: 0.556
```

Interpretation: this is a more standard pretrained 3D volume baseline than the
2D slice-MIL model, but it performs worse on the current dataset. This suggests
that end-to-end volume modeling is the right research direction, but the current
small and noisy label setting still favors a lower-capacity slice-MIL baseline.
The selected technical baseline therefore remains the fine-tuned ResNet-18
mean-MIL model.

### CT-Specific Pretrained Model Investigation

Three CT/medical pretrained routes were checked after the ImageNet-backbone
ablations:

```text
RadImageNet:
  official repo: .deepbridge_refs/RadImageNet
  paper: RadImageNet: An Open Radiologic Deep Learning Research Dataset for Effective Transfer Learning
  weights: artifacts/pretrained/radimagenet/RadImageNet_pytorch/RadImageNet_pytorch
  status: PyTorch ResNet50 and DenseNet121 weights are integrated and runnable
  result: neither model beats ResNet-18 mean-MIL on the current side-label task

MedicalNet / Med3D:
  local repo: .deepbridge_refs/MedicalNet
  paper: Med3D: Transfer Learning for 3D Medical Image Analysis
  status: code is local, but pretrained weights are not available locally
  blocker: official weights are provided as a Google Drive / Tencent Weiyun zip,
           not as a stable single-file checkpoint in the current workspace

CT-CLIP / CT-RATE:
  official repo: https://github.com/ibrahimethemhamamci/CT-CLIP
  paper: Developing Generalist Foundation Models from a Multimodal Dataset for 3D CT
  status: stronger CT-specific candidate, but not yet integrated
  blocker: official pretrained model links point to Hugging Face resources that
           require access in the current environment; anonymous access returned 401
  compute note: official README reports A100 80GB for efficient training,
                although inference can run on smaller GPUs with adjusted settings
```

Interpretation: an available medical-imaging checkpoint alone does not solve
the current task. RadImageNet is runnable but underperforms; MedicalNet weights
are still not locally available in a stable checkpoint; CT-CLIP / CT-RATE remains
a stronger CT-volume candidate but needs credentialed Hugging Face access and
additional dependencies. The current selected baseline should therefore stay as
the fully fine-tuned ImageNet ResNet-18 mean-MIL while the next work focuses on
label quality, series selection, or a CT-volume foundation model that is actually
runnable on this machine.

### Baseline Comparison Artifact

A small comparison utility was added to avoid hand-copying metrics:

```text
script: LLM/training/compare_kfold_baselines.py
csv:    outputs/training/baseline_comparison.csv
md:     outputs/training/baseline_comparison.md
```

The comparison table reads each experiment's `kfold_summary.json`, derives
binary metrics from the aggregate confusion matrix when needed, and includes
train-selected threshold summaries if they exist.

The same utility now also reads ensemble outputs written by
`LLM/training/ensemble_kfold_predictions.py`, so single-model and ensemble
baselines can be compared in one table.

### Current Selected Baseline After Prediction-Alignment Fix

The previous mean-MIL run wrote `train_predictions.csv` without sample IDs, and
the training loader used shuffled rows. The training code now exports final
train/validation predictions with patient/series/side/evidence metadata and uses
a non-shuffled loader for final prediction artifacts. This makes downstream
error analysis and threshold calibration auditable.

The current selected technical baseline is:

```text
output: outputs/training/slice-mil-right-full-5fold-mean-finetune-v2
input: raw DICOM slices, uniform 16-slice bag
encoder: torchvision ResNet-18 ImageNet weights
pooling: mean
normalization: none
fine-tuning: full encoder
split: 5-fold patient-level CV
rows: 152 right-side rows, negative 102 / positive 50
```

Default-threshold aggregate result:

```text
confusion matrix: [[89, 13], [24, 26]]
positive precision: 0.667
positive recall: 0.520
positive F1: 0.584
negative specificity: 0.873
balanced accuracy: 0.696
ROC AUC mean: 0.710
```

Thresholds selected on each fold's training predictions are now technically
auditable, but they overfit the training folds and do not improve validation:

```text
train-selected F1 threshold:
  confusion matrix: [[79, 23], [30, 20]]
  positive F1: 0.430
  balanced accuracy: 0.587

train-selected balanced-accuracy threshold:
  confusion matrix: [[72, 30], [24, 26]]
  positive F1: 0.491
  balanced accuracy: 0.613
```

Interpretation: this is the strongest current end-to-end pretrained baseline in
the repository. It is still not a clinically valid diagnostic model because the
labels are project-generated and not physician-confirmed, but it is now a
useful research baseline: it reads DICOM data directly, uses a validated
pretrained backbone, runs on GPU, exports loss/accuracy monitoring, confusion
matrices, ROC curves, F1-score, and traceable per-sample predictions.

### Out-of-Fold Ensemble Check

Several out-of-fold probability-averaging ensembles were tested to check
whether the existing pretrained baselines contain complementary signal. The
ensemble script aligns validation rows by patient, series, side, and evidence
JSON path, then averages `prob_positive` across models.

```text
script: LLM/training/ensemble_kfold_predictions.py
comparison: outputs/training/baseline_comparison.md
```

Results:

```text
ensemble-right-resnet18-mean-lastblock-v1:
  members: ResNet18 mean-MIL full finetune + ResNet18 mean-MIL last-block finetune
  confusion matrix: [[78,24],[27,23]]
  positive F1: 0.474
  balanced accuracy: 0.612
  ROC AUC: 0.642

ensemble-right-resnet18-mean-max-v1:
  members: ResNet18 mean-MIL full finetune + ResNet18 max-MIL
  confusion matrix: [[84,18],[31,19]]
  positive F1: 0.437
  balanced accuracy: 0.602
  ROC AUC: 0.642

ensemble-right-slice-mean-plus-r3d18-kinetics-v1:
  members: ResNet18 mean-MIL full finetune + R3D-18 Kinetics volume model
  confusion matrix: [[76,26],[28,22]]
  positive F1: 0.449
  balanced accuracy: 0.593
  ROC AUC: 0.624

ensemble-right-resnet18-slice-family-v1:
  members: mean-MIL, last-block mean-MIL, 32-slice mean-MIL, max-MIL
  confusion matrix: [[85,17],[35,15]]
  positive F1: 0.366
  balanced accuracy: 0.567
  ROC AUC: 0.664

ensemble-right-resnet18-mean-16-32slices-v1:
  members: 16-slice mean-MIL + 32-slice mean-MIL
  confusion matrix: [[85,17],[38,12]]
  positive F1: 0.304
  balanced accuracy: 0.537
  ROC AUC: 0.672
```

Interpretation: ensembling did not beat the selected single-model baseline.
The older comparison point was `slice-mil-right-full-5fold-mean-finetune-v1`
(positive F1 `0.505`, balanced accuracy `0.637`); after the prediction-alignment
fix, the selected baseline is `slice-mil-right-full-5fold-mean-finetune-v2`
(positive F1 `0.584`, balanced accuracy `0.696`). Some ensembles improve
rank-based ROC AUC, especially the
16/32-slice pair, but their fixed-threshold classification gets worse because
positive recall drops. This suggests the current bottleneck is not simply model
variance; it is more likely label noise, small data, domain mismatch, or missing
carotid-localized representation.

Engineering note: the older `train_predictions.csv` files do not include sample
IDs, and the training loader can shuffle rows. The ensemble script therefore
does not use them for strict train-threshold calibration unless alignment is
safe. The validation out-of-fold ensemble metrics above are still usable because
validation predictions align with `cv_val.csv`.

### Target-Side Half-Crop Ablation

Based on the few-shot literature review, the next ablation tested whether a
minimal side-aware spatial prior helps the current best slice-MIL baseline. This
changes only the input crop: after the existing central body crop, the image is
split along the x axis and the target-side half is used. The model, folds,
labels, slice count, pooling, normalization, optimizer settings, and monitoring
remain aligned with `slice-mil-right-full-5fold-mean-finetune-v2`.

```powershell
.\.runtime\python311-embed\python.exe LLM\training\run_side_binary_slice_mil_kfold.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side right `
  --out-dir outputs\training\slice-mil-right-full-5fold-mean-targethalf-v1 `
  --folds 5 `
  --epochs 12 `
  --patience 5 `
  --batch-size 2 `
  --encoder resnet18 `
  --num-slices 16 `
  --slice-selection uniform `
  --pooling mean `
  --spatial-crop target_side_half `
  --normalization none `
  --image-size 160 `
  --max-source-slices 64 `
  --lr 1e-4 `
  --weight-decay 1e-4 `
  --seed 42 `
  --num-workers 0 `
  --require-cuda
```

Result:

```text
output: outputs/training/slice-mil-right-full-5fold-mean-targethalf-v1
spatial crop: target_side_half
aggregate confusion matrix: [[83,19],[19,31]]
positive precision: 0.620
positive recall: 0.620
positive F1: 0.620
balanced accuracy: 0.717
ROC AUC mean: 0.778
```

Comparison against the previous selected baseline:

```text
center crop baseline:
  positive F1: 0.584
  balanced accuracy: 0.696
  ROC AUC mean: 0.710
  confusion matrix: [[89,13],[24,26]]

target-side half crop:
  positive F1: 0.620
  balanced accuracy: 0.717
  ROC AUC mean: 0.778
  confusion matrix: [[83,19],[19,31]]
```

Interpretation: the target-side half crop improves positive recall and ROC AUC,
but it also increases false positives and fold variance. This is a useful
single-variable improvement, not final proof that the crop convention is
anatomically correct. The next ablation should test the opposite-side half crop
with all other parameters unchanged before adding attention pooling or more
slices.

### Feature Sanity Baseline

A non-image feature baseline was run to test whether the current labels are
internally separable by the score features used during review:

```text
script: LLM/training/run_side_feature_baseline.py
feature: side median-score difference from the full-scan review evidence
```

Right side:

```text
outputs/training/feature-right-full-3fold-v1

aggregate confusion matrix:
  true negative: 98 negative, 4 positive
  true positive: 2 negative, 48 positive

accuracy: 0.961
positive precision: 0.923
positive recall: 0.960
positive F1: 0.941
balanced accuracy: 0.960
```

Left side:

```text
outputs/training/feature-left-full-3fold-v1

aggregate confusion matrix:
  true negative: 104 negative, 2 positive
  true positive: 3 negative, 43 positive

accuracy: 0.967
positive precision: 0.956
positive recall: 0.935
positive F1: 0.945
balanced accuracy: 0.958
```

Interpretation: this feature baseline is not a valid final end-to-end model
because it uses review-derived score features closely related to the label
generation process. Its value is diagnostic: the labels are separable by the
heuristic evidence, while the current end-to-end pretrained models only recover
part of that signal from raw DICOM slices.
