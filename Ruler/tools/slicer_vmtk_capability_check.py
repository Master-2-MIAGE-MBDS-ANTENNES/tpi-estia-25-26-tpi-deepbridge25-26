"""Check the usable SlicerVMTK Python modules without touching case data."""

import json
import os
from pathlib import Path

import slicer


names = [
    "vtkvmtkCommonPython",
    "vtkvmtkSegmentationPython",
    "vtkvmtkComputationalGeometryPython",
    "vtkSlicerCrossSectionAnalysisModuleLogicPython",
    "vtkSlicerStenosisMeasurement3DModuleLogicPython",
]
result = {"slicer_version": slicer.app.applicationVersion, "modules": {}}
for name in names:
    try:
        __import__(name)
        result["modules"][name] = "imported"
    except Exception as exc:
        result["modules"][name] = f"failed: {exc}"
output = Path(os.environ["SLICER_VMTK_CAPABILITY_STATUS"])
output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False))
slicer.util.exit()
