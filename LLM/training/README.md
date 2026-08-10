# DeepBridge Training Scripts

## Evidence CNN Smoke Baseline

`train_ternary_evidence_cnn.py` is a small ResNet-18 ternary classifier used to
verify the training pipeline and GPU usage.

Input:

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

Run a GPU smoke test:

```powershell
.\.venv-ml\Scripts\python.exe LLM\training\train_ternary_evidence_cnn.py `
  --labels-csv artifacts\image-weak-labels-v2\training_ready_ternary_labels.csv `
  --out-dir outputs\training\ternary-evidence-cnn-smoke `
  --epochs 1 `
  --batch-size 4 `
  --limit 24 `
  --require-cuda
```

This baseline uses evidence PNGs, not raw DICOM slices. It is useful for checking
CUDA, DataLoader, model training, checkpointing, and metrics output. It should
not be used as the final scientific baseline because evidence PNGs contain
overlays and text.

Next step: replace the image source with raw DICOM axial slices or carotid ROI
crops while keeping the same label and training-loop structure.

## DICOM Triplet CNN Baseline

`train_ternary_dicom_cnn.py` is the first real DICOM-input baseline.

For each row in `training_ready_ternary_labels.csv`, it:

1. opens the row's `evidence_json`;
2. finds the original DICOM files selected by the weak-label pipeline;
3. reads three axial slices as HU arrays;
4. crops the same neck-oriented central ROI used by the weak-label script;
5. windows HU to `[-100, 700]`;
6. stacks the three slices as a 3-channel tensor;
7. trains a ResNet-18 ternary classifier.

GPU smoke command:

```powershell
.\.venv-ml\Scripts\python.exe LLM\training\train_ternary_dicom_cnn.py `
  --labels-csv artifacts\image-weak-labels-v2\training_ready_ternary_labels.csv `
  --out-dir outputs\training\ternary-dicom-cnn-smoke `
  --epochs 1 `
  --batch-size 2 `
  --limit 12 `
  --image-size 160 `
  --require-cuda
```

Verified smoke result:

```text
input: dicom_triplet_hu_roi
device: cuda
torch: 2.6.0+cu124
device_name: NVIDIA GeForce RTX 4060 Laptop GPU
train samples: 9
validation samples: 3
checkpoint: outputs/training/ternary-dicom-cnn-smoke/best_model.pt
```

This is still a baseline, not a final model. It uses weak labels and a simple
ROI heuristic. The next improvement should add patient-level train/validation
splits and better carotid localization.

### Manual AI Visual Review Labels

After the visual review pass, generate a training-compatible CSV from the manual
review artifact:

```powershell
.\.runtime\python311-embed\python.exe LLM\annotation\build_manual_training_labels.py `
  --input-csv artifacts\manual-review-v1\manual_ai_review_labels.csv `
  --output-csv artifacts\manual-review-v1\training_ready_manual_ai_labels.csv
```

Run the same DICOM triplet baseline on the reviewed labels:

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

For a longer background run on Windows, use Task Scheduler so the training
process is not killed when the current shell exits:

```powershell
powershell.exe -ExecutionPolicy Bypass -File LLM\training\start_dicom_cnn_schtask.ps1 `
  -OutDir outputs\training\manual-ai-dicom-cnn-long-v3 `
  -TaskName DeepBridge-DicomCnn-LongV3 `
  -Epochs 30 `
  -Patience 8 `
  -BatchSize 4 `
  -ImageSize 224
```

Verified result:

```text
device: cuda
total rows: 142
train rows: 113
validation rows: 29
final validation accuracy: 0.586
right-class validation accuracy: 0.625
```

The script now writes monitoring artifacts at the end of each run:

```text
history.csv                   # train/val loss and accuracy per epoch
training_monitoring.json      # compact trend summary
loss_accuracy_curves.svg      # quick visual loss/accuracy curves
training_monitoring_report.md # human-readable convergence report
summary.json                  # config, metrics, confusion matrices
best_model.pt                 # best checkpoint by validation accuracy
```

## DICOM Volume 3D ResNet Baseline

`train_ternary_dicom_volume_resnet.py` is the first volume-level baseline. It is
closer to a standard CT-volume classifier than the triplet script because it
uses a stack of DICOM slices instead of choosing three axial slices.

For each row, it:

1. opens `evidence_json`;
2. collects usable DICOM slices selected by the preprocessing pipeline;
3. reads HU arrays;
4. crops the neck-oriented central ROI;
5. windows HU to `[-100, 700]`;
6. resamples the stack to a fixed `D x H x W` tensor;
7. trains a 3D ResNet-18 from `torchvision.models.video.r3d_18`.

Full baseline command:

```powershell
.\.venv-ml\Scripts\python.exe LLM\training\train_ternary_dicom_volume_resnet.py `
  --labels-csv artifacts\image-weak-labels-v2\training_ready_ternary_labels.csv `
  --out-dir outputs\training\ternary-dicom-volume-r3d18-full-v1 `
  --epochs 8 `
  --batch-size 2 `
  --depth 16 `
  --image-size 128 `
  --max-source-slices 24 `
  --require-cuda
