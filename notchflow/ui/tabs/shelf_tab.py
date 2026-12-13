"""File Shelf tab with drag-in, drag-out, card context menu, and local Wi-Fi QR sharing."""

from __future__ import annotations

import os
import time

from PySide6.QtCore import QFileInfo, QMimeData, QPoint, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QDesktopServices,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QGuiApplication,
    QMouseEvent,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from notchflow.config import get_data_dir
from notchflow.services.shelf_service import ShelfItem, ShelfService, format_bytes
from notchflow.ui.theme import draw_icon, menu_stylesheet
from notchflow.ui.widgets import IconButton


class DraggableFileCard(QFrame):
    """Shelf item card supporting drag-out to external apps and right-click context actions."""

    remove_clicked = Signal(str)
    open_clicked = Signal(str)
    reveal_clicked = Signal(str)
    menu_active = Signal(bool)

    def __init__(
        self,
        item: ShelfItem,
        icon_provider: QFileIconProvider,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._item = item
        self._drag_start: QPoint | None = None
        self.setFixedSize(120, 128)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setStyleSheet(
            """
            DraggableFileCard {
                background: rgba(255,255,255,0.06);
                border: 1px solid rgba(255,255,255,0.10);
                border-radius: 13px;
            }
            DraggableFileCard:hover {
                background: rgba(255,255,255,0.12);
                border: 1px solid rgba(255,255,255,0.22);
            }
            """
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(4)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.addStretch()
        rm_btn = IconButton(
            "close",
            size=18,
            icon_size=9,
            bg="rgba(255,255,255,0.08)",
            hover_bg="#EF4444",
            tooltip="Remove from Shelf",
        )
        rm_btn.clicked.connect(lambda: self.remove_clicked.emit(self._item.id))
        top_bar.addWidget(rm_btn)
        lay.addLayout(top_bar)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setFixedHeight(44)
        icon_lbl.setPixmap(self._load_preview(item.path, icon_provider))
        lay.addWidget(icon_lbl)

        name = item.name if len(item.name) <= 15 else item.name[:13] + "…"
        name_lbl = QLabel(name)
        name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_lbl.setToolTip(item.path)
        name_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #F3F4F6;")
        lay.addWidget(name_lbl)

        meta_txt = "Folder" if item.is_dir else format_bytes(item.size_bytes)
        meta_lbl = QLabel(meta_txt)
        meta_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        meta_lbl.setStyleSheet("font-size: 10px; color: #9CA3AF;")
        lay.addWidget(meta_lbl)

    def _load_preview(self, path: str, provider: QFileIconProvider) -> QPixmap:
        ext = os.path.splitext(path)[1].lower()
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"} and os.path.isfile(path):
            pm = QPixmap(path)
            if not pm.isNull():
                return pm.scaled(
                    42, 42, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
        icon = provider.icon(QFileInfo(path))
        return icon.pixmap(36, 36)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._drag_start is not None
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and (event.position().toPoint() - self._drag_start).manhattanLength() > 8
        ):
            drag = QDrag(self)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(self._item.path)])
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
            self._drag_start = None
            return
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self.open_clicked.emit(self._item.id)
        super().mouseDoubleClickEvent(event)

    def _show_context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(menu_stylesheet())
        open_act = QAction("Open", menu)
        open_act.triggered.connect(lambda: self.open_clicked.emit(self._item.id))
        reveal_act = QAction(draw_icon("folder", "#F4F6FA", 13), "Reveal in Explorer", menu)
        reveal_act.triggered.connect(lambda: self.reveal_clicked.emit(self._item.id))
        copy_path_act = QAction(draw_icon("copy", "#F4F6FA", 13), "Copy Path", menu)
        copy_path_act.triggered.connect(
            lambda: QGuiApplication.clipboard().setText(self._item.path)
        )
        rm_act = QAction(draw_icon("trash", "#FCA5A5", 13), "Remove from Shelf", menu)
        rm_act.triggered.connect(lambda: self.remove_clicked.emit(self._item.id))

        menu.addAction(open_act)
        menu.addAction(reveal_act)
        menu.addAction(copy_path_act)
        menu.addSeparator()
        menu.addAction(rm_act)

        self.menu_active.emit(True)
        menu.exec(pos)
        self.menu_active.emit(False)


