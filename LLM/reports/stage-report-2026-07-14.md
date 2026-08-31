# DeepBridge Stage Report

Date: 2026-07-14
Reference branch: `yongxin`
Recorded commit: `0189c93 Add target-side half-crop MIL ablation`

## Status boundary

This document records a historical engineering baseline. It is not a current
training run and it is not a medical report. The labels were not certified by a
physician, so all values below are research evidence only.

## Objective

The stage evaluated whether raw DICOM images contain learnable side-related
signals, whether the available project labels support an observable baseline,
and whether one-variable ablations can improve a reproducible experiment.

## Data and labels

The side-aware label builder expands each scan into left and right targets for
binary experiments. The documented source contained 152 rows:

| Label group | Count |
| --- | ---: |
| Suspected left signal | 46 |
| Suspected right signal | 50 |
| No clear lateralized signal | 56 |
| Left positive / negative | 46 / 106 |
| Right positive / negative | 50 / 102 |

These are project weak labels rather than expert ground truth. A negative side
means that side was not selected as the suspected lateralized side; it does not
mean healthy.

## Selected historical baseline

The strongest recorded configuration was a right-side slice-level MIL model:

```text
raw DICOM slices
    -> pixel array to HU
    -> central body crop
    -> target-side half crop
    -> HU window [-100, 700]
    -> normalize and resize to 160 x 160
    -> replicate one channel to three channels
    -> uniform sampling of 16 slices
    -> ImageNet-pretrained TorchVision ResNet-18
    -> mean pooling
    -> linear binary classifier
```

The documented configuration used full encoder fine-tuning, weighted cross
entropy, AdamW, learning rate `1e-4`, weight decay `1e-4`, early stopping, and
patient-level stratified 5-fold cross-validation on a CUDA RTX 4060 Laptop GPU.

## Recorded results

The target-side half-crop ablation was compared with a center-crop baseline.
Only the crop variable was changed.

| Experiment | Positive F1 | Balanced accuracy | Mean ROC AUC | Confusion matrix |
| --- | ---: | ---: | ---: | --- |
| Center crop | 0.584 | 0.696 | 0.710 | `[[89,13],[24,26]]` |
| Target-side half crop | 0.620 | 0.717 | 0.778 | `[[83,19],[19,31]]` |

The half-crop run improved recorded positive recall from `0.520` to `0.620`,
but also increased false positives. Fold results varied materially, so the
change is evidence for a research direction, not proof of clinical utility.

## Reproducibility artifacts

The historical training runs were designed to save checkpoints, summaries,
history files, monitoring reports, prediction CSV files, ROC data, and curves.
Those generated artifacts are local and are not included in this source
delivery. The script entry points are:

- `LLM/training/train_side_binary_slice_mil.py`
- `LLM/training/run_side_binary_slice_mil_kfold.py`
- `LLM/training/compare_kfold_baselines.py`
- `LLM/docs/training-baseline-results.md`
- `LLM/training/README.md`

## Conclusions and limitations

- The DICOM-to-HU-to-slice-to-MIL engineering chain was demonstrated in the
  historical runs.
- Side-aware binary framing was more practical than a three-class framing for
  the available weak labels.
- The recorded half-crop improvement was unstable across folds.
- No expert-certified anatomy, lumen mask, stenosis center, or stenosis
  percentage was available.
- The AI path is therefore a research baseline, not a diagnostic model.

## Next controlled experiments

When the machine is available and the data run is explicitly authorized, use
one variable per experiment: compare the contralateral crop, then pooling,
slice count, and encoder-freezing policy. Each result must retain the patient
split, source label version, configuration, metrics, and limitation statement.
