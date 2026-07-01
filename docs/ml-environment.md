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

The local training virtual environment is:

```text
.venv-ml/
```

It is intentionally ignored by git.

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

## Recommended Next Step

Start the first 2.5D CNN baseline from:

```text
artifacts/image-weak-labels-v2/training_ready_ternary_labels.csv
```

The target column is:

```text
ternary_training_label
```

