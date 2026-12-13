"""Persistent quick scratchpad / notes service."""

from __future__ import annotations

from notchflow.config import get_data_dir


class NotesService:
    def __init__(self) -> None:
        self._path = get_data_dir() / "notes.txt"

    def load(self) -> str:
        if not self._path.exists():
            return ""
        try:
            return self._path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def save(self, text: str) -> None:
        try:
            self._path.write_text(text, encoding="utf-8")
        except OSError:
            pass
