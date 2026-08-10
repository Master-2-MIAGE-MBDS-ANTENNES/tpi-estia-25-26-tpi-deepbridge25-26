# AI route

## Purpose

The AI route uses labeled DICOM-derived inputs to learn a prediction signal.
Its current role is a research baseline and experiment platform. It is not yet
the final clinical system.

## Flow

```text
Raw DICOM + Excel metadata
  -> dataset governance and series binding
  -> review / weak labels / side-aware labels
  -> HU conversion, crop, window, resize or volume resampling
  -> model branch
       2D slice MIL: ordered slices -> ResNet18 encoder -> pooling -> classifier
       3D volume: slice stack -> fixed volume -> 3D ResNet18 -> classifier
       feature baseline / CNN smoke tests
  -> patient-level split or cross-validation
  -> checkpoint, predictions, metrics, monitoring report
```

## Main structure

| Directory | Role |
| --- | --- |
| `LLM/annotation/` | Build manual, weak, full-scan, and side-aware label tables. |
| `LLM/preprocessing/` | Find series, read DICOM metadata, create evidence images and weak labels. |
| `LLM/training/` | Train CNN, slice-MIL, volume-ResNet, feature baselines, and evaluate folds. |
| `LLM/0714/` | The stage experiment report already added to the remote `main`. |

## Implemented

- DICOM pixel reading and HU conversion are implemented in the training and
  preprocessing scripts.
- A three-slice DICOM CNN smoke baseline exists for pipeline verification.
- A 2D slice-level MIL route exists and uses an ImageNet-pretrained ResNet18
  encoder with slice pooling.
- A 3D volume-level ResNet18 route exists and consumes a resampled slice stack.
- Patient-level cross-validation, prediction exports, monitoring files, and
  comparison scripts exist.
- The current reports correctly describe these as baselines or experiments,
  not as medical conclusions.

## Not implemented or not accepted as final

- Expert-confirmed slice-level or voxel-level carotid lumen annotations.
- A validated label definition for the exact stenosis location and severity.
- Reliable separation of carotid anatomy from other enhanced structures for all
  cases.
- Final model selection based on an independent clinical test set.
- Clinical validation of predictions or formal stenosis percentage output.
- A complete inference contract connecting a validated model to the viewer.

The AI route may predict a case-level or side-level signal, but that signal
does not by itself provide the vessel centerline, bifurcation, lumen diameter,
or NASCET reference measurement required by the project target.
