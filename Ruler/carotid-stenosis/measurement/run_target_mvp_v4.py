"""Run the automatic v4 candidate-tree MVP without manual UID or seed input."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict
from ctypes import wintypes
from pathlib import Path
from typing import Any

import numpy as np

MEASUREMENT_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = MEASUREMENT_ROOT.parents[2]
RULER_ROOT = MEASUREMENT_ROOT.parents[1]
TOOLS_ROOT = RULER_ROOT / "tools"
sys.path.insert(0, str(MEASUREMENT_ROOT))
sys.path.insert(0, str(TOOLS_ROOT))

from auto_carotid_locator_v3 import CandidateTrack, locate_bilateral_candidates  # noqa: E402
from bind_branch_labeled_profile import write_bound_profile  # noqa: E402
from candidate_graph_v4 import build_candidate_graph, candidate_graph_dict  # noqa: E402
from lumen_centerline_v3 import clean_lumen_candidate, extract_track_centerline  # noqa: E402
from stenosis_measurement_v3 import calculate_formal_stenosis, sample_orthogonal_profiles  # noqa: E402
from evaluate_centerline_stenosis_candidate_v1 import evaluate as evaluate_stenosis_candidate  # noqa: E402
from volume_io_v3 import read_exact_series, reconstruct_volume, volume_index_dict  # noqa: E402
from resolve_target_series_v4 import resolve  # noqa: E402
from render_target_mvp_v4_review import render  # noqa: E402
from run_four_vessel_search_v3 import run as run_four_vessel_search  # noqa: E402

try:  # The canonical Harness injects this module through PYTHONPATH.
    from formal_entry_guard import require_harness_formal_entry
except ImportError:  # pragma: no cover - explicit temporary runs may use the repository alone.
    require_harness_formal_entry = None


VERSION = "target_mvp_v4"
NOT_EVALUABLE = "NOT_EVALUABLE"


def _json_default(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Object is not JSON serializable: {type(value).__name__}")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")


def _resolve_scan_dir(args: argparse.Namespace) -> Path:
    if args.scan_dir:
        return Path(args.scan_dir).resolve()
    if not args.scan_root:
        raise ValueError("either --scan-dir or --scan-root is required")
    split_path = RULER_ROOT / "carotid-stenosis" / "config" / "mvp-patient-split-v1.json"
    split = json.loads(split_path.read_text(encoding="utf-8"))
    cases = [*split.get("development_cases", []), *split.get("test_cases", [])]
    matches = [item for item in cases if str(item.get("case_id")) == str(args.case_id)]
    if len(matches) != 1:
        raise ValueError(f"case_id must resolve exactly once in the patient split: {args.case_id}")
    scan_dir = (Path(args.scan_root) / str(matches[0]["scan_dir_name"])).resolve()
    if not scan_dir.is_dir():
        raise FileNotFoundError(f"registered case scan directory is missing: {scan_dir}")
    return scan_dir


def _write_observation_request(path: Path, args: argparse.Namespace, output: Path) -> None:
    _write_json(
        path,
        {
            "schema": "observation-request/deepbridge-carotid-case-evaluation/v1",
            "request_type": "candidate_review",
            "dag_block_id": "deepbridge-carotid-case-evaluation",
            "route_id": "rule-carotid-tree-target-mvp-v4",
            "case_id": args.case_id,
            "input_contract": "complete_patient_ct_tsa_dicom_series",
            "output_root": str(output),
            "requested_outputs": [
                "three_dimensional_candidate_html",
                "standardized_medical_estimate",
            ],
            "review_boundary": "candidate_geometry_only",
            "medical_identity_confirmed": False,
        },
    )


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _segmentation_cache_settings(settings: dict[str, Any]) -> dict[str, Any]:
    """Keep model/output semantics separate from runtime resource controls."""
    return {
        str(key): value
        for key, value in settings.items()
        if str(key) != "resource_limits"
    }


def _raw_input_fingerprint(series_uid: str, records: list[Any], settings: dict[str, Any]) -> str:
    payload = {
        "series_uid": series_uid,
        "sop_uids": [record.sop_instance_uid for record in records],
        "settings": settings,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _input_fingerprint(series_uid: str, records: list[Any], settings: dict[str, Any]) -> str:
    """Fingerprint only the input and settings that can change label geometry."""
    return _raw_input_fingerprint(series_uid, records, _segmentation_cache_settings(settings))


def _write_fullres_volume(output: Path, records: list[Any], counters: dict[str, int], series_uid: str) -> tuple[np.ndarray, Any]:
    fullres_dir = output / "01_volume_highres"
    fullres_dir.mkdir(parents=True, exist_ok=True)
    volume, volume_index = reconstruct_volume(records, 1)
    np.savez_compressed(fullres_dir / "volume_fullres.npz", volume=volume)
    metadata = volume_index_dict(volume_index)
    metadata.update(
        {
            "dicom_read_counters": counters,
            "source_volume": "native_in_plane_resolution_no_xy_downsampling",
            "series_uid": series_uid,
        }
    )
    _write_json(fullres_dir / "volume_fullres_index.json", metadata)
    return volume, volume_index


def _write_totalsegmentator_input(volume: np.ndarray, volume_index: Any, output_path: Path) -> None:
    import nibabel as nib

    geometry = volume_index.geometry
    lps_to_ras = np.diag([-1.0, -1.0, 1.0])
    affine = np.eye(4, dtype=np.float64)
    affine[:3, 0] = lps_to_ras @ (geometry.row_direction * geometry.pixel_spacing_col_mm)
    affine[:3, 1] = lps_to_ras @ (geometry.column_direction * geometry.pixel_spacing_row_mm)
    affine[:3, 2] = lps_to_ras @ (geometry.normal_direction * volume_index.spacing_zyx_mm[0])
    affine[:3, 3] = lps_to_ras @ geometry.origin_patient_mm
    image = nib.Nifti1Image(np.transpose(volume.astype(np.float32), (2, 1, 0)), affine)
    image.header.set_xyzt_units("mm", "sec")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(image, output_path)


def _totalsegmentator_resource_limits(settings: dict[str, Any], task_spec: dict[str, Any]) -> dict[str, Any]:
    """Resolve conservative process limits without changing model semantics."""
    limits = dict(settings.get("resource_limits", {}))
    limits.update(task_spec.get("resource_limits", {}))
    return limits


_RUNTIME_RESOURCE_GUARD_SOURCE = '''"""Process-local DeepBridge CPU guard."""
import multiprocessing
import os

_THREAD_LIMIT = 1
for _name in (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS",
):
    os.environ[_name] = str(_THREAD_LIMIT)
os.environ["DEEPBRIDGE_RUNTIME_RESOURCE_GUARD"] = "sitecustomize-v1"
os.cpu_count = lambda: _THREAD_LIMIT
multiprocessing.cpu_count = lambda: _THREAD_LIMIT
try:
    import torch
    torch.set_num_threads(_THREAD_LIMIT)
    try:
        torch.set_num_interop_threads(_THREAD_LIMIT)
    except RuntimeError:
        pass
except Exception:
    pass
'''


def _prepare_totalsegmentator_runtime_guard(stage: Path) -> Path:
    guard_dir = stage / "runtime_resource_guard"
    guard_dir.mkdir(parents=True, exist_ok=True)
    (guard_dir / "sitecustomize.py").write_text(_RUNTIME_RESOURCE_GUARD_SOURCE, encoding="utf-8")
    return guard_dir


class _WindowsCpuRateJob:
    """Apply a hard CPU-rate cap to a process and its Windows job descendants."""

    _CPU_RATE_CONTROL_INFORMATION = 15
    _ENABLE = 0x1
    _HARD_CAP = 0x4

    class _Info(ctypes.Structure):
        _fields_ = [
            ("ControlFlags", wintypes.DWORD),
            ("CpuRate", wintypes.DWORD),
        ]

    def __init__(self, percent: int) -> None:
        if os.name != "nt":
            raise RuntimeError("Windows Job Object CPU cap is required on this host")
        if not 1 <= int(percent) <= 100:
            raise ValueError("cpu_rate_percent must be between 1 and 100")
        self.percent = int(percent)
        self.handle = None
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._close = kernel32.CloseHandle
        self._create = kernel32.CreateJobObjectW
        self._set_information = kernel32.SetInformationJobObject
        self._assign = kernel32.AssignProcessToJobObject
        self._terminate = kernel32.TerminateJobObject
        self.handle = self._create(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = self._Info(
            ControlFlags=self._ENABLE | self._HARD_CAP,
            CpuRate=self.percent * 100,
        )
        if not self._set_information(
            self.handle,
            self._CPU_RATE_CONTROL_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        ):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def assign(self, process: subprocess.Popen[str]) -> None:
        process_handle = getattr(process, "_handle", None)
        if not process_handle:
            raise RuntimeError("cannot access the TotalSegmentator process handle")
        if not self._assign(self.handle, process_handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        if self.handle:
            self._terminate(self.handle, 1)

    def close(self) -> None:
        if self.handle:
            self._close(self.handle)
            self.handle = None


def _run_totalsegmentator_process(
    command: list[str],
    resource_limits: dict[str, Any],
    timeout: int,
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    """Run one label task with a process-tree CPU cap when configured."""
    raw_rate = resource_limits.get("cpu_rate_percent")
    cpu_rate = int(raw_rate) if raw_rate not in (None, "") else None
    job = _WindowsCpuRateJob(cpu_rate) if cpu_rate is not None else None
    process: subprocess.Popen[str] | None = None
    environment = _totalsegmentator_environment(resource_limits)
    try:
        process = subprocess.Popen(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            creationflags=_totalsegmentator_creation_flags(resource_limits),
        )
        if job is not None:
            try:
                job.assign(process)
            except Exception:
                process.kill()
                process.communicate()
                raise
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            if job is not None:
                job.terminate()
            else:
                process.kill()
            process.communicate()
            raise
        evidence = {
            "status": "applied" if job is not None else "not_requested",
            "control": "windows_job_object_hard_cap" if job is not None else None,
            "cpu_rate_percent": cpu_rate,
        }
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr), evidence
    finally:
        if job is not None:
            job.close()


def _totalsegmentator_environment(limits: dict[str, Any]) -> dict[str, str]:
    environment = os.environ.copy()
    for name, value in dict(limits.get("environment", {})).items():
        environment[str(name)] = str(value)
    runtime_path = str(limits.get("runtime_python_path", "")).strip()
    if runtime_path:
        runtime_dir = Path(runtime_path)
        if not runtime_dir.is_absolute():
            runtime_dir = Path(__file__).resolve().parents[1] / runtime_dir
        existing_python_path = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = os.pathsep.join(
            part for part in (str(runtime_dir), existing_python_path) if part
        )
        environment["DEEPBRIDGE_RUNTIME_RESOURCE_GUARD"] = "sitecustomize-v1"
    return environment


def _totalsegmentator_creation_flags(limits: dict[str, Any]) -> int:
    """Start model workers below normal priority on Windows when requested."""
    if os.name != "nt":
        return 0
    priority = str(limits.get("process_priority", "")).strip().lower()
    if priority == "below_normal":
        return int(getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    return 0


def _run_label_contract(
    output: Path,
    volume: np.ndarray,
    volume_index: Any,
    fingerprint: str,
    settings: dict[str, Any],
    *,
    series_uid: str | None = None,
    records: list[Any] | None = None,
) -> dict[str, Any]:
    """Run configured label tasks and fail closed when any geometry label is absent."""
    stage = output / "08_totalsegmentator"
    input_path = stage / "input" / "volume_fullres.nii.gz"
    manifest_path = stage / "run_manifest.json"
    source_map = {
        str(name): str(relative)
        for name, relative in settings.get("required_label_sources", {}).items()
    }
    task_outputs: dict[str, str] = {}
    for task_spec in settings.get("label_tasks", []):
        raw_labels = task_spec.get("labels", [])
        task_labels = raw_labels.split() if isinstance(raw_labels, str) else [str(label) for label in raw_labels]
        output_subdir = str(task_spec["output_subdir"])
        for label in task_labels:
            task_outputs[str(output / "08_totalsegmentator" / "output" / output_subdir / f"{label}.nii.gz")] = str(label)
    expected = [output / relative for relative in source_map.values()]
    previous = None
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
    cache_settings = _segmentation_cache_settings(settings)
    previous_settings = previous.get("settings") if isinstance(previous, dict) else None
    previous_cache_settings = previous.get("cache_settings") if isinstance(previous, dict) else None
    if not isinstance(previous_cache_settings, dict):
        previous_cache_settings = _segmentation_cache_settings(
            previous_settings if isinstance(previous_settings, dict) else {}
        )
    input_matches = bool(previous and previous.get("input_fingerprint") == fingerprint)
    if (
        not input_matches
        and previous
        and series_uid
        and records is not None
        and isinstance(previous_settings, dict)
    ):
        # Compatibility path for schema v2 manifests written before runtime
        # limits were excluded from the semantic cache key.
        input_matches = previous.get("input_fingerprint") == _raw_input_fingerprint(
            series_uid, records, previous_settings
        )
    if (
        previous
        and previous.get("schema_version") == 2
        and input_matches
        and previous_cache_settings == cache_settings
        and all(path.exists() for path in expected)
    ):
        return {
            **previous,
            "cache_settings": cache_settings,
            "cache_status": "reused",
            "cache_reuse_reason": "same_input_and_segmentation_semantics",
        }

    missing_producers = [
        name for name, relative in source_map.items()
        if not (output / relative).exists()
        and str(output / relative) not in task_outputs
    ]
    if missing_producers:
        raise RuntimeError(
            "LABEL_GEOMETRY_PRODUCER_MISSING: required label sources have no configured "
            f"producer: {missing_producers}"
        )

    executable = shutil.which(str(settings.get("executable", "TotalSegmentator")))
    if not executable:
        raise RuntimeError("TotalSegmentator executable is not available on PATH")
    _write_totalsegmentator_input(volume, volume_index, input_path)
    runtime_guard_dir = _prepare_totalsegmentator_runtime_guard(stage)
    runtime_guard_rel = str(runtime_guard_dir.relative_to(output)).replace("\\", "/")
    task_reports: list[dict[str, Any]] = []
    for task_spec in settings.get("label_tasks", []):
        task_name = str(task_spec["task"])
        raw_labels = task_spec.get("labels", [])
        task_labels = raw_labels.split() if isinstance(raw_labels, str) else [str(label) for label in raw_labels]
        output_subdir = stage / "output" / str(task_spec["output_subdir"])
        output_subdir.mkdir(parents=True, exist_ok=True)
        report_path = stage / f"{task_spec['output_subdir']}_report.json"
        command = [
            executable,
            "-i", str(input_path),
            "-o", str(output_subdir),
            "-ta", task_name,
            "-d", str(settings.get("device", "cpu")),
            "-q",
        ]
        if task_name in {"total", "total_mr"}:
            command.extend(["-rs", *task_labels])
        if bool(task_spec.get("fast", False)):
            command.append("--fast")
        if bool(task_spec.get("robust_crop", False)):
            command.append("--robust_crop")
        if bool(task_spec.get("higher_order_resampling", False)):
            command.append("--higher_order_resampling")
        if bool(task_spec.get("force_split", False)):
            command.append("--force_split")
        resource_limits = _totalsegmentator_resource_limits(settings, task_spec)
        resource_limits["runtime_python_path"] = str(runtime_guard_dir)
        for option, key in (("-nr", "nr_thr_resamp"), ("-ns", "nr_thr_saving")):
            value = resource_limits.get(key)
            if value is not None:
                command.extend([option, str(int(value))])
        command.extend(["-rp", str(report_path)])
        completed, process_guard = _run_totalsegmentator_process(
            command,
            resource_limits,
            timeout=int(settings.get("timeout_seconds", 3600)),
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"TotalSegmentator label task failed ({task_name}): "
                f"{(completed.stderr or completed.stdout).strip()}"
            )
        task_reports.append({
            "task": task_name,
            "output_subdir": str(task_spec["output_subdir"]),
            "labels": task_labels,
            "report": str(report_path.relative_to(output)).replace("\\", "/") if report_path.exists() else None,
            "resource_guard": {
                "nr_thr_resamp": resource_limits.get("nr_thr_resamp"),
                "nr_thr_saving": resource_limits.get("nr_thr_saving"),
                "process_priority": resource_limits.get("process_priority"),
                "runtime_python_path": runtime_guard_rel,
                "runtime_marker": "sitecustomize-v1",
                "cpu_rate_percent": process_guard.get("cpu_rate_percent"),
                "cpu_control": process_guard.get("control"),
                "cpu_control_status": process_guard.get("status"),
            },
        })
    missing = [str(path.relative_to(output)).replace("\\", "/") for path in expected if not path.exists()]
    if missing:
        raise RuntimeError(
            "LABEL_GEOMETRY_REQUIRED: configured label contract is incomplete; "
            f"missing {missing}"
        )
    manifest = {
        "schema_version": 2,
        "status": "PASS",
        "input_fingerprint": fingerprint,
        "settings": settings,
        "cache_settings": cache_settings,
        "cache_policy": "runtime_resource_limits_do_not_invalidate_segmentation_cache",
        "tasks": task_reports,
        "required_label_sources": source_map,
        "labels": [str(path.relative_to(output)).replace("\\", "/") for path in expected],
        "resource_guard": {
            "mode": "single_case_serial_runtime_cap",
            "process_priority": settings.get("resource_limits", {}).get("process_priority"),
            "runtime_python_path": runtime_guard_rel,
            "thread_environment": settings.get("resource_limits", {}).get("environment", {}),
            "runtime_marker": "sitecustomize-v1",
            "cpu_rate_percent": settings.get("resource_limits", {}).get("cpu_rate_percent"),
            "cpu_control": "windows_job_object_hard_cap",
        },
        "cache_status": "generated",
    }
    _write_json(manifest_path, manifest)
    return manifest


def _run_totalsegmentator(
    output: Path,
    volume: np.ndarray,
    volume_index: Any,
    fingerprint: str,
    config: dict[str, Any],
    *,
    series_uid: str | None = None,
    records: list[Any] | None = None,
) -> dict[str, Any]:
    stage = output / "08_totalsegmentator"
    input_path = stage / "input" / "volume_fullres.nii.gz"
    label_dir = stage / "output" / "full_total"
    manifest_path = stage / "run_manifest.json"
    labels = ["aorta", "brachiocephalic_trunk", "common_carotid_artery_left", "common_carotid_artery_right"]
    settings = config.get("totalsegmentator", {})
    if settings.get("label_tasks") and settings.get("required_label_sources"):
        return _run_label_contract(
            output,
            volume,
            volume_index,
            fingerprint,
            settings,
            series_uid=series_uid,
            records=records,
        )
    expected = [label_dir / f"{name}.nii.gz" for name in labels]
    if manifest_path.exists() and all(path.exists() for path in expected):
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        if previous.get("input_fingerprint") == fingerprint:
            return {**previous, "cache_status": "reused"}

    executable = shutil.which(str(settings.get("executable", "TotalSegmentator")))
    if not executable:
        raise RuntimeError("TotalSegmentator executable is not available on PATH")
    _write_totalsegmentator_input(volume, volume_index, input_path)
    label_dir.mkdir(parents=True, exist_ok=True)
    command = [
        executable,
        "-i", str(input_path),
        "-o", str(label_dir),
        "-ta", str(settings.get("task", "total")),
        "-rs", *labels,
        "-d", str(settings.get("device", "cpu")),
        "-q",
    ]
    if bool(settings.get("fast", True)):
        command.append("--fast")
    if bool(settings.get("robust_crop", False)):
        command.append("--robust_crop")
    if bool(settings.get("higher_order_resampling", False)):
        command.append("--higher_order_resampling")
    if bool(settings.get("force_split", False)):
        command.append("--force_split")
    report_path = stage / "totalsegmentator_report.json"
    command.extend(["-rp", str(report_path)])
    completed = subprocess.run(command, text=True, capture_output=True, timeout=int(settings.get("timeout_seconds", 3600)))
    if completed.returncode != 0:
        raise RuntimeError(f"TotalSegmentator failed: {(completed.stderr or completed.stdout).strip()}")
    missing = [str(path) for path in expected if not path.exists()]
    if missing:
        raise RuntimeError(f"TotalSegmentator did not produce required labels: {missing}")
    manifest = {
        "version": 1,
        "status": "PASS",
        "input_fingerprint": fingerprint,
        "settings": settings,
        "labels": [str(path.relative_to(output)).replace("\\", "/") for path in expected],
        "report": str(report_path.relative_to(output)).replace("\\", "/") if report_path.exists() else None,
        "cache_status": "generated",
    }
    _write_json(manifest_path, manifest)
    return manifest


def _decorate_centerline(centerline: Any, records: list[Any]) -> None:
    for point in centerline.points:
        index = int(point["voxel_zyx"][0])
        if 0 <= index < len(records):
            point["source_sop_uid"] = records[index].sop_instance_uid
            point["source_file"] = records[index].path
            point["series_uid"] = records[index].series_uid
        else:
            point["source_sop_uid"] = None
            point["source_file"] = None
            point["series_uid"] = None


def _decorate_profile(profile: Any, records: list[Any]) -> None:
    for row in profile.rows:
        index = int(row["source_series_index"])
        if 0 <= index < len(records):
            row["source_sop_uid"] = records[index].sop_instance_uid
            row["source_file"] = records[index].path
            row["series_uid"] = records[index].series_uid


def _track_dict(track: Any) -> dict[str, Any] | None:
    return asdict(track) if track is not None else None


def _build_full_cca_ica_tracks(
    four_vessel_payload: dict[str, Any],
    spacing_zyx_mm: tuple[float, float, float],
) -> list[CandidateTrack]:
    """Build measurement tracks from the serialized CCA and ICA target paths.

    The automatic locator is intentionally conservative and may stop at a
    lower CCA fragment. The four-vessel search already serializes the longer
    CCA->ICA candidate path, so measurement must use that path rather than
    silently reusing the shorter locator track.
    """

    output: list[CandidateTrack] = []
    for side in ("image_left", "image_right"):
        parts = [
            track
            for track in four_vessel_payload.get("tracks", [])
            if str(track.get("side")) == side
            and str(track.get("segment")) in {"CCA", "ICA"}
            and str(track.get("role")) == "target"
        ]
        parts.sort(key=lambda track: int(track.get("start_series_index", 0)))
        if not parts or {str(track.get("segment")) for track in parts} != {"CCA", "ICA"}:
            continue

        points: list[dict[str, Any]] = []
        for track in parts:
            segment = str(track.get("segment"))
            track_id = str(track.get("id"))
            for raw_point in track.get("points", []):
                point = {
                    **raw_point,
                    "score": float(
                        raw_point.get(
                            "score",
                            raw_point.get("candidate_score", raw_point.get("arterial_score", 0.0)),
                        )
                    ),
                    "branch_label": segment,
                    "track_id": track_id,
                    "mean_hu": float(raw_point.get("mean_hu", 0.0)),
                    "area_px": int(raw_point.get("area_px", 0)),
                    "bone_context_fraction": float(raw_point.get("bone_context_fraction", 0.0)),
                }
                # CCA and ICA both serialize the fork point. Keep one source
                # slice so the profile does not create a zero-length edge.
                if points and int(point["series_index"]) == int(points[-1]["series_index"]):
                    continue
                points.append(point)
        if len(points) < 2:
            continue
        span_mm = (int(points[-1]["series_index"]) - int(points[0]["series_index"])) * float(
            spacing_zyx_mm[0]
        )
        output.append(
            CandidateTrack(
                side=side,
                points=points,
                track_span_mm=float(span_mm),
                mean_score=float(np.mean([float(point["score"]) for point in points])),
                status="CANDIDATE_ONLY",
            )
        )
    return output


def _arterial_hu_candidate_mask(volume: np.ndarray, config: dict[str, Any]) -> np.ndarray:
    """Create a transparent CT-HU candidate mask for full-path sampling.

    This is not a lumen segmentation and must remain candidate-only. It is
    used because the conservative locator mask can terminate before the
    serialized ICA path, while the full CT still contains the contrast signal.
    """

    low_hu = float(config.get("low_hu", 250.0))
    high_hu = float(config.get("high_hu", 1200.0))
    return (volume >= low_hu) & (volume <= high_hu)


def _final_payload(final: Any) -> dict[str, Any]:
    payload = asdict(final)
    candidate_minimum = payload.pop("minimum_lumen_diameter_mm", None)
    candidate_location = payload.pop("minimum_location", None)
    payload["candidate_minimum_diameter_mm"] = candidate_minimum
    payload["candidate_minimum_location"] = candidate_location
    if payload["status"] != "PASS":
        payload["minimum_lumen_diameter_mm"] = None
        payload["minimum_location"] = None
    return payload


def _stage_dirs(output: Path) -> dict[str, Path]:
    names = ("00_source", "01_volume", "02_candidates", "03_graph", "04_measurement", "05_review", "06_final")
    directories = {name: output / name for name in names}
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)
    return directories


def _stop_at_resolution(output: Path, resolution: dict[str, Any]) -> dict[str, Any]:
    _write_json(output / "00_source" / "series_resolution.json", resolution)
    result = {
        "version": VERSION,
        "status": NOT_EVALUABLE,
        "release_level": "L0_source_ready",
        "candidate_status": NOT_EVALUABLE,
        "anatomy_status": NOT_EVALUABLE,
        "formal_status": NOT_EVALUABLE,
        "source": {"series_resolution_status": resolution.get("status")},
        "stages": [
            {"stage": "M0_source_binding", "status": resolution.get("status", NOT_EVALUABLE), "output": "00_source/series_resolution.json"},
            {"stage": "M1_full_3d_reconstruction", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M2_automatic_candidate_localization", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M3_candidate_graph", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M4_centerline_measurement", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M5_review_evidence", "status": NOT_EVALUABLE, "output": None},
            {"stage": "M6_formal_evidence_gate", "status": NOT_EVALUABLE, "output": None},
        ],
        "required_gates_missing": ["unique_target_series"],
        "warnings": ["Series resolution did not produce one unique eligible series; processing stopped before 3D reconstruction."],
    }
    _write_json(output / "result.json", result)
    return result


def run(args: argparse.Namespace, config: dict[str, Any]) -> dict[str, Any]:
    output = Path(args.output_dir).resolve()
    stage_dirs = _stage_dirs(output)
    scan_dir = _resolve_scan_dir(args)
    observation_request = getattr(args, "observation_request", None)
    if observation_request:
        _write_observation_request(Path(observation_request), args, output)
    resolution = resolve(scan_dir, minimum_slices=int(args.minimum_slices), minimum_score_margin=float(args.minimum_score_margin))
    if resolution["status"] != "PASS" or not resolution.get("selected"):
        return _stop_at_resolution(output, resolution)

    selected = resolution["selected"]
    series_uid = str(selected["series_uid"])
    records, counters = read_exact_series(scan_dir, series_uid)
    source = {
        "case_id": args.case_id,
        "patient_id": records[0].patient_id,
        "series_uid": series_uid,
        "series_description": records[0].series_description,
        "ordered_series_slice_count": len(records),
        "selected_sop_uids": [record.sop_instance_uid for record in records],
        "seed_file": None,
        "manual_carotid_coordinate": None,
        "legacy_curve_csv": None,
        "localization_input": "complete_reconstructed_3d_series",
        "localization_method": "automatic_3d_bilateral_candidate_search",
        "dicom_files_seen": counters.get("dicom_files_seen", 0),
        "series_resolution_status": resolution["status"],
    }
    manifest = {
        "version": VERSION,
        "status": "PASS",
        "source": source,
        "series_resolution": resolution,
        "read_counters": counters,
        "records": [
            {
                "series_index": index,
                "sop_instance_uid": record.sop_instance_uid,
                "file": record.path,
                "position_mm": record.position_mm,
                "rows": record.rows,
                "columns": record.columns,
            }
            for index, record in enumerate(records)
        ],
    }
    _write_json(stage_dirs["00_source"] / "series_manifest.json", manifest)
    _write_json(stage_dirs["00_source"] / "series_resolution.json", resolution)

    volume, volume_index = reconstruct_volume(records, int(config["xy_stride"]))
    _write_json(stage_dirs["01_volume"] / "volume_index.json", volume_index_dict(volume_index))
    np.savez_compressed(stage_dirs["01_volume"] / "volume.npz", volume=volume)
    fullres_volume, fullres_index = _write_fullres_volume(output, records, counters, series_uid)

    localization_config = {**config, "candidate_pixel_spacing_mm": float(volume_index.spacing_zyx_mm[1])}
    localization = locate_bilateral_candidates(volume, volume_index.spacing_zyx_mm, localization_config)
    automatic_tracks = [track for track in (localization.left, localization.right) if track is not None]
    candidate_track_sets = {
        "image_left": [track for track in [localization.left, *localization.alternatives.get("image_left", [])] if track is not None],
        "image_right": [track for track in [localization.right, *localization.alternatives.get("image_right", [])] if track is not None],
    }
    cleaned = clean_lumen_candidate(localization.mask, volume_index.spacing_zyx_mm, config)
    np.savez_compressed(stage_dirs["02_candidates"] / "candidate_mask.npz", mask=cleaned.mask)
    centerline = extract_track_centerline(automatic_tracks, volume_index.spacing_zyx_mm, volume.shape)
    _decorate_centerline(centerline, records)
    hypotheses_payload = {
        "version": VERSION,
        "status": localization.status,
        "source": source,
        "hypotheses": [
            {
                "hypothesis_id": f"{side}_{'primary' if index == 0 else f'alternative_{index}'}",
                "side": side,
                "track_role": "primary" if index == 0 else "alternative",
                "track": _track_dict(track),
                "status": "CANDIDATE_ONLY",
                "anatomical_label": "UNVERIFIED",
            }
            for side, tracks in candidate_track_sets.items()
            for index, track in enumerate(tracks)
        ],
        "gates": localization.gates,
        "rejected_confounds": localization.rejected_confounds,
        "mask_voxels": int(cleaned.mask.sum()),
    }
    _write_json(stage_dirs["02_candidates"] / "candidate_hypotheses.json", hypotheses_payload)
    _write_json(
        stage_dirs["02_candidates"] / "candidate_mask.json",
        {
            "version": VERSION,
            "status": cleaned.status,
            "component_count": cleaned.component_count,
            "mask_voxels": int(cleaned.mask.sum()),
            "rejected_components": cleaned.rejected_components,
            "source": source,
        },
    )

    graph = build_candidate_graph(
        centerline,
        candidate_track_sets,
        slice_spacing_mm=float(volume_index.spacing_zyx_mm[0]),
        minimum_branch_overlap_mm=float(config.get("minimum_branch_track_span_mm", 20.0)),
    )
    _write_json(stage_dirs["03_graph"] / "candidate_tree.json", candidate_graph_dict(graph))
    four_vessel = run_four_vessel_search(output, config)
    measurement_tracks = _build_full_cca_ica_tracks(
        four_vessel,
        tuple(float(value) for value in volume_index.spacing_zyx_mm),
    )
    measurement_centerline_tracks = measurement_tracks or automatic_tracks
    measurement_centerline = extract_track_centerline(
        measurement_centerline_tracks,
        volume_index.spacing_zyx_mm,
        volume.shape,
    )
    _decorate_centerline(measurement_centerline, records)
    _write_csv(stage_dirs["04_measurement"] / "centerline_points.csv", centerline.points)
    _write_csv(stage_dirs["04_measurement"] / "measurement_centerline_points.csv", measurement_centerline.points)
    _write_json(
        stage_dirs["04_measurement"] / "centerline_graph.json",
        {
            "version": VERSION,
            "status": centerline.status,
            "component_count": centerline.component_count,
            "point_count": len(centerline.points),
            "edge_count": len(centerline.edges),
            "edges": centerline.edges,
            "source": source,
        },
    )
    _write_json(
        stage_dirs["04_measurement"] / "measurement_centerline_graph.json",
        {
            "version": VERSION,
            "status": measurement_centerline.status,
            "component_count": measurement_centerline.component_count,
            "point_count": len(measurement_centerline.points),
            "edge_count": len(measurement_centerline.edges),
            "track_source": "four_vessel_target_cca_ica" if measurement_tracks else "automatic_locator_fallback",
            "source": source,
        },
    )
    measurement_mask = _arterial_hu_candidate_mask(volume, config)
    np.savez_compressed(stage_dirs["04_measurement"] / "arterial_hu_candidate_mask.npz", mask=measurement_mask)
    profile = sample_orthogonal_profiles(
        measurement_mask,
        measurement_centerline,
        volume_index.spacing_zyx_mm,
        config,
    )
    _decorate_profile(profile, records)
    for row in profile.rows:
        row["profile_mask_source"] = "reconstructed_ct_hu_threshold"
        row["profile_mask_hu_range"] = f"{float(config.get('low_hu', 250.0)):.1f}:{float(config.get('high_hu', 1200.0)):.1f}"
    diameter_profile_path = stage_dirs["04_measurement"] / "diameter_profile.csv"
    branch_labeled_profile_path = stage_dirs["04_measurement"] / "branch_labeled_diameter_profile.csv"
    branch_binding_audit_path = stage_dirs["04_measurement"] / "branch_labeled_diameter_profile.audit.json"
    _write_csv(diameter_profile_path, profile.rows)
    branch_binding_audit = write_bound_profile(
        diameter_profile_path,
        branch_labeled_profile_path,
        branch_binding_audit_path,
    )
    candidate_profile_path = (
        branch_labeled_profile_path
        if branch_binding_audit["status"] == "PASS_CANDIDATE_BRANCH_BOUND"
        else diameter_profile_path
    )
    _write_json(
        stage_dirs["04_measurement"] / "profile_summary.json",
        {
            "version": VERSION,
            "status": profile.status,
            "gates": profile.gates,
            "warnings": profile.warnings,
            "source": source,
            "centerline_source": "four_vessel_target_cca_ica" if measurement_tracks else "automatic_locator_fallback",
            "mask_source": "reconstructed_ct_hu_threshold",
            "mask_hu_range": [float(config.get("low_hu", 250.0)), float(config.get("high_hu", 1200.0))],
            "branch_binding": branch_binding_audit,
        },
    )
    candidate_measurement_path = stage_dirs["05_review"] / "candidate_stenosis_measurement.json"
    evaluate_stenosis_candidate(
        candidate_profile_path,
        candidate_measurement_path,
        stage_dirs["03_graph"] / "four_vessel_candidates_v3.json",
    )

    overview_path = stage_dirs["05_review"] / "candidate_geometry_overview.png"
    axial_coverage_path = stage_dirs["05_review"] / "axial_coverage.png"
    review_images = render(output, overview_path, axial_coverage_path)
    review_manifest = {
        "version": VERSION,
        "status": "PASS" if all(Path(path).exists() for path in review_images.values()) else NOT_EVALUABLE,
        "images": review_images,
        "source": source,
        "review_scope": "candidate_geometry_only",
    }
    _write_json(stage_dirs["05_review"] / "review_manifest.json", review_manifest)

    tree_config = {**config, "slice_spacing_mm": float(volume_index.spacing_zyx_mm[0])}
    final = calculate_formal_stenosis(profile, graph, tree_config)
    final_payload = _final_payload(final)
    _write_json(stage_dirs["06_final"] / "final_measurement.json", final_payload)

    segmentation_settings = config.get("totalsegmentator", {})
    segmentation_fingerprint = _input_fingerprint(series_uid, records, segmentation_settings)
    segmentation_manifest = _run_totalsegmentator(
        output,
        fullres_volume,
        fullres_index,
        segmentation_fingerprint,
        config,
        series_uid=series_uid,
        records=records,
    )

    release_level = "L1.5_candidate_tree_review" if graph.status == "PASS" and review_manifest["status"] == "PASS" else "L1_candidate_geometry"
    stages = [
        {"stage": "M0_source_binding", "status": "PASS", "output": "00_source/series_manifest.json"},
        {"stage": "M1_full_3d_reconstruction", "status": "PASS", "output": "01_volume_highres/volume_fullres_index.json"},
        {"stage": "M2_automatic_candidate_localization", "status": "PASS" if automatic_tracks else NOT_EVALUABLE, "output": "02_candidates/candidate_hypotheses.json"},
        {"stage": "M3_candidate_graph", "status": graph.status, "output": "03_graph/four_vessel_candidates_v3.json", "detail": four_vessel.get("status")},
        {"stage": "M4_centerline_measurement", "status": "PASS" if centerline.status == "PASS" and profile.status == "PASS" else NOT_EVALUABLE, "output": "04_measurement/branch_labeled_diameter_profile.csv"},
        {"stage": "M5_review_evidence", "status": segmentation_manifest["status"], "output": "08_totalsegmentator/run_manifest.json"},
        {"stage": "M6_formal_evidence_gate", "status": final.status, "output": "06_final/final_measurement.json"},
    ]
    result = {
        "version": VERSION,
        "status": final.status,
        "release_level": release_level,
        "candidate_status": localization.status,
        "anatomy_status": graph.anatomy_gate_status,
        "formal_status": final.status,
        "source": source,
        "stages": stages,
        "required_gates_missing": final.required_gates_missing,
        "artifacts": {
            "series_manifest": "00_source/series_manifest.json",
            "series_resolution": "00_source/series_resolution.json",
            "volume_index": "01_volume/volume_index.json",
            "volume": "01_volume/volume.npz",
            "fullres_volume_index": "01_volume_highres/volume_fullres_index.json",
            "fullres_volume": "01_volume_highres/volume_fullres.npz",
            "candidate_hypotheses": "02_candidates/candidate_hypotheses.json",
            "candidate_mask": "02_candidates/candidate_mask.npz",
            "candidate_graph": "03_graph/candidate_tree.json",
            "four_vessel_candidates": "03_graph/four_vessel_candidates_v3.json",
            "centerline": "04_measurement/centerline_points.csv",
            "measurement_centerline": "04_measurement/measurement_centerline_points.csv",
            "measurement_centerline_graph": "04_measurement/measurement_centerline_graph.json",
            "measurement_profile_mask": "04_measurement/arterial_hu_candidate_mask.npz",
            "diameter_profile": "04_measurement/diameter_profile.csv",
            "branch_labeled_diameter_profile": "04_measurement/branch_labeled_diameter_profile.csv",
            "branch_labeled_diameter_profile_audit": "04_measurement/branch_labeled_diameter_profile.audit.json",
            "review_manifest": "05_review/review_manifest.json",
            "candidate_stenosis_measurement": "05_review/candidate_stenosis_measurement.json",
            "candidate_viewer": "05_review/candidate_3d_viewer_v3.html",
            "viewer_manifest": "05_review/three_route_comparison_manifest.json",
            "label_identity_audit": "03_graph/label_identity_audit_v1.json",
            "totalsegmentator_manifest": "08_totalsegmentator/run_manifest.json",
            "final_measurement": "06_final/final_measurement.json",
        },
        "warnings": final.warnings + graph.warnings + profile.warnings,
    }
    _write_json(output / "result.json", result)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--scan-dir")
    parser.add_argument("--scan-root")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--observation-request", type=Path, default=None)
    parser.add_argument("--minimum-slices", type=int, default=100)
    parser.add_argument("--minimum-score-margin", type=float, default=5.0)
    parser.add_argument(
        "--config",
        default=str(RULER_ROOT / "carotid-stenosis" / "config" / "target-mvp-v4.json"),
    )
    return parser


def main() -> None:
    if require_harness_formal_entry is not None:
        require_harness_formal_entry(__file__, "algorithm")
    elif os.environ.get("DATAFLOW_EXECUTION_MODE") != "temporary":
        raise RuntimeError("FORMAL_EXECUTION_REQUIRES_HARNESS")
    args = build_parser().parse_args()
    payload = json.loads(Path(args.config).read_text(encoding="utf-8"))
    config = {
        **payload.get("defaults", payload),
        "totalsegmentator": payload.get("totalsegmentator", {}),
    }
    result = run(args, config)
    print(json.dumps({"status": result["status"], "release_level": result["release_level"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
