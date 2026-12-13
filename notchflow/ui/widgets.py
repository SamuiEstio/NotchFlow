"""Reusable custom UI widgets: AudioVisualizer, SmoothStackedWidget, IconButton, RoundedPixmapLabel."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QComboBox, QGraphicsOpacityEffect, QLabel, QPushButton, QStackedWidget, QWidget


class AudioVisualizer(QWidget):
    """Animated equalizer supporting 'bars', 'dots', and 'wave' styles."""

    def __init__(
        self,
        bar_count: int = 5,
        color: str = "#60A5FA",
        bar_width: int = 3,
        gap: int = 2,
        max_height: int = 16,
        style: str = "bars",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._bar_count = bar_count
        self._color = QColor(color)
        self._bar_width = bar_width
        self._gap = gap
        self._max_height = max_height
        self._style = style
        self._active = False
        self._phase = 0.0
        self._levels = [0.22] * bar_count
        self._targets = [0.22] * bar_count

        total_w = bar_count * bar_width + (bar_count - 1) * gap
        self.setFixedSize(max(total_w, 18), max_height)

        self._timer = QTimer(self)
        self._timer.setInterval(65)
        self._timer.timeout.connect(self._tick)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def set_style(self, style: str) -> None:
        self._style = style if style in ("bars", "dots", "wave") else "bars"
        self.update()

    def set_active(self, active: bool) -> None:
        if self._active == active:
            return
        self._active = active
        if active:
            self._timer.start()
        else:
            self._timer.stop()
            self._levels = [0.22] * self._bar_count
            self.update()

    def _tick(self) -> None:
        self._phase += 0.42
        for i in range(self._bar_count):
            wave = 0.52 + 0.44 * math.sin(self._phase + i * 1.15)
            jitter = random.uniform(-0.14, 0.16)
            self._targets[i] = max(0.18, min(1.0, wave + jitter))
            self._levels[i] += (self._targets[i] - self._levels[i]) * 0.48
        self.update()

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h = self.height()
        w = self.width()

        if self._style == "wave":
            path = QPainterPath()
            mid_y = h / 2.0
            amp = (h * 0.38) if self._active else 1.5
            steps = max(12, w)
            for i in range(steps + 1):
                t = i / steps
                px = t * w
                env = math.sin(t * math.pi)
                py = mid_y + math.sin(t * 9.0 + self._phase * 1.6) * amp * env
                if i == 0:
                    path.moveTo(px, py)
                else:
                    path.lineTo(px, py)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self._color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
            return

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        for i, lvl in enumerate(self._levels):
            x = i * (self._bar_width + self._gap)
            if self._style == "dots":
                d = max(2.5, float(self._bar_width) + 0.5)
                travel = (h - d) * (0.5 + 0.45 * (lvl - 0.5) * 1.6 if self._active else 0.5)
                y = max(0.5, min(h - d - 0.5, travel))
                p.drawEllipse(QRectF(x, y, d, d))
            else:
                bar_h = max(3.0, h * lvl)
                y = (h - bar_h) / 2.0
                p.drawRoundedRect(
                    QRectF(x, y, self._bar_width, bar_h),
                    self._bar_width / 2.0,
                    self._bar_width / 2.0,
                )


class RoundedPixmapLabel(QLabel):
    """Displays a rounded-corner pixmap with subtle border or placeholder."""

    def __init__(self, size: int = 56, radius: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._radius = radius
        self._pixmap: QPixmap | None = None
        self._dominant_color: QColor | None = None
        self.setFixedSize(size, size)

    @property
    def dominant_color(self) -> QColor | None:
        return self._dominant_color

    def set_image_bytes(self, data: bytes) -> None:
        if not data:
            self._pixmap = None
            self._dominant_color = None
            self.update()
            return
        pm = QPixmap()
        if pm.loadFromData(data):
            self._pixmap = pm
            self._dominant_color = self._sample_dominant_color(pm)
        else:
            self._pixmap = None
            self._dominant_color = None
        self.update()

    @staticmethod
    def _sample_dominant_color(pm: QPixmap) -> QColor:
        tiny = pm.scaled(8, 8, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        img: QImage = tiny.toImage()
        r = g = b = count = 0
        for y in range(img.height()):
            for x in range(img.width()):
                c = img.pixelColor(x, y)
                r += c.red()
                g += c.green()
                b += c.blue()
                count += 1
        if count == 0:
            return QColor("#3B82F6")
        col = QColor(r // count, g // count, b // count)
        # Boost saturation/lightness slightly for ambient UI glow
        h, s, l, _ = col.getHslF()
        col.setHslF(h, min(1.0, max(0.35, s * 1.2)), min(0.65, max(0.42, l)), 1.0)
        return col

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, self._radius, self._radius)
        p.save()
        p.setClipPath(clip)

        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size() * 2,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - self.width() * 2) // 2)
            sy = max(0, (scaled.height() - self.height() * 2) // 2)
            cropped = scaled.copy(sx, sy, self.width() * 2, self.height() * 2)
            cropped.setDevicePixelRatio(2.0)
            p.drawPixmap(0, 0, cropped)
        else:
            p.fillRect(rect, QColor("#181D2B"))
            p.setPen(QColor("#4B5563"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "♪")

        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, self._radius, self._radius)


class IconButton(QPushButton):
    def __init__(
        self,
        icon_name: str = "",
        size: int = 30,
        icon_size: int = 15,
        bg: str = "rgba(255,255,255,0.08)",
        hover_bg: str = "rgba(255,255,255,0.16)",
        tooltip: str = "",
        icon_color: str = "#F4F6FA",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._base_bg = bg
        self._hover_bg = hover_bg
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)
        self.setIconSize(QSize(icon_size, icon_size))
        self.set_bg(bg, hover_bg)
        if icon_name:
            self.set_icon(icon_name, icon_color)

    def set_icon(self, icon_name: str, color: str = "#F4F6FA") -> None:
        from notchflow.ui.theme import draw_icon

        self._icon_name = icon_name
        self.setIcon(draw_icon(icon_name, color, self._icon_size))

    def set_bg(self, bg: str, hover_bg: str | None = None) -> None:
        self._base_bg = bg
        if hover_bg is not None:
            self._hover_bg = hover_bg
        radius = self._size // 2
        self.setStyleSheet(
            f"""
            QPushButton {{
                background: {self._base_bg};
                border: 1px solid rgba(255,255,255,0.06);
                border-radius: {radius}px;
                color: #F4F6FA;
            }}
            QPushButton:hover {{
                background: {self._hover_bg};
                border: 1px solid rgba(255,255,255,0.14);
            }}
            QPushButton:pressed {{
                background: rgba(255,255,255,0.24);
            }}
            """
        )


class SmoothStackedWidget(QStackedWidget):
    """QStackedWidget with crisp fade-in transition that detaches effects on rest."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._anim: QPropertyAnimation | None = None
        self._effect_widget: QWidget | None = None

    def setCurrentIndex(self, index: int) -> None:
        if index == self.currentIndex():
            return
        super().setCurrentIndex(index)
        w = self.currentWidget()
        if w is None or not self.isVisible():
            return
        self._clear_effect()
        eff = QGraphicsOpacityEffect(w)
        eff.setOpacity(0.0)
        w.setGraphicsEffect(eff)
        self._effect_widget = w

        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(155)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(self._clear_effect)
        self._anim = anim
        anim.start()

    def _clear_effect(self) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        if self._effect_widget is not None:
            self._effect_widget.setGraphicsEffect(None)
            self._effect_widget = None


