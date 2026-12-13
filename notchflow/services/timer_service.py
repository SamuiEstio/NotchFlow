"""Focus / Pomodoro timer service."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal


def format_seconds(seconds: int) -> str:
    seconds = max(0, int(seconds))
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


class TimerService(QObject):
    ticked = Signal(int, int, bool)  # remaining_sec, total_sec, is_running
    finished = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._total_sec = 25 * 60
        self._remaining_sec = self._total_sec
        self._running = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)

    @property
    def remaining_sec(self) -> int:
        return self._remaining_sec

    @property
    def total_sec(self) -> int:
        return self._total_sec

    @property
    def is_running(self) -> bool:
        return self._running

    def set_preset_minutes(self, minutes: int) -> None:
        self.stop()
        self._total_sec = max(1, minutes) * 60
        self._remaining_sec = self._total_sec
        self.ticked.emit(self._remaining_sec, self._total_sec, self._running)

    def start(self) -> None:
        if self._remaining_sec <= 0:
            self._remaining_sec = self._total_sec
        self._running = True
        self._timer.start()
        self.ticked.emit(self._remaining_sec, self._total_sec, self._running)

    def pause(self) -> None:
        self._running = False
        self._timer.stop()
        self.ticked.emit(self._remaining_sec, self._total_sec, self._running)

    def toggle(self) -> None:
        if self._running:
            self.pause()
        else:
            self.start()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()

    def reset(self) -> None:
        self.stop()
        self._remaining_sec = self._total_sec
        self.ticked.emit(self._remaining_sec, self._total_sec, self._running)

    def _on_tick(self) -> None:
        if self._remaining_sec > 0:
            self._remaining_sec -= 1
        self.ticked.emit(self._remaining_sec, self._total_sec, self._running)
        if self._remaining_sec <= 0:
            self.stop()
            self.ticked.emit(0, self._total_sec, False)
            self.finished.emit()
