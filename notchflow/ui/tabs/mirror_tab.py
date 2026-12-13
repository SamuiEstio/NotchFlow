"""Boring Notch-inspired Quick Camera Mirror tab with privacy-first on-demand activation."""

from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from notchflow.config import get_data_dir
from notchflow.services.shelf_service import ShelfService
from notchflow.ui.widgets import StayOpenComboBox

try:
    from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink

    HAS_MULTIMEDIA = True
except Exception:
    HAS_MULTIMEDIA = False


class MirrorPreviewWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._frame: QImage | None = None
        self._mirror_flip = True
        self._status = "Opening camera..."
        self.setMinimumHeight(140)

    def set_mirror_flip(self, enabled: bool) -> None:
        self._mirror_flip = enabled
        self.update()

    def set_status(self, text: str) -> None:
        self._status = text
        self._frame = None
        self.update()

    def set_frame(self, img: QImage) -> None:
        if not img.isNull():
            self._frame = img
            self.update()

    def current_frame(self) -> QImage | None:
        if self._frame is None:
            return None
        if self._mirror_flip:
            return self._frame.transformed(QTransform().scale(-1, 1))
        return self._frame

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 15.0, 15.0)
        p.save()
        p.setClipPath(clip)

        img = self.current_frame()
        if img is not None and not img.isNull():
            scaled = img.scaled(
                self.size() * 2,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - self.width() * 2) // 2)
            sy = max(0, (scaled.height() - self.height() * 2) // 2)
            cropped = scaled.copy(sx, sy, self.width() * 2, self.height() * 2)
            cropped.setDevicePixelRatio(2.0)
            p.drawImage(0, 0, cropped)
        else:
            p.fillRect(rect, QColor(14, 18, 28, 220))
            p.setPen(QColor("#9CA3AF"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._status)

        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 32), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 15.0, 15.0)


class MirrorTab(QWidget):
    modal_active = Signal(bool)

    def __init__(self, shelf_service: ShelfService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._shelf = shelf_service
        self._active = False
        self._camera: object | None = None
        self._session: object | None = None
        self._sink: object | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 4, 12, 8)
        root.setSpacing(7)

        bar = QHBoxLayout()
        bar.setSpacing(6)

        self.cam_cb = StayOpenComboBox()
        self.cam_cb.popup_state_changed.connect(self.modal_active.emit)
        self.cam_cb.currentIndexChanged.connect(self._on_camera_selected)
        bar.addWidget(self.cam_cb, 1)

        self.flip_btn = QPushButton("Flip")
        self.flip_btn.setCheckable(True)
        self.flip_btn.setChecked(True)
        self.flip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.flip_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.12);"
            "border-radius:8px;padding:4px 10px;font-size:11px;font-weight:600;}"
            "QPushButton:checked{background:rgba(59,130,246,0.30);border-color:rgba(59,130,246,0.55);color:#93C5FD;}"
        )
        self.flip_btn.toggled.connect(self._on_flip_toggled)
        bar.addWidget(self.flip_btn)

        self.snap_btn = QPushButton("Snap to Shelf")
        self.snap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.snap_btn.setStyleSheet(
            "QPushButton{background:#3B82F6;border:none;border-radius:8px;padding:4px 10px;"
            "font-size:11px;font-weight:600;color:white;}"
            "QPushButton:hover{background:#2563EB;}"
        )
        self.snap_btn.clicked.connect(self._snap_to_shelf)
        bar.addWidget(self.snap_btn)
        root.addLayout(bar)

        self.preview = MirrorPreviewWidget()
        root.addWidget(self.preview, 1)

        self._refresh_devices()

    def _refresh_devices(self) -> None:
        self.cam_cb.blockSignals(True)
        self.cam_cb.clear()
        if HAS_MULTIMEDIA:
            try:
                devices = QMediaDevices.videoInputs()
                for idx, dev in enumerate(devices):
                    self.cam_cb.addItem(dev.description() or f"Camera {idx + 1}", dev)
            except Exception:
                pass
        if self.cam_cb.count() == 0:
            self.cam_cb.addItem("No Camera Detected", None)
            self.preview.set_status("No camera detected on this PC")
            self.snap_btn.setEnabled(False)
        else:
            self.snap_btn.setEnabled(True)
        self.cam_cb.blockSignals(False)

    def set_active(self, active: bool) -> None:
        if self._active == active:
            return
        self._active = active
        if active:
            self._start_camera()
        else:
            self._stop_camera()

    def _start_camera(self) -> None:
        if not HAS_MULTIMEDIA:
            self.preview.set_status("Camera support unavailable")
            return
        dev = self.cam_cb.currentData()
        if dev is None:
            self._refresh_devices()
            dev = self.cam_cb.currentData()
        if dev is None:
            self.preview.set_status("No camera detected on this PC")
            return

        self._stop_camera()
        try:
            self.preview.set_status("Starting camera...")
            cam = QCamera(dev, self)
            sink = QVideoSink(self)
            session = QMediaCaptureSession(self)
            session.setCamera(cam)
            session.setVideoSink(sink)
            sink.videoFrameChanged.connect(self._on_video_frame)
            cam.start()
            self._camera = cam
            self._sink = sink
            self._session = session
        except Exception:
            self.preview.set_status("Could not access camera")

    def _stop_camera(self) -> None:
        if self._camera is not None:
            try:
                self._camera.stop()
                self._camera.deleteLater()
            except Exception:
                pass
            self._camera = None
        if self._session is not None:
            try:
                self._session.deleteLater()
            except Exception:
                pass
            self._session = None
        if self._sink is not None:
            try:
                self._sink.deleteLater()
            except Exception:
                pass
            self._sink = None

    def _on_video_frame(self, frame: object) -> None:
        try:
            if hasattr(frame, "toImage"):
                img = frame.toImage()
                if not img.isNull():
                    self.preview.set_frame(img)
        except Exception:
            pass

    def _on_camera_selected(self) -> None:
        if self._active:
            self._start_camera()

    def _on_flip_toggled(self, checked: bool) -> None:
        self.preview.set_mirror_flip(checked)

    def _snap_to_shelf(self) -> None:
        img = self.preview.current_frame()
        if img is None or img.isNull():
            return
        cap_dir = get_data_dir() / "captures"
        cap_dir.mkdir(parents=True, exist_ok=True)
        out = cap_dir / f"Mirror_{time.strftime('%Y%m%d_%H%M%S')}.png"
        if img.save(str(out), "PNG"):
            self._shelf.add_paths([str(out)])
            self.snap_btn.setText("Saved!")
            QTimer.singleShot(900, lambda: self.snap_btn.setText("Snap to Shelf"))
