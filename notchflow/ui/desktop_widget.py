"""Optional draggable, scroll-resizable Desktop Day/Clock, Weather & Telemetry Widget."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QMouseEvent, QPainter, QPen, QWheelEvent
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from notchflow.config import AppConfig
from notchflow.services.system_service import SystemService, SystemStats
from notchflow.services.timer_service import TimerService, format_seconds
from notchflow.services.weather_service import WeatherInfo, WeatherService


class DesktopWidgetWindow(QWidget):
    """Floating desktop widget inspired by NotchPixel's Day Clock & Weather/Stats overlay."""

    def __init__(
        self,
        config: AppConfig,
        system_service: SystemService,
        timer_service: TimerService,
        weather_service: WeatherService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._system = system_service
        self._timer = timer_service
        self._weather = weather_service
        self._drag_offset: QPoint | None = None
        self._stats = SystemStats()
        self._weather_info = WeatherInfo()
        self._timer_running = False
        self._timer_rem = 0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnBottomHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(3)

        self.day_lbl = QLabel("THURSDAY")
        self.day_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.day_lbl)

        self.date_lbl = QLabel("14 DECEMBER, 2026")
        self.date_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.date_lbl)

        self.time_lbl = QLabel("12:00 PM")
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.time_lbl)

        self.weather_lbl = QLabel("")
        self.weather_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.weather_lbl)

        self.stats_lbl = QLabel("CPU 0% · RAM 0%")
        self.stats_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.stats_lbl)

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._refresh_text)
        self._clock.start()

        self._system.stats_updated.connect(self._on_stats)
        self._timer.ticked.connect(self._on_timer)
        if self._weather is not None:
            self._weather.weather_updated.connect(self._on_weather)
            self._weather_info = self._weather.latest

        self.sync_from_config()

    def sync_from_config(self) -> None:
        scale = max(0.75, min(1.5, float(self._cfg.desktop_widget_scale)))
        show_w = bool(self._cfg.desktop_widget_show_weather)
        show_s = bool(self._cfg.desktop_widget_show_stats)
        extra_h = (16 if show_w else 0) + (16 if show_s else 0)
        w = round(256 * scale)
        h = round((94 + extra_h) * scale)
        self.setGeometry(self._cfg.desktop_widget_x, self._cfg.desktop_widget_y, w, h)

        self.setCursor(
            Qt.CursorShape.ArrowCursor
            if self._cfg.desktop_widget_lock
            else Qt.CursorShape.OpenHandCursor
        )
        self.setToolTip(
            "Locked (unlock in Settings → Widgets)"
            if self._cfg.desktop_widget_lock
            else "Drag to move · Scroll wheel to resize"
        )

        day_px = round(21 * scale)
        date_px = round(10 * scale)
        time_px = round(13 * scale)
        sub_px = round(10 * scale)

        self.day_lbl.setStyleSheet(
            f"color:#F9FAFB;font-size:{day_px}px;font-weight:800;letter-spacing:3px;background:transparent;"
        )
        self.date_lbl.setStyleSheet(
            f"color:#D1D5DB;font-size:{date_px}px;font-weight:600;letter-spacing:1.4px;background:transparent;"
        )
        self.time_lbl.setStyleSheet(
            f"color:{self._cfg.accent_color};font-size:{time_px}px;font-weight:700;background:transparent;"
        )
        self.weather_lbl.setStyleSheet(
            f"color:#E5E7EB;font-size:{sub_px}px;font-weight:600;background:transparent;"
        )
        self.stats_lbl.setStyleSheet(
            f"color:#9CA3AF;font-size:{sub_px}px;font-weight:600;background:transparent;"
        )
        self.weather_lbl.setVisible(show_w)
        self.stats_lbl.setVisible(show_s)
        self._refresh_text()
        self.setVisible(bool(self._cfg.show_desktop_widget))
        self.update()

    def _on_stats(self, stats: SystemStats) -> None:
        self._stats = stats
        self._refresh_text()

    def _on_weather(self, info: WeatherInfo) -> None:
        self._weather_info = info
        self._refresh_text()

    def _on_timer(self, remaining: int, total: int, running: bool) -> None:
        self._timer_rem = remaining
        self._timer_running = running
        self._refresh_text()

    def _refresh_text(self) -> None:
        now = datetime.now()
        self.day_lbl.setText(now.strftime("%A").upper())
        self.date_lbl.setText(now.strftime("%d %B, %Y").upper())
        if self._timer_running:
            self.time_lbl.setText(f"FOCUS · {format_seconds(self._timer_rem)}")
        else:
            self.time_lbl.setText(now.strftime("%I:%M %p").lstrip("0"))

        if self._weather_info.available:
            self.weather_lbl.setText(
                f"{self._weather_info.formatted_temp()} · {self._weather_info.condition} · {self._weather_info.city}"
            )
        else:
            self.weather_lbl.setText("Weather offline")

        bat = f" · {self._stats.battery_percent}%" if self._stats.has_battery else ""
        self.stats_lbl.setText(
            f"CPU {self._stats.cpu_percent:.0f}% · RAM {self._stats.ram_percent:.0f}%{bat}"
        )

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        rad = 18.0 * (self._cfg.corner_roundness / 100.0) + 4.0

        op = max(0.35, min(1.0, float(self._cfg.desktop_widget_opacity)))
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor(14, 18, 28, int(215 * op)))
        grad.setColorAt(1.0, QColor(8, 10, 16, int(235 * op)))
        p.setBrush(grad)
        p.setPen(QPen(QColor(255, 255, 255, int(42 * op)), 1.0))
        p.drawRoundedRect(r, rad, rad)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._cfg.desktop_widget_lock:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self._cfg.desktop_widget_x = self.x()
            self._cfg.desktop_widget_y = self.y()
            self._cfg.save()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._cfg.desktop_widget_lock:
            return
        delta = event.angleDelta().y()
        if delta != 0:
            step = 0.06 if delta > 0 else -0.06
            self._cfg.desktop_widget_scale = max(
                0.75, min(1.5, round(self._cfg.desktop_widget_scale + step, 2))
            )
            self._cfg.save()
            self.sync_from_config()
            event.accept()