```

Outputs:

```text
history.csv   # train/val loss and accuracy per epoch
summary.json  # config, metrics, confusion matrices
best_model.pt # best checkpoint by validation accuracy
```

## Side-Binary DICOM CNN Experiment

`train_side_binary_dicom_cnn.py` trains the same lightweight DICOM triplet CNN
as a binary side-aware experiment. The target is selected with `--side left` or
`--side right`.

Input:

```text
artifacts/side-aware-labels-v1/side_binary_long_labels.csv
artifacts/side-aware-labels-v1-high-confidence/side_binary_long_labels.csv
```

Target:

```text
side_training_label
```

Classes:

```text
0 = negative
1 = positive
```

Important: `negative` is a project-level side label. It does not mean healthy;
it means the target side was not selected as the lateralized suspected side, or
is an unclear negative if the source CSV was built that way.

High-confidence left-side smoke:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\train_side_binary_dicom_cnn.py `
  --labels-csv artifacts\side-aware-labels-v1-high-confidence\side_binary_long_labels.csv `
  --side left `
  --out-dir outputs\training\side-binary-left-smoke-v1 `
  --epochs 1 `
  --batch-size 2 `
  --image-size 160 `
  --require-cuda
```

Full left-side experiment:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\train_side_binary_dicom_cnn.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side left `
  --out-dir outputs\training\side-binary-left-full-v1 `
  --epochs 8 `
  --patience 4 `
  --batch-size 4 `
  --image-size 224 `
  --require-cuda
```

Current left-side full result:

```text
device: cuda / NVIDIA GeForce RTX 4060 Laptop GPU
total rows: 152
train rows: 123
validation rows: 29
train label counts: negative 86, positive 37
validation label counts: negative 20, positive 9
early stopping: epoch 7
best validation accuracy: 0.655 at epoch 3
```

Best-checkpoint validation confusion matrix:

```text
true negative: 19 negative, 1 positive
true positive:  9 negative, 0 positive
```

Interpretation: the side-aware binary pipeline works technically, but the
current triplet representation still does not reliably recover the left-side
positive class. The next baseline should use a stronger volume-level or
explicit left/right ROI representation.

## Side-Binary DICOM Volume 3D ResNet Baseline

`train_side_binary_dicom_volume_resnet.py` is the first side-aware volume-level
baseline. It uses the same 3D ResNet-18 backbone as the ternary volume
experiment, but trains a binary target for one side at a time.

High-confidence left-side run:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\train_side_binary_dicom_volume_resnet.py `
  --labels-csv artifacts\side-aware-labels-v1-high-confidence\side_binary_long_labels.csv `
  --side left `
  --out-dir outputs\training\side-binary-volume-left-highconf-v1 `
  --epochs 8 `
  --patience 4 `
  --batch-size 2 `
  --depth 16 `
  --image-size 128 `
  --max-source-slices 24 `
  --require-cuda
```

Current result:

```text
device: cuda / NVIDIA GeForce RTX 4060 Laptop GPU
total rows: 58
train rows: 46
validation rows: 12
best validation accuracy: 0.750 at epoch 1
early stopping: epoch 5
```

Best-checkpoint validation confusion matrix:

```text
true negative: 3 negative, 3 positive
true positive: 0 negative, 6 positive
```

Interpretation: this is a more serious baseline than the triplet CNN because it
uses a resampled DICOM volume instead of three selected slices. The validation
set is still too small for a strong conclusion, but the left-positive class no
longer collapses in this run.

### Patient-Level 3-Fold Cross-Validation

`run_side_binary_volume_kfold.py` runs repeated patient-level validation folds
for the side-binary 3D ResNet baseline. It uses the full medium+high side-aware
label file by default:

```text
artifacts/side-aware-labels-v1/side_binary_long_labels.csv
```

Left side:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\run_side_binary_volume_kfold.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side left `
  --out-dir outputs\training\side-binary-volume-left-full-3fold-v1 `
  --folds 3 `
  --epochs 6 `
  --patience 3 `
  --batch-size 2 `
  --depth 16 `
  --image-size 128 `
  --max-source-slices 24 `
  --require-cuda
