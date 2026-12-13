"""Clipboard history service supporting text, links, images, and files."""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from PySide6.QtCore import QMimeData, QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QClipboard, QGuiApplication, QImage

from notchflow.config import get_data_dir

ClipKind = Literal["text", "link", "image", "file"]

_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


@dataclass
class ClipItem:
    id: str
    kind: ClipKind
    preview: str
    text: str = ""
    image_path: str = ""
    files: list[str] | None = None
    pinned: bool = False
    timestamp: float = 0.0
    digest: str = ""


def classify_text(text: str) -> ClipKind:
    stripped = text.strip()
    if _URL_RE.match(stripped):
        return "link"
    return "text"


class ClipboardService(QObject):
    history_changed = Signal()

    def __init__(
        self,
        max_items: int = 60,
        capture_images: bool = True,
        capture_files: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._max_items = max_items
        self._capture_images = capture_images
        self._capture_files = capture_files
        self._data_dir = get_data_dir()
        self._img_dir = self._data_dir / "clip_images"
        self._img_dir.mkdir(parents=True, exist_ok=True)
        self._store_path = self._data_dir / "clipboard.json"
        self._items: list[ClipItem] = []
        self._ignore_digest: str | None = None
        self._last_digest: str | None = None

        self._load()

        # Connect Qt clipboard signal + lightweight fallback poll (handles some Windows edge cases)
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.dataChanged.connect(self._capture_clipboard)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1200)
        self._poll_timer.timeout.connect(self._capture_clipboard)
        self._poll_timer.start()

    def configure(self, max_items: int, capture_images: bool, capture_files: bool) -> None:
        self._max_items = max(10, int(max_items))
        self._capture_images = bool(capture_images)
        self._capture_files = bool(capture_files)

    @property
    def items(self) -> list[ClipItem]:
        pinned = [i for i in self._items if i.pinned]
        unpinned = [i for i in self._items if not i.pinned]
        return pinned + unpinned

    def filter_items(self, kind: str = "all", query: str = "") -> list[ClipItem]:
        q = query.strip().lower()
        result: list[ClipItem] = []
        for item in self.items:
            if kind != "all" and item.kind != kind:
                continue
            if q and q not in item.preview.lower() and q not in item.text.lower():
                continue
            result.append(item)
        return result

    def copy_item(self, item_id: str) -> bool:
        item = next((i for i in self._items if i.id == item_id), None)
        if item is None:
            return False
        cb = QGuiApplication.clipboard()
        if cb is None:
            return False

        self._ignore_digest = item.digest
        if item.kind in ("text", "link"):
            cb.setText(item.text)
        elif item.kind == "image" and item.image_path and Path(item.image_path).exists():
            img = QImage(item.image_path)
            if not img.isNull():
                cb.setImage(img)
        elif item.kind == "file" and item.files:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(p) for p in item.files])
            cb.setMimeData(mime)
        else:
            return False
        return True

    def toggle_pin(self, item_id: str) -> None:
        for item in self._items:
            if item.id == item_id:
                item.pinned = not item.pinned
                self._save()
                self.history_changed.emit()
                return

    def delete_item(self, item_id: str) -> None:
        target = next((i for i in self._items if i.id == item_id), None)
        if target is None:
            return
        if target.image_path:
            Path(target.image_path).unlink(missing_ok=True)
        self._items = [i for i in self._items if i.id != item_id]
        self._save()
        self.history_changed.emit()

    def clear_unpinned(self) -> None:
        removed = [i for i in self._items if not i.pinned]
        for item in removed:
            if item.image_path:
                Path(item.image_path).unlink(missing_ok=True)
        self._items = [i for i in self._items if i.pinned]
        self._save()
        self.history_changed.emit()

    def _capture_clipboard(self) -> None:
        cb = QGuiApplication.clipboard()
        if cb is None:
            return
        mime = cb.mimeData()
        if mime is None:
            return

        new_item: ClipItem | None = None

        if self._capture_files and mime.hasUrls():
            paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
            if paths:
                joined = "|".join(paths)
                digest = hashlib.sha256(("file:" + joined).encode("utf-8")).hexdigest()
                names = ", ".join(Path(p).name for p in paths[:3])
                if len(paths) > 3:
                    names += f" (+{len(paths) - 3})"
                new_item = ClipItem(
                    id=uuid.uuid4().hex[:12],
                    kind="file",
                    preview=names,
                    files=paths,
                    timestamp=time.time(),
                    digest=digest,
                )

        if new_item is None and self._capture_images and mime.hasImage():
            img = cb.image()
            if not img.isNull():
                raw = bytes(img.constBits())[:65536] if img.sizeInBytes() > 0 else b""
                digest = hashlib.sha256(
                    f"img:{img.width()}x{img.height()}:".encode() + raw
                ).hexdigest()
                if digest != self._last_digest and digest != self._ignore_digest:
                    item_id = uuid.uuid4().hex[:12]
                    img_path = self._img_dir / f"{item_id}.png"
                    img.save(str(img_path), "PNG")
                    new_item = ClipItem(
                        id=item_id,
                        kind="image",
                        preview=f"Image ({img.width()}×{img.height()})",
                        image_path=str(img_path),
                        timestamp=time.time(),
                        digest=digest,
                    )
                else:
                    self._last_digest = digest
                    return

        if new_item is None and mime.hasText():
            text = mime.text()
            if text and text.strip():
                digest = hashlib.sha256(("text:" + text).encode("utf-8")).hexdigest()
                kind = classify_text(text)
                preview = " ".join(text.strip().split())
                if len(preview) > 120:
                    preview = preview[:117] + "..."
                new_item = ClipItem(
                    id=uuid.uuid4().hex[:12],
                    kind=kind,
                    preview=preview,
                    text=text,
                    timestamp=time.time(),
                    digest=digest,
                )

        if new_item is None:
            return

        if new_item.digest == self._last_digest:
            return
        if new_item.digest == self._ignore_digest:
            self._ignore_digest = None
            self._last_digest = new_item.digest
            return

        self._last_digest = new_item.digest
        self._push_item(new_item)

    def _push_item(self, item: ClipItem) -> None:
        # Preserve pinned status if identical item already existed
        existing = next((i for i in self._items if i.digest == item.digest), None)
        if existing is not None:
            item.pinned = existing.pinned
            if existing.image_path and existing.image_path != item.image_path:
                Path(existing.image_path).unlink(missing_ok=True)
            self._items = [i for i in self._items if i.digest != item.digest]

        self._items.insert(0, item)

        # Trim unpinned overflow
        pinned = [i for i in self._items if i.pinned]
        unpinned = [i for i in self._items if not i.pinned]
        max_unpinned = max(10, self._max_items - len(pinned))
        if len(unpinned) > max_unpinned:
            for dropped in unpinned[max_unpinned:]:
                if dropped.image_path:
                    Path(dropped.image_path).unlink(missing_ok=True)
            unpinned = unpinned[:max_unpinned]

        self._items = pinned + unpinned
        self._save()
        self.history_changed.emit()

    def _load(self) -> None:
        if not self._store_path.exists():
            return
        try:
            raw = json.loads(self._store_path.read_text(encoding="utf-8"))
            self._items = [ClipItem(**entry) for entry in raw if isinstance(entry, dict)]
            if self._items:
                self._last_digest = self._items[0].digest
        except Exception:
            self._items = []

    def _save(self) -> None:
        try:
            data = [asdict(i) for i in self._items]
            self._store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            pass
