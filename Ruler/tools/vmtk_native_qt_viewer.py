"""Native PySide6/VTK viewer for the full VMTK arterial candidate surface."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import vtk
from PySide6 import QtCore, QtGui, QtWidgets
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor


REPO_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS_ROOT = REPO_ROOT.parents[1] / "artifacts"
DEFAULT_RESULT_DIR = ARTIFACTS_ROOT / "target-mvp-v4" / "0350623919" / "07_mature_model" / "vmtk"

VIEW_PRESETS: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
    "review": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "review": ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0)),
    "left": ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "review": ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
    "review": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "review": ((1.25, 0.75, 1.55), (0.0, 1.0, 0.0)),
}


def read_polydata(path: Path) -> vtk.vtkPolyData:
    reader = vtk.vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    output = vtk.vtkPolyData()
    output.DeepCopy(reader.GetOutput())
    if output.GetNumberOfPoints() == 0:
        raise ValueError(f"VTP filehasreviewShowpoints: {path}")
    return output


def read_image(path: Path) -> vtk.vtkImageData:
    reader = vtk.vtkXMLImageDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    output = vtk.vtkImageData()
    output.DeepCopy(reader.GetOutput())
    if output.GetNumberOfPoints() == 0:
        raise ValueError(f"VTI filehasreviewShowvolume: {path}")
    return output


class VmtkNativeWindow(QtWidgets.QMainWindow):
    def __init__(self, surface_path: Path | None, centerline_path: Path | None, volume_path: Path | None) -> None:
        super().__init__()
        self.setWindowTitle("VMTK / VTK reviewArterial candidatereviewreview")
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)

        self.surface_path = surface_path
        self.centerline_path = centerline_path
        self.volume_path = volume_path
        self.surface_actor: vtk.vtkActor | None = None
        self.centerline_actor: vtk.vtkActor | None = None
        self.volume_actor: vtk.vtkVolume | None = None
        self.volume_loaded = False

        self.renderer = vtk.vtkRenderer()
        self.renderer.SetBackground(0.035, 0.06, 0.075)

        self.surface_check = QtWidgets.QCheckBox("VMTK candidatesurface")
        self.surface_check.setChecked(True)
        self.surface_check.stateChanged.connect(self.update_visibility)
        self.centerline_check = QtWidgets.QCheckBox("VMTK Centerlines")
        self.centerline_check.setChecked(True)
        self.centerline_check.stateChanged.connect(self.update_visibility)
        self.volume_check = QtWidgets.QCheckBox("Show CTA volumereference")
        self.volume_check.setChecked(False)
        self.volume_check.stateChanged.connect(self.toggle_volume)
        self.view_combo = QtWidgets.QComboBox()
        self.view_combo.addItems(list(VIEW_PRESETS))
        self.view_combo.setCurrentText("review")
        self.view_combo.currentTextChanged.connect(self.set_view)

        self.surface_info = QtWidgets.QLabel("surface:Not loaded")
        self.centerline_info = QtWidgets.QLabel("Centerlines:Not loaded")
        self.volume_info = QtWidgets.QLabel("CTA reference:Not loaded")
        for label in (self.surface_info, self.centerline_info, self.volume_info):
            label.setWordWrap(True)
            label.setStyleSheet("color: #5b6b72; font-size: 11px;")
        self._build_ui()
        self._load_defaults()

    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QHBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        sidebar = QtWidgets.QWidget()
        sidebar.setFixedWidth(300)
        sidebar_layout = QtWidgets.QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(2, 2, 2, 2)
        title = QtWidgets.QLabel("VMTK / VTK reviewreviewreview")
        title.setStyleSheet("font-size: 17px; font-weight: 700; color: #17212b;")
        subtitle = QtWidgets.QLabel("candidatesurface,review HTML")
        subtitle.setStyleSheet("color: #416b70; margin-bottom: 8px;")
        sidebar_layout.addWidget(title)
        sidebar_layout.addWidget(subtitle)

        geometry_box = QtWidgets.QGroupBox("reviewslices")
        geometry_layout = QtWidgets.QVBoxLayout(geometry_box)
        geometry_layout.addWidget(self.surface_check)
        geometry_layout.addWidget(self.surface_info)
        geometry_layout.addSpacing(6)
        geometry_layout.addWidget(self.centerline_check)
        geometry_layout.addWidget(self.centerline_info)
        sidebar_layout.addWidget(geometry_box)

        reference_box = QtWidgets.QGroupBox("CT reviewreference")
        reference_layout = QtWidgets.QVBoxLayout(reference_box)
        reference_layout.addWidget(self.volume_check)
        reference_layout.addWidget(self.volume_info)
        sidebar_layout.addWidget(reference_box)

        view_box = QtWidgets.QGroupBox("review")
        view_layout = QtWidgets.QVBoxLayout(view_box)
        view_layout.addWidget(self.view_combo)
        reset_button = QtWidgets.QPushButton("Resetcurrent review")
        reset_button.clicked.connect(self.reset_camera)
        view_layout.addWidget(reset_button)
        sidebar_layout.addWidget(view_box)

        action_box = QtWidgets.QGroupBox("filewithreview")
        action_layout = QtWidgets.QVBoxLayout(action_box)
        for text, callback in (
            ("Loading VTP surface", self.choose_surface),
            ("Loading VTP Centerlines", self.choose_centerlines),
            ("Loading VTI CTA reference", self.choose_volume),
            ("Exportcurrent review PNG", self.save_screenshot),
        ):
            button = QtWidgets.QPushButton(text)
            button.clicked.connect(callback)
            action_layout.addWidget(button)
        sidebar_layout.addWidget(action_box)
        sidebar_layout.addStretch(1)
        self.status_label = QtWidgets.QLabel("review loading VMTK candidatesurface")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #52636a; font-size: 11px;")
        sidebar_layout.addWidget(self.status_label)

        viewport = QtWidgets.QFrame()
        viewport.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        viewport_layout = QtWidgets.QVBoxLayout(viewport)
        viewport_layout.setContentsMargins(0, 0, 0, 0)
        self.vtk_widget = QVTKRenderWindowInteractor(viewport)
        self.vtk_widget.GetRenderWindow().AddRenderer(self.renderer)
        self.vtk_widget.GetRenderWindow().SetMultiSamples(0)
        viewport_layout.addWidget(self.vtk_widget)
        layout.addWidget(sidebar)
        layout.addWidget(viewport, 1)
        self.vtk_widget.Initialize()
        self.vtk_widget.Enable()

    def _load_defaults(self) -> None:
        if self.surface_path and self.surface_path.exists():
            self.load_surface(self.surface_path)
        if self.centerline_path and self.centerline_path.exists():
            self.load_centerlines(self.centerline_path)
        if self.volume_path and self.volume_path.exists():
            self.volume_info.setText(f"CTA reference:{self.volume_path.name}(reviewShow)")
        self.reset_camera()

    def load_surface(self, path: Path) -> None:
        try:
            data = read_polydata(path)
            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(data)
            mapper.ScalarVisibilityOff()
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(0.10, 0.82, 0.72)
            actor.GetProperty().SetOpacity(0.82)
            actor.GetProperty().SetAmbient(0.28)
            actor.GetProperty().SetDiffuse(0.72)
            actor.GetProperty().SetSpecular(0.12)
            self._replace_actor("surface_actor", actor)
            self.surface_path = path
            self.surface_info.setText(f"surface:{data.GetNumberOfPoints():,} points / {data.GetNumberOfPolys():,} triangles")
            self.status_label.setText(f"Loadedreview VMTK surface:{path.name}")
            self.reset_camera()
        except Exception as exc:
            self.show_error("Loading VTP surfacefailed", exc)

    def load_centerlines(self, path: Path) -> None:
        try:
            data = read_polydata(path)
            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(data)
            mapper.ScalarVisibilityOff()
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(1.0, 0.84, 0.20)
            actor.GetProperty().SetLineWidth(4.0)
            actor.GetProperty().SetAmbient(0.4)
            actor.GetProperty().SetDiffuse(0.6)
            self._replace_actor("centerline_actor", actor)
            self.centerline_path = path
            self.centerline_info.setText(f"Centerlines:{data.GetNumberOfPoints():,} points / {data.GetNumberOfLines():,} review")
            self.status_label.setText(f"Loaded VMTK Centerlines:{path.name}")
            self.reset_camera()
        except Exception as exc:
            self.show_error("Loading VTP Centerlinesfailed", exc)

    def load_volume(self, path: Path) -> None:
        try:
            data = read_image(path)
            mapper = vtk.vtkSmartVolumeMapper()
            mapper.SetInputData(data)
            mapper.SetBlendModeToComposite()
            color = vtk.vtkColorTransferFunction()
            color.AddRGBPoint(-1000, 0.02, 0.03, 0.04)
            color.AddRGBPoint(120, 0.20, 0.28, 0.30)
            color.AddRGBPoint(300, 0.62, 0.70, 0.72)
            color.AddRGBPoint(900, 0.92, 0.96, 0.96)
            opacity = vtk.vtkPiecewiseFunction()
            opacity.AddPoint(-1000, 0.0)
            opacity.AddPoint(100, 0.0)
            opacity.AddPoint(180, 0.012)
            opacity.AddPoint(450, 0.035)
            opacity.AddPoint(1000, 0.10)
            opacity.AddPoint(1800, 0.18)
            property_ = vtk.vtkVolumeProperty()
            property_.SetColor(color)
            property_.SetScalarOpacity(opacity)
            property_.SetInterpolationTypeToLinear()
            property_.ShadeOn()
            property_.SetAmbient(0.25)
            property_.SetDiffuse(0.65)
            volume = vtk.vtkVolume()
            volume.SetMapper(mapper)
            volume.SetProperty(property_)
            self._replace_actor("volume_actor", volume)
            self.volume_path = path
            self.volume_loaded = True
            self.volume_info.setText(f"CTA reference:{path.name}(Loaded)")
            self.status_label.setText(f"Loaded CTA volume:{path.name}")
            self.update_visibility()
            self.reset_camera()
        except Exception as exc:
            self.show_error("Loading VTI volumefailed", exc)

    def _replace_actor(self, attribute: str, actor: vtk.vtkProp3D) -> None:
        previous = getattr(self, attribute)
        if previous is not None:
            self.renderer.RemoveViewProp(previous)
        setattr(self, attribute, actor)
        self.renderer.AddViewProp(actor)

    @QtCore.Slot()
    def update_visibility(self) -> None:
        if self.surface_actor is not None:
            self.surface_actor.SetVisibility(self.surface_check.isChecked())
        if self.centerline_actor is not None:
            self.centerline_actor.SetVisibility(self.centerline_check.isChecked())
        if self.volume_actor is not None:
            self.volume_actor.SetVisibility(self.volume_check.isChecked())
        self.vtk_widget.GetRenderWindow().Render()

    @QtCore.Slot()
    def toggle_volume(self) -> None:
        if self.volume_check.isChecked() and self.volume_actor is None:
            if self.volume_path and self.volume_path.exists():
                self.load_volume(self.volume_path)
            else:
                self.volume_check.setChecked(False)
                self.choose_volume()
                return
        self.update_visibility()

    @QtCore.Slot()
    def reset_camera(self) -> None:
        bounds = [0.0] * 6
        self.renderer.ComputeVisiblePropBounds(bounds)
        if bounds[0] >= bounds[1]:
            self.vtk_widget.GetRenderWindow().Render()
            return
        center = ((bounds[0] + bounds[1]) / 2.0, (bounds[2] + bounds[3]) / 2.0, (bounds[4] + bounds[5]) / 2.0)
        radius = max(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4], 20.0)
        direction, up = VIEW_PRESETS[self.view_combo.currentText()]
        length = math.sqrt(sum(value * value for value in direction))
        camera = self.renderer.GetActiveCamera()
        camera.SetFocalPoint(*center)
        camera.SetPosition(*(center[index] + direction[index] / length * radius * 2.8 for index in range(3)))
        camera.SetViewUp(*up)
        self.renderer.ResetCameraClippingRange()
        self.vtk_widget.GetRenderWindow().Render()

    @QtCore.Slot(str)
    def set_view(self, _name: str = "") -> None:
        self.reset_camera()

    def choose_surface(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select VTK surface", str(self.surface_path or REPO_ROOT), "VTK PolyData (*.vtp);;hasfile (*)")
        if path:
            self.load_surface(Path(path))

    def choose_centerlines(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select VMTK Centerlines", str(self.centerline_path or REPO_ROOT), "VTK PolyData (*.vtp);;hasfile (*)")
        if path:
            self.load_centerlines(Path(path))

    def choose_volume(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select CTA volume", str(self.volume_path or REPO_ROOT), "VTK ImageData (*.vti);;hasfile (*)")
        if path:
            self.volume_check.setChecked(True)
            self.load_volume(Path(path))

    def save_screenshot(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "ExportCurrent VTK review", str(REPO_ROOT / f"vmtk_{self.view_combo.currentText()}.png"), "PNG review (*.png)")
        if not path:
            return
        self.vtk_widget.GetRenderWindow().Render()
        capture = vtk.vtkWindowToImageFilter()
        capture.SetInput(self.vtk_widget.GetRenderWindow())
        capture.ReadFrontBufferOff()
        capture.Update()
        writer = vtk.vtkPNGWriter()
        writer.SetFileName(path)
        writer.SetInputConnection(capture.GetOutputPort())
        writer.Write()
        self.status_label.setText(f"reviewExport:{Path(path).name}")

    def show_error(self, title: str, error: Exception) -> None:
        self.status_label.setText(f"Error:{error}")
        QtWidgets.QMessageBox.critical(self, title, str(error))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self.vtk_widget.GetRenderWindow().Finalize()
        event.accept()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface", type=Path, default=DEFAULT_RESULT_DIR / "vmtk_vessel_surface.vtp")
    parser.add_argument("--centerlines", type=Path, default=DEFAULT_RESULT_DIR / "vmtk_centerlines.vtp")
    parser.add_argument("--volume", type=Path, default=DEFAULT_RESULT_DIR / "vmtk_cta_roi.vti")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    window = VmtkNativeWindow(args.surface, args.centerlines, args.volume)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
