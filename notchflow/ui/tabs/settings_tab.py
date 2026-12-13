"""Categorized NotchPixel-style Settings tab with full customization options."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from notchflow.config import AppConfig, set_launch_on_startup
from notchflow.ui.theme import draw_icon
from notchflow.ui.widgets import StayOpenComboBox


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setStyleSheet(
        "QFrame{background:rgba(255,255,255,0.045);border:1px solid rgba(255,255,255,0.09);border-radius:11px;}"
    )
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(11, 9, 11, 9)
    lay.setSpacing(7)
    hdr = QLabel(title.upper())
    hdr.setStyleSheet(
        "color:#9CA3AF;font-size:10px;font-weight:700;letter-spacing:0.6px;border:none;background:transparent;"
    )
    lay.addWidget(hdr)
    return frame, lay


def _field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("color:#D1D5DB;font-size:11px;font-weight:600;border:none;background:transparent;")
    return lbl


class SettingsTab(QWidget):
    config_changed = Signal()
    quit_requested = Signal()
    modal_active = Signal(bool)

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cfg = config
        self._syncing = False
        self._cat_buttons: list[QPushButton] = []
        self._swatch_buttons: dict[str, QPushButton] = {}
        self._surface_buttons: dict[str, QPushButton] = {}
        self._unit_buttons: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 2, 8, 6)
        root.setSpacing(6)

        body = QHBoxLayout()
        body.setSpacing(8)

        # Left Category Sidebar (NotchPixel-style)
        rail = QFrame()
        rail.setFixedWidth(122)
        rail.setStyleSheet(
            "QFrame{background:rgba(255,255,255,0.035);border:1px solid rgba(255,255,255,0.08);border-radius:11px;}"
        )
        rail_lay = QVBoxLayout(rail)
        rail_lay.setContentsMargins(6, 7, 6, 7)
        rail_lay.setSpacing(3)

        categories = [
            ("General", "settings"),
            ("Appearance", "sun"),
            ("Position & Size", "drag"),
            ("Media & Pill", "music"),
            ("Widgets", "widgets"),
            ("Clipboard & Keys", "clipboard"),
        ]
        for idx, (label, icon_name) in enumerate(categories):
            btn = QPushButton(f" {label}")
            btn.setIcon(draw_icon(icon_name, "#9CA3AF", 12))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._select_category(i))
            self._cat_buttons.append(btn)
            rail_lay.addWidget(btn)
        rail_lay.addStretch()
        body.addWidget(rail)

        # Right Stacked Category Pages
        self.pages = QStackedWidget()
        self.pages.addWidget(self._wrap_scroll(self._build_general_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_appearance_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_position_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_media_pill_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_widgets_page()))
        self.pages.addWidget(self._wrap_scroll(self._build_clipboard_keys_page()))
        body.addWidget(self.pages, 1)

        root.addLayout(body, 1)

        # Footer
        footer = QHBoxLayout()
        footer.setContentsMargins(4, 0, 4, 0)
        hint = QLabel("All changes apply live and save automatically")
        hint.setStyleSheet("color:#6B7280;font-size:10px;")
        footer.addWidget(hint)
        footer.addStretch()

        reset_btn = QPushButton(" Reset Defaults")
        reset_btn.setIcon(draw_icon("reset", "#D1D5DB", 12))
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.12);"
            "border-radius:8px;padding:4px 9px;color:#E5E7EB;font-weight:600;font-size:11px;}"
            "QPushButton:hover{background:rgba(255,255,255,0.15);}"
        )
        reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(reset_btn)

        quit_btn = QPushButton("Quit")
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.setStyleSheet(
            "QPushButton{background:rgba(239,68,68,0.20);border:1px solid rgba(239,68,68,0.42);"
            "border-radius:8px;padding:4px 11px;color:#FCA5A5;font-weight:600;font-size:11px;}"
            "QPushButton:hover{background:rgba(239,68,68,0.36);}"
        )
        quit_btn.clicked.connect(self.quit_requested.emit)
        footer.addWidget(quit_btn)
        root.addLayout(footer)

        self._select_category(0)
        self.sync_from_config()

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setWidget(inner)
        return sc

    def _select_category(self, idx: int) -> None:
        self.pages.setCurrentIndex(idx)
        accent = self._cfg.accent_color
        for i, btn in enumerate(self._cat_buttons):
            if i == idx:
                btn.setStyleSheet(
                    f"QPushButton{{text-align:left;background:{accent};color:#FFFFFF;border:none;"
                    "border-radius:8px;padding:6px 8px;font-size:11px;font-weight:600;}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{text-align:left;background:transparent;color:#9CA3AF;border:none;"
                    "border-radius:8px;padding:6px 8px;font-size:11px;}"
                    "QPushButton:hover{background:rgba(255,255,255,0.08);color:#F3F4F6;}"
                )

    def _make_slider(
        self, low: int, high: int, unit: str, slot: object
    ) -> tuple[QHBoxLayout, QSlider, QLabel]:
        row = QHBoxLayout()
        row.setSpacing(8)
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(low, high)
        val = QLabel(f"{low}{unit}")
        val.setFixedWidth(44)
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val.setStyleSheet("color:#9CA3AF;font-size:10px;border:none;background:transparent;")
        s.valueChanged.connect(lambda v, vl=val, u=unit: vl.setText(f"{v}{u}"))
        s.valueChanged.connect(slot)
        row.addWidget(s, 1)
        row.addWidget(val)
        return row, s, val

    def _make_combo(self, items: list[tuple[str, object]], slot: object) -> StayOpenComboBox:
        cb = StayOpenComboBox()
        for label, data in items:
            cb.addItem(label, data)
        cb.popup_state_changed.connect(self.modal_active.emit)
        cb.currentIndexChanged.connect(slot)
        return cb

    # --- Pages ---

    def _build_general_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(8)

        c1, l1 = _card("Hover & Retraction")
        self.hover_cb = QCheckBox("Expand automatically on hover")
        self.hover_cb.toggled.connect(self._on_any_change)
        l1.addWidget(self.hover_cb)

        r_hd, self.hover_delay_sl, self.hover_delay_val = self._make_slider(60, 450, "ms", self._on_any_change)
        r_hd_wrap = QHBoxLayout()
        r_hd_wrap.addWidget(_field_label("Hover Delay"))
        r_hd_wrap.addLayout(r_hd, 1)
        l1.addLayout(r_hd_wrap)

        r_cd, self.collapse_delay_sl, self.collapse_delay_val = self._make_slider(150, 1200, "ms", self._on_any_change)
        r_cd_wrap = QHBoxLayout()
        r_cd_wrap.addWidget(_field_label("Close Delay"))
        r_cd_wrap.addLayout(r_cd, 1)
        l1.addLayout(r_cd_wrap)

        trig_row = QHBoxLayout()
        trig_row.addWidget(_field_label("When Mouse Leaves"))
        self.collapse_trigger_cb = self._make_combo(
            [("Collapse Automatically", "leave"), ("Stay Open Until Clicked", "click_outside")],
            self._on_any_change,
        )
        trig_row.addWidget(self.collapse_trigger_cb, 1)
        l1.addLayout(trig_row)

        click_row = QHBoxLayout()
        click_row.addWidget(_field_label("Pill Click Action"))
        self.pill_click_cb = self._make_combo(
            [("Expand Notch", "expand"), ("Play / Pause Media", "play_pause"), ("Open File Shelf", "shelf")],
            self._on_any_change,
        )
        click_row.addWidget(self.pill_click_cb, 1)
        l1.addLayout(click_row)
        lay.addWidget(c1)

        c2, l2 = _card("Fullscreen Gaming & Startup")
        fs_row = QHBoxLayout()
        fs_row.addWidget(_field_label("In Fullscreen"))
        self.fullscreen_cb = self._make_combo(
            [
                ("Hide Completely", "hide"),
                ("Show Slim Gaming Stats HUD", "slim_hud"),
                ("Keep Notch Visible", "stay"),
            ],
            self._on_any_change,
        )
        fs_row.addWidget(self.fullscreen_cb, 1)
        l2.addLayout(fs_row)

        self.startup_cb = QCheckBox("Launch NotchFlow automatically at Windows startup")
        self.startup_cb.toggled.connect(self._on_startup_change)
        l2.addWidget(self.startup_cb)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    def _build_appearance_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(8)

        c1, l1 = _card("Shape & Glass Surface")
        st_row = QHBoxLayout()
        st_row.addWidget(_field_label("Notch Style"))
        self.style_cb = self._make_combo(
            [("Mac Notch (Top Bezel)", "notch"), ("Dynamic Island (Floating)", "island")],
            self._on_any_change,
        )
        st_row.addWidget(self.style_cb, 1)
        l1.addLayout(st_row)

        surf_row = QHBoxLayout()
        surf_row.setSpacing(5)
        surf_row.addWidget(_field_label("Surface"))
        for key, label in (
            ("pure_black", "OLED"),
            ("matte", "Matte"),
            ("graphite", "Graphite"),
            ("glass", "Liquid Glass"),
        ):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._set_surface(k))
            self._surface_buttons[key] = btn
            surf_row.addWidget(btn)
        surf_row.addStretch()
        l1.addLayout(surf_row)

        cr_row, self.corner_sl, _ = self._make_slider(0, 100, "%", self._on_any_change)
        cr_wrap = QHBoxLayout()
        cr_wrap.addWidget(_field_label("Corners"))
        cr_wrap.addLayout(cr_row, 1)
        l1.addLayout(cr_wrap)

        op_row, self.opacity_sl, _ = self._make_slider(55, 100, "%", self._on_any_change)
        op_wrap = QHBoxLayout()
        op_wrap.addWidget(_field_label("Opacity"))
        op_wrap.addLayout(op_row, 1)
        l1.addLayout(op_wrap)

        sh_row, self.shadow_sl, _ = self._make_slider(0, 100, "%", self._on_any_change)
        sh_wrap = QHBoxLayout()
        sh_wrap.addWidget(_field_label("Shadow"))
        sh_wrap.addLayout(sh_row, 1)
        l1.addLayout(sh_wrap)
        lay.addWidget(c1)

        c2, l2 = _card("Accent & Highlights")
        sw_row = QHBoxLayout()
        sw_row.setSpacing(6)
        sw_row.addWidget(_field_label("Accent"))
        for name, hex_col in (
            ("Blue", "#3B82F6"),
            ("Purple", "#8B5CF6"),
            ("Emerald", "#10B981"),
            ("Rose", "#F43F5E"),
            ("Amber", "#F59E0B"),
            ("Cyan", "#06B6D4"),
        ):
            sw = QPushButton()
            sw.setFixedSize(19, 19)
            sw.setToolTip(name)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.clicked.connect(lambda _=False, c=hex_col: self._set_accent(c))
            self._swatch_buttons[hex_col] = sw
            sw_row.addWidget(sw)

        pick_btn = QPushButton("Custom...")
        pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pick_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.12);"
            "border-radius:7px;padding:3px 8px;font-size:10px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.16);}"
        )
        pick_btn.clicked.connect(self._pick_custom_color)
        sw_row.addWidget(pick_btn)
        sw_row.addStretch()
        l2.addLayout(sw_row)

        self.glow_cb = QCheckBox("Specular glass border highlight")
        self.glow_cb.toggled.connect(self._on_any_change)
        self.art_accent_cb = QCheckBox("Match accent color dynamically to playing album art")
        self.art_accent_cb.toggled.connect(self._on_any_change)
        l2.addWidget(self.glow_cb)
        l2.addWidget(self.art_accent_cb)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    def _build_position_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(8)

        c1, l1 = _card("Display & Screen Placement")
        mon_row = QHBoxLayout()
        mon_row.addWidget(_field_label("Monitor"))
        mon_items = []
        for i, scr in enumerate(QGuiApplication.screens()):
            g = scr.geometry()
            mon_items.append((f"Display {i + 1} ({g.width()}×{g.height()})", i))
        self.mon_cb = self._make_combo(mon_items, self._on_monitor_change)
        mon_row.addWidget(self.mon_cb, 1)
        l1.addLayout(mon_row)

        xr, self.x_sl, _ = self._make_slider(-600, 600, "px", self._on_any_change)
        xwrap = QHBoxLayout()
        xwrap.addWidget(_field_label("X Offset"))
        xwrap.addLayout(xr, 1)
        center_btn = QPushButton("Center")
        center_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        center_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.12);"
            "border-radius:7px;padding:3px 9px;font-size:10px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.16);}"
        )
        center_btn.clicked.connect(self._center_position)
        xwrap.addWidget(center_btn)
        l1.addLayout(xwrap)

        yr, self.y_sl, _ = self._make_slider(0, 80, "px", self._on_any_change)
        ywrap = QHBoxLayout()
        ywrap.addWidget(_field_label("Top Gap"))
        ywrap.addLayout(yr, 1)
        l1.addLayout(ywrap)
        lay.addWidget(c1)

        c2, l2 = _card("Pill & Expanded Card Dimensions")
        for lbl, lo, hi, attr in (
            ("Pill Width", 140, 320, "cw_sl"),
            ("Pill Height", 26, 44, "ch_sl"),
            ("Card Width", 380, 680, "ew_sl"),
            ("Card Height", 200, 380, "eh_sl"),
        ):
            r, sl, _ = self._make_slider(lo, hi, "px", self._on_any_change)
            setattr(self, attr, sl)
            wrap = QHBoxLayout()
            wrap.addWidget(_field_label(lbl))
            wrap.addLayout(r, 1)
            l2.addLayout(wrap)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    def _build_media_pill_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(8)

        c1, l1 = _card("Collapsed Pill Live Activities")
        self.pill_art_cb = QCheckBox("Show album artwork thumbnail in pill")
        self.pill_art_cb.toggled.connect(self._on_any_change)
        self.pill_title_cb = QCheckBox("Show track title in pill")
        self.pill_title_cb.toggled.connect(self._on_any_change)
        self.vis_cb = QCheckBox("Show animated audio visualizer")
        self.vis_cb.toggled.connect(self._on_any_change)
        l1.addWidget(self.pill_art_cb)
        l1.addWidget(self.pill_title_cb)
        l1.addWidget(self.vis_cb)

        vrow = QHBoxLayout()
        vrow.addWidget(_field_label("Visualizer Style"))
        self.vis_style_cb = self._make_combo(
            [("Equalizer Bars", "bars"), ("Floating Dots", "dots"), ("Smooth Wave", "wave")],
            self._on_any_change,
        )
        vrow.addWidget(self.vis_style_cb, 1)
        l1.addLayout(vrow)

        self.scroll_vol_cb = QCheckBox("Scroll mouse wheel over collapsed pill to adjust volume")
        self.scroll_vol_cb.toggled.connect(self._on_any_change)
        l1.addWidget(self.scroll_vol_cb)
        lay.addWidget(c1)

        c2, l2 = _card("Idle Status & Boring Notch HUDs")
        self.clock_cb = QCheckBox("Show clock when idle")
        self.clock_cb.toggled.connect(self._on_any_change)
        self.bat_cb = QCheckBox("Show battery percentage next to clock")
        self.bat_cb.toggled.connect(self._on_any_change)
        self.hud_vol_cb = QCheckBox("Show live Volume HUD bar inside notch on key press")
        self.hud_vol_cb.toggled.connect(self._on_any_change)
        self.hud_chg_cb = QCheckBox("Show live Charging / Battery HUD on power change")
        self.hud_chg_cb.toggled.connect(self._on_any_change)
        l2.addWidget(self.clock_cb)
        l2.addWidget(self.bat_cb)
        l2.addWidget(self.hud_vol_cb)
        l2.addWidget(self.hud_chg_cb)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    def _build_widgets_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(8)

        c1, l1 = _card("Weather & Focus Timer")
        city_row = QHBoxLayout()
        city_row.addWidget(_field_label("City (blank = Auto IP)"))
        self.city_edit = QLineEdit()
        self.city_edit.setPlaceholderText("Auto-detect")
        self.city_edit.editingFinished.connect(self._on_any_change)
        city_row.addWidget(self.city_edit, 1)
        for u in ("C", "F"):
            ub = QPushButton(f"°{u}")
            ub.setFixedWidth(34)
            ub.setCursor(Qt.CursorShape.PointingHandCursor)
            ub.clicked.connect(lambda _=False, unit=u: self._set_unit(unit))
            self._unit_buttons[u] = ub
            city_row.addWidget(ub)
        l1.addLayout(city_row)

        fr, self.focus_sl, _ = self._make_slider(5, 90, "m", self._on_any_change)
        fwrap = QHBoxLayout()
        fwrap.addWidget(_field_label("Default Focus"))
        fwrap.addLayout(fr, 1)
        l1.addLayout(fwrap)

        self.mirror_cb = QCheckBox("Enable Quick Camera Mirror tab")
        self.mirror_cb.toggled.connect(self._on_any_change)
        self.calendar_cb = QCheckBox("Show 7-day Calendar strip in Widgets")
        self.calendar_cb.toggled.connect(self._on_any_change)
        l1.addWidget(self.mirror_cb)
        l1.addWidget(self.calendar_cb)
        lay.addWidget(c1)

        c2, l2 = _card("Floating Desktop Day/Clock Widget")
        self.desktop_w_cb = QCheckBox("Show floating Desktop Day/Clock widget")
        self.desktop_w_cb.toggled.connect(self._on_any_change)
        self.dw_weather_cb = QCheckBox("Show live weather on Desktop widget")
        self.dw_weather_cb.toggled.connect(self._on_any_change)
        self.dw_stats_cb = QCheckBox("Show CPU / RAM stats on Desktop widget")
        self.dw_stats_cb.toggled.connect(self._on_any_change)
        self.dw_lock_cb = QCheckBox("Lock Desktop widget position & size")
        self.dw_lock_cb.toggled.connect(self._on_any_change)
        l2.addWidget(self.desktop_w_cb)
        l2.addWidget(self.dw_weather_cb)
        l2.addWidget(self.dw_stats_cb)
        l2.addWidget(self.dw_lock_cb)

        dws, self.dw_scale_sl, _ = self._make_slider(75, 150, "%", self._on_any_change)
        dwswrap = QHBoxLayout()
        dwswrap.addWidget(_field_label("Scale"))
        dwswrap.addLayout(dws, 1)
        l2.addLayout(dwswrap)

        dwo, self.dw_op_sl, _ = self._make_slider(35, 100, "%", self._on_any_change)
        dwowrap = QHBoxLayout()
        dwowrap.addWidget(_field_label("Opacity"))
        dwowrap.addLayout(dwo, 1)
        l2.addLayout(dwowrap)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    def _build_clipboard_keys_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 4)
        lay.setSpacing(8)

        c1, l1 = _card("Clipboard & File Shelf")
        mr, self.max_clip_sl, _ = self._make_slider(20, 150, "", self._on_any_change)
        mwrap = QHBoxLayout()
        mwrap.addWidget(_field_label("History Limit"))
        mwrap.addLayout(mr, 1)
        l1.addLayout(mwrap)

        self.clip_img_cb = QCheckBox("Capture copied images in clipboard history")
        self.clip_img_cb.toggled.connect(self._on_any_change)
        self.clip_file_cb = QCheckBox("Capture copied files in clipboard history")
        self.clip_file_cb.toggled.connect(self._on_any_change)
        self.drag_exp_cb = QCheckBox("Auto-open File Shelf when dragging files onto pill")
        self.drag_exp_cb.toggled.connect(self._on_any_change)
        l1.addWidget(self.clip_img_cb)
        l1.addWidget(self.clip_file_cb)
        l1.addWidget(self.drag_exp_cb)
        lay.addWidget(c1)

        c2, l2 = _card("Global Windows Hotkeys")
        self.hk_mic_cb = QCheckBox("Ctrl + Alt + M  — Global Mic Mute toggle")
        self.hk_mic_cb.toggled.connect(self._on_any_change)
        self.hk_notch_cb = QCheckBox("Ctrl + Alt + Space  — Expand / Collapse Notch")
        self.hk_notch_cb.toggled.connect(self._on_any_change)
        self.hk_clip_cb = QCheckBox("Ctrl + Alt + V  — Open Clipboard History")
        self.hk_clip_cb.toggled.connect(self._on_any_change)
        l2.addWidget(self.hk_mic_cb)
        l2.addWidget(self.hk_notch_cb)
        l2.addWidget(self.hk_clip_cb)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    # --- Sync & Mutators ---

    @staticmethod
    def _set_combo_by_data(cb: StayOpenComboBox, value: object) -> None:
        idx = cb.findData(value)
        if idx >= 0:
            cb.setCurrentIndex(idx)

    def sync_from_config(self) -> None:
        self._syncing = True
        try:
            self.hover_cb.setChecked(self._cfg.expand_on_hover)
            self.hover_delay_sl.setValue(self._cfg.hover_delay_ms)
            self.collapse_delay_sl.setValue(self._cfg.collapse_delay_ms)
            self._set_combo_by_data(self.collapse_trigger_cb, self._cfg.collapse_trigger)
            self._set_combo_by_data(self.pill_click_cb, self._cfg.pill_click_action)
            self._set_combo_by_data(self.fullscreen_cb, self._cfg.fullscreen_mode)
            self.startup_cb.setChecked(self._cfg.launch_on_startup)

            self._set_combo_by_data(self.style_cb, self._cfg.style)
            self.corner_sl.setValue(self._cfg.corner_roundness)
            self.opacity_sl.setValue(int(round(self._cfg.opacity * 100)))
            self.shadow_sl.setValue(self._cfg.shadow_strength)
            self.glow_cb.setChecked(self._cfg.glow_border)
            self.art_accent_cb.setChecked(self._cfg.custom_accent_from_art)

            self._set_combo_by_data(self.mon_cb, self._cfg.monitor_index)
            self.x_sl.setValue(self._cfg.x_offset)
            self.y_sl.setValue(self._cfg.y_offset)
            self.y_sl.setEnabled(self._cfg.style == "island")
            self.cw_sl.setValue(self._cfg.collapsed_width)
            self.ch_sl.setValue(self._cfg.collapsed_height)
            self.ew_sl.setValue(self._cfg.expanded_width)
            self.eh_sl.setValue(self._cfg.expanded_height)

            self.pill_art_cb.setChecked(self._cfg.show_art_in_pill)
            self.pill_title_cb.setChecked(self._cfg.show_title_in_pill)
            self.vis_cb.setChecked(self._cfg.show_visualizer)
            self._set_combo_by_data(self.vis_style_cb, self._cfg.visualizer_style)
            self.scroll_vol_cb.setChecked(self._cfg.scroll_volume_on_pill)
            self.clock_cb.setChecked(self._cfg.show_clock_idle)
            self.bat_cb.setChecked(self._cfg.show_battery_idle)
            self.hud_vol_cb.setChecked(self._cfg.hud_volume_enabled)
            self.hud_chg_cb.setChecked(self._cfg.hud_charging_enabled)

            self.city_edit.setText(self._cfg.weather_city)
            self.focus_sl.setValue(self._cfg.focus_default_minutes)
            self.mirror_cb.setChecked(self._cfg.mirror_enabled)
            self.calendar_cb.setChecked(self._cfg.calendar_enabled)
            self.desktop_w_cb.setChecked(self._cfg.show_desktop_widget)
            self.dw_weather_cb.setChecked(self._cfg.desktop_widget_show_weather)
            self.dw_stats_cb.setChecked(self._cfg.desktop_widget_show_stats)
            self.dw_lock_cb.setChecked(self._cfg.desktop_widget_lock)
            self.dw_scale_sl.setValue(int(round(self._cfg.desktop_widget_scale * 100)))
            self.dw_op_sl.setValue(int(round(self._cfg.desktop_widget_opacity * 100)))

            self.max_clip_sl.setValue(self._cfg.max_clipboard_items)
            self.clip_img_cb.setChecked(self._cfg.clip_capture_images)
            self.clip_file_cb.setChecked(self._cfg.clip_capture_files)
            self.drag_exp_cb.setChecked(self._cfg.auto_expand_on_drag)

            self.hk_mic_cb.setChecked(self._cfg.hotkey_mic_mute)
            self.hk_notch_cb.setChecked(self._cfg.hotkey_toggle_notch)
            self.hk_clip_cb.setChecked(self._cfg.hotkey_clipboard)

            self._refresh_swatches()
            self._refresh_surface_buttons()
            self._refresh_unit_buttons()
            self._select_category(self.pages.currentIndex())
        finally:
            self._syncing = False

    def _on_any_change(self, *_args: object) -> None:
        if self._syncing:
            return
        self._cfg.expand_on_hover = self.hover_cb.isChecked()
        self._cfg.hover_delay_ms = self.hover_delay_sl.value()
        self._cfg.collapse_delay_ms = self.collapse_delay_sl.value()
        self._cfg.collapse_trigger = self.collapse_trigger_cb.currentData()
        self._cfg.pill_click_action = self.pill_click_cb.currentData()
        self._cfg.fullscreen_mode = self.fullscreen_cb.currentData()
        self._cfg.auto_hide_fullscreen = self._cfg.fullscreen_mode == "hide"

        self._cfg.style = self.style_cb.currentData()
        self.y_sl.setEnabled(self._cfg.style == "island")
        self._cfg.corner_roundness = self.corner_sl.value()
        self._cfg.opacity = max(0.55, min(1.0, self.opacity_sl.value() / 100.0))
        self._cfg.shadow_strength = self.shadow_sl.value()
        self._cfg.glow_border = self.glow_cb.isChecked()
        self._cfg.custom_accent_from_art = self.art_accent_cb.isChecked()

        self._cfg.x_offset = self.x_sl.value()
        self._cfg.y_offset = self.y_sl.value()
        self._cfg.collapsed_width = self.cw_sl.value()
        self._cfg.collapsed_height = self.ch_sl.value()
        self._cfg.expanded_width = self.ew_sl.value()
        self._cfg.expanded_height = self.eh_sl.value()

        self._cfg.show_art_in_pill = self.pill_art_cb.isChecked()
        self._cfg.show_title_in_pill = self.pill_title_cb.isChecked()
        self._cfg.show_visualizer = self.vis_cb.isChecked()
        self._cfg.visualizer_style = self.vis_style_cb.currentData()
        self._cfg.scroll_volume_on_pill = self.scroll_vol_cb.isChecked()
        self._cfg.show_clock_idle = self.clock_cb.isChecked()
        self._cfg.show_battery_idle = self.bat_cb.isChecked()
        self._cfg.hud_volume_enabled = self.hud_vol_cb.isChecked()
        self._cfg.hud_charging_enabled = self.hud_chg_cb.isChecked()

        self._cfg.weather_city = self.city_edit.text().strip()
        self._cfg.focus_default_minutes = self.focus_sl.value()
        self._cfg.mirror_enabled = self.mirror_cb.isChecked()
        self._cfg.calendar_enabled = self.calendar_cb.isChecked()
        self._cfg.show_desktop_widget = self.desktop_w_cb.isChecked()
        self._cfg.desktop_widget_show_weather = self.dw_weather_cb.isChecked()
        self._cfg.desktop_widget_show_stats = self.dw_stats_cb.isChecked()
        self._cfg.desktop_widget_lock = self.dw_lock_cb.isChecked()
        self._cfg.desktop_widget_scale = round(self.dw_scale_sl.value() / 100.0, 2)
        self._cfg.desktop_widget_opacity = round(self.dw_op_sl.value() / 100.0, 2)

        self._cfg.max_clipboard_items = self.max_clip_sl.value()
        self._cfg.clip_capture_images = self.clip_img_cb.isChecked()
        self._cfg.clip_capture_files = self.clip_file_cb.isChecked()
        self._cfg.auto_expand_on_drag = self.drag_exp_cb.isChecked()

        self._cfg.hotkey_mic_mute = self.hk_mic_cb.isChecked()
        self._cfg.hotkey_toggle_notch = self.hk_notch_cb.isChecked()
        self._cfg.hotkey_clipboard = self.hk_clip_cb.isChecked()

        self._cfg.save()
        self.config_changed.emit()

    def _on_monitor_change(self) -> None:
        if self._syncing:
            return
        self._cfg.monitor_index = int(self.mon_cb.currentData() or 0)
        self._cfg.x_offset = 0
        self.x_sl.blockSignals(True)
        self.x_sl.setValue(0)
        self.x_sl.blockSignals(False)
        self._cfg.save()
        self.config_changed.emit()

    def _on_startup_change(self, checked: bool) -> None:
        if self._syncing:
            return
        set_launch_on_startup(checked)
        self._cfg.launch_on_startup = checked
        self._cfg.save()
        self.config_changed.emit()

    def _set_surface(self, mode: str) -> None:
        self._cfg.surface_mode = mode  # type: ignore[assignment]
        presets = {"pure_black": 0.98, "matte": 0.95, "graphite": 0.90, "glass": 0.80}
        self._cfg.opacity = presets.get(mode, 0.88)
        self._cfg.save()
        self.sync_from_config()
        self.config_changed.emit()

    def _set_accent(self, color: str) -> None:
        self._cfg.accent_color = color
        self._cfg.save()
        self.sync_from_config()
        self.config_changed.emit()

    def _set_unit(self, unit: str) -> None:
        self._cfg.weather_unit = "F" if unit == "F" else "C"
        self._cfg.save()
        self._refresh_unit_buttons()
        self.config_changed.emit()

    def _pick_custom_color(self) -> None:
        self.modal_active.emit(True)
        try:
            col = QColorDialog.getColor(QColor(self._cfg.accent_color), self, "Choose Accent Color")
            if col.isValid():
                self._set_accent(col.name())
        finally:
            self.modal_active.emit(False)

    def _center_position(self) -> None:
        self._cfg.x_offset = 0
        self._cfg.y_offset = 10
        self._cfg.save()
        self.sync_from_config()
        self.config_changed.emit()

    def _reset_defaults(self) -> None:
        self._cfg.reset_layout_and_style()
        self.sync_from_config()
        self.config_changed.emit()

    def _refresh_swatches(self) -> None:
        for hex_col, sw in self._swatch_buttons.items():
            active = hex_col.lower() == self._cfg.accent_color.lower()
            border = "2px solid #FFFFFF" if active else "2px solid rgba(255,255,255,0.28)"
            sw.setStyleSheet(
                f"QPushButton{{background:{hex_col};border:{border};border-radius:9px;}}"
                "QPushButton:hover{border:2px solid #FFFFFF;}"
            )

    def _refresh_surface_buttons(self) -> None:
        for key, btn in self._surface_buttons.items():
            if key == self._cfg.surface_mode:
                btn.setStyleSheet(
                    f"QPushButton{{background:{self._cfg.accent_color};color:#FFFFFF;border:none;"
                    "border-radius:7px;padding:3px 8px;font-size:10px;font-weight:600;}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{background:rgba(255,255,255,0.07);color:#9CA3AF;border:none;"
                    "border-radius:7px;padding:3px 8px;font-size:10px;}"
                    "QPushButton:hover{background:rgba(255,255,255,0.15);color:#FFFFFF;}"
                )

    def _refresh_unit_buttons(self) -> None:
        for u, btn in self._unit_buttons.items():
            if u == self._cfg.weather_unit:
                btn.setStyleSheet(
                    f"QPushButton{{background:{self._cfg.accent_color};color:#FFFFFF;border:none;"
                    "border-radius:7px;padding:3px 6px;font-size:11px;font-weight:700;}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{background:rgba(255,255,255,0.07);color:#9CA3AF;border:none;"
                    "border-radius:7px;padding:3px 6px;font-size:11px;}"
                )
