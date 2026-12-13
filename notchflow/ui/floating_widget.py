"""Modular detachable floating desktop widgets pulled out from NotchFlow."""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from notchflow.config import AppConfig
from notchflow.services.notes_service import NotesService
from notchflow.services.system_service import SystemService, SystemStats
from notchflow.services.timer_service import TimerService, format_seconds
from notchflow.services.weather_service import WeatherInfo, WeatherService
from notchflow.ui.theme import build_stylesheet, menu_stylesheet
from notchflow.ui.widgets import IconButton

WIDGET_TITLES = {
    "weather": "Weather",
    "stats": "System Stats",
    "timer": "Focus Timer",
    "calendar": "Calendar",
    "note": "Quick Note",
}

_BASE_SIZES = {
    "weather": (236, 98),
    "stats": (244, 128),
    "timer": (244, 124),
    "calendar": (268, 108),
    "note": (254, 152),
}


def _bar(color: str) -> QProgressBar:
    b = QProgressBar()
    b.setRange(0, 100)
    b.setTextVisible(False)
    b.setFixedHeight(5)
    b.setStyleSheet(
        f"QProgressBar{{background:rgba(255,255,255,0.12);border:none;border-radius:2px;}}"
        f"QProgressBar::chunk{{background:{color};border-radius:2px;}}"
    )
    return b


