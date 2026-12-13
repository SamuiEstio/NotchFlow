"""Clipboard history tab with category filters, search, click-to-copy, and pin support."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from notchflow.services.clipboard_service import ClipboardService, ClipItem
from notchflow.ui.widgets import IconButton


def _rel_time(ts: float) -> str:
    if ts <= 0:
        return ""
    diff = max(0, int(time.time() - ts))
    if diff < 60:
        return "now"
    if diff < 3600:
        return f"{diff // 60}m"
    if diff < 86400:
        return f"{diff // 3600}h"
    return f"{diff // 86400}d"


class ClipRowCard(QFrame):
    clicked = Signal(str)

    def __init__(self, item_id: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._item_id = item_id
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            ClipRowCard {
                background: rgba(255,255,255,0.05);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 10px;
            }
            ClipRowCard:hover {
                background: rgba(255,255,255,0.095);
                border: 1px solid rgba(255,255,255,0.16);
            }
            """
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._item_id)
            event.accept()
            return
        super().mousePressEvent(event)


class ClipboardTab(QWidget):
    def __init__(
        self,
        clipboard_service: ClipboardService,
        accent_color: str = "#3B82F6",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._cb = clipboard_service
        self._accent = accent_color
        self._active_kind = "all"
        self._filter_buttons: dict[str, QPushButton] = {}
        self._copy_buttons: dict[str, IconButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 8)
        root.setSpacing(6)

        # Top row: category pills + search + clear
        top = QHBoxLayout()
        top.setSpacing(4)
        for key, label in (
            ("all", "All"),
            ("text", "Text"),
            ("link", "Links"),
            ("image", "Images"),
            ("file", "Files"),
        ):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._set_kind(k))
            self._filter_buttons[key] = btn
            top.addWidget(btn)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search clipboard...")
        self.search.setFixedHeight(26)
        self.search.textChanged.connect(lambda: self._rebuild())
        top.addWidget(self.search, 1)

        clear_btn = IconButton("trash", size=26, icon_size=13, tooltip="Clear Unpinned")
        clear_btn.clicked.connect(self._cb.clear_unpinned)
        top.addWidget(clear_btn)
        root.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 4, 0)
        self.list_layout.setSpacing(5)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.list_container)
        root.addWidget(self.scroll, 1)

        self._cb.history_changed.connect(self._rebuild)
        self._update_filter_styles()
        self._rebuild()

    def set_accent(self, color: str) -> None:
        self._accent = color
        self._update_filter_styles()
        self._rebuild()

    def _set_kind(self, kind: str) -> None:
        self._active_kind = kind
        self._update_filter_styles()
        self._rebuild()

    def _update_filter_styles(self) -> None:
        for k, btn in self._filter_buttons.items():
            if k == self._active_kind:
                btn.setStyleSheet(
                    f"QPushButton{{background:{self._accent};color:white;border:none;border-radius:7px;"
                    "padding:3px 9px;font-size:11px;font-weight:600;}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{background:rgba(255,255,255,0.07);color:#9CA3AF;border:none;"
                    "border-radius:7px;padding:3px 9px;font-size:11px;}"
                    "QPushButton:hover{background:rgba(255,255,255,0.14);color:white;}"
                )

    def _rebuild(self) -> None:
        self._copy_buttons.clear()
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        items = self._cb.filter_items(self._active_kind, self.search.text())
        if not items:
            empty = QLabel("No clipboard items yet.\nCopy text, links, images, or files anywhere on Windows.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color:#6B7280; padding:38px;")
            self.list_layout.addWidget(empty)
            return

        for item in items[:30]:
            self.list_layout.addWidget(self._build_row(item))

    def _build_row(self, item: ClipItem) -> QFrame:
        card = ClipRowCard(item.id)
        card.clicked.connect(self._copy_with_feedback)
        row = QHBoxLayout(card)
        row.setContentsMargins(8, 5, 8, 5)
        row.setSpacing(8)

        if item.kind == "image" and item.image_path:
            thumb = QLabel()
            pm = QPixmap(item.image_path)
            if not pm.isNull():
                thumb.setPixmap(
                    pm.scaled(28, 28, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
            row.addWidget(thumb)
        else:
            badge_colors = {
                "text": ("TXT", "#9CA3AF"),
                "link": ("URL", "#60A5FA"),
                "file": ("FILE", "#34D399"),
                "image": ("IMG", "#C084FC"),
            }
            tag, col = badge_colors.get(item.kind, ("TXT", "#9CA3AF"))
            badge = QLabel(tag)
            badge.setFixedWidth(34)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(
                f"background: rgba(255,255,255,0.06); color: {col}; border-radius: 5px; "
                "padding: 2px 4px; font-size: 9px; font-weight: 700;"
            )
            row.addWidget(badge)

        lbl = QLabel(item.preview)
        lbl.setStyleSheet("color: #E5E7EB; font-size: 11px;")
        lbl.setWordWrap(False)
        row.addWidget(lbl, 1)

        age = _rel_time(item.timestamp)
        if age:
            age_lbl = QLabel(age)
            age_lbl.setStyleSheet("color:#6B7280;font-size:10px;")
            row.addWidget(age_lbl)

        pin_btn = IconButton(
            "pin",
            size=24,
            icon_size=12,
            bg=self._accent if item.pinned else "rgba(255,255,255,0.07)",
            tooltip="Pin / Unpin",
        )
        pin_btn.clicked.connect(lambda _=False, cid=item.id: self._cb.toggle_pin(cid))
        row.addWidget(pin_btn)

        copy_btn = IconButton("copy", size=24, icon_size=12, tooltip="Copy to Clipboard")
        copy_btn.clicked.connect(lambda _=False, cid=item.id: self._copy_with_feedback(cid))
        self._copy_buttons[item.id] = copy_btn
        row.addWidget(copy_btn)

        del_btn = IconButton("trash", size=24, icon_size=12, tooltip="Delete")
        del_btn.clicked.connect(lambda _=False, cid=item.id: self._cb.delete_item(cid))
        row.addWidget(del_btn)
        return card

    def _copy_with_feedback(self, item_id: str) -> None:
        if self._cb.copy_item(item_id):
            btn = self._copy_buttons.get(item_id)
            if btn is not None:
                btn.set_icon("check", "#FFFFFF")
                btn.set_bg("#10B981", "#10B981")

                def _restore(b: IconButton = btn) -> None:
                    try:
                        b.set_icon("copy", "#F4F6FA")
                        b.set_bg("rgba(255,255,255,0.08)", "rgba(255,255,255,0.16)")
                    except RuntimeError:
                        pass

                QTimer.singleShot(850, _restore)
