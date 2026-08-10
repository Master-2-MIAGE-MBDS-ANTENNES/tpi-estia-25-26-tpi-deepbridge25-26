# ML Training Environment

This project currently has a working native Windows PyTorch GPU environment.
Docker GPU passthrough can see the NVIDIA device, but PyTorch CUDA initialization
inside the tested containers fails, so Docker should not be the primary training
path until that compatibility issue is fixed.

## Verified Hardware

- GPU: NVIDIA GeForce RTX 4060 Laptop GPU
- VRAM: 8 GB
- Driver: 596.08
- Driver-reported CUDA capability: CUDA 13.2

Verified with:

```powershell
nvidia-smi
```

## Native Windows PyTorch Environment

The local training packages are in:

```text
.venv-ml/
```

It is intentionally ignored by git. The original base Python 3.11 installation
was no longer available, so the current verified launcher is a project-local
Python 3.11 embeddable runtime:

```text
.runtime/python311-embed/python.exe
```

The runtime is configured through `.runtime/python311-embed/python311._pth` to
load packages from `.venv-ml/Lib/site-packages`. `.runtime/` is ignored by git
and should be recreated locally when needed.

Create and install:

```powershell
python -m venv .venv-ml
.\.venv-ml\Scripts\python.exe -m pip install --upgrade pip
.\.venv-ml\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
```

Current verified packages:

- PyTorch: `2.6.0+cu124`
- Torch CUDA runtime: `12.4`
- cuDNN available: yes
- cuDNN version: `90100`

Verification command:

```powershell
@'
import torch
print("torch", torch.__version__)
print("cuda_available", torch.cuda.is_available())
print("torch_cuda", torch.version.cuda)
print("cudnn_available", torch.backends.cudnn.is_available())
print("cudnn_version", torch.backends.cudnn.version())
print("device_count", torch.cuda.device_count())
if torch.cuda.is_available():
    print("device_name", torch.cuda.get_device_name(0))
    x = torch.randn(2048, 2048, device="cuda")
    y = x @ x
    torch.cuda.synchronize()
    print("matmul_sum", float(y.sum().cpu()))
'@ | .\.venv-ml\Scripts\python.exe -
```

Current fallback command when `.venv-ml\Scripts\python.exe` cannot start:

```powershell
@'
import torch
print("torch", torch.__version__)
print("cuda_available", torch.cuda.is_available())
print("device_name", torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
'@ | .\.runtime\python311-embed\python.exe -
```

Expected result:

```text
cuda_available True
device_name NVIDIA GeForce RTX 4060 Laptop GPU
```

## Docker Status

Docker Desktop is installed and uses the WSL2 Linux backend.

Verified:

```powershell
docker --version
docker compose version
docker info
```

GPU device visibility works in a CUDA base container:

```powershell
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi
```

However, tested PyTorch CUDA containers failed at CUDA runtime initialization:

```text
pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
pytorch/pytorch:2.3.1-cuda12.1-cudnn8-runtime
```

Observed error:

```text
RuntimeError: Unexpected error from cudaGetDeviceCount()
Error 500: named symbol not found
```

The likely cause is a mismatch between the NVIDIA driver exposed through WSL2
and the `libcuda` compatibility libraries injected into the container. For now,
use the native Windows `.venv-ml` environment for model training.

The compose file includes a `trainer` service so the Docker path is explicit:

```powershell
docker compose run --rm trainer nvidia-smi
docker compose run --rm trainer python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

Current state:

- `nvidia-smi` inside the trainer container sees the RTX 4060.
- PyTorch inside the trainer container reports `torch.cuda.is_available() == False`.
- Native Windows PyTorch remains the working GPU training route.

## First Training Smoke Test

The first smoke baseline is:

```text
LLM/training/train_ternary_evidence_cnn.py
```

It trains a small ResNet-18 classifier from the evidence PNGs referenced by:

```text
artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv
```

This is only a GPU and training-pipeline smoke test. Evidence PNGs contain
overlays and text, so this should not be treated as the final medical image
model. The next baseline should replace the dataset input with raw DICOM slices
or carotid ROI crops.

Smoke command:

```powershell
.\.venv-ml\Scripts\python.exe LLM\training\train_ternary_evidence_cnn.py `
  --labels-csv artifacts\image-weak-labels-v2\training_ready_ternary_labels.csv `
  --out-dir outputs\training\ternary-evidence-cnn-smoke `
  --epochs 1 `
  --batch-size 4 `
  --limit 24 `
  --require-cuda
```

Verified smoke result:

```text
device: cuda
torch: 2.6.0+cu124
device_name: NVIDIA GeForce RTX 4060 Laptop GPU
train samples: 19
validation samples: 5
train accuracy: 0.421
validation accuracy: 0.400
checkpoint: outputs/training/ternary-evidence-cnn-smoke/best_model.pt
```

## First Real DICOM Smoke Test

The first DICOM-input baseline is:

```text
LLM/training/train_ternary_dicom_cnn.py
```

It reads raw DICOM files referenced by each row's `evidence_json`, converts
pixels to HU, crops a neck-oriented ROI, stacks three axial slices as a
3-channel tensor, and trains the same ternary classifier.

Install the extra DICOM dependency:

```powershell
.\.venv-ml\Scripts\python.exe -m pip install pydicom
```

Smoke command:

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
validation accuracy: 0.333
checkpoint: outputs/training/ternary-dicom-cnn-smoke/best_model.pt
```

## Recommended Next Step

Start the first 2.5D CNN baseline from:

```text
artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv
```

The target column is:

```text
ternary_training_label
```
