"""System telemetry, audio/brightness controls, and fullscreen detection."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import queue
import threading
import time
from ctypes import POINTER, cast
from dataclasses import dataclass

import comtypes
import psutil
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from PySide6.QtCore import QObject, QRect, QTimer, Signal

_IGNORED_FULLSCREEN_CLASSES = frozenset(
    {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow",
    }
)


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.wintypes.DWORD),
        ("rcMonitor", ctypes.wintypes.RECT),
        ("rcWork", ctypes.wintypes.RECT),
        ("dwFlags", ctypes.wintypes.DWORD),
    ]


@dataclass
class SystemStats:
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    net_up_kbps: float = 0.0
    net_down_kbps: float = 0.0
    battery_percent: int = 100
    battery_plugged: bool = True
    has_battery: bool = False
    volume_percent: int = 50
    is_muted: bool = False
    mic_muted: bool = False
    has_mic: bool = False
    brightness_percent: int = 80
    has_brightness: bool = False


def _activate_endpoint_volume(device: object) -> object | None:
    if device is None:
        return None
    if hasattr(device, "EndpointVolume"):
        return device.EndpointVolume
    if hasattr(device, "Activate"):
        iface = device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
        return cast(iface, POINTER(IAudioEndpointVolume))
    return None


def is_foreground_fullscreen(screen_rect: QRect, own_hwnd: int = 0, dpr: float = 1.0) -> bool:
    """Return True if a non-desktop foreground window covers its entire physical monitor (including taskbar)."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd == own_hwnd:
            return False

        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls_buf, 256)
        if cls_buf.value in _IGNORED_FULLSCREEN_CLASSES:
            return False

        win_rect = ctypes.wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(win_rect)):
            return False

        MONITOR_DEFAULTTONEAREST = 2
        hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return False

        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False

        mon = mi.rcMonitor
        # Check physical monitor match against target screen center
        target_cx = int((screen_rect.x() + screen_rect.width() / 2.0) * dpr)
        target_cy = int((screen_rect.y() + screen_rect.height() / 2.0) * dpr)
        if not (mon.left <= target_cx <= mon.right and mon.top <= target_cy <= mon.bottom):
            return False

        return (
            win_rect.left <= mon.left + 1
            and win_rect.top <= mon.top + 1
            and win_rect.right >= mon.right - 1
            and win_rect.bottom >= mon.bottom - 1
        )
    except Exception:
        return False