```

Right side:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\run_side_binary_volume_kfold.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side right `
  --out-dir outputs\training\side-binary-volume-right-full-3fold-v1 `
  --folds 3 `
  --epochs 6 `
  --patience 3 `
  --batch-size 2 `
  --depth 16 `
  --image-size 128 `
  --max-source-slices 24 `
  --require-cuda
```

Outputs:

```text
fold_01/summary.json
fold_02/summary.json
fold_03/summary.json
kfold_summary.json
```

Current left-side aggregate:

```text
total rows: 152
label counts: negative 106, positive 46
aggregate confusion matrix:
  true negative: 106 negative, 0 positive
  true positive:  46 negative, 0 positive
aggregate balanced accuracy: 0.500
positive accuracy: 0.000
```

Current right-side aggregate:

```text
total rows: 152
label counts: negative 102, positive 50
aggregate confusion matrix:
  true negative: 75 negative, 27 positive
  true positive: 33 negative, 17 positive
aggregate balanced accuracy: 0.538
positive accuracy: 0.340
```

Interpretation: with all medium+high labels, the 3D volume baseline is still not
a reliable side detector. Right-side prediction shows some signal but is
unstable across folds; left-side prediction collapses to the negative class.

## Pretrained Baselines

Two pretrained end-to-end baselines were added after the from-scratch 3D ResNet
failed to provide stable side-positive detection.

### Models Genesis 3D CT Encoder

Source:

```text
official repo: .deepbridge_refs/ModelsGenesis
paper: Models Genesis, MICCAI 2019 / Medical Image Analysis 2021
weights: artifacts/pretrained/modelsgenesis/Genesis_Chest_CT.pt
download: https://huggingface.co/MrGiovanni/ModelsGenesis
```

Smoke:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\train_side_binary_dicom_volume_resnet.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side right `
  --backbone models_genesis_unet3d `
  --pretrained-path artifacts\pretrained\modelsgenesis\Genesis_Chest_CT.pt `
  --out-dir outputs\training\modelsgenesis-right-smoke-v1 `
  --epochs 1 `
  --batch-size 1 `
  --depth 16 `
  --image-size 128 `
  --max-source-slices 24 `
  --limit 12 `
  --require-cuda `
  --freeze-encoder
```

Right-side 3-fold frozen encoder:

```text
outputs/training/modelsgenesis-right-full-3fold-frozen-v1
aggregate balanced accuracy: 0.500
positive F1 mean: 0.000
ROC AUC mean: 0.505
```

Right-side 3-fold full fine-tune:

```text
outputs/training/modelsgenesis-right-full-3fold-finetune-v1
aggregate balanced accuracy: 0.515
positive F1 mean: 0.091
ROC AUC mean: 0.547
aggregate confusion matrix:
  true negative: 99 negative, 3 positive
  true positive: 47 negative, 3 positive
```

Interpretation: Models Genesis is a valid pretrained medical 3D baseline, but
on the current labels it still mostly predicts the negative class.

### Slice Attention MIL with ImageNet ResNet-18

Source:

```text
architecture: Attention-based Deep Multiple Instance Learning
slice encoder: torchvision ResNet-18 with official ImageNet weights
weights cache: artifacts/pretrained/torch/
```

This baseline treats each DICOM series as a bag of slices. It does not require a
manual ROI or slice-level labels.

Right-side 3-fold frozen slice encoder:

```text
outputs/training/slice-mil-right-full-3fold-frozen-v1
aggregate balanced accuracy: 0.520
positive F1 mean: 0.130
ROC AUC mean: 0.523
```

Right-side 3-fold fine-tuned slice encoder:

```text
outputs/training/slice-mil-right-full-3fold-finetune-v1
aggregate balanced accuracy: 0.556
positive F1 mean: 0.291
ROC AUC mean: 0.535
aggregate confusion matrix:
  true negative: 87 negative, 15 positive
  true positive: 37 negative, 13 positive