class FloatingWidgetWindow(QWidget):
    """A single detached widget tile living on the Windows desktop."""

    return_requested = Signal(str)
    state_changed = Signal()

    def __init__(
        self,
        kind: str,
        config: AppConfig,
        system_service: SystemService,
        timer_service: TimerService,
        notes_service: NotesService,
        weather_service: WeatherService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self._cfg = config
        self._system = system_service
        self._timer = timer_service
        self._notes = notes_service
        self._weather = weather_service
        self._drag_offset: QPoint | None = None

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet(build_stylesheet(self._cfg.accent_color))

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 10)
        root.setSpacing(6)

        # Compact header with drag title + Return-to-Notch button
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self.title_lbl = QLabel(WIDGET_TITLES.get(kind, kind).upper())
        self.title_lbl.setStyleSheet(
            "color:#9CA3AF;font-size:9px;font-weight:700;letter-spacing:0.6px;background:transparent;"
        )
        hdr.addWidget(self.title_lbl)
        hdr.addStretch()

        self.dock_btn = IconButton(
            "dock",
            size=20,
            icon_size=11,
            bg="rgba(255,255,255,0.08)",
            hover_bg="rgba(59,130,246,0.45)",
            tooltip="Return widget to Notch",
        )
        self.dock_btn.clicked.connect(lambda: self.return_requested.emit(self.kind))
        hdr.addWidget(self.dock_btn)
        root.addLayout(hdr)

        self._build_body(root)
        self.sync_from_config()

    def _entry(self) -> dict:
        entry = self._cfg.detached_widgets.setdefault(
            self.kind,
            {"x": 80, "y": 140, "scale": 1.0, "locked": False, "always_on_top": False},
        )
        return entry

    def _apply_window_flags(self) -> None:
        entry = self._entry()
        top_flag = (
            Qt.WindowType.WindowStaysOnTopHint
            if entry.get("always_on_top")
            else Qt.WindowType.WindowStaysOnBottomHint
        )
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | top_flag)

    def _build_body(self, root: QVBoxLayout) -> None:
        if self.kind == "weather":
            row = QHBoxLayout()
            row.setSpacing(10)
            self.w_temp = QLabel("--°")
            self.w_temp.setStyleSheet("font-size:24px;font-weight:800;color:#F9FAFB;")
            row.addWidget(self.w_temp)
            col = QVBoxLayout()
            col.setSpacing(1)
            self.w_cond = QLabel("Local")
            self.w_cond.setStyleSheet("font-size:12px;font-weight:600;color:#E5E7EB;")
            self.w_range = QLabel("H: --°  L: --°")
            self.w_range.setStyleSheet("font-size:10px;color:#9CA3AF;")
            col.addWidget(self.w_cond)
            col.addWidget(self.w_range)
            row.addLayout(col, 1)
            root.addLayout(row)
            self._weather.weather_updated.connect(self._on_weather)
            self._on_weather(self._weather.latest)

        elif self.kind == "stats":
            c_row = QHBoxLayout()
            c_row.addWidget(QLabel("CPU"))
            self.cpu_val = QLabel("0%")
            self.cpu_val.setStyleSheet("color:#60A5FA;font-weight:700;")
            c_row.addStretch()
            c_row.addWidget(self.cpu_val)
            root.addLayout(c_row)
            self.cpu_bar = _bar("#60A5FA")
            root.addWidget(self.cpu_bar)

            r_row = QHBoxLayout()
            r_row.addWidget(QLabel("RAM"))
            self.ram_val = QLabel("0%")
            self.ram_val.setStyleSheet("color:#A78BFA;font-weight:700;")
            r_row.addStretch()
            r_row.addWidget(self.ram_val)
            root.addLayout(r_row)
            self.ram_bar = _bar("#A78BFA")
            root.addWidget(self.ram_bar)

            n_row = QHBoxLayout()
            self.net_lbl = QLabel("↓ 0 KB/s  ↑ 0 KB/s")
            self.net_lbl.setStyleSheet("font-size:10px;color:#9CA3AF;")
            self.bat_lbl = QLabel("")
            self.bat_lbl.setStyleSheet("font-size:10px;color:#34D399;font-weight:700;")
            n_row.addWidget(self.net_lbl)
            n_row.addStretch()
            n_row.addWidget(self.bat_lbl)
            root.addLayout(n_row)
            self._system.stats_updated.connect(self._on_stats)
            self._on_stats(self._system.latest)

        elif self.kind == "timer":
            chips = QHBoxLayout()
            chips.setSpacing(4)
            for m in (25, 15, 5):
                b = QPushButton(f"{m}m")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet(
                    "QPushButton{background:rgba(255,255,255,0.08);border:none;border-radius:6px;"
                    "padding:2px 7px;font-size:10px;color:#D1D5DB;font-weight:600;}"
                    "QPushButton:hover{background:rgba(255,255,255,0.16);}"
                )
                b.clicked.connect(lambda _=False, mins=m: self._timer.set_preset_minutes(mins))
                chips.addWidget(b)
            chips.addStretch()
            root.addLayout(chips)

            mid = QHBoxLayout()
            self.t_lbl = QLabel(format_seconds(self._timer.remaining_sec))
            self.t_lbl.setStyleSheet("font-size:22px;font-weight:700;color:#F9FAFB;")
            mid.addWidget(self.t_lbl)
            mid.addStretch()
            self.t_btn = QPushButton("Pause" if self._timer.is_running else "Start")
            self.t_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.t_btn.clicked.connect(self._timer.toggle)
            rst = QPushButton("Reset")
            rst.setCursor(Qt.CursorShape.PointingHandCursor)
            rst.setStyleSheet(
                "QPushButton{background:rgba(255,255,255,0.08);border:none;border-radius:7px;padding:4px 8px;}"
            )
            rst.clicked.connect(self._timer.reset)
            mid.addWidget(self.t_btn)
            mid.addWidget(rst)
            root.addLayout(mid)
            self.t_bar = _bar(self._cfg.accent_color)
            self.t_bar.setValue(100)
            root.addWidget(self.t_bar)
            self._timer.ticked.connect(self._on_timer)
            self._on_timer(self._timer.remaining_sec, self._timer.total_sec, self._timer.is_running)

        elif self.kind == "calendar":
            self.cal_hdr = QLabel(datetime.now().strftime("%B %Y").upper())
            self.cal_hdr.setStyleSheet("font-size:10px;font-weight:700;color:#D1D5DB;")
            root.addWidget(self.cal_hdr)
            row = QHBoxLayout()
            row.setSpacing(4)
            self.cal_days: list[QLabel] = []
            for _ in range(7):
                dl = QLabel()
                dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.cal_days.append(dl)
                row.addWidget(dl, 1)
            root.addLayout(row)
            self._refresh_cal()

        elif self.kind == "note":
            self.note_edit = QPlainTextEdit()
            self.note_edit.setPlaceholderText("Sticky note synced with NotchFlow...")
            self.note_edit.setPlainText(self._notes.load())
            save_t = QTimer(self)
            save_t.setSingleShot(True)
            save_t.setInterval(400)
            save_t.timeout.connect(lambda: self._notes.save(self.note_edit.toPlainText()))
            self.note_edit.textChanged.connect(save_t.start)
            root.addWidget(self.note_edit, 1)

    def sync_from_config(self) -> None:
        entry = self._entry()
        scale = max(0.75, min(1.5, float(entry.get("scale", 1.0))))
        bw, bh = _BASE_SIZES.get(self.kind, (240, 110))
        self.setGeometry(int(entry.get("x", 80)), int(entry.get("y", 140)), round(bw * scale), round(bh * scale))
        locked = bool(entry.get("locked", False))
        self.setCursor(Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.OpenHandCursor)
        self.setStyleSheet(build_stylesheet(self._cfg.accent_color))
        if self.kind == "calendar":
            self._refresh_cal()
        elif self.kind == "timer":
            self._apply_timer_style(self._timer.is_running)
        self.update()

    def _on_weather(self, info: WeatherInfo) -> None:
        self.w_temp.setText(info.formatted_temp())
        self.w_cond.setText(f"{info.city} · {info.condition}" if info.available else "Offline")
        self.w_range.setText(info.formatted_range())

    def _on_stats(self, stats: SystemStats) -> None:
        self.cpu_val.setText(f"{stats.cpu_percent:.0f}%")
        self.cpu_bar.setValue(int(stats.cpu_percent))
        self.ram_val.setText(f"{stats.ram_percent:.0f}% ({stats.ram_used_gb:.1f}G)")
        self.ram_bar.setValue(int(stats.ram_percent))
        self.net_lbl.setText(f"↓ {stats.net_down_kbps:.0f} KB/s  ↑ {stats.net_up_kbps:.0f} KB/s")
        self.bat_lbl.setText(f"{stats.battery_percent}%" if stats.has_battery else "AC")

    def _apply_timer_style(self, running: bool) -> None:
        bg = "#F59E0B" if running else self._cfg.accent_color
        self.t_btn.setStyleSheet(
            f"QPushButton{{background:{bg};border:none;border-radius:7px;padding:4px 10px;"
            "font-weight:600;color:white;}"
        )
        self.t_bar.setStyleSheet(
            f"QProgressBar{{background:rgba(255,255,255,0.12);border:none;border-radius:2px;}}"
            f"QProgressBar::chunk{{background:{self._cfg.accent_color};border-radius:2px;}}"
        )

    def _on_timer(self, rem: int, total: int, running: bool) -> None:
        self.t_lbl.setText(format_seconds(rem))
        self.t_btn.setText("Pause" if running else "Start")
        self._apply_timer_style(running)
        self.t_bar.setValue(int(round((rem / max(1, total)) * 100)))

    def _refresh_cal(self) -> None:
        today = datetime.now().date()
        self.cal_hdr.setText(today.strftime("%B %Y").upper())
        monday = today - timedelta(days=today.weekday())
        for i, lbl in enumerate(self.cal_days):
            d = monday + timedelta(days=i)
            lbl.setText(f"{d.strftime('%a')[:2]}\n{d.day}")
            if d == today:
                lbl.setStyleSheet(
                    f"background:{self._cfg.accent_color};color:#FFFFFF;border-radius:7px;"
                    "padding:3px 0;font-size:10px;font-weight:700;"
                )
            else:
                lbl.setStyleSheet(
                    "background:rgba(255,255,255,0.05);color:#D1D5DB;border-radius:7px;"
                    "padding:3px 0;font-size:10px;font-weight:600;"
                )

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        rad = 18.0 * (self._cfg.corner_roundness / 100.0) + 4.0
        op = max(0.45, min(1.0, float(self._cfg.desktop_widget_opacity)))

        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor(18, 22, 34, int(225 * op)))
        grad.setColorAt(1.0, QColor(9, 12, 18, int(240 * op)))
        p.setBrush(grad)
        p.setPen(QPen(QColor(255, 255, 255, int(44 * op)), 1.0))
        p.drawRoundedRect(r, rad, rad)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._show_menu(event.globalPosition().toPoint())
            event.accept()
            return
        entry = self._entry()
        if event.button() == Qt.MouseButton.LeftButton and not entry.get("locked", False):
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            entry = self._entry()
            entry["x"] = self.x()
            entry["y"] = self.y()
            self._cfg.save()
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        entry = self._entry()
        if entry.get("locked", False):
            return
        delta = event.angleDelta().y()
        if delta != 0:
            step = 0.06 if delta > 0 else -0.06
            cur = float(entry.get("scale", 1.0))
            entry["scale"] = max(0.75, min(1.5, round(cur + step, 2)))
            self._cfg.save()
            self.sync_from_config()
            event.accept()

    def _show_menu(self, pos: QPoint) -> None:
        entry = self._entry()
        menu = QMenu(self)
        menu.setStyleSheet(menu_stylesheet(self._cfg.accent_color))

        ret_act = QAction("Return to Notch", menu)
        ret_act.triggered.connect(lambda: self.return_requested.emit(self.kind))
        menu.addAction(ret_act)

        top_act = QAction("Always on Top", menu)
        top_act.setCheckable(True)
        top_act.setChecked(bool(entry.get("always_on_top", False)))
        top_act.toggled.connect(self._toggle_on_top)
        menu.addAction(top_act)

        lock_act = QAction("Lock Position & Size", menu)
        lock_act.setCheckable(True)
        lock_act.setChecked(bool(entry.get("locked", False)))
        lock_act.toggled.connect(self._toggle_lock)
        menu.addAction(lock_act)

        rst_act = QAction("Reset Size", menu)
        rst_act.triggered.connect(self._reset_size)
        menu.addAction(rst_act)
        menu.exec(pos)

    def _toggle_on_top(self, checked: bool) -> None:
        self._entry()["always_on_top"] = checked
        self._cfg.save()
        self._apply_window_flags()
        self.show()

    def _toggle_lock(self, checked: bool) -> None:
        self._entry()["locked"] = checked
        self._cfg.save()
        self.sync_from_config()

    def _reset_size(self) -> None:
        self._entry()["scale"] = 1.0
        self._cfg.save()
        self.sync_from_config()


