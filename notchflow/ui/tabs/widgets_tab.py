"""Widgets Bento Tab with pull-out-to-desktop draggable tiles, Weather, Calendar, Controls, Timer, and Notes."""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from notchflow.services.notes_service import NotesService
from notchflow.services.system_service import SystemService, SystemStats
from notchflow.services.timer_service import TimerService, format_seconds
from notchflow.services.weather_service import WeatherInfo, WeatherService
from notchflow.ui.widgets import IconButton


def _card_frame() -> QFrame:
    frame = QFrame()
    frame.setStyleSheet(
        "QFrame{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.09);border-radius:12px;}"
    )
    return frame


def _mini_bar(color: str) -> QProgressBar:
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setTextVisible(False)
    bar.setFixedHeight(5)
    bar.setStyleSheet(
        f"""
        QProgressBar {{
            background: rgba(255,255,255,0.10);
            border: none;
            border-radius: 2px;
        }}
        QProgressBar::chunk {{
            background: {color};
            border-radius: 2px;
        }}
        """
    )
    return bar


class _DragGhost(QLabel):
    def __init__(self, title: str) -> None:
        super().__init__(f"  {title} → Desktop  ")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setStyleSheet(
            "background:rgba(15,19,30,0.92);color:#F9FAFB;border:1px solid rgba(59,130,246,0.8);"
            "border-radius:10px;padding:6px 12px;font-size:11px;font-weight:700;"
        )
        self.adjustSize()