```

Thresholds selected on each fold's training predictions did not improve
validation balanced accuracy:

```text
outputs/training/slice-mil-right-full-3fold-finetune-v1/threshold_summary_f1_positive.json
aggregate balanced accuracy at train-selected thresholds: 0.469
aggregate positive F1 at train-selected thresholds: 0.324
```

Interpretation: attention MIL is currently the strongest tested pretrained
baseline, but the signal is still weak and unstable.

High-confidence right-side fine-tuned MIL:

```text
outputs/training/slice-mil-right-highconf-3fold-finetune-v1
total rows: 58
aggregate balanced accuracy: 0.563
positive F1 mean: 0.412
ROC AUC mean: 0.417
aggregate confusion matrix:
  true negative: 22 negative, 8 positive
  true positive: 17 negative, 11 positive
```

Interpretation: high-confidence labels improve positive recall, but the low ROC
AUC means the representation is still not robust.


### Slice Mean-Pooling MIL with ImageNet ResNet-18

The slice MIL script also supports simpler pooling modes:

```text
--pooling attention
--pooling mean
--pooling max
```

Mean pooling is useful as a small-data baseline because it removes the extra
learned attention layer and forces the classifier to use an aggregate slice
representation.

Right-side 5-fold mean-pooling MIL:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\run_side_binary_slice_mil_kfold.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side right `
  --out-dir outputs\training\slice-mil-right-full-5fold-mean-finetune-v1 `
  --folds 5 `
  --epochs 10 `
  --patience 4 `
  --batch-size 2 `
  --num-slices 16 `
  --slice-selection uniform `
  --pooling mean `
  --image-size 160 `
  --max-source-slices 128 `
  --lr 0.00001 `
  --require-cuda
```

Current right-side aggregate:

```text
total rows: 152
label counts: negative 102, positive 50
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

Right-side high-confidence-only 5-fold mean-pooling MIL:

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

Interpretation: filtering to high-confidence labels increases positive recall
and F1, but the validation folds become very small and unstable. The low ROC AUC
and weaker balanced accuracy mean this is not a better selected baseline than
the full medium+high 152-row run.

Left-side 5-fold mean-pooling MIL:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\run_side_binary_slice_mil_kfold.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side left `
  --out-dir outputs\training\slice-mil-left-full-5fold-mean-finetune-v1 `
  --folds 5 `
  --epochs 10 `
  --patience 4 `
  --batch-size 2 `
  --num-slices 16 `
  --slice-selection uniform `
  --pooling mean `
  --image-size 160 `
  --max-source-slices 128 `
  --lr 0.00001 `
  --require-cuda
```

Current left-side aggregate:

```text
total rows: 152
label counts: negative 106, positive 46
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

Interpretation: mean-pooling MIL is currently the strongest end-to-end
pretrained baseline tested in this repository. It reads DICOM slices directly,
uses a pretrained ResNet-18 encoder, does not require manual ROI annotation, and
writes loss curves, confusion matrices, ROC curves, and F1 metrics. It is still
not medically usable; it is a technical baseline showing limited but measurable
learnable signal, especially on the right-side label.

Threshold calibration on each fold's training predictions was also tested:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\evaluate_kfold_thresholds.py `
  outputs\training\slice-mil-right-full-5fold-mean-finetune-v1 `
  --objective balanced_accuracy
```

It did not improve the validation aggregate metrics:

```text
right, objective=f1_positive:
  positive F1: 0.405
  balanced accuracy: 0.587
right, objective=balanced_accuracy:
  positive F1: 0.421
  balanced accuracy: 0.577
left, objective=f1_positive or balanced_accuracy:
  positive F1: 0.257
  balanced accuracy: 0.527
```

The default model threshold is therefore still the current reported baseline.

### Slice MIL Ablations

The slice MIL script now supports several official TorchVision ImageNet
pretrained encoders, three pooling modes, and optional ImageNet normalization:

```text
--encoder resnet18|resnet50|radimagenet_resnet50|densenet121|radimagenet_densenet121|efficientnet_b0|convnext_tiny
--pooling attention|mean|max
--normalization none|imagenet|radimagenet
```

Right-side 5-fold ablations:

```text
resnet18, mean, no normalization:
  output: outputs/training/slice-mil-right-full-5fold-mean-finetune-v1
  positive F1: 0.505
  balanced accuracy: 0.637
  ROC AUC mean: 0.647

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
  positive F1: 0.500
  balanced accuracy: 0.632
  ROC AUC mean: 0.636

resnet18, mean, no normalization, frozen encoder:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-mean-frozen-v1
  default-threshold positive F1: 0.145
  default-threshold balanced accuracy: 0.535
  train-selected balanced threshold positive F1: 0.511
  train-selected balanced threshold balanced accuracy: 0.590

resnet18, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-mean-imagenetnorm-v1
  positive F1: 0.316
  balanced accuracy: 0.551
  ROC AUC mean: 0.630

resnet18, max, no normalization:
  output: outputs/training/slice-mil-right-full-5fold-resnet18-max-v1
  positive F1: 0.405
  balanced accuracy: 0.587
  ROC AUC mean: 0.608

resnet50, mean, ImageNet normalization:
  output: outputs/training/slice-mil-right-full-5fold-resnet50-mean-imagenetnorm-v1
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

Threshold calibration did not turn any of the weaker ablations into a better
baseline. After fixing prediction export alignment and rerunning the strongest
configuration, the current selected baseline is:

```text
output: outputs/training/slice-mil-right-full-5fold-mean-finetune-v2
encoder: resnet18
pooling: mean
normalization: none
selection: uniform 16-slice bag
fine-tuning: full encoder
rows: 152 right-side rows
confusion matrix: [[89, 13], [24, 26]]
positive F1: 0.584
balanced accuracy: 0.696
ROC AUC mean: 0.710
```

The rerun writes traceable prediction CSVs with `patient_id`, `series_uid`,
`target_side`, and `evidence_json`, so error analysis and threshold calibration
can be audited:

```text
outputs/training/slice-mil-right-full-5fold-mean-finetune-v2/fold_*/train_predictions.csv
outputs/training/slice-mil-right-full-5fold-mean-finetune-v2/fold_*/val_predictions.csv
```

Train-selected thresholds are now technically auditable, but still worse than
the default 0.5 threshold:

```text
train-selected F1 threshold:
  positive F1 0.430
  balanced accuracy 0.587

train-selected balanced-accuracy threshold:
  positive F1 0.491
  balanced accuracy 0.613
```

To regenerate the comparison table:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\compare_kfold_baselines.py `
  outputs\training\slice-mil-right-full-5fold-mean-finetune-v2 `
  outputs\training\slice-mil-right-full-5fold-mean-finetune-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet18-mean-32slices-v1 `
  outputs\training\slice-mil-left-full-5fold-mean-finetune-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet18-mean-lastblock-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet18-mean-frozen-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet18-mean-imagenetnorm-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet18-max-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet50-mean-imagenetnorm-v1 `
  outputs\training\side-binary-volume-right-full-5fold-r3d18-kinetics-v1 `
  outputs\training\slice-mil-right-full-5fold-densenet121-mean-v1 `
  outputs\training\slice-mil-right-full-5fold-radimagenet-resnet50-mean-v1 `
  outputs\training\slice-mil-right-full-5fold-radimagenet-densenet121-mean-v1 `
  outputs\training\slice-mil-right-full-5fold-efficientnet-b0-mean-v1 `
  outputs\training\slice-mil-right-full-5fold-convnext-tiny-mean-v1 `
  outputs\training\ensemble-right-resnet18-mean-lastblock-v1 `
  outputs\training\ensemble-right-resnet18-mean-16-32slices-v1 `
  outputs\training\ensemble-right-resnet18-mean-max-v1 `
  outputs\training\ensemble-right-resnet18-slice-family-v1 `
  outputs\training\ensemble-right-slice-mean-plus-r3d18-kinetics-v1 `
  --out-csv outputs\training\baseline_comparison.csv `
  --out-md outputs\training\baseline_comparison.md
```

### Out-of-Fold Ensemble Check

Use `ensemble_kfold_predictions.py` to average validation probabilities from
already completed k-fold experiments:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\ensemble_kfold_predictions.py `
  outputs\training\slice-mil-right-full-5fold-mean-finetune-v1 `
  outputs\training\slice-mil-right-full-5fold-resnet18-mean-lastblock-v1 `
  --out-dir outputs\training\ensemble-right-resnet18-mean-lastblock-v1
```

The script aligns validation rows by patient, series, side, and evidence JSON
path before averaging `prob_positive`. It writes:

```text
ensemble_summary.json
ensemble_summary.md
ensemble_val_predictions.csv
```

Current ensemble results:

