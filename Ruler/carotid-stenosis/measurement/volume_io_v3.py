"""Strict DICOM series binding and patient-space volume reconstruction."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from carotid_geometry_prototype import SliceRecord, read_hu, read_series_records


VERSION = "volume_io_v3"


@dataclass(frozen=True)
class Geometry:
    origin_patient_mm: np.ndarray
    row_direction: np.ndarray
    column_direction: np.ndarray
    normal_direction: np.ndarray
    pixel_spacing_row_mm: float
    pixel_spacing_col_mm: float


@dataclass(frozen=True)
class VolumeIndex:
    volume_shape_zyx: tuple[int, int, int]
    spacing_zyx_mm: tuple[float, float, float]
    xy_stride: int
    source_matrix_yx: tuple[int, int]
    positions_mm: tuple[float, ...]
    geometry: Geometry
    source_slice_count: int


def _geometry_from_record(record: SliceRecord) -> Geometry:
    import pydicom

    ds = pydicom.dcmread(
        record.path,
        stop_before_pixels=True,
        specific_tags=["ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing"],
    )
    position = np.asarray([float(value) for value in getattr(ds, "ImagePositionPatient")], dtype=np.float64)
    orientation = np.asarray([float(value) for value in getattr(ds, "ImageOrientationPatient")], dtype=np.float64)
    spacing = np.asarray([float(value) for value in getattr(ds, "PixelSpacing")], dtype=np.float64)
    row_direction = orientation[:3]
    column_direction = orientation[3:6]
    normal_direction = np.cross(row_direction, column_direction)
    normal_norm = float(np.linalg.norm(normal_direction))
    if position.shape != (3,) or orientation.shape != (6,) or spacing.shape != (2,) or normal_norm == 0:
        raise ValueError("DICOM geometry is incomplete or invalid")
    return Geometry(
        origin_patient_mm=position,
        row_direction=row_direction,
        column_direction=column_direction,
        normal_direction=normal_direction / normal_norm,
        pixel_spacing_row_mm=float(spacing[0]),
        pixel_spacing_col_mm=float(spacing[1]),
    )


def read_exact_series(cab_dir: Path, series_uid: str) -> tuple[list[SliceRecord], dict[str, int]]:
    """Read one complete series and reject ambiguous source metadata."""

    records, counters = read_series_records(cab_dir, series_uid)
    if counters.get("duplicate_sop", 0):
        raise ValueError("duplicate SOPInstanceUID values were found in the requested series")
    if any(not record.sop_instance_uid for record in records):
        raise ValueError("every target slice must have SOPInstanceUID")
    if any(record.position_mm is None for record in records):
        raise ValueError("every target slice must have ImagePositionPatient-derived position")
    if any(record.rows is None or record.columns is None for record in records):
        raise ValueError("every target slice must have Rows and Columns")
    positions = np.asarray([float(record.position_mm) for record in records], dtype=np.float64)
    if len(positions) < 2 or np.any(np.diff(positions) <= 0):
        raise ValueError("target slices must be strictly ordered by patient-space position")
    matrix = {(record.rows, record.columns) for record in records}
    if len(matrix) != 1:
        raise ValueError("target series contains inconsistent image matrices")
    return records, counters


def reconstruct_volume(records: list[SliceRecord], xy_stride: int) -> tuple[np.ndarray, VolumeIndex]:
    """Read every target slice; never replace a failed pixel read with zeros."""

    if not records:
        raise ValueError("cannot reconstruct an empty series")
    if xy_stride <= 0:
        raise ValueError("xy_stride must be positive")
    first = read_hu(Path(records[0].path))
    if first.ndim != 2:
        raise ValueError("target series contains non-2D pixel data")
    sample = first[::xy_stride, ::xy_stride]
    volume = np.empty((len(records), sample.shape[0], sample.shape[1]), dtype=np.int16)
    for index, record in enumerate(records):
        hu = read_hu(Path(record.path))
        if hu.shape != first.shape:
            raise ValueError(f"slice {index} matrix {hu.shape} differs from {first.shape}")
        volume[index] = np.clip(hu[::xy_stride, ::xy_stride], -1024, 2000).astype(np.int16)
    positions = tuple(float(record.position_mm) for record in records if record.position_mm is not None)
    if len(positions) != len(records):
        raise ValueError("every record needs a patient-space position")
    steps = np.diff(np.asarray(positions, dtype=np.float64))
    if np.any(steps <= 0):
        raise ValueError("slice positions are not strictly increasing")
    geometry = _geometry_from_record(records[0])
    z_spacing = float(np.median(steps))
    index = VolumeIndex(
        volume_shape_zyx=tuple(int(value) for value in volume.shape),
        spacing_zyx_mm=(z_spacing, geometry.pixel_spacing_row_mm * xy_stride, geometry.pixel_spacing_col_mm * xy_stride),
        xy_stride=xy_stride,
        source_matrix_yx=(int(first.shape[0]), int(first.shape[1])),
        positions_mm=positions,
        geometry=geometry,
        source_slice_count=len(records),
    )
    return volume, index


def voxel_to_patient(
    index: int,
    y_px: float,
    x_px: float,
    positions: list[float] | tuple[float, ...],
    geometry: Geometry,
    xy_stride: int = 1,
) -> np.ndarray:
    """Map a sampled voxel to millimetres in the DICOM patient frame."""

    if not 0 <= index < len(positions):
        raise IndexError("slice index is outside the ordered series")
    z_delta = float(positions[index] - positions[0])
    return (
        geometry.origin_patient_mm
        + y_px * xy_stride * geometry.pixel_spacing_row_mm * geometry.column_direction
        + x_px * xy_stride * geometry.pixel_spacing_col_mm * geometry.row_direction
        + z_delta * geometry.normal_direction
    )


def patient_to_voxel(
    point: np.ndarray,
    records: list[SliceRecord],
    geometry: Geometry,
    xy_stride: int = 1,
) -> tuple[int, float, float]:
    """Map a patient-space point to nearest slice and sampled y/x coordinates."""

    if not records:
        raise ValueError("records cannot be empty")
    positions = np.asarray([float(record.position_mm) for record in records], dtype=np.float64)
    delta = np.asarray(point, dtype=np.float64) - geometry.origin_patient_mm
    target_position = positions[0] + float(np.dot(delta, geometry.normal_direction))
    index = int(np.argmin(np.abs(positions - target_position)))
    y_full = float(np.dot(delta, geometry.column_direction) / geometry.pixel_spacing_row_mm)
    x_full = float(np.dot(delta, geometry.row_direction) / geometry.pixel_spacing_col_mm)
    return index, y_full / xy_stride, x_full / xy_stride


def volume_index_dict(index: VolumeIndex) -> dict[str, Any]:
    """Serialize the non-array portion of a volume index."""

    return {
        "version": VERSION,
        "volume_shape_zyx": list(index.volume_shape_zyx),
        "spacing_zyx_mm": list(index.spacing_zyx_mm),
        "xy_stride": index.xy_stride,
        "source_matrix_yx": list(index.source_matrix_yx),
        "positions_mm": list(index.positions_mm),
        "patient_coordinate_origin_mm": index.geometry.origin_patient_mm.tolist(),
        "row_direction": index.geometry.row_direction.tolist(),
        "column_direction": index.geometry.column_direction.tolist(),
        "normal_direction": index.geometry.normal_direction.tolist(),
        "source_slice_count": index.source_slice_count,
    }
