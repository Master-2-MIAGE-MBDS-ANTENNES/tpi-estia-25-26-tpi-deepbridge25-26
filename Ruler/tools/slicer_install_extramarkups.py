"""Install the Slicer extension required by SlicerVMTK Shape markups."""

import json
import os
import time
from pathlib import Path

import slicer


out = Path(os.environ["SLICER_EXTRAMARKUPS_STATUS"])
model = slicer.app.extensionsManagerModel()
before = bool(model.isExtensionInstalled("ExtraMarkups"))
payload = {"slicer_version": slicer.app.applicationVersion, "installed_before": before}
if not before:
    installer = getattr(model, "downloadAndInstallExtensionByName", None)
    if installer is None:
        payload["status"] = "BLOCKED_NO_INSTALLER"
    else:
        payload["request"] = str(installer("ExtraMarkups", True))
        deadline = time.monotonic() + 300.0
        while time.monotonic() < deadline and not model.isExtensionInstalled("ExtraMarkups"):
            slicer.app.processEvents()
            time.sleep(0.5)
payload["installed_after"] = bool(model.isExtensionInstalled("ExtraMarkups"))
payload["status"] = "PASS" if payload["installed_after"] else "FAILED"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(payload, ensure_ascii=False))
slicer.util.exit()