class SystemService(QObject):
    stats_updated = Signal(object)  # SystemStats
    volume_changed = Signal(int, bool)  # volume_percent, is_muted
    charging_changed = Signal(bool, int)  # is_plugged, battery_percent

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._last_net = psutil.net_io_counters()
        self._last_net_t = time.monotonic()
        self._sbc_module: object | None = None
        self._sbc_checked = False
        self._brightness_cache = 80
        self._has_brightness = False
        self._brightness_polled = False
        self._latest = SystemStats()
        self._running = True
        self._cmd_queue: queue.Queue[tuple[str, int]] = queue.Queue()
        self._last_vol: int | None = None
        self._last_mute: bool | None = None
        self._last_plugged: bool | None = None
        self._full_tick_counter = 0

        # Prime psutil cpu_percent
        psutil.cpu_percent(interval=None)

        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

        # Fast lightweight 300ms poll for instant Volume/Charger HUD, full stats every 5th tick (1.5s)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(300)
        self._poll_timer.timeout.connect(self._enqueue_tick)
        self._poll_timer.start()
        self._enqueue_refresh()

    @property
    def latest(self) -> SystemStats:
        return self._latest

    def stop(self) -> None:
        self._running = False
        self._cmd_queue.put(("stop", 0))

    def _enqueue_tick(self) -> None:
        self._full_tick_counter += 1
        if self._full_tick_counter >= 5:
            self._full_tick_counter = 0
            self._enqueue_refresh()
        elif self._cmd_queue.qsize() < 4:
            self._cmd_queue.put(("fast_hud", 0))

    def _enqueue_refresh(self) -> None:
        if self._cmd_queue.qsize() < 4:
            self._cmd_queue.put(("refresh", 0))

    def _get_sbc(self) -> object | None:
        if not self._sbc_checked:
            self._sbc_checked = True
            try:
                import screen_brightness_control as sbc

                self._sbc_module = sbc
            except BaseException:
                self._sbc_module = None
        return self._sbc_module

    def _worker_loop(self) -> None:
        """Single long-lived COM-initialized worker thread to prevent cross-thread Release crashes."""
        comtypes.CoInitialize()
        spk_ep = None
        mic_ep = None

        try:
            while self._running:
                try:
                    cmd, arg = self._cmd_queue.get(timeout=1.0)
                except queue.Empty:
                    continue

                if cmd == "stop":
                    break

                if spk_ep is None:
                    try:
                        spk_ep = _activate_endpoint_volume(AudioUtilities.GetSpeakers())
                    except Exception:
                        spk_ep = None

                if mic_ep is None:
                    try:
                        mic_ep = _activate_endpoint_volume(AudioUtilities.GetMicrophone())
                    except Exception:
                        mic_ep = None

                if cmd == "set_vol" and spk_ep is not None:
                    try:
                        val = max(0, min(100, arg)) / 100.0
                        spk_ep.SetMasterVolumeLevelScalar(val, None)
                        if val > 0 and spk_ep.GetMute():
                            spk_ep.SetMute(0, None)
                    except Exception:
                        spk_ep = None
                elif cmd == "toggle_mute" and spk_ep is not None:
                    try:
                        spk_ep.SetMute(0 if spk_ep.GetMute() else 1, None)
                    except Exception:
                        spk_ep = None
                elif cmd == "toggle_mic" and mic_ep is not None:
                    try:
                        mic_ep.SetMute(0 if mic_ep.GetMute() else 1, None)
                    except Exception:
                        mic_ep = None
                elif cmd == "set_brightness":
                    sbc = self._get_sbc()
                    if sbc is not None:
                        try:
                            val = max(0, min(100, arg))
                            sbc.set_brightness(val)
                            self._brightness_cache = val
                            self._has_brightness = True
                        except Exception:
                            pass

                if cmd == "fast_hud":
                    self._check_hud_deltas(spk_ep)
                else:
                    self._collect_stats(spk_ep, mic_ep)
                    self._check_hud_deltas(spk_ep)
        finally:
            spk_ep = None
            mic_ep = None
            try:
                comtypes.CoUninitialize()
            except Exception:
                pass

    def _check_hud_deltas(self, spk_ep: object | None) -> None:
        if spk_ep is not None:
            try:
                vol = round(spk_ep.GetMasterVolumeLevelScalar() * 100)
                mute = bool(spk_ep.GetMute())
                if self._last_vol is not None and (vol != self._last_vol or mute != self._last_mute):
                    self.volume_changed.emit(vol, mute)
                self._last_vol = vol
                self._last_mute = mute
            except Exception:
                pass

        bat = psutil.sensors_battery()
        if bat is not None:
            plugged = bool(bat.power_plugged)
            pct = int(bat.percent)
            if self._last_plugged is not None and plugged != self._last_plugged:
                self.charging_changed.emit(plugged, pct)
            self._last_plugged = plugged

    def _collect_stats(self, spk_ep: object | None, mic_ep: object | None) -> None:
        stats = SystemStats()
        stats.cpu_percent = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        stats.ram_percent = vm.percent
        stats.ram_used_gb = vm.used / (1024**3)
        stats.ram_total_gb = vm.total / (1024**3)

        now = time.monotonic()
        net = psutil.net_io_counters()
        dt = max(0.1, now - self._last_net_t)
        stats.net_up_kbps = max(0.0, (net.bytes_sent - self._last_net.bytes_sent) / 1024.0 / dt)
        stats.net_down_kbps = max(0.0, (net.bytes_recv - self._last_net.bytes_recv) / 1024.0 / dt)
        self._last_net = net
        self._last_net_t = now

        bat = psutil.sensors_battery()
        if bat is not None:
            stats.has_battery = True
            stats.battery_percent = int(bat.percent)
            stats.battery_plugged = bool(bat.power_plugged)

        if spk_ep is not None:
            try:
                stats.volume_percent = round(spk_ep.GetMasterVolumeLevelScalar() * 100)
                stats.is_muted = bool(spk_ep.GetMute())
            except Exception:
                pass

        if mic_ep is not None:
            try:
                stats.has_mic = True
                stats.mic_muted = bool(mic_ep.GetMute())
            except Exception:
                pass

        # Read brightness once initially (not every 1.5s) to avoid heavy WMI COM churn
        if not self._brightness_polled:
            self._brightness_polled = True
            sbc = self._get_sbc()
            if sbc is not None:
                try:
                    vals = sbc.get_brightness()
                    if vals:
                        self._brightness_cache = int(vals[0])
                        self._has_brightness = True
                except Exception:
                    pass

        stats.brightness_percent = self._brightness_cache
        stats.has_brightness = self._has_brightness
        self._latest = stats
        self.stats_updated.emit(stats)

    def set_volume(self, percent: int) -> None:
        self._cmd_queue.put(("set_vol", int(percent)))

    def toggle_mute(self) -> None:
        self._cmd_queue.put(("toggle_mute", 0))

    def toggle_mic_mute(self) -> None:
        self._cmd_queue.put(("toggle_mic", 0))

    def set_brightness(self, percent: int) -> None:
        self._cmd_queue.put(("set_brightness", int(percent)))
