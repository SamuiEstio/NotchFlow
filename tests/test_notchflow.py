"""Unit and headless UI smoke tests for NotchFlow."""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from notchflow.config import AppConfig
from notchflow.services.clipboard_service import ClipboardService, classify_text
from notchflow.services.media_service import MediaInfo, MediaService
from notchflow.services.notes_service import NotesService
from notchflow.services.shelf_service import ShelfService, format_bytes
from notchflow.services.system_service import SystemService
from notchflow.services.timer_service import TimerService, format_seconds
from notchflow.ui.notch_window import NotchWindow
from notchflow.ui.widgets import SpringValue


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    return app


def test_config_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cfg = AppConfig(
        style="island",
        accent_color="#8B5CF6",
        show_clock_idle=False,
        x_offset=120,
        y_offset=24,
        expanded_width=640,
    )
    cfg.save()
    loaded = AppConfig.load()
    assert loaded.style == "island"
    assert loaded.accent_color == "#8B5CF6"
    assert loaded.show_clock_idle is False
    assert loaded.x_offset == 120
    assert loaded.y_offset == 24
    assert loaded.expanded_width == 640
    loaded.reset_layout_and_style()
    assert loaded.x_offset == 0
    assert loaded.style == "notch"
    assert loaded.surface_mode == "glass"
    assert loaded.corner_roundness == 88


def test_timer_and_formatters() -> None:
    assert format_seconds(0) == "00:00"
    assert format_seconds(125) == "02:05"
    assert format_seconds(3661) == "1:01:01"
    assert format_bytes(512) == "512 B"
    assert format_bytes(2048) == "2.0 KB"

    svc = TimerService()
    svc.set_preset_minutes(10)
    assert svc.remaining_sec == 600
    svc.start()
    assert svc.is_running is True
    svc._on_tick()
    assert svc.remaining_sec == 599
    svc.reset()
    assert svc.is_running is False
    assert svc.remaining_sec == 600


def test_clipboard_classification_and_filtering(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert classify_text("https://example.com/foo") == "link"
    assert classify_text("hello world") == "text"

    cb = ClipboardService(max_items=20)
    cb._poll_timer.stop()
    cb._items.clear()

    from notchflow.services.clipboard_service import ClipItem

    cb._push_item(ClipItem(id="1", kind="text", preview="Meeting notes", text="Meeting notes", digest="d1"))
    cb._push_item(ClipItem(id="2", kind="link", preview="https://notchpixel.com", text="https://notchpixel.com", digest="d2"))
    cb.toggle_pin("1")

    assert [i.id for i in cb.items] == ["1", "2"]
    assert len(cb.filter_items("link")) == 1
    assert len(cb.filter_items("all", "meeting")) == 1
    cb.clear_unpinned()
    assert [i.id for i in cb.items] == ["1"]


def test_shelf_add_and_wifi_share(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    sample = tmp_path / "hello.txt"
    sample.write_text("NotchFlow QR share payload", encoding="utf-8")

    shelf = ShelfService()
    added = shelf.add_paths([str(sample), str(sample)])
    assert added == 1
    assert len(shelf.items) == 1

    url, qr_png = shelf.start_wifi_share()
    try:
        assert url.startswith("http://")
        assert qr_png.startswith(b"\x89PNG")
        with urllib.request.urlopen(url, timeout=3) as resp:
            body = resp.read().decode("utf-8")
            assert "hello.txt" in body
        dl_url = f"{url}dl/{shelf.items[0].id}"
        with urllib.request.urlopen(dl_url, timeout=3) as resp:
            assert resp.read().decode("utf-8") == "NotchFlow QR share payload"
    finally:
        shelf.stop_wifi_share()


def test_notch_window_smoke(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cfg = AppConfig()
    media = MediaService()
    sys_svc = SystemService()
    cb = ClipboardService()
    cb._poll_timer.stop()
    shelf = ShelfService()
    timer = TimerService()
    notes = NotesService()

    win = NotchWindow(cfg, media, sys_svc, cb, shelf, timer, notes)
    win.set_expand_progress(0.0)
    assert win.collapsed_widget.isHidden() is False

    win.set_expand_progress(1.0)
    assert win.expanded_widget.isHidden() is False

    win.switch_tab(1)
    assert win.stack.currentIndex() == 1
    win.switch_tab(2)
    assert win.stack.currentIndex() == 2
    win.switch_tab(3)
    assert win.stack.currentIndex() == 3
    win.switch_tab(4)
    assert win.stack.currentIndex() == 4
    win.switch_tab(5)
    assert win.stack.currentIndex() == 5

    win._on_media_updated(
        MediaInfo(available=True, title="Midnight City", artist="M83", is_playing=True)
    )
    assert "Midnight City" in win.mini_label.text()

    # Verify dropdown popup interaction does not collapse the Notch
    win.expand(5)
    win.set_expand_progress(1.0)
    win.settings_tab.style_cb.popup_state_changed.emit(True)
    assert win._modal_open is True
    assert win._can_auto_collapse() is False
    win.settings_tab.style_cb.setCurrentIndex(1)
    win.settings_tab.style_cb.popup_state_changed.emit(False)
    win._maybe_collapse()
    assert win._expanded is True

    # Verify live Volume HUD pill bar
    win.set_expand_progress(0.0)
    win._on_volume_hud(68, False)
    assert win.hud_bar.value() == 68
    assert "68%" in win.mini_label.text()

    # Verify detaching & returning a modular widget tile onto desktop
    from PySide6.QtCore import QPoint

    win.widgets_tab.detach_requested.emit("weather", QPoint(240, 260))
    assert win._widget_mgr.is_detached("weather") is True
    assert "weather" in cfg.detached_widgets
    assert win.widgets_tab._tiles["weather"]._placeholder.isHidden() is False
    win.widgets_tab.return_requested.emit("weather")
    assert win._widget_mgr.is_detached("weather") is False
    assert "weather" not in cfg.detached_widgets

    # Verify custom x_offset persists in geometry instead of snapping back to center
    base_x = win.x()
    cfg.x_offset = 140
    win._apply_geometry(win.get_expand_progress())
    assert win.x() != base_x
    win.center_position()
    assert cfg.x_offset == 0

    media.stop()
    sys_svc.stop()
    win.close()


def test_spring_physics_overshoot_and_settle() -> None:
    spring = SpringValue(0.0, stiffness=340.0, damping=26.5)
    spring.target = 1.0
    max_val = 0.0
    for _ in range(180):
        still = spring.step(0.008)
        max_val = max(max_val, spring.value)
        if not still:
            break
    assert max_val > 1.0  # slight organic overshoot
    assert spring.value == 1.0
    assert spring.is_settled

    spring.set_params(stiffness=410.0, damping=40.5)
    spring.target = 0.0
    min_val = 1.0
    for _ in range(180):
        still = spring.step(0.008)
        min_val = min(min_val, spring.value)
        if not still:
            break
    assert min_val >= -0.01  # critically damped collapse without bounce
    assert spring.value == 0.0