class DetachableTile(QFrame):
    """Bento tile that can be pulled out of the Notch and dropped onto the desktop."""

    detach_requested = Signal(str, object)  # kind, QPoint | None
    return_requested = Signal(str)
    drag_active = Signal(bool)

    def __init__(
        self,
        kind: str,
        title: str,
        content_widget: QWidget,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self._title = title
        self._content = content_widget
        self._drag_start: QPoint | None = None
        self._dragging = False
        self._ghost: _DragGhost | None = None

        self.setStyleSheet(
            "DetachableTile{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.09);border-radius:12px;}"
        )

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(10, 6, 10, 7)
        self._lay.setSpacing(4)

        # Header (drag handle + pop-out button)
        self._hdr = QWidget()
        self._hdr.setCursor(Qt.CursorShape.OpenHandCursor)
        self._hdr.setToolTip(f"Drag out onto desktop or click to pop out {title}")
        hlay = QHBoxLayout(self._hdr)
        hlay.setContentsMargins(0, 0, 0, 0)
        hlay.setSpacing(4)

        self._title_lbl = QLabel(title.upper())
        self._title_lbl.setStyleSheet(
            "color:#9CA3AF;font-size:9px;font-weight:700;letter-spacing:0.6px;background:transparent;"
        )
        hlay.addWidget(self._title_lbl)
        hlay.addStretch()

        self._pop_btn = IconButton(
            "popout",
            size=18,
            icon_size=10,
            bg="rgba(255,255,255,0.07)",
            hover_bg="rgba(59,130,246,0.42)",
            tooltip=f"Place {title} on Desktop",
        )
        self._pop_btn.clicked.connect(lambda: self.detach_requested.emit(self.kind, None))
        hlay.addWidget(self._pop_btn)
        self._lay.addWidget(self._hdr)

        self._lay.addWidget(self._content, 1)

        # Placeholder shown when tile is docked on desktop
        self._placeholder = QWidget()
        self._placeholder.setVisible(False)
        play = QHBoxLayout(self._placeholder)
        play.setContentsMargins(0, 0, 0, 0)
        play.setSpacing(6)
        plbl = QLabel(f"{title} · On Desktop")
        plbl.setStyleSheet("color:#93C5FD;font-size:10px;font-weight:600;background:transparent;")
        play.addWidget(plbl, 1)
        ret_btn = QPushButton("Return")
        ret_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ret_btn.setStyleSheet(
            "QPushButton{background:rgba(59,130,246,0.22);border:1px solid rgba(59,130,246,0.45);"
            "border-radius:6px;padding:2px 8px;font-size:10px;font-weight:600;color:#BFDBFE;}"
            "QPushButton:hover{background:rgba(59,130,246,0.40);}"
        )
        ret_btn.clicked.connect(lambda: self.return_requested.emit(self.kind))
        play.addWidget(ret_btn)
        self._lay.addWidget(self._placeholder)

    def set_detached(self, detached: bool) -> None:
        self._hdr.setVisible(not detached)
        self._content.setVisible(not detached)
        self._placeholder.setVisible(detached)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._hdr.isVisible()
            and self._hdr.geometry().contains(event.position().toPoint())
        ):
            self._drag_start = event.globalPosition().toPoint()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            gpos = event.globalPosition().toPoint()
            if not self._dragging and (gpos - self._drag_start).manhattanLength() > 12:
                self._dragging = True
                self.drag_active.emit(True)
                self._ghost = _DragGhost(self._title)
                self._ghost.show()
            if self._dragging and self._ghost is not None:
                self._ghost.move(gpos.x() - self._ghost.width() // 2, gpos.y() - 14)
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is not None:
            gpos = event.globalPosition().toPoint()
            was_dragging = self._dragging
            self._drag_start = None
            self._dragging = False
            if self._ghost is not None:
                self._ghost.close()
                self._ghost.deleteLater()
                self._ghost = None
            if was_dragging:
                self.drag_active.emit(False)
                # Drop onto desktop if released outside the Notch card
                win = self.window()
                inside = False
                if win is not None and hasattr(win, "_visual_hit_rect"):
                    local = win.mapFromGlobal(gpos)
                    inside = win._visual_hit_rect().contains(local)
                elif win is not None:
                    inside = win.geometry().contains(gpos)
                if not inside:
                    self.detach_requested.emit(self.kind, gpos)
                event.accept()
                return
        super().mouseReleaseEvent(event)


class WidgetsTab(QWidget):
    detach_requested = Signal(str, object)
    return_requested = Signal(str)
    drag_active = Signal(bool)

    def __init__(
        self,
        system_service: SystemService,
        timer_service: TimerService,
        notes_service: NotesService,
        weather_service: WeatherService,
        accent_color: str = "#3B82F6",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._system = system_service
        self._timer = timer_service
        self._notes = notes_service
        self._weather = weather_service
        self._accent = accent_color
        self._bright_dragging = False
        self._vol_dragging = False
        self._tiles: dict[str, DetachableTile] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 4, 10, 8)
        root.setSpacing(9)

        # LEFT COLUMN: Weather (detachable) + Telemetry (detachable) + Quick Controls
        left = QVBoxLayout()
        left.setSpacing(6)

        w_inner = QWidget()
        wlay = QHBoxLayout(w_inner)
        wlay.setContentsMargins(0, 0, 0, 0)
        wlay.setSpacing(8)
        self.weather_temp_lbl = QLabel("--°")
        self.weather_temp_lbl.setStyleSheet("font-size:19px;font-weight:800;color:#F9FAFB;")
        wlay.addWidget(self.weather_temp_lbl)
        wmeta = QVBoxLayout()
        wmeta.setSpacing(1)
        self.weather_cond_lbl = QLabel(datetime.now().strftime("%a %d %b"))
        self.weather_cond_lbl.setStyleSheet("font-size:11px;font-weight:600;color:#E5E7EB;")
        self.weather_range_lbl = QLabel("Fetching weather...")
        self.weather_range_lbl.setStyleSheet("font-size:10px;color:#9CA3AF;")
        wmeta.addWidget(self.weather_cond_lbl)
        wmeta.addWidget(self.weather_range_lbl)
        wlay.addLayout(wmeta, 1)
        left.addWidget(self._register_tile("weather", "Weather", w_inner))

        s_inner = QWidget()
        slay = QVBoxLayout(s_inner)
        slay.setContentsMargins(0, 0, 0, 0)
        slay.setSpacing(4)
        cpu_row = QHBoxLayout()
        cpu_row.addWidget(QLabel("CPU"))
        self.cpu_val = QLabel("0%")
        self.cpu_val.setStyleSheet("color:#60A5FA;font-weight:600;")
        cpu_row.addStretch()
        cpu_row.addWidget(self.cpu_val)
        slay.addLayout(cpu_row)
        self.cpu_bar = _mini_bar("#60A5FA")
        slay.addWidget(self.cpu_bar)

        ram_row = QHBoxLayout()
        ram_row.addWidget(QLabel("RAM"))
        self.ram_val = QLabel("0%")
        self.ram_val.setStyleSheet("color:#A78BFA;font-weight:600;")
        ram_row.addStretch()
        ram_row.addWidget(self.ram_val)
        slay.addLayout(ram_row)
        self.ram_bar = _mini_bar("#A78BFA")
        slay.addWidget(self.ram_bar)

        net_row = QHBoxLayout()
        self.net_lbl = QLabel("↓ 0 KB/s  ↑ 0 KB/s")
        self.net_lbl.setStyleSheet("font-size:10px;color:#9CA3AF;")
        self.bat_lbl = QLabel("")
        self.bat_lbl.setStyleSheet("font-size:10px;color:#34D399;font-weight:600;")
        net_row.addWidget(self.net_lbl)
        net_row.addStretch()
        net_row.addWidget(self.bat_lbl)
        slay.addLayout(net_row)
        left.addWidget(self._register_tile("stats", "System Stats", s_inner))

        ctrl_card = _card_frame()
        clay = QVBoxLayout(ctrl_card)
        clay.setContentsMargins(10, 6, 10, 6)
        clay.setSpacing(5)

        vrow = QHBoxLayout()
        self.mute_btn = IconButton("volume", size=22, icon_size=11, tooltip="Mute Audio")
        self.mute_btn.clicked.connect(self._system.toggle_mute)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.sliderPressed.connect(lambda: setattr(self, "_vol_dragging", True))
        self.vol_slider.sliderReleased.connect(self._on_vol_release)
        self.vol_lbl = QLabel("50%")
        self.vol_lbl.setFixedWidth(30)
        self.vol_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.vol_lbl.setStyleSheet("font-size:10px;color:#9CA3AF;")
        vrow.addWidget(self.mute_btn)
        vrow.addWidget(self.vol_slider, 1)
        vrow.addWidget(self.vol_lbl)
        clay.addLayout(vrow)

        brow = QHBoxLayout()
        self.sun_btn = IconButton("sun", size=22, icon_size=11, tooltip="Display Brightness")
        self.bright_slider = QSlider(Qt.Orientation.Horizontal)
        self.bright_slider.setRange(0, 100)
        self.bright_slider.sliderPressed.connect(lambda: setattr(self, "_bright_dragging", True))
        self.bright_slider.sliderReleased.connect(self._on_bright_release)
        self.bright_lbl = QLabel("80%")
        self.bright_lbl.setFixedWidth(30)
        self.bright_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.bright_lbl.setStyleSheet("font-size:10px;color:#9CA3AF;")
        brow.addWidget(self.sun_btn)
        brow.addWidget(self.bright_slider, 1)
        brow.addWidget(self.bright_lbl)
        clay.addLayout(brow)

        self.mic_btn = QPushButton(" Mic Active")
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.setStyleSheet(
            "QPushButton{background:rgba(16,185,129,0.18);border:1px solid rgba(16,185,129,0.4);"
            "border-radius:8px;padding:3px 8px;font-size:10px;font-weight:600;color:#6EE7B7;}"
        )
        self.mic_btn.clicked.connect(self._system.toggle_mic_mute)
        clay.addWidget(self.mic_btn)
        left.addWidget(ctrl_card)

        root.addLayout(left, 1)

        # RIGHT COLUMN: Calendar (detachable) + Focus Timer (detachable) + Quick Note (detachable)
        right = QVBoxLayout()
        right.setSpacing(6)

        cal_inner = QWidget()
        cal_lay = QVBoxLayout(cal_inner)
        cal_lay.setContentsMargins(0, 0, 0, 0)
        cal_lay.setSpacing(3)
        self.cal_month_lbl = QLabel(datetime.now().strftime("%B %Y"))
        self.cal_month_lbl.setStyleSheet("font-size:10px;font-weight:700;color:#D1D5DB;")
        cal_lay.addWidget(self.cal_month_lbl)
        days_row = QHBoxLayout()
        days_row.setSpacing(3)
        self._cal_day_labels: list[QLabel] = []
        for _ in range(7):
            dl = QLabel()
            dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._cal_day_labels.append(dl)
            days_row.addWidget(dl, 1)
        cal_lay.addLayout(days_row)
        self.calendar_tile = self._register_tile("calendar", "Calendar", cal_inner)
        right.addWidget(self.calendar_tile)

        t_inner = QWidget()
        tlay = QVBoxLayout(t_inner)
        tlay.setContentsMargins(0, 0, 0, 0)
        tlay.setSpacing(4)
        t_head = QHBoxLayout()
        for mins in (25, 15, 5):
            chip = QPushButton(f"{mins}m")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet(
                "QPushButton{background:rgba(255,255,255,0.08);border:none;border-radius:6px;"
                "padding:2px 6px;font-size:10px;color:#D1D5DB;font-weight:600;}"
                "QPushButton:hover{background:rgba(255,255,255,0.16);color:#FFFFFF;}"
            )
            chip.clicked.connect(lambda _=False, m=mins: self._timer.set_preset_minutes(m))
            t_head.addWidget(chip)
        t_head.addStretch()
        tlay.addLayout(t_head)

        t_body = QHBoxLayout()
        self.timer_lbl = QLabel("25:00")
        self.timer_lbl.setStyleSheet("font-size:20px;font-weight:700;color:#F9FAFB;")
        t_body.addWidget(self.timer_lbl)
        t_body.addStretch()
        self.timer_toggle = QPushButton("Start")
        self.timer_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_timer_btn_style(False)
        self.timer_toggle.clicked.connect(self._timer.toggle)

        self.timer_reset = QPushButton("Reset")
        self.timer_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timer_reset.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.08);border:none;border-radius:8px;padding:4px 9px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.16);}"
        )
        self.timer_reset.clicked.connect(self._timer.reset)
        t_body.addWidget(self.timer_toggle)
        t_body.addWidget(self.timer_reset)
        tlay.addLayout(t_body)
        self.timer_bar = _mini_bar(self._accent)
        self.timer_bar.setValue(100)
        tlay.addWidget(self.timer_bar)
        right.addWidget(self._register_tile("timer", "Focus Timer", t_inner))

        n_inner = QWidget()
        nlay = QVBoxLayout(n_inner)
        nlay.setContentsMargins(0, 0, 0, 0)
        nlay.setSpacing(2)
        self.note_edit = QPlainTextEdit()
        self.note_edit.setPlaceholderText("Jot down a quick reminder or scratch note...")
        self.note_edit.setPlainText(self._notes.load())
        self._note_save_timer = QTimer(self)
        self._note_save_timer.setSingleShot(True)
        self._note_save_timer.setInterval(400)
        self._note_save_timer.timeout.connect(
            lambda: self._notes.save(self.note_edit.toPlainText())
        )
        self.note_edit.textChanged.connect(self._note_save_timer.start)
        nlay.addWidget(self.note_edit, 1)
        right.addWidget(self._register_tile("note", "Quick Note", n_inner), 1)

        root.addLayout(right, 1)

        self._system.stats_updated.connect(self._on_stats)
        self._timer.ticked.connect(self._on_timer_tick)
        self._timer.finished.connect(self._on_timer_finished)
        self._weather.weather_updated.connect(self._on_weather)
        self._on_weather(self._weather.latest)
        self._refresh_calendar()

    def _register_tile(self, kind: str, title: str, inner: QWidget) -> DetachableTile:
        tile = DetachableTile(kind, title, inner)
        tile.detach_requested.connect(self.detach_requested.emit)
        tile.return_requested.connect(self.return_requested.emit)
        tile.drag_active.connect(self.drag_active.emit)
        self._tiles[kind] = tile
        return tile

    def sync_detached_states(self, detached_kinds: set[str]) -> None:
        for kind, tile in self._tiles.items():
            tile.set_detached(kind in detached_kinds)

    def set_calendar_visible(self, visible: bool) -> None:
        self.calendar_tile.setVisible(visible)

    def _refresh_calendar(self) -> None:
        today = datetime.now().date()
        self.cal_month_lbl.setText(today.strftime("%B %Y").upper())
        monday = today - timedelta(days=today.weekday())
        for i, lbl in enumerate(self._cal_day_labels):
            d = monday + timedelta(days=i)
            dow = d.strftime("%a")[:2]
            lbl.setText(f"{dow}\n{d.day}")
            if d == today:
                lbl.setStyleSheet(
                    f"background:{self._accent};color:#FFFFFF;border-radius:7px;"
                    "padding:2px 0;font-size:9px;font-weight:700;"
                )
            else:
                lbl.setStyleSheet(
                    "background:rgba(255,255,255,0.04);color:#D1D5DB;border-radius:7px;"
                    "padding:2px 0;font-size:9px;font-weight:600;"
                )

    def set_accent(self, color: str) -> None:
        self._accent = color
        self.timer_bar.setStyleSheet(
            f"QProgressBar{{background:rgba(255,255,255,0.10);border:none;border-radius:2px;}}"
            f"QProgressBar::chunk{{background:{color};border-radius:2px;}}"
        )
        self._apply_timer_btn_style(self._timer.is_running)
        self._refresh_calendar()

    def _apply_timer_btn_style(self, running: bool) -> None:
        bg = "#F59E0B" if running else self._accent
        self.timer_toggle.setStyleSheet(
            f"QPushButton{{background:{bg};border:none;border-radius:8px;padding:4px 11px;"
            "font-weight:600;color:white;}"
        )

    def _on_weather(self, info: WeatherInfo) -> None:
        self.weather_temp_lbl.setText(info.formatted_temp())
        if info.available:
            self.weather_cond_lbl.setText(f"{info.city} · {info.condition}")
            self.weather_range_lbl.setText(info.formatted_range())
        else:
            self.weather_cond_lbl.setText(datetime.now().strftime("%A · %d %b"))
            self.weather_range_lbl.setText("Weather offline")

    def _on_stats(self, stats: SystemStats) -> None:
        self.cpu_val.setText(f"{stats.cpu_percent:.0f}%")
        self.cpu_bar.setValue(int(stats.cpu_percent))
        self.ram_val.setText(f"{stats.ram_percent:.0f}% ({stats.ram_used_gb:.1f}G)")
        self.ram_bar.setValue(int(stats.ram_percent))
        self.net_lbl.setText(f"↓ {stats.net_down_kbps:.0f} KB/s  ↑ {stats.net_up_kbps:.0f} KB/s")
        if stats.has_battery:
            chg = " ⚡" if stats.battery_plugged else ""
            self.bat_lbl.setText(f"{stats.battery_percent}%{chg}")
        else:
            self.bat_lbl.setText("AC")

        if not self._vol_dragging:
            self.vol_slider.blockSignals(True)
            self.vol_slider.setValue(stats.volume_percent)
            self.vol_slider.blockSignals(False)
            self.vol_lbl.setText("Mute" if stats.is_muted else f"{stats.volume_percent}%")
        self.mute_btn.set_icon("volume", "#FCA5A5" if stats.is_muted else "#F4F6FA")

        self.bright_slider.setEnabled(stats.has_brightness)
        if not self._bright_dragging:
            self.bright_slider.blockSignals(True)
            self.bright_slider.setValue(stats.brightness_percent)
            self.bright_slider.blockSignals(False)
            self.bright_lbl.setText(f"{stats.brightness_percent}%" if stats.has_brightness else "N/A")

        if not stats.has_mic:
            self.mic_btn.setText(" No Mic Detected")
            self.mic_btn.setEnabled(False)
        elif stats.mic_muted:
            self.mic_btn.setEnabled(True)
            self.mic_btn.setText(" Mic Muted (Ctrl+Alt+M)")
            self.mic_btn.setStyleSheet(
                "QPushButton{background:rgba(239,68,68,0.22);border:1px solid rgba(239,68,68,0.45);"
                "border-radius:8px;padding:3px 8px;font-size:10px;font-weight:600;color:#FCA5A5;}"
            )
        else:
            self.mic_btn.setEnabled(True)
            self.mic_btn.setText(" Mic Live (Ctrl+Alt+M)")
            self.mic_btn.setStyleSheet(
                "QPushButton{background:rgba(16,185,129,0.18);border:1px solid rgba(16,185,129,0.4);"
                "border-radius:8px;padding:3px 8px;font-size:10px;font-weight:600;color:#6EE7B7;}"
            )

    def _on_vol_release(self) -> None:
        self._vol_dragging = False
        self._system.set_volume(self.vol_slider.value())

    def _on_bright_release(self) -> None:
        self._bright_dragging = False
        self._system.set_brightness(self.bright_slider.value())

    def _on_timer_tick(self, remaining: int, total: int, running: bool) -> None:
        self.timer_lbl.setText(format_seconds(remaining))
        self.timer_toggle.setText("Pause" if running else "Start")
        self._apply_timer_btn_style(running)
        pct = int(round((remaining / max(1, total)) * 100))
        self.timer_bar.setValue(pct)

    def _on_timer_finished(self) -> None:
        QApplication.beep()
        self.timer_lbl.setText("Done!")
