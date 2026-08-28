"""Build a label-free bone-suppressed surface from the raw CTA candidate."""

import os
from pathlib import Path

import vtk


case_root = Path(os.environ["DEEPBRIDGE_CASE_ROOT"])
root = case_root / "09_lumen_export" / "slicer_native_label_free"
source = root / "cta_largest_hu_component_preview.nrrd"
reader = vtk.vtkNrrdReader()
reader.SetFileName(str(source))
reader.Update()
if reader.GetOutput().GetScalarRange()[1] <= 0:
    raise RuntimeError("Empty bone-suppressed CTA candidate")
surface = vtk.vtkFlyingEdges3D()
surface.SetInputConnection(reader.GetOutputPort())
surface.SetValue(0, 0.5)
surface.Update()
clean = vtk.vtkCleanPolyData()
clean.SetInputConnection(surface.GetOutputPort())
clean.Update()
writer = vtk.vtkXMLPolyDataWriter()
writer.SetFileName(str(root / "cta_bone_suppressed_surface.vtp"))
writer.SetInputConnection(clean.GetOutputPort())
writer.Write()
print("LABEL_FREE_BONE_SUPPRESSED_SURFACE_OK", clean.GetOutput().GetNumberOfPoints())