class ShelfTab(QWidget):
    modal_active = Signal(bool)

    def __init__(self, shelf_service: ShelfService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._shelf = shelf_service
        self._icon_provider = QFileIconProvider()
        self._qr_visible = False
        self._share_url = ""
        self._drag_hover = False
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 8)
        root.setSpacing(8)

        # Action toolbar
        bar = QHBoxLayout()
        bar.setSpacing(5)
        hint = QLabel("Drop or capture files")
        hint.setStyleSheet("font-size: 11px; color: #9CA3AF;")
        bar.addWidget(hint, 1)

        shot_btn = QPushButton("Screenshot")
        shot_btn.setToolTip("Capture full screen directly onto Shelf")
        shot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        shot_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.10);"
            "border-radius:8px;padding:4px 8px;font-size:11px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.16);}"
        )
        shot_btn.clicked.connect(self._capture_screenshot)
        bar.addWidget(shot_btn)

        snip_btn = QPushButton("Snip")
        snip_btn.setToolTip("Open Windows Snipping Tool")
        snip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        snip_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.10);"
            "border-radius:8px;padding:4px 8px;font-size:11px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.16);}"
        )
        snip_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("ms-screenclip:")))
        bar.addWidget(snip_btn)

        add_btn = QPushButton("+ Add")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.10);"
            "border-radius:8px;padding:4px 9px;font-size:11px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.16);}"
        )
        add_btn.clicked.connect(self._browse_files)
        bar.addWidget(add_btn)

        self.qr_btn = QPushButton(" QR")
        self.qr_btn.setToolTip("Share Shelf over Wi-Fi QR")
        self.qr_btn.setIcon(draw_icon("qr", "#93C5FD", 13))
        self.qr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.qr_btn.setStyleSheet(
            "QPushButton{background:rgba(59,130,246,0.22);border:1px solid rgba(59,130,246,0.45);"
            "border-radius:8px;padding:4px 9px;font-size:11px;font-weight:600;color:#93C5FD;}"
            "QPushButton:hover{background:rgba(59,130,246,0.35);}"
        )
        self.qr_btn.clicked.connect(self._toggle_qr)
        bar.addWidget(self.qr_btn)

        clear_btn = IconButton("trash", size=26, icon_size=13, tooltip="Clear Shelf")
        clear_btn.clicked.connect(self._shelf.clear)
        bar.addWidget(clear_btn)
        root.addLayout(bar)

        # Body: horizontal cards + optional QR pane
        body = QHBoxLayout()
        body.setSpacing(8)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.cards_container = QWidget()
        self.cards_layout = QHBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(2, 2, 2, 4)
        self.cards_layout.setSpacing(8)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.scroll.setWidget(self.cards_container)
        body.addWidget(self.scroll, 1)

        self.qr_panel = QFrame()
        self.qr_panel.setFixedWidth(156)
        self.qr_panel.setVisible(False)
        self.qr_panel.setStyleSheet(
            "QFrame{background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.12);border-radius:12px;}"
        )
        qr_lay = QVBoxLayout(self.qr_panel)
        qr_lay.setContentsMargins(8, 8, 8, 8)
        qr_lay.setSpacing(5)
        self.qr_img_lbl = QLabel()
        self.qr_img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_lay.addWidget(self.qr_img_lbl)
        self.qr_url_lbl = QLabel("")
        self.qr_url_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_url_lbl.setWordWrap(True)
        self.qr_url_lbl.setStyleSheet("font-size: 9px; color: #93C5FD;")
        qr_lay.addWidget(self.qr_url_lbl)

        self.copy_url_btn = QPushButton("Copy URL")
        self.copy_url_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_url_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.10);border:none;border-radius:6px;"
            "padding:3px 8px;font-size:10px;font-weight:600;}"
            "QPushButton:hover{background:rgba(255,255,255,0.18);}"
        )
        self.copy_url_btn.clicked.connect(self._copy_qr_url)
        qr_lay.addWidget(self.copy_url_btn)
        body.addWidget(self.qr_panel)

        root.addLayout(body, 1)

        self._shelf.shelf_changed.connect(self._rebuild)
        self._rebuild()

    def _rebuild(self) -> None:
        while self.cards_layout.count():
            child = self.cards_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        items = self._shelf.items
        if not items:
            border_col = "rgba(59,130,246,0.75)" if self._drag_hover else "rgba(255,255,255,0.15)"
            bg_col = "rgba(59,130,246,0.10)" if self._drag_hover else "rgba(255,255,255,0.02)"
            empty = QLabel("Drag & drop files or folders here\nto stash them for quick access or phone sharing.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(
                f"color: #9CA3AF; font-size: 12px; background: {bg_col}; "
                f"border: 1.5px dashed {border_col}; border-radius: 13px; padding: 28px 36px;"
            )
            self.cards_layout.addWidget(empty, 1)
            return

        for item in items:
            card = DraggableFileCard(item, self._icon_provider)
            card.remove_clicked.connect(self._shelf.remove_item)
            card.open_clicked.connect(self._shelf.open_item)
            card.reveal_clicked.connect(self._shelf.reveal_in_explorer)
            card.menu_active.connect(self.modal_active.emit)
            self.cards_layout.addWidget(card)
        self.cards_layout.addStretch()

    def _capture_screenshot(self) -> None:
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        pm = scr.grabWindow(0)
        if pm.isNull():
            return
        cap_dir = get_data_dir() / "captures"
        cap_dir.mkdir(parents=True, exist_ok=True)
        out = cap_dir / f"Screenshot_{time.strftime('%Y%m%d_%H%M%S')}.png"
        if pm.save(str(out), "PNG"):
            self._shelf.add_paths([str(out)])

    def _browse_files(self) -> None:
        self.modal_active.emit(True)
        try:
            files, _ = QFileDialog.getOpenFileNames(self, "Add Files to NotchFlow Shelf")
            if files:
                self._shelf.add_paths(files)
        finally:
            self.modal_active.emit(False)

    def _toggle_qr(self) -> None:
        if self._qr_visible:
            self._qr_visible = False
            self._share_url = ""
            self.qr_panel.setVisible(False)
            self._shelf.stop_wifi_share()
            self.qr_btn.setText(" QR")
        else:
            url, png_bytes = self._shelf.start_wifi_share()
            self._share_url = url
            pm = QPixmap()
            pm.loadFromData(png_bytes)
            self.qr_img_lbl.setPixmap(pm.scaled(102, 102, Qt.AspectRatioMode.KeepAspectRatio))
            self.qr_url_lbl.setText(url)
            self._qr_visible = True
            self.qr_panel.setVisible(True)
            self.qr_btn.setText(" Stop")

    def _copy_qr_url(self) -> None:
        if self._share_url:
            QGuiApplication.clipboard().setText(self._share_url)
            self.copy_url_btn.setText("Copied!")
            QTimer.singleShot(900, lambda: self.copy_url_btn.setText("Copy URL"))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            self._drag_hover = True
            if not self._shelf.items:
                self._rebuild()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._drag_hover = False
        if not self._shelf.items:
            self._rebuild()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._drag_hover = False
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self._shelf.add_paths(paths)
            event.acceptProposedAction()