class StayOpenComboBox(QComboBox):
    """QComboBox that notifies the parent NotchWindow while its popup is open or just closed."""

    popup_state_changed = Signal(bool)

    def showPopup(self) -> None:
        self.popup_state_changed.emit(True)
        super().showPopup()

    def hidePopup(self) -> None:
        super().hidePopup()
        self.popup_state_changed.emit(False)


class SpringValue:
    """Critically/lightly underdamped harmonic spring solver for Apple-style motion."""

    def __init__(
        self,
        value: float = 0.0,
        stiffness: float = 340.0,
        damping: float = 25.0,
    ) -> None:
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0
        self.stiffness = stiffness
        self.damping = damping

    @property
    def is_settled(self) -> bool:
        return abs(self.value - self.target) < 0.0012 and abs(self.velocity) < 0.003

    def set_params(self, stiffness: float, damping: float) -> None:
        self.stiffness = stiffness
        self.damping = damping

    def snap(self, value: float) -> None:
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0

    def step(self, dt: float) -> bool:
        """Advance spring by dt seconds. Returns True if still animating."""
        if self.is_settled:
            self.value = self.target
            self.velocity = 0.0
            return False

        dt = max(0.001, min(0.032, dt))
        substeps = 2
        sub_dt = dt / substeps
        for _ in range(substeps):
            force = -self.stiffness * (self.value - self.target) - self.damping * self.velocity
            self.velocity += force * sub_dt
            self.value += self.velocity * sub_dt

        if self.is_settled:
            self.value = self.target
            self.velocity = 0.0
            return False
        return True