class FloatingWidgetManager(QObject):
    """Manages spawning, positioning, and docking modular desktop widgets."""

    detached_changed = Signal()

    def __init__(
        self,
        config: AppConfig,
        system_service: SystemService,
        timer_service: TimerService,
        notes_service: NotesService,
        weather_service: WeatherService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._system = system_service
        self._timer = timer_service
        self._notes = notes_service
        self._weather = weather_service
        self._windows: dict[str, FloatingWidgetWindow] = {}

        for kind in list(self._cfg.detached_widgets.keys()):
            if kind in WIDGET_TITLES:
                self._spawn_window(kind)

    def is_detached(self, kind: str) -> bool:
        return kind in self._windows

    def detach_widget(self, kind: str, global_pos: QPoint | None = None) -> None:
        if kind not in WIDGET_TITLES:
            return
        bw, bh = _BASE_SIZES.get(kind, (240, 110))
        if kind not in self._cfg.detached_widgets:
            if global_pos is not None:
                x = max(8, global_pos.x() - bw // 2)
                y = max(48, global_pos.y() - 24)
            else:
                idx = len(self._cfg.detached_widgets)
                x = 64 + (idx * 36)
                y = 140 + (idx * 44)
            self._cfg.detached_widgets[kind] = {
                "x": x,
                "y": y,
                "scale": 1.0,
                "locked": False,
                "always_on_top": False,
            }
            self._cfg.save()
        elif global_pos is not None:
            self._cfg.detached_widgets[kind]["x"] = max(8, global_pos.x() - bw // 2)
            self._cfg.detached_widgets[kind]["y"] = max(48, global_pos.y() - 24)
            self._cfg.save()

        self._spawn_window(kind)
        self.detached_changed.emit()

    def return_widget(self, kind: str) -> None:
        win = self._windows.pop(kind, None)
        if win is not None:
            win.close()
            win.deleteLater()
        if kind in self._cfg.detached_widgets:
            self._cfg.detached_widgets.pop(kind, None)
            self._cfg.save()
        self.detached_changed.emit()

    def sync_all(self) -> None:
        for win in self._windows.values():
            win.sync_from_config()

    def close_all(self) -> None:
        for win in list(self._windows.values()):
            win.close()
        self._windows.clear()

    def _spawn_window(self, kind: str) -> None:
        if kind in self._windows:
            self._windows[kind].sync_from_config()
            self._windows[kind].show()
            return
        win = FloatingWidgetWindow(
            kind=kind,
            config=self._cfg,
            system_service=self._system,
            timer_service=self._timer,
            notes_service=self._notes,
            weather_service=self._weather,
        )
        win.return_requested.connect(self.return_widget)
        self._windows[kind] = win
        win.show()
