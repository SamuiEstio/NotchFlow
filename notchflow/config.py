"""Configuration persistence and Windows startup management for NotchFlow."""

from __future__ import annotations

import json
import os
import sys
import winreg
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

StyleMode = Literal["notch", "island"]
SurfaceMode = Literal["pure_black", "matte", "graphite", "glass"]
FullscreenMode = Literal["hide", "slim_hud", "stay"]
CollapseTrigger = Literal["leave", "click_outside"]
PillClickAction = Literal["expand", "play_pause", "shelf"]
VisualizerStyle = Literal["bars", "dots", "wave"]

APP_NAME = "NotchFlow"
REGISTRY_RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    data_dir = base / APP_NAME
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir
    except OSError:
        fallback = Path(__file__).resolve().parent.parent / ".data"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


@dataclass
class AppConfig:
    # Appearance & Glass
    style: StyleMode = "notch"
    surface_mode: SurfaceMode = "glass"
    corner_roundness: int = 88
    opacity: float = 0.88
    shadow_strength: int = 85
    glow_border: bool = True
    accent_color: str = "#3B82F6"
    custom_accent_from_art: bool = False

    # Display & Position
    monitor_index: int = 0
    x_offset: int = 0
    y_offset: int = 10
    collapsed_width: int = 180
    collapsed_height: int = 32
    expanded_width: int = 468
    expanded_height: int = 244

    # Behavior & Interaction
    expand_on_hover: bool = True
    hover_delay_ms: int = 150
    collapse_delay_ms: int = 420
    collapse_trigger: CollapseTrigger = "leave"
    pill_click_action: PillClickAction = "expand"
    scroll_volume_on_pill: bool = True
    auto_hide_fullscreen: bool = True
    fullscreen_mode: FullscreenMode = "hide"
    launch_on_startup: bool = False

    # Media & Pill Display
    show_clock_idle: bool = True
    show_battery_idle: bool = True
    show_visualizer: bool = True
    visualizer_style: VisualizerStyle = "bars"
    show_art_in_pill: bool = True
    show_title_in_pill: bool = True
    hud_volume_enabled: bool = True
    hud_charging_enabled: bool = True

    # Widgets & Weather
    weather_city: str = ""
    weather_unit: Literal["C", "F"] = "C"
    focus_default_minutes: int = 25
    mirror_enabled: bool = True
    calendar_enabled: bool = True
    show_desktop_widget: bool = False
    desktop_widget_x: int = 64
    desktop_widget_y: int = 120
    desktop_widget_scale: float = 1.0
    desktop_widget_opacity: float = 0.78
    desktop_widget_lock: bool = False
    desktop_widget_show_weather: bool = True
    desktop_widget_show_stats: bool = True

    # Clipboard & Shelf
    max_clipboard_items: int = 60
    clip_capture_images: bool = True
    clip_capture_files: bool = True
    auto_expand_on_drag: bool = True

    # Global Hotkeys
    hotkey_mic_mute: bool = True
    hotkey_toggle_notch: bool = True
    hotkey_clipboard: bool = True

    # Detached modular desktop widgets: {kind: {x, y, scale, locked, always_on_top}}
    detached_widgets: dict[str, dict] = field(default_factory=dict)

    def reset_layout_and_style(self) -> None:
        defaults = AppConfig()
        for field_name in (
            "style",
            "surface_mode",
            "corner_roundness",
            "opacity",
            "shadow_strength",
            "glow_border",
            "accent_color",
            "custom_accent_from_art",
            "x_offset",
            "y_offset",
            "collapsed_width",
            "collapsed_height",
            "expanded_width",
            "expanded_height",
            "hover_delay_ms",
            "collapse_delay_ms",
        ):
            setattr(self, field_name, getattr(defaults, field_name))
        self.save()

    @classmethod
    def config_path(cls) -> Path:
        return get_data_dir() / "config.json"

    @classmethod
    def load(cls) -> "AppConfig":
        path = cls.config_path()
        if not path.exists():
            cfg = cls()
            cfg.save()
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            valid_fields = {f for f in cls.__dataclass_fields__}
            filtered = {k: v for k, v in raw.items() if k in valid_fields}
            return cls(**filtered)
        except Exception:
            return cls()

    def save(self) -> None:
        try:
            path = self.config_path()
            path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError:
            pass


def set_launch_on_startup(enabled: bool) -> bool:
    """Register or remove NotchFlow from current user Windows startup."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, REGISTRY_RUN_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"'
                else:
                    pythonw = Path(sys.executable).with_name("pythonw.exe")
                    exe = pythonw if pythonw.exists() else Path(sys.executable)
                    root = Path(__file__).resolve().parent.parent
                    cmd = f'"{exe}" -m notchflow.main --cwd "{root}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