```text
ensemble-right-resnet18-mean-lastblock-v1:
  positive F1 0.474, balanced accuracy 0.612, ROC AUC 0.642

ensemble-right-resnet18-mean-max-v1:
  positive F1 0.437, balanced accuracy 0.602, ROC AUC 0.642

ensemble-right-slice-mean-plus-r3d18-kinetics-v1:
  positive F1 0.449, balanced accuracy 0.593, ROC AUC 0.624

ensemble-right-resnet18-slice-family-v1:
  positive F1 0.366, balanced accuracy 0.567, ROC AUC 0.664

ensemble-right-resnet18-mean-16-32slices-v1:
  positive F1 0.304, balanced accuracy 0.537, ROC AUC 0.672
```

None of these ensembles beats the current selected single-model baseline,
`slice-mil-right-full-5fold-mean-finetune-v2`:

```text
positive F1 0.584
balanced accuracy 0.696
ROC AUC mean 0.710
```

Engineering note: the older `train_predictions.csv` files do not include sample
IDs, and training prediction order is not safe to align with `cv_train.csv`.
The ensemble script therefore falls back to default-threshold evaluation when
train-threshold calibration cannot be proven safe.

### Official Kinetics 3D ResNet Volume Baseline

The side-binary volume script also supports an official pretrained 3D video
backbone:

```text
--backbone r3d18_kinetics400
```

Source:

```text
architecture: torchvision.models.video.r3d_18
weights: torchvision R3D_18_Weights.DEFAULT, pretrained on Kinetics-400
weights cache: artifacts/pretrained/torch/
```

Right-side 5-fold command:

```powershell
.\.runtime\python311-embed\python.exe LLM\training\run_side_binary_volume_kfold.py `
  --labels-csv artifacts\side-aware-labels-v1\side_binary_long_labels.csv `
  --side right `
  --backbone r3d18_kinetics400 `
  --out-dir outputs\training\side-binary-volume-right-full-5fold-r3d18-kinetics-v1 `
  --folds 5 `
  --epochs 8 `
  --patience 4 `
  --batch-size 1 `
  --depth 16 `
  --image-size 128 `
  --max-source-slices 48 `
  --require-cuda
```

Current aggregate:

```text
total rows: 152
label counts: negative 102, positive 50
aggregate confusion matrix:
  true negative: 71 negative, 31 positive
  true positive: 26 negative, 24 positive
positive F1: 0.457
balanced accuracy: 0.588
ROC AUC mean: 0.555
```

Interpretation: this is a proper pretrained volume-level baseline, but it is
below the current ResNet-18 mean-pooling slice MIL result. It is still valuable
as a comparison point because it shows that "more end-to-end" and "3D" are not
automatically better on this small noisy-label dataset.

### Target-Side Half-Crop Ablation

The first few-shot-oriented ablation changes only the spatial crop. It keeps
the current best `resnet18 + mean MIL` setup fixed and replaces the default
central crop with `--spatial-crop target_side_half`.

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
aggregate confusion matrix: [[83,19],[19,31]]
positive F1: 0.620
balanced accuracy: 0.717
ROC AUC mean: 0.778
```

Compared with `slice-mil-right-full-5fold-mean-finetune-v2`
(`positive F1 0.584`, `balanced accuracy 0.696`, `ROC AUC mean 0.710`), the
half-crop improves recall and rank-based separation but increases false
positives. Treat this as a single-variable ablation result. Do not combine it
with attention pooling, more slices, or a different encoder in the same
comparison step.

### Feature Sanity Baseline

`run_side_feature_baseline.py` is not an end-to-end image model. It thresholds
the side-score features generated during the full-scan review pipeline:

```text
left score  = right_median - left_median
right score = left_median - right_median
```

This is intentionally circular because the current side labels were derived
from related visual-score evidence. Use it only as a sanity check that the
labels are internally separable by the heuristic evidence used to create them.

Right-side result:

```text
outputs/training/feature-right-full-3fold-v1
aggregate confusion matrix:
  true negative: 98 negative, 4 positive
  true positive: 2 negative, 48 positive
positive F1: 0.941
balanced accuracy: 0.960
```

Left-side result:

```text
outputs/training/feature-left-full-3fold-v1
aggregate confusion matrix:
  true negative: 104 negative, 2 positive
  true positive: 3 negative, 43 positive
positive F1: 0.945
balanced accuracy: 0.958
```

Interpretation: the heuristic label signal is not random, but the current
end-to-end pretrained models do not yet recover it reliably from raw DICOM
slices.
