"""Main Notch / Dynamic Island overlay window with 120 FPS spring physics, per-tab morphing, and full NotchPixel-style customization."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import time
from datetime import datetime

from PySide6.QtCore import (
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QDragEnterEvent,
    QDropEvent,
    QEnterEvent,
    QGuiApplication,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from notchflow.config import AppConfig
from notchflow.services.clipboard_service import ClipboardService
from notchflow.services.media_service import MediaInfo, MediaService
from notchflow.services.notes_service import NotesService
from notchflow.services.shelf_service import ShelfService
from notchflow.services.system_service import SystemService, SystemStats, is_foreground_fullscreen
from notchflow.services.timer_service import TimerService, format_seconds
from notchflow.services.weather_service import WeatherService
from notchflow.ui.floating_widget import FloatingWidgetManager
from notchflow.ui.tabs.clipboard_tab import ClipboardTab
from notchflow.ui.tabs.media_tab import MediaTab
from notchflow.ui.tabs.mirror_tab import MirrorTab
from notchflow.ui.tabs.settings_tab import SettingsTab
from notchflow.ui.tabs.shelf_tab import ShelfTab
from notchflow.ui.tabs.widgets_tab import WidgetsTab
from notchflow.ui.theme import build_stylesheet, draw_icon, menu_stylesheet
from notchflow.ui.widgets import (
    AudioVisualizer,
    IconButton,
    RoundedPixmapLabel,
    SmoothStackedWidget,
    SpringValue,
)

_WM_NCHITTEST = 0x0084
_WM_HOTKEY = 0x0312
_HTTRANSPARENT = -1

_HOTKEY_MIC_MUTE_ID = 0x4E46
_HOTKEY_TOGGLE_ID = 0x4E47
_HOTKEY_CLIPBOARD_ID = 0x4E48

_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_NOREPEAT = 0x4000
_VK_M = 0x4D
_VK_SPACE = 0x20
_VK_V = 0x56

_SHADOW_PAD = 20


class NotchWindow(QWidget):
    quit_requested = Signal()

    def __init__(
        self,
        config: AppConfig,
        media_service: MediaService,
        system_service: SystemService,
        clipboard_service: ClipboardService,
        shelf_service: ShelfService,
        timer_service: TimerService,
        notes_service: NotesService,
        weather_service: WeatherService | None = None,
        widget_manager: FloatingWidgetManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._media = media_service
        self._system = system_service
        self._clipboard = clipboard_service
        self._shelf = shelf_service
        self._timer = timer_service
        self._notes = notes_service
        self._weather = weather_service or WeatherService(config.weather_city, config.weather_unit, self)
        self._widget_mgr = widget_manager or FloatingWidgetManager(
            config, system_service, timer_service, notes_service, self._weather, self
        )

        self._expanded = False
        self._pinned_open = False
        self._hidden_for_fs = False
        self._in_fullscreen = False
        self._modal_open = False
        self._grace_until = 0.0
        self._registered_hotkeys: set[int] = set()

        self._media_info = MediaInfo()
        self._sys_stats = SystemStats()
        self._timer_running = False
        self._timer_rem = 25 * 60
        self._toast_text = ""
        self._toast_color = "#6EE7B7"
        self._toast_until = 0.0
        self._hud_percent: int | None = None
        self._hud_bar_color = "#3B82F6"
        self._vol_cache: int | None = None

        init_w, init_h = self._target_tab_size(0)
        self._expand_spring = SpringValue(0.0, stiffness=350.0, damping=27.0)
        self._width_spring = SpringValue(float(init_w), stiffness=310.0, damping=29.0)
        self._height_spring = SpringValue(float(init_h), stiffness=310.0, damping=29.0)
        self._pill_spring = SpringValue(0.0, stiffness=280.0, damping=28.0)
        self._hover_spring = SpringValue(0.0, stiffness=380.0, damping=30.0)
        self._last_frame_t = time.monotonic()

        self._frame_timer = QTimer(self)
        self._frame_timer.setInterval(8)
        self._frame_timer.timeout.connect(self._on_spring_frame)

        self._drag_origin_global: QPoint | None = None
        self._drag_start_x_off = 0
        self._drag_start_y_off = 10
        self._drag_moved = False
        self._dragging_pos = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAcceptDrops(True)
        self.setStyleSheet(build_stylesheet(self._cfg.accent_color))

        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.timeout.connect(self.expand)

        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.timeout.connect(self._maybe_collapse)

        self._build_ui()
        self._connect_signals()
        self._sync_canvas_geometry()
        self._layout_children()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._tick_clock_and_fullscreen)
        self._clock_timer.start()
        self._refresh_collapsed_bar()

    def _build_ui(self) -> None:
        self.collapsed_widget = QWidget(self)
        self.collapsed_widget.setCursor(Qt.CursorShape.PointingHandCursor)
        clay = QHBoxLayout(self.collapsed_widget)
        clay.setContentsMargins(6, 0, 6, 0)
        clay.setSpacing(6)

        self.mini_art = RoundedPixmapLabel(size=18, radius=5)
        self.mini_art.setVisible(False)
        clay.addWidget(self.mini_art)

        self.dot_indicator = QLabel("●")
        self.dot_indicator.setStyleSheet(f"color: {self._cfg.accent_color}; font-size: 8px;")
        clay.addWidget(self.dot_indicator)

        self.mini_label = QLabel("NotchFlow")
        self.mini_label.setStyleSheet("color: #F3F4F6; font-size: 11px; font-weight: 600;")
        clay.addWidget(self.mini_label, 1)

        self.hud_bar = QProgressBar()
        self.hud_bar.setRange(0, 100)
        self.hud_bar.setTextVisible(False)
        self.hud_bar.setFixedSize(64, 5)
        self.hud_bar.setVisible(False)
        clay.addWidget(self.hud_bar)

        self.mini_badge = QLabel("")
        self.mini_badge.setVisible(False)
        self.mini_badge.setStyleSheet(
            "background: rgba(59,130,246,0.28); color: #93C5FD; "
            "border-radius: 6px; padding: 1px 5px; font-size: 9px; font-weight: 700;"
        )
        clay.addWidget(self.mini_badge)

        self.mini_vis = AudioVisualizer(
            bar_count=5,
            color=self._cfg.accent_color,
            bar_width=2,
            gap=2,
            max_height=12,
            style=self._cfg.visualizer_style,
        )
        self.mini_vis.setVisible(False)
        clay.addWidget(self.mini_vis)

        self.expanded_widget = QWidget(self)
        self.expanded_widget.setVisible(False)
        self._exp_opacity: QGraphicsOpacityEffect | None = None

        elay = QVBoxLayout(self.expanded_widget)
        elay.setContentsMargins(0, 3, 0, 2)
        elay.setSpacing(4)

        nav = QHBoxLayout()
        nav.setContentsMargins(8, 2, 8, 0)
        nav.setSpacing(4)

        self.drag_handle = QLabel()
        self.drag_handle.setFixedSize(22, 24)
        self.drag_handle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drag_handle.setPixmap(draw_icon("drag", "#6B7280", 13).pixmap(13, 13))
        self.drag_handle.setCursor(Qt.CursorShape.SizeAllCursor)
        self.drag_handle.setToolTip("Drag to reposition NotchFlow")
        nav.addWidget(self.drag_handle)

        nav.addStretch()

        self._nav_buttons: list[tuple[QPushButton, str]] = []
        nav_specs = [
            ("music", "Now Playing"),
            ("shelf", "File Shelf"),
            ("clipboard", "Clipboard History"),
            ("widgets", "Widgets, Weather & Calendar"),
            ("camera", "Quick Camera Mirror"),
        ]
        for idx, (icon_name, tooltip) in enumerate(nav_specs):
            btn = QPushButton()
            btn.setFixedSize(30, 24)
            btn.setToolTip(tooltip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self.switch_tab(i))
            self._nav_buttons.append((btn, icon_name))
            nav.addWidget(btn)
        self._nav_buttons[4][0].setVisible(self._cfg.mirror_enabled)

        nav.addStretch()

        self.pin_btn = IconButton("pin", size=24, icon_size=11, tooltip="Keep Notch Expanded")
        self.pin_btn.clicked.connect(self._toggle_pin)
        nav.addWidget(self.pin_btn)

        self.settings_btn = IconButton(
            "settings", size=24, icon_size=12, tooltip="Customize & Settings"
        )
        self.settings_btn.clicked.connect(lambda: self.switch_tab(5))
        nav.addWidget(self.settings_btn)

        elay.addLayout(nav)

        self.stack = SmoothStackedWidget()
        self.media_tab = MediaTab(self._media, self._system)
        self.media_tab.set_visualizer_style(self._cfg.visualizer_style)
        self.shelf_tab = ShelfTab(self._shelf)
        self.clipboard_tab = ClipboardTab(self._clipboard, self._cfg.accent_color)
        self.widgets_tab = WidgetsTab(
            self._system, self._timer, self._notes, self._weather, self._cfg.accent_color
        )
        self.widgets_tab.set_calendar_visible(self._cfg.calendar_enabled)
        self.mirror_tab = MirrorTab(self._shelf)
        self.settings_tab = SettingsTab(self._cfg)

        self.stack.addWidget(self.media_tab)
        self.stack.addWidget(self.shelf_tab)
        self.stack.addWidget(self.clipboard_tab)
        self.stack.addWidget(self.widgets_tab)
        self.stack.addWidget(self.mirror_tab)
        self.stack.addWidget(self.settings_tab)

        elay.addWidget(self.stack, 1)
        self._update_nav_styles(0)

    def _connect_signals(self) -> None:
        self._media.media_updated.connect(self._on_media_updated)
        self._system.stats_updated.connect(self._on_system_updated)
        self._system.volume_changed.connect(self._on_volume_hud)
        self._system.charging_changed.connect(self._on_charging_hud)
        self._timer.ticked.connect(self._on_timer_ticked)
        self._shelf.shelf_changed.connect(self._refresh_collapsed_bar)
        self.shelf_tab.modal_active.connect(self._set_modal_active)
        self.mirror_tab.modal_active.connect(self._set_modal_active)
        self.settings_tab.modal_active.connect(self._set_modal_active)
        self.settings_tab.config_changed.connect(self._on_config_changed)
        self.settings_tab.quit_requested.connect(self.quit_requested.emit)
        self.widgets_tab.detach_requested.connect(self._on_detach_widget)
        self.widgets_tab.return_requested.connect(self._widget_mgr.return_widget)
        self.widgets_tab.drag_active.connect(self._set_modal_active)
        self._widget_mgr.detached_changed.connect(self._sync_detached_tiles)
        self._sync_detached_tiles()

    def _on_detach_widget(self, kind: str, pos: object) -> None:
        self._widget_mgr.detach_widget(kind, pos)

    def _sync_detached_tiles(self) -> None:
        detached = {k for k in self._cfg.detached_widgets if self._widget_mgr.is_detached(k)}
        self.widgets_tab.sync_detached_states(detached)

    def _sync_hotkeys(self) -> None:
        if not self.isVisible():
            return
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        desired = {
            _HOTKEY_MIC_MUTE_ID: (_VK_M, self._cfg.hotkey_mic_mute),
            _HOTKEY_TOGGLE_ID: (_VK_SPACE, self._cfg.hotkey_toggle_notch),
            _HOTKEY_CLIPBOARD_ID: (_VK_V, self._cfg.hotkey_clipboard),
        }
        for hk_id, (vk, enabled) in desired.items():
            if enabled and hk_id not in self._registered_hotkeys:
                try:
                    if user32.RegisterHotKey(hwnd, hk_id, _MOD_CONTROL | _MOD_ALT | _MOD_NOREPEAT, vk):
                        self._registered_hotkeys.add(hk_id)
                except Exception:
                    pass
            elif not enabled and hk_id in self._registered_hotkeys:
                try:
                    user32.UnregisterHotKey(hwnd, hk_id)
                except Exception:
                    pass
                self._registered_hotkeys.discard(hk_id)

    def _unregister_all_hotkeys(self) -> None:
        if not self._registered_hotkeys:
            return
        try:
            hwnd = int(self.winId())
            for hk_id in list(self._registered_hotkeys):
                ctypes.windll.user32.UnregisterHotKey(hwnd, hk_id)
        except Exception:
            pass
        self._registered_hotkeys.clear()

    def showEvent(self, event: object) -> None:
        super().showEvent(event)
        self._sync_hotkeys()

    def closeEvent(self, event: object) -> None:
        self.mirror_tab.set_active(False)
        self._widget_mgr.close_all()
        self._unregister_all_hotkeys()
        super().closeEvent(event)

    def changeEvent(self, event: object) -> None:
        super().changeEvent(event)
        # Support "click_outside" collapse trigger when window loses activation
        if (
            self._expanded
            and self._cfg.collapse_trigger == "click_outside"
            and not self._pinned_open
            and not self._modal_open
            and not self._dragging_pos
            and time.monotonic() >= self._grace_until
            and QApplication.activePopupWidget() is None
            and not self.isActiveWindow()
            and not self._cursor_inside()
        ):
            self.collapse()

    def nativeEvent(self, eventType: object, message: object) -> tuple[bool, int]:
        if eventType == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == _WM_NCHITTEST:
                local = self.mapFromGlobal(QCursor.pos())
                if not self._visual_hit_rect().contains(QPointF(local)):
                    return True, _HTTRANSPARENT
            elif msg.message == _WM_HOTKEY:
                if msg.wParam == _HOTKEY_MIC_MUTE_ID:
                    self._handle_global_mic_hotkey()
                    return True, 0
                if msg.wParam == _HOTKEY_TOGGLE_ID:
                    self.toggle_expand()
                    return True, 0
                if msg.wParam == _HOTKEY_CLIPBOARD_ID:
                    self.expand(2)
                    self.activateWindow()
                    return True, 0
        return super().nativeEvent(eventType, message)

    def _handle_global_mic_hotkey(self) -> None:
        new_muted = not self._sys_stats.mic_muted
        self._system.toggle_mic_mute()
        if new_muted:
            self._show_pill_toast("Mic Muted", "#FCA5A5")
        else:
            self._show_pill_toast("Mic Live", "#6EE7B7")

    def _show_pill_toast(
        self,
        text: str,
        color: str,
        duration_sec: float = 1.8,
        hud_percent: int | None = None,
    ) -> None:
        self._toast_text = text
        self._toast_color = color
        self._hud_percent = hud_percent
        self._hud_bar_color = color
        self._toast_until = time.monotonic() + duration_sec
        self._refresh_collapsed_bar()

    def _on_volume_hud(self, vol: int, muted: bool) -> None:
        self._vol_cache = vol
        if not self._cfg.hud_volume_enabled or self._expanded:
            return
        if muted:
            self._show_pill_toast("Muted", "#FCA5A5", 1.7, 0)
        else:
            self._show_pill_toast(f"Vol {vol}%", self._active_accent(), 1.7, vol)

    def _on_charging_hud(self, plugged: bool, pct: int) -> None:
        if not self._cfg.hud_charging_enabled or self._expanded:
            return
        if plugged:
            self._show_pill_toast(f"⚡ {pct}%", "#34D399", 2.2, pct)
        else:
            self._show_pill_toast(f"Battery {pct}%", "#FBBF24", 1.8, pct)

    def _set_modal_active(self, active: bool) -> None:
        self._modal_open = active
        if active:
            self._collapse_timer.stop()
        else:
            self._grace_until = time.monotonic() + 1.4
            if (
                self._expanded
                and not self._pinned_open
                and self._cfg.collapse_trigger == "leave"
            ):
                self._collapse_timer.start(1450)

    # --- Per-Tab Dynamic Dimensions & Spring Engine ---

    def _target_tab_size(self, tab_index: int) -> tuple[int, int]:
        base_w = max(380, int(self._cfg.expanded_width))
        base_h = max(200, int(self._cfg.expanded_height))
        if tab_index == 0:  # Media
            return max(360, base_w - 64), max(172, base_h - 56)
        if tab_index == 1:  # File Shelf
            return base_w, max(214, base_h - 16)
        if tab_index == 2:  # Clipboard History
            return base_w, max(250, base_h + 10)
        if tab_index == 3:  # Widgets Bento
            return max(460, base_w + 26), max(316, base_h + 74)
        if tab_index == 4:  # Camera Mirror
            return max(380, base_w - 40), max(230, base_h - 6)
        # Settings with sidebar
        return max(548, base_w + 88), max(340, base_h + 98)

    def _ensure_spring_loop(self) -> None:
        if not self._frame_timer.isActive():
            self._last_frame_t = time.monotonic()
            self._frame_timer.start()

    def _on_spring_frame(self) -> None:
        now = time.monotonic()
        dt = now - self._last_frame_t
        self._last_frame_t = now

        a1 = self._expand_spring.step(dt)
        a2 = self._width_spring.step(dt)
        a3 = self._height_spring.step(dt)
        a4 = self._pill_spring.step(dt)
        a5 = self._hover_spring.step(dt)

        self._layout_children()
        self.update()

        if not (a1 or a2 or a3 or a4 or a5):
            self._frame_timer.stop()
            self._on_springs_settled()

    def _on_springs_settled(self) -> None:
        if not self._expanded and self._expand_spring.value <= 0.02:
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self._refresh_collapsed_bar()
        elif self._expanded and self._exp_opacity is not None:
            self.expanded_widget.setGraphicsEffect(None)
            self._exp_opacity = None

    def get_expand_progress(self) -> float:
        return self._expand_spring.value

    def set_expand_progress(self, value: float) -> None:
        self._expand_spring.snap(float(value))
        self._expanded = value >= 0.5
        tw, th = self._target_tab_size(self.stack.currentIndex())
        self._width_spring.snap(float(tw))
        self._height_spring.snap(float(th))
        self._layout_children()
        if value >= 0.99 and self._exp_opacity is not None:
            self.expanded_widget.setGraphicsEffect(None)
            self._exp_opacity = None
        self.update()

    def _target_screen_geo(self) -> QRect:
        screens = QGuiApplication.screens()
        if not screens:
            return QRect(0, 0, 1920, 1080)
        idx = self._cfg.monitor_index
        if idx < 0 or idx >= len(screens):
            idx = 0
        return screens[idx].geometry()

    def _target_screen_dpr(self) -> float:
        screens = QGuiApplication.screens()
        if not screens:
            return 1.0
        idx = self._cfg.monitor_index
        if idx < 0 or idx >= len(screens):
            idx = 0
        return float(screens[idx].devicePixelRatio() or 1.0)

    def _ear_size(self, progress: float) -> float:
        if self._cfg.style != "notch":
            return 0.0
        p_clamped = max(0.0, min(1.08, progress))
        return 9.0 + 4.5 * p_clamped

    def _sync_canvas_geometry(self) -> None:
        geo = self._target_screen_geo()
        max_tab_w = max(self._target_tab_size(i)[0] for i in range(6))
        max_tab_h = max(self._target_tab_size(i)[1] for i in range(6))
        max_ear = 16

        canvas_w = max(max_tab_w + 50, self._cfg.collapsed_width + 90) + max_ear * 2 + _SHADOW_PAD * 2
        canvas_h = max(max_tab_h + 30, self._cfg.collapsed_height + 20) + max(0, self._cfg.y_offset) + _SHADOW_PAD + 12

        half_card = (max_tab_w + max_ear * 2) // 2
        cx = geo.x() + geo.width() // 2 + self._cfg.x_offset
        cx = max(geo.x() + half_card, min(geo.x() + geo.width() - half_card, cx))
        self.setGeometry(cx - canvas_w // 2, geo.y(), canvas_w, canvas_h)

    def _apply_geometry(self, _progress: float = 0.0) -> None:
        self._sync_canvas_geometry()
        self._layout_children()
        self.update()

    def _visual_geometry(self) -> tuple[QRectF, float]:
        p = self._expand_spring.value
        hover_w = 8.0 * self._hover_spring.value * max(0.0, 1.0 - p * 3.0)
        hover_h = 2.0 * self._hover_spring.value * max(0.0, 1.0 - p * 3.0)

        cw = float(self._cfg.collapsed_width) + self._pill_spring.value + hover_w
        ch = float(self._cfg.collapsed_height) + hover_h
        ew = self._width_spring.value
        eh = self._height_spring.value

        body_w = max(120.0, cw + (ew - cw) * p)
        body_h = max(24.0, ch + (eh - ch) * p)
        ear = self._ear_size(p)
        total_w = body_w + ear * 2.0

        local_x = (self.width() - total_w) / 2.0
        local_y = 0.0 if self._cfg.style == "notch" else float(max(2, min(100, self._cfg.y_offset)))
        return QRectF(local_x, local_y, total_w, body_h), ear

    def _visual_hit_rect(self) -> QRectF:
        rect, _ = self._visual_geometry()
        return rect.adjusted(-3.0, 0.0 if self._cfg.style == "notch" else -3.0, 3.0, 3.0)

    def _layout_children(self) -> None:
        p = self._expand_spring.value
        rect, ear = self._visual_geometry()
        body_x = round(rect.x() + ear)
        body_w = max(80, round(rect.width() - ear * 2.0))
        local_y = round(rect.y())

        if p < 0.25:
            self.collapsed_widget.setVisible(True)
            self.expanded_widget.setVisible(False)
            ch = max(20, round(rect.height()) - 6)
            self.collapsed_widget.setGeometry(body_x + 8, local_y + 3, max(60, body_w - 16), ch)
        else:
            self.collapsed_widget.setVisible(False)
            self.expanded_widget.setVisible(True)

            ew = max(200, round(self._width_spring.value) - 16)
            eh = max(140, round(self._height_spring.value) - 10)
            slide_y = round(7.0 * max(0.0, 1.0 - p))
            ex = round((self.width() - ew) / 2.0)
            ey = local_y + 3 + slide_y
            self.expanded_widget.setGeometry(ex, ey, ew, eh)

            if p >= 0.985 and self._expand_spring.is_settled:
                if self._exp_opacity is not None:
                    self.expanded_widget.setGraphicsEffect(None)
                    self._exp_opacity = None
            else:
                if self._exp_opacity is None:
                    self._exp_opacity = QGraphicsOpacityEffect(self.expanded_widget)
                    self.expanded_widget.setGraphicsEffect(self._exp_opacity)
                alpha = max(0.0, min(1.0, (p - 0.25) / 0.50))
                self._exp_opacity.setOpacity(alpha)

    def _animate_pill_width(self, target_extra: float) -> None:
        if abs(self._pill_spring.target - target_extra) < 0.5:
            return
        self._pill_spring.target = target_extra
        self._ensure_spring_loop()

    def expand(self, tab_index: int | None = None) -> None:
        if tab_index is not None:
            self.switch_tab(tab_index)
        else:
            tw, th = self._target_tab_size(self.stack.currentIndex())
            self._width_spring.target = float(tw)
            self._height_spring.target = float(th)
            self.mirror_tab.set_active(self.stack.currentIndex() == 4)
        if self._expanded:
            self._ensure_spring_loop()
            return
        self._expanded = True
        self._collapse_timer.stop()
        self._hover_spring.target = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

        self._expand_spring.set_params(stiffness=350.0, damping=27.0)
        self._expand_spring.target = 1.0
        self._ensure_spring_loop()

    def collapse(self, force: bool = False) -> None:
        if self._pinned_open and not force:
            return
        if not self._expanded:
            return
        self._expanded = False
        self.mirror_tab.set_active(False)
        self._hover_timer.stop()
        self._collapse_timer.stop()
        self._hover_spring.target = 0.0

        self._expand_spring.set_params(stiffness=415.0, damping=40.5)
        self._expand_spring.target = 0.0
        self._ensure_spring_loop()

    def toggle_expand(self) -> None:
        if self._expanded:
            self.collapse(force=True)
        else:
            self.expand()

    def _cursor_inside(self) -> bool:
        local = self.mapFromGlobal(QCursor.pos())
        return self._visual_hit_rect().contains(QPointF(local))

    def _can_auto_collapse(self) -> bool:
        if self._pinned_open or self._modal_open or self._dragging_pos:
            return False
        if QApplication.activePopupWidget() is not None:
            return False
        if time.monotonic() < self._grace_until:
            return False
        if self._cursor_inside():
            return False
        return True

    def _maybe_collapse(self) -> None:
        if self._cfg.collapse_trigger == "click_outside":
            return
        if QApplication.activePopupWidget() is not None or self._modal_open or self._dragging_pos:
            self._collapse_timer.start(350)
            return
        remaining_grace = self._grace_until - time.monotonic()
        if remaining_grace > 0:
            self._collapse_timer.start(int(remaining_grace * 1000) + 80)
            return
        if self._can_auto_collapse():
            self.collapse()

    def switch_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self._update_nav_styles(index)
        self.mirror_tab.set_active(index == 4)
        tw, th = self._target_tab_size(index)
        self._width_spring.target = float(tw)
        self._height_spring.target = float(th)
        if not self._expanded:
            self.expand()
        else:
            self._ensure_spring_loop()

    def _active_accent(self) -> str:
        if (
            self._cfg.custom_accent_from_art
            and self._media_info.available
            and self.mini_art.dominant_color is not None
        ):
            return self.mini_art.dominant_color.name()
        return self._cfg.accent_color

    def _update_nav_styles(self, active_idx: int) -> None:
        accent = self._active_accent()
        for idx, (btn, icon_name) in enumerate(self._nav_buttons):
            if idx == active_idx:
                btn.setIcon(draw_icon(icon_name, "#FFFFFF", 14))
                btn.setStyleSheet(
                    f"QPushButton{{background:{accent};border:1px solid rgba(255,255,255,0.20);"
                    "border-radius:9px;}"
                )
            else:
                btn.setIcon(draw_icon(icon_name, "#9CA3AF", 14))
                btn.setStyleSheet(
                    "QPushButton{background:rgba(255,255,255,0.05);border:1px solid transparent;"
                    "border-radius:9px;}"
                    "QPushButton:hover{background:rgba(255,255,255,0.13);}"
                )

        if active_idx == 5:
            self.settings_btn.set_bg(accent, accent)
            self.settings_btn.set_icon("settings", "#FFFFFF")
        else:
            self.settings_btn.set_bg("rgba(255,255,255,0.07)", "rgba(255,255,255,0.16)")
            self.settings_btn.set_icon("settings", "#D1D5DB")

    def _toggle_pin(self) -> None:
        self._pinned_open = not self._pinned_open
        accent = self._active_accent()
        if self._pinned_open:
            self.pin_btn.set_bg(accent, accent)
            self.pin_btn.set_icon("pin", "#FFFFFF")
        else:
            self.pin_btn.set_bg("rgba(255,255,255,0.07)", "rgba(255,255,255,0.16)")
            self.pin_btn.set_icon("pin", "#D1D5DB")

    def set_style_mode(self, style: str) -> None:
        self._cfg.style = "island" if style == "island" else "notch"
        self._cfg.save()
        self.settings_tab.sync_from_config()
        self._on_config_changed()

    def center_position(self) -> None:
        self._cfg.x_offset = 0
        self._cfg.y_offset = 10
        self._cfg.save()
        self.settings_tab.sync_from_config()
        self._sync_canvas_geometry()
        self._layout_children()
        self.update()

    # --- Live State Updates ---

    def _on_media_updated(self, info: MediaInfo) -> None:
        self._media_info = info
        self._refresh_collapsed_bar()
        if self._cfg.custom_accent_from_art:
            accent = self._active_accent()
            self.media_tab.set_accent(accent)
            self.mini_vis.set_color(accent)
            self._update_nav_styles(self.stack.currentIndex())

    def _on_system_updated(self, stats: SystemStats) -> None:
        self._sys_stats = stats
        if self._vol_cache is None:
            self._vol_cache = stats.volume_percent
        if not self._expanded:
            self._refresh_collapsed_bar()

    def _on_timer_ticked(self, remaining: int, total: int, running: bool) -> None:
        self._timer_rem = remaining
        self._timer_running = running
        self._refresh_collapsed_bar()

    def _on_config_changed(self) -> None:
        self._grace_until = max(self._grace_until, time.monotonic() + 0.9)
        accent = self._active_accent()
        self.setStyleSheet(build_stylesheet(accent))
        self.media_tab.set_accent(accent)
        self.media_tab.set_visualizer_style(self._cfg.visualizer_style)
        self.mini_vis.set_style(self._cfg.visualizer_style)
        self.mini_vis.set_color(accent)
        self.clipboard_tab.set_accent(accent)
        self.widgets_tab.set_accent(accent)
        self.widgets_tab.set_calendar_visible(self._cfg.calendar_enabled)
        self._nav_buttons[4][0].setVisible(self._cfg.mirror_enabled)
        if not self._cfg.mirror_enabled and self.stack.currentIndex() == 4:
            self.switch_tab(0)
        self.dot_indicator.setStyleSheet(f"color: {accent}; font-size: 8px;")
        if self._pinned_open:
            self.pin_btn.set_bg(accent, accent)

        self._weather.set_preferences(self._cfg.weather_city, self._cfg.weather_unit)
        self._widget_mgr.sync_all()
        self._clipboard.configure(
            self._cfg.max_clipboard_items,
            self._cfg.clip_capture_images,
            self._cfg.clip_capture_files,
        )
        self._sync_hotkeys()

        tw, th = self._target_tab_size(self.stack.currentIndex())
        self._width_spring.target = float(tw)
        self._height_spring.target = float(th)
        self._ensure_spring_loop()

        self._update_nav_styles(self.stack.currentIndex())
        self._sync_canvas_geometry()
        self._layout_children()
        self._refresh_collapsed_bar()
        self.update()

    def _tick_clock_and_fullscreen(self) -> None:
        geo = self._target_screen_geo()
        dpr = self._target_screen_dpr()
        self._in_fullscreen = is_foreground_fullscreen(geo, int(self.winId()), dpr)

        if self._cfg.fullscreen_mode == "hide" and not self._expanded:
            if self._in_fullscreen and not self._hidden_for_fs:
                self._hidden_for_fs = True
                self.hide()
            elif not self._in_fullscreen and self._hidden_for_fs:
                self._hidden_for_fs = False
                self.show()
        elif self._hidden_for_fs:
            self._hidden_for_fs = False
            self.show()

        if not self._expanded:
            self._refresh_collapsed_bar()

    def _refresh_collapsed_bar(self) -> None:
        now = time.monotonic()
        if now < self._toast_until and self._toast_text:
            self.mini_art.setVisible(False)
            self.dot_indicator.setVisible(True)
            self.dot_indicator.setStyleSheet(f"color: {self._toast_color}; font-size: 8px;")
            self.mini_badge.setVisible(False)
            self.mini_vis.setVisible(False)
            self.mini_vis.set_active(False)
            self.mini_label.setText(self._toast_text)
            if self._hud_percent is not None:
                self.hud_bar.setVisible(True)
                self.hud_bar.setValue(max(0, min(100, self._hud_percent)))
                self.hud_bar.setStyleSheet(
                    f"QProgressBar{{background:rgba(255,255,255,0.14);border:none;border-radius:2px;}}"
                    f"QProgressBar::chunk{{background:{self._hud_bar_color};border-radius:2px;}}"
                )
                extra = 48.0
            else:
                self.hud_bar.setVisible(False)
                extra = 0.0
            if not self._expanded:
                self._animate_pill_width(extra)
            return

        self.hud_bar.setVisible(False)
        self._hud_percent = None
        accent = self._active_accent()
        self.dot_indicator.setStyleSheet(f"color: {accent}; font-size: 8px;")

        # Fullscreen Slim Gaming HUD mode
        if self._in_fullscreen and self._cfg.fullscreen_mode == "slim_hud":
            self.mini_art.setVisible(False)
            self.dot_indicator.setVisible(True)
            self.mini_badge.setVisible(False)
            self.mini_vis.setVisible(False)
            self.mini_vis.set_active(False)
            t_str = datetime.now().strftime("%H:%M")
            self.mini_label.setText(
                f"CPU {self._sys_stats.cpu_percent:.0f}% · RAM {self._sys_stats.ram_percent:.0f}% · {t_str}"
            )
            if not self._expanded:
                self._animate_pill_width(40.0)
            return

        shelf_count = len(self._shelf.items)
        if shelf_count > 0 and not self._timer_running:
            self.mini_badge.setText(f"{shelf_count}F")
            self.mini_badge.setVisible(True)
        else:
            self.mini_badge.setVisible(False)

        target_extra = 0.0
        if self._timer_running:
            self.mini_art.setVisible(False)
            self.dot_indicator.setVisible(True)
            self.mini_vis.setVisible(False)
            self.mini_vis.set_active(False)
            self.mini_label.setText(f"{format_seconds(self._timer_rem)}")
            target_extra = 8.0
        elif self._media_info.available and (self._media_info.is_playing or self._media_info.title):
            show_art = self._cfg.show_art_in_pill
            self.mini_art.setVisible(show_art)
            self.dot_indicator.setVisible(not show_art)
            if show_art:
                self.mini_art.set_image_bytes(self._media_info.thumbnail_bytes)
            if self._cfg.show_title_in_pill:
                title = self._media_info.title
                if len(title) > 17:
                    title = title[:16] + "…"
                self.mini_label.setText(title)
                target_extra = 48.0 if self._media_info.is_playing else 30.0
            else:
                self.mini_label.setText("")
                target_extra = -36.0
            show_vis = self._cfg.show_visualizer
            self.mini_vis.setVisible(show_vis)
            self.mini_vis.set_active(show_vis and self._media_info.is_playing)
        else:
            self.mini_art.setVisible(False)
            self.dot_indicator.setVisible(True)
            self.mini_vis.setVisible(False)
            self.mini_vis.set_active(False)
            if self._cfg.show_clock_idle:
                now_str = datetime.now().strftime("%I:%M %p").lstrip("0")
                if self._cfg.show_battery_idle and self._sys_stats.has_battery:
                    self.mini_label.setText(f"{now_str} · {self._sys_stats.battery_percent}%")
                else:
                    self.mini_label.setText(now_str)
            else:
                self.mini_label.setText("NotchFlow")

        if not self._expanded:
            self._animate_pill_width(target_extra)

    # --- Painting (OLED / Matte / Graphite / Liquid Glass, Shadows, Corners) ---

    def _corner_radius(self, rect_h: float, p_norm: float) -> float:
        factor = max(0.05, self._cfg.corner_roundness / 100.0)
        if self._cfg.style == "notch":
            max_r = 26.0 * factor + 2.0
            base_r = 14.0 * factor + 2.0
            return base_r + (max_r - base_r) * max(0.0, min(1.05, p_norm))
        collapsed_r = (rect_h / 2.0) * factor + 3.0 * (1.0 - factor)
        expanded_r = 26.0 * factor + 4.0
        t = max(0.0, min(1.0, p_norm))
        return collapsed_r * (1.0 - t) + expanded_r * t

    def _build_shape_path(self, rect: QRectF, ear: float, p_norm: float) -> QPainterPath:
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        r = min(self._corner_radius(h, p_norm), h / 2.0, w / 2.5)

        if self._cfg.style == "notch":
            path = QPainterPath()
            path.moveTo(x, y)
            path.cubicTo(x + ear * 0.58, y, x + ear, y + ear * 0.42, x + ear, y + ear)
            path.lineTo(x + ear, y + h - r)
            path.quadTo(x + ear, y + h, x + ear + r, y + h)
            path.lineTo(x + w - ear - r, y + h)
            path.quadTo(x + w - ear, y + h, x + w - ear, y + h - r)
            path.lineTo(x + w - ear, y + ear)
            path.cubicTo(x + w - ear, y + ear * 0.42, x + w - ear * 0.58, y, x + w, y)
            path.closeSubpath()
            return path

        path = QPainterPath()
        path.addRoundedRect(rect, r, r)
        return path

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        p_norm = self._expand_spring.value
        rect, ear = self._visual_geometry()
        shape = self._build_shape_path(rect, ear, p_norm)

        # Ambient multi-layer drop shadow scaled by shadow_strength
        sh_strength = max(0.0, min(1.0, self._cfg.shadow_strength / 100.0))
        if sh_strength > 0.01:
            shadow_intensity = (0.35 + 0.65 * max(0.0, min(1.0, p_norm))) * sh_strength
            p.setPen(Qt.PenStyle.NoPen)
            for spread, alpha in ((11.0, 14), (6.0, 26), (2.5, 42)):
                s_rect = rect.adjusted(
                    -spread,
                    0.0 if self._cfg.style == "notch" else -spread * 0.4,
                    spread,
                    spread * 1.15,
                )
                s_path = self._build_shape_path(s_rect, ear, p_norm)
                p.setBrush(QColor(0, 0, 0, int(alpha * shadow_intensity)))
                p.drawPath(s_path)

        op = self._cfg.opacity if p_norm > 0.05 else min(0.97, self._cfg.opacity + 0.08)
        mode = self._cfg.surface_mode
        if mode == "pure_black":
            p.setBrush(QColor(5, 6, 8, int(255 * op)))
        elif mode == "matte":
            p.setBrush(QColor(13, 15, 20, int(255 * op)))
        elif mode == "graphite":
            p.setBrush(QColor(22, 26, 36, int(255 * op)))
        else:
            grad = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.bottom())
            top_a = int(255 * max(0.54, op * 0.92))
            bot_a = int(255 * min(0.96, op + 0.08))
            grad.setColorAt(0.0, QColor(28, 35, 50, top_a))
            grad.setColorAt(0.45, QColor(13, 16, 25, bot_a))
            grad.setColorAt(1.0, QColor(8, 10, 16, bot_a))
            p.setBrush(grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(shape)

        if self._cfg.glow_border:
            alpha = int(28 + 26 * max(0.0, min(1.0, p_norm)) + 18 * self._hover_spring.value)
            if mode == "glass":
                alpha = min(92, alpha + 18)
            if self._cfg.style == "notch":
                r = min(self._corner_radius(rect.height(), p_norm), rect.height() / 2.0, rect.width() / 2.5)
                x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
                rim = QPainterPath()
                rim.moveTo(x + ear + 0.8, y + ear)
                rim.lineTo(x + ear + 0.8, y + h - r)
                rim.quadTo(x + ear + 0.8, y + h - 0.8, x + ear + r, y + h - 0.8)
                rim.lineTo(x + w - ear - r, y + h - 0.8)
                rim.quadTo(x + w - ear - 0.8, y + h - 0.8, x + w - ear - 0.8, y + h - r)
                rim.lineTo(x + w - ear - 0.8, y + ear)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255, alpha), 1.0))
                p.drawPath(rim)
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255, alpha + 8), 1.0))
                p.drawPath(shape)

    # --- Mouse, Scroll Wheel Volume, Drag-to-Reposition, Context Menu ---

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(menu_stylesheet(self._active_accent()))

        pin_act = QAction(
            draw_icon("pin", "#F4F6FA", 13),
            "Unpin Notch" if self._pinned_open else "Keep Expanded",
            menu,
        )
        pin_act.triggered.connect(self._toggle_pin)
        menu.addAction(pin_act)

        if self._cfg.style == "notch":
            style_act = QAction("Switch to Dynamic Island", menu)
            style_act.triggered.connect(lambda: self.set_style_mode("island"))
        else:
            style_act = QAction("Switch to Mac Notch", menu)
            style_act.triggered.connect(lambda: self.set_style_mode("notch"))
        menu.addAction(style_act)

        center_act = QAction(draw_icon("reset", "#F4F6FA", 13), "Center Position", menu)
        center_act.triggered.connect(self.center_position)
        menu.addAction(center_act)

        menu.addSeparator()
        for idx, (icon_name, name) in enumerate(
            [
                ("music", "Media"),
                ("shelf", "File Shelf"),
                ("clipboard", "Clipboard"),
                ("widgets", "Widgets & Weather"),
                ("camera", "Camera Mirror"),
                ("settings", "Customize & Settings"),
            ]
        ):
            act = QAction(draw_icon(icon_name, "#F4F6FA", 13), name, menu)
            act.triggered.connect(lambda _=False, i=idx: self.expand(i))
            menu.addAction(act)

        menu.addSeparator()
        quit_act = QAction("Quit NotchFlow", menu)
        quit_act.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_act)

        self._set_modal_active(True)
        menu.exec(global_pos)
        self._set_modal_active(False)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if not self._expanded and self._cfg.scroll_volume_on_pill:
            delta = event.angleDelta().y()
            if delta != 0:
                base = self._vol_cache if self._vol_cache is not None else self._sys_stats.volume_percent
                step = 4 if delta > 0 else -4
                new_vol = max(0, min(100, base + step))
                self._vol_cache = new_vol
                self._system.set_volume(new_vol)
                self._show_pill_toast(f"Volume {new_vol}%", self._active_accent(), 1.2)
                event.accept()
                return
        super().wheelEvent(event)

    def enterEvent(self, event: QEnterEvent) -> None:
        self._collapse_timer.stop()
        if not self._expanded and not self._dragging_pos:
            self._hover_spring.target = 1.0
            self._ensure_spring_loop()
            if self._cfg.expand_on_hover:
                self._hover_timer.start(self._cfg.hover_delay_ms)
        super().enterEvent(event)

    def leaveEvent(self, event: object) -> None:
        self._hover_timer.stop()
        if not self._expanded:
            self._hover_spring.target = 0.0
            self._ensure_spring_loop()
        if (
            self._expanded
            and self._cfg.collapse_trigger == "leave"
            and not self._pinned_open
            and not self._dragging_pos
            and not self._modal_open
        ):
            delay = self._cfg.collapse_delay_ms
            remaining_grace = self._grace_until - time.monotonic()
            if remaining_grace > 0:
                delay = max(delay, int(remaining_grace * 1000) + 80)
            self._collapse_timer.start(delay)
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            on_handle = self._expanded and self.drag_handle.geometry().contains(
                self.drag_handle.parentWidget().mapFrom(self, event.position().toPoint())
            )
            if not self._expanded or on_handle or (event.modifiers() & Qt.KeyboardModifier.AltModifier):
                self._drag_origin_global = event.globalPosition().toPoint()
                self._drag_start_x_off = self._cfg.x_offset
                self._drag_start_y_off = self._cfg.y_offset
                self._drag_moved = False
                self._dragging_pos = True
                self._hover_timer.stop()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_origin_global is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            delta = event.globalPosition().toPoint() - self._drag_origin_global
            if not self._drag_moved and delta.manhattanLength() > 7:
                self._drag_moved = True
                self._hover_timer.stop()
            if self._drag_moved:
                self._cfg.x_offset = max(-600, min(600, self._drag_start_x_off + delta.x()))
                if self._cfg.style == "island":
                    self._cfg.y_offset = max(0, min(80, self._drag_start_y_off + delta.y()))
                self._sync_canvas_geometry()
                self._layout_children()
                self.update()
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_origin_global is not None:
            was_moved = self._drag_moved
            self._drag_origin_global = None
            self._drag_moved = False
            self._dragging_pos = False
            if was_moved:
                self._cfg.save()
                self.settings_tab.sync_from_config()
            elif not self._expanded:
                action = self._cfg.pill_click_action
                if action == "play_pause":
                    self._media.play_pause()
                elif action == "shelf":
                    self.expand(1)
                else:
                    self.expand()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            if self._cfg.auto_expand_on_drag:
                self.expand(tab_index=1)

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self._shelf.add_paths(paths)
            self.expand(tab_index=1)
            event.acceptProposedAction()
