"""Inspect or install SlicerVMTK from inside a 3D Slicer runtime."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import slicer


def main() -> None:
    output = Path(os.environ["SLICER_VMTK_STATUS"])
    model = slicer.app.extensionsManagerModel()
    methods = sorted(name for name in dir(model) if any(token in name.lower() for token in ("install", "download", "extension")))
    installed = bool(model.isExtensionInstalled("SlicerVMTK")) if hasattr(model, "isExtensionInstalled") else False
    payload = {
        "slicerVersion": slicer.app.applicationVersion,
        "installedBefore": installed,
        "methods": methods,
        "action": "inspect",
    }
    if os.environ.get("SLICER_VMTK_INSTALL") == "1" and not installed:
        installer = getattr(model, "downloadAndInstallExtensionByName", None)
        if installer is None:
            payload["action"] = "blocked"
            payload["reason"] = "downloadAndInstallExtensionByName unavailable"
        else:
            payload["action"] = "install_requested"
            request_result = installer("SlicerVMTK", True)
            payload["installRequestResult"] = str(request_result)
            deadline = time.monotonic() + 240.0
            while time.monotonic() < deadline and not model.isExtensionInstalled("SlicerVMTK"):
                slicer.app.processEvents()
                time.sleep(0.25)
    payload["installedAfterRequest"] = bool(model.isExtensionInstalled("SlicerVMTK")) if hasattr(model, "isExtensionInstalled") else False
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    slicer.util.exit()


main()
