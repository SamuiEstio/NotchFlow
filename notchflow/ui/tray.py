"""System tray icon and polished context menu for NotchFlow."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from notchflow.ui.notch_window import NotchWindow
from notchflow.ui.theme import draw_icon, menu_stylesheet


def create_tray_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#0D1017"))
    p.drawRoundedRect(QRectF(4, 4, 56, 56), 14, 14)

    p.setBrush(QColor("#3B82F6"))
    p.drawRoundedRect(QRectF(14, 14, 36, 12), 6, 6)

    p.setBrush(QColor("#F9FAFB"))
    p.drawRoundedRect(QRectF(16, 34, 32, 14), 7, 7)
    p.end()
    return QIcon(pm)


class NotchTray(QSystemTrayIcon):
    def __init__(self, window: NotchWindow, on_quit: object) -> None:
        super().__init__(create_tray_icon(), window)
        self._window = window
        self.setToolTip("NotchFlow — Dynamic Island for Windows")

        menu = QMenu()
        menu.setStyleSheet(menu_stylesheet())

        toggle_act = QAction("Toggle Notch", menu)
        toggle_act.triggered.connect(self._window.toggle_expand)
        menu.addAction(toggle_act)

        center_act = QAction(draw_icon("reset", "#F4F6FA", 13), "Center Position", menu)
        center_act.triggered.connect(self._window.center_position)
        menu.addAction(center_act)

        style_menu = menu.addMenu("Appearance Style")
        style_menu.setStyleSheet(menu_stylesheet())
        notch_act = QAction("Mac Notch (Top Bezel)", style_menu)
        notch_act.triggered.connect(lambda: self._window.set_style_mode("notch"))
        island_act = QAction("Dynamic Island (Floating)", style_menu)
        island_act.triggered.connect(lambda: self._window.set_style_mode("island"))
        style_menu.addAction(notch_act)
        style_menu.addAction(island_act)

        menu.addSeparator()

        media_act = QAction(draw_icon("music", "#F4F6FA", 13), "Now Playing", menu)
        media_act.triggered.connect(lambda: self._window.expand(0))
        menu.addAction(media_act)

        shelf_act = QAction(draw_icon("shelf", "#F4F6FA", 13), "File Shelf", menu)
        shelf_act.triggered.connect(lambda: self._window.expand(1))
        menu.addAction(shelf_act)

        clip_act = QAction(draw_icon("clipboard", "#F4F6FA", 13), "Clipboard History", menu)
        clip_act.triggered.connect(lambda: self._window.expand(2))
        menu.addAction(clip_act)

        widgets_act = QAction(draw_icon("widgets", "#F4F6FA", 13), "Widgets & Timer", menu)
        widgets_act.triggered.connect(lambda: self._window.expand(3))
        menu.addAction(widgets_act)

        mirror_act = QAction(draw_icon("camera", "#F4F6FA", 13), "Camera Mirror", menu)
        mirror_act.triggered.connect(lambda: self._window.expand(4))
        menu.addAction(mirror_act)

        settings_act = QAction(draw_icon("settings", "#F4F6FA", 13), "Customize & Settings", menu)
        settings_act.triggered.connect(lambda: self._window.expand(5))
        menu.addAction(settings_act)

        menu.addSeparator()
        quit_act = QAction("Quit NotchFlow", menu)
        quit_act.triggered.connect(on_quit)
        menu.addAction(quit_act)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._window.toggle_expand()
