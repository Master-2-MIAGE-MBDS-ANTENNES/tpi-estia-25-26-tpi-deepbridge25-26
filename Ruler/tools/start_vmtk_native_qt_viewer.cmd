@echo off
set "REPO_ROOT=%~dp0..\.."
"%REPO_ROOT%\.venv-vmtk\Scripts\python.exe" "%~dp0vmtk_native_qt_viewer.py" %*
