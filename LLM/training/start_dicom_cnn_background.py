from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def windows_runtime_paths() -> list[Path]:
    paths: list[Path] = []
    system_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR")
    if system_root:
        root = Path(system_root)
        paths.extend(
            [
                root / "System32",
                root,
                root / "System32" / "Wbem",
                root / "System32" / "WindowsPowerShell" / "v1.0",
            ]
        )
    program_files = os.environ.get("ProgramFiles")
    if program_files:
        paths.append(Path(program_files) / "NVIDIA Corporation" / "NVSMI")
    cuda_path = os.environ.get("CUDA_PATH")
    if cuda_path:
        paths.append(Path(cuda_path) / "bin")
    return paths


def clean_environment(repo: Path) -> dict[str, str]:
    path_parts = [
        repo / ".runtime" / "python311-embed",
        *windows_runtime_paths(),
    ]
    env = {
        "PATH": ";".join(str(path) for path in path_parts if path.exists()),
        "PYTHONUNBUFFERED": "1",
    }
    for name in ["SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA"]:
        value = os.environ.get(name)
        if value:
            env[name] = value
    return env


def cmd_quote(value: str) -> str:
    return '"' + value.replace('"', r'\"') + '"'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-csv", default=r"artifacts\manual-review-v1\training_ready_manual_ai_labels.csv")
    parser.add_argument("--out-dir", default=r"outputs\training\manual-ai-dicom-cnn-long-v1")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--min-delta", type=float, default=0.001)
    parser.add_argument("--plateau-patience", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--probe-seconds", type=float, default=3.0)
    args = parser.parse_args()

    repo = repo_root()
    out_dir = repo / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    pythonw = Path(sys.executable).with_name("pythonw.exe")
    python_executable = pythonw if pythonw.exists() else Path(sys.executable)
    train_script = repo / "LLM" / "training" / "train_ternary_dicom_cnn.py"
    command = [
        str(python_executable),
        str(train_script),
        "--labels-csv",
        str(repo / args.labels_csv),
        "--out-dir",
        str(out_dir),
        "--epochs",
        str(args.epochs),
        "--batch-size",
        str(args.batch_size),
        "--image-size",
        str(args.image_size),
        "--split-by-patient",
        "--require-cuda",
        "--patience",
        str(args.patience),
        "--min-delta",
        str(args.min_delta),
        "--lr-scheduler",
        "plateau",
        "--plateau-patience",
        str(args.plateau_patience),
        "--seed",
        str(args.seed),
    ]

    stdout_path = out_dir / "train.log"
    stderr_path = out_dir / "train.err.log"
    launcher_stdout_path = out_dir / "launcher.log"
    launcher_stderr_path = out_dir / "launcher.err.log"
    command_path = out_dir / "train_command.json"
    pid_path = out_dir / "train.pid"
    command_path.write_text(json.dumps(command, ensure_ascii=False, indent=2), encoding="utf-8")
    command_line = " ".join(cmd_quote(part) if any(ch in part for ch in [' ', '\\', ':']) else part for part in command)
    command_line = f'{command_line} 1> {cmd_quote(str(stdout_path))} 2> {cmd_quote(str(stderr_path))}'

    creationflags = 0
    if os.name == "nt":
        breakaway_from_job = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
        creationflags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | breakaway_from_job

    process = subprocess.Popen(
        command_line,
        shell=True,
        cwd=repo,
        env=clean_environment(repo),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    pid_path.write_text(str(process.pid), encoding="ascii")
    status = "running"
    exit_code = None
    try:
        exit_code = process.wait(timeout=args.probe_seconds)
        status = "exited"
    except subprocess.TimeoutExpired:
        status = "running"
    print(
        json.dumps(
            {
                "pid": process.pid,
                "status_after_probe": status,
                "exit_code": exit_code,
                "out_dir": str(out_dir),
                "stdout": str(stdout_path),
                "stderr": str(stderr_path),
                "launcher_stdout": str(launcher_stdout_path),
                "launcher_stderr": str(launcher_stderr_path),
                "command": str(command_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
