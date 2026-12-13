"""File shelf service with drag-and-drop stash and local Wi-Fi QR sharing."""

from __future__ import annotations

import html
import io
import json
import mimetypes
import os
import socket
import subprocess
import threading
import time
import urllib.parse
import uuid
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import qrcode
from PySide6.QtCore import QObject, Signal

from notchflow.config import get_data_dir


@dataclass
class ShelfItem:
    id: str
    path: str
    name: str
    size_bytes: int
    is_dir: bool
    added_at: float


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB"):
        size_f = size / 1024.0
        if size_f < 1024.0 or unit == "GB":
            return f"{size_f:.1f} {unit}"
        size = int(size_f)
    return f"{size} B"


def get_local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except OSError:
        return "127.0.0.1"


class ShelfService(QObject):
    shelf_changed = Signal()
    share_state_changed = Signal(bool, str)  # active, url

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._store_path = get_data_dir() / "shelf.json"
        self._items: list[ShelfItem] = []
        self._server: ThreadingHTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self._share_url: str = ""
        self._load()

    @property
    def items(self) -> list[ShelfItem]:
        return list(self._items)

    @property
    def is_sharing(self) -> bool:
        return self._server is not None

    @property
    def share_url(self) -> str:
        return self._share_url

    def add_paths(self, paths: list[str]) -> int:
        added = 0
        existing = {os.path.normcase(os.path.abspath(i.path)) for i in self._items}
        for raw_path in paths:
            norm = os.path.abspath(raw_path)
            if not os.path.exists(norm):
                continue
            key = os.path.normcase(norm)
            if key in existing:
                continue
            p = Path(norm)
            is_dir = p.is_dir()
            size = 0 if is_dir else p.stat().st_size
            self._items.insert(
                0,
                ShelfItem(
                    id=uuid.uuid4().hex[:10],
                    path=norm,
                    name=p.name or norm,
                    size_bytes=size,
                    is_dir=is_dir,
                    added_at=time.time(),
                ),
            )
            existing.add(key)
            added += 1
        if added > 0:
            self._save()
            self.shelf_changed.emit()
        return added

    def remove_item(self, item_id: str) -> None:
        self._items = [i for i in self._items if i.id != item_id]
        self._save()
        self.shelf_changed.emit()

    def clear(self) -> None:
        self._items.clear()
        self._save()
        self.shelf_changed.emit()

    def open_item(self, item_id: str) -> None:
        item = next((i for i in self._items if i.id == item_id), None)
        if item and os.path.exists(item.path):
            os.startfile(item.path)

    def reveal_in_explorer(self, item_id: str) -> None:
        item = next((i for i in self._items if i.id == item_id), None)
        if item and os.path.exists(item.path):
            subprocess.Popen(["explorer", "/select,", item.path])

    def start_wifi_share(self) -> tuple[str, bytes]:
        """Start local HTTP server for shelf files and return (url, qr_png_bytes)."""
        if self._server is None:
            service = self

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, format: str, *args: object) -> None:
                    return

                def do_GET(self) -> None:
                    if self.path in ("/", "/index.html"):
                        rows = []
                        for item in service.items:
                            if item.is_dir or not os.path.isfile(item.path):
                                continue
                            name_esc = html.escape(item.name)
                            size_str = format_bytes(item.size_bytes)
                            rows.append(
                                f'<a class="card" href="/dl/{item.id}">'
                                f'<span class="name">{name_esc}</span>'
                                f'<span class="meta">{size_str} · Download</span>'
                                f"</a>"
                            )
                        cards_html = "\n".join(rows) or "<p>Shelf is currently empty.</p>"
                        page = (
                            "<!doctype html><html><head>"
                            '<meta name="viewport" content="width=device-width,initial-scale=1">'
                            "<title>NotchFlow Shelf</title>"
                            "<style>"
                            "body{font-family:system-ui,-apple-system,sans-serif;background:#0b0d12;"
                            "color:#f3f4f6;margin:0;padding:24px;}"
                            "h1{font-size:20px;margin:0 0 16px;}"
                            ".card{display:flex;justify-content:space-between;align-items:center;"
                            "background:#161b26;border:1px solid #262e3f;border-radius:14px;"
                            "padding:14px 16px;margin-bottom:10px;text-decoration:none;color:inherit;}"
                            ".name{font-weight:600;word-break:break-word;margin-right:12px;}"
                            ".meta{font-size:12px;color:#60a5fa;white-space:nowrap;}"
                            "</style></head><body>"
                            "<h1>NotchFlow File Shelf</h1>"
                            f"{cards_html}</body></html>"
                        ).encode("utf-8")
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(page)))
                        self.end_headers()
                        self.wfile.write(page)
                        return

                    if self.path.startswith("/dl/"):
                        item_id = self.path[4:].split("?")[0]
                        item = next((i for i in service.items if i.id == item_id), None)
                        if item and os.path.isfile(item.path):
                            ctype, _ = mimetypes.guess_type(item.path)
                            self.send_response(200)
                            self.send_header("Content-Type", ctype or "application/octet-stream")
                            self.send_header("Content-Length", str(os.path.getsize(item.path)))
                            encoded_name = urllib.parse.quote(item.name)
                            self.send_header(
                                "Content-Disposition",
                                f"attachment; filename*=UTF-8''{encoded_name}",
                            )
                            self.end_headers()
                            with open(item.path, "rb") as fh:
                                while chunk := fh.read(65536):
                                    self.wfile.write(chunk)
                            return

                    self.send_error(404)

            self._server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
            port = self._server.server_address[1]
            ip = get_local_ip()
            self._share_url = f"http://{ip}:{port}/"
            self._server_thread = threading.Thread(
                target=self._server.serve_forever, daemon=True
            )
            self._server_thread.start()
            self.share_state_changed.emit(True, self._share_url)

        qr = qrcode.QRCode(box_size=6, border=2)
        qr.add_data(self._share_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#FFFFFF", back_color="#111318")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return self._share_url, buf.getvalue()

    def stop_wifi_share(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._server_thread = None
            self._share_url = ""
            self.share_state_changed.emit(False, "")

    def _load(self) -> None:
        if not self._store_path.exists():
            return
        try:
            raw = json.loads(self._store_path.read_text(encoding="utf-8"))
            items = [ShelfItem(**entry) for entry in raw if isinstance(entry, dict)]
            self._items = [i for i in items if os.path.exists(i.path)]
        except Exception:
            self._items = []

    def _save(self) -> None:
        try:
            self._store_path.write_text(
                json.dumps([asdict(i) for i in self._items], indent=2), encoding="utf-8"
            )
        except OSError:
            pass
