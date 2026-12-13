"""Application entry point for NotchFlow."""

from __future__ import annotations

import argparse
import ctypes
import os
import sys

from PySide6.QtWidgets import QApplication

from notchflow.config import AppConfig
from notchflow.services.clipboard_service import ClipboardService
from notchflow.services.media_service import MediaService
from notchflow.services.notes_service import NotesService
from notchflow.services.shelf_service import ShelfService
from notchflow.services.system_service import SystemService
from notchflow.services.timer_service import TimerService
from notchflow.services.weather_service import WeatherService
from notchflow.ui.desktop_widget import DesktopWidgetWindow
from notchflow.ui.floating_widget import FloatingWidgetManager
from notchflow.ui.notch_window import NotchWindow
from notchflow.ui.tray import NotchTray

_MUTEX_NAME = "Local\\NotchFlowSingleInstanceMutex"


def _acquire_single_instance_mutex() -> object | None:
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        last_err = kernel32.GetLastError()
        ERROR_ALREADY_EXISTS = 183
        if last_err == ERROR_ALREADY_EXISTS:
            if handle:
                kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return True


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--cwd", default="")
    args, qt_args = parser.parse_known_args()
    if args.cwd and os.path.isdir(args.cwd):
        os.chdir(args.cwd)

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        return 0

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("NotchFlow")
    app.setQuitOnLastWindowClosed(False)

    cfg = AppConfig.load()
    media_svc = MediaService()
    sys_svc = SystemService()
    clip_svc = ClipboardService(
        max_items=cfg.max_clipboard_items,
        capture_images=cfg.clip_capture_images,
        capture_files=cfg.clip_capture_files,
    )
    shelf_svc = ShelfService()
    timer_svc = TimerService()
    timer_svc.set_preset_minutes(cfg.focus_default_minutes)
    notes_svc = NotesService()
    weather_svc = WeatherService(cfg.weather_city, cfg.weather_unit)

    widget_mgr = FloatingWidgetManager(cfg, sys_svc, timer_svc, notes_svc, weather_svc)

    window = NotchWindow(
        config=cfg,
        media_service=media_svc,
        system_service=sys_svc,
        clipboard_service=clip_svc,
        shelf_service=shelf_svc,
        timer_service=timer_svc,
        notes_service=notes_svc,
        weather_service=weather_svc,
        widget_manager=widget_mgr,
    )
    desktop_widget = DesktopWidgetWindow(cfg, sys_svc, timer_svc, weather_svc)
    window.settings_tab.config_changed.connect(desktop_widget.sync_from_config)

    def shutdown() -> None:
        shelf_svc.stop_wifi_share()
        media_svc.stop()
        sys_svc.stop()
        widget_mgr.close_all()
        desktop_widget.close()
        window.close()
        app.quit()

    window.quit_requested.connect(shutdown)
    tray = NotchTray(window, shutdown)
    tray.show()
    window.show()
    if cfg.show_desktop_widget:
        desktop_widget.show()

    exit_code = app.exec()
    shelf_svc.stop_wifi_share()
    media_svc.stop()
    sys_svc.stop()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
