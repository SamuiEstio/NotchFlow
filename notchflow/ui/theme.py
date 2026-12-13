"""Theme palette, QSS styles, and crisp vector QPainter icons."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

BG_PRIMARY = "#080A0F"
BG_CARD = "#12151E"
BG_CARD_HOVER = "#1A1F2C"
BORDER_SUBTLE = "rgba(255, 255, 255, 0.10)"
TEXT_PRIMARY = "#F4F6FA"
TEXT_SECONDARY = "#9CA3AF"
TEXT_MUTED = "#6B7280"
DEFAULT_ACCENT = "#3B82F6"


def menu_stylesheet(accent: str = DEFAULT_ACCENT) -> str:
    return f"""
    QMenu {{
        background: #12151E;
        color: {TEXT_PRIMARY};
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 10px;
        padding: 5px;
        font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
        font-size: 12px;
    }}
    QMenu::item {{
        padding: 6px 24px 6px 12px;
        border-radius: 6px;
        margin: 1px 0;
    }}
    QMenu::item:selected {{
        background: {accent};
        color: #FFFFFF;
    }}
    QMenu::separator {{
        height: 1px;
        background: rgba(255, 255, 255, 0.09);
        margin: 4px 8px;
    }}
    """


def build_stylesheet(accent: str = DEFAULT_ACCENT) -> str:
    return f"""
    QWidget {{
        color: {TEXT_PRIMARY};
        font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
        font-size: 12px;
        background: transparent;
    }}
    QToolTip {{
        background: #151924;
        color: {TEXT_PRIMARY};
        border: 1px solid rgba(255, 255, 255, 0.15);
        border-radius: 7px;
        padding: 4px 8px;
        font-size: 11px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        width: 5px;
        background: transparent;
        margin: 2px 0;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(255, 255, 255, 0.18);
        border-radius: 2px;
        min-height: 22px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(255, 255, 255, 0.34);
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        height: 5px;
        background: transparent;
        margin: 0 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: rgba(255, 255, 255, 0.18);
        border-radius: 2px;
        min-width: 22px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: rgba(255, 255, 255, 0.34);
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}
    QLineEdit, QPlainTextEdit {{
        background: rgba(255, 255, 255, 0.055);
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 9px;
        padding: 5px 10px;
        color: {TEXT_PRIMARY};
        selection-background-color: {accent};
    }}
    QLineEdit:hover, QPlainTextEdit:hover {{
        border: 1px solid rgba(255, 255, 255, 0.18);
    }}
    QLineEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid {accent};
        background: rgba(255, 255, 255, 0.08);
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: rgba(255, 255, 255, 0.14);
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        width: 12px;
        height: 12px;
        margin: -4px 0;
        border-radius: 6px;
        border: 1px solid rgba(0, 0, 0, 0.25);
    }}
    QSlider::handle:horizontal:hover {{
        background: #FFFFFF;
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QComboBox {{
        background: rgba(255, 255, 255, 0.07);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 8px;
        padding: 5px 26px 5px 10px;
        color: {TEXT_PRIMARY};
        min-height: 18px;
    }}
    QComboBox:hover {{
        background: rgba(255, 255, 255, 0.11);
        border: 1px solid rgba(255, 255, 255, 0.22);
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 22px;
        border: none;
    }}
    QComboBox::down-arrow {{
        width: 0px;
        height: 0px;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid #9CA3AF;
        margin-right: 6px;
    }}
    QComboBox QAbstractItemView {{
        background: #141822;
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 8px;
        padding: 4px;
        outline: none;
        selection-background-color: {accent};
        selection-color: #FFFFFF;
        color: {TEXT_PRIMARY};
    }}
    QComboBox QAbstractItemView::item {{
        padding: 6px 10px;
        border-radius: 5px;
    }}
    QCheckBox {{
        spacing: 8px;
        color: {TEXT_PRIMARY};
        padding: 2px 0;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 5px;
        border: 1px solid rgba(255, 255, 255, 0.24);
        background: rgba(255, 255, 255, 0.06);
    }}
    QCheckBox::indicator:hover {{
        border: 1px solid rgba(255, 255, 255, 0.42);
    }}
    QCheckBox::indicator:checked {{
        background: {accent};
        border: 1px solid {accent};
    }}
    {menu_stylesheet(accent)}
    """


def draw_icon(name: str, color: str = "#F4F6FA", size: int = 16) -> QIcon:
    """Render crisp high-DPI vector icons using QPainter."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = float(size * 2)
    c = QColor(color)
    pen = QPen(
        c,
        s * 0.088,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(pen)

    if name == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(s * 0.30, s * 0.20)
        path.lineTo(s * 0.80, s * 0.50)
        path.lineTo(s * 0.30, s * 0.80)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.22, s * 0.16, s * 0.56), s * 0.05, s * 0.05)
        p.drawRoundedRect(QRectF(s * 0.58, s * 0.22, s * 0.16, s * 0.56), s * 0.05, s * 0.05)
    elif name == "next":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.24)
        path.lineTo(s * 0.62, s * 0.50)
        path.lineTo(s * 0.22, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)
        p.drawRoundedRect(QRectF(s * 0.68, s * 0.24, s * 0.10, s * 0.52), s * 0.04, s * 0.04)
    elif name == "prev":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(s * 0.78, s * 0.24)
        path.lineTo(s * 0.38, s * 0.50)
        path.lineTo(s * 0.78, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.24, s * 0.10, s * 0.52), s * 0.04, s * 0.04)
    elif name == "music":
        p.drawLine(QPointF(s * 0.38, s * 0.70), QPointF(s * 0.38, s * 0.26))
        p.drawLine(QPointF(s * 0.38, s * 0.26), QPointF(s * 0.76, s * 0.18))
        p.drawLine(QPointF(s * 0.76, s * 0.18), QPointF(s * 0.76, s * 0.62))
        p.setBrush(c)
        p.drawEllipse(QPointF(s * 0.30, s * 0.72), s * 0.10, s * 0.08)
        p.drawEllipse(QPointF(s * 0.68, s * 0.64), s * 0.10, s * 0.08)
    elif name == "shelf":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.24, s * 0.68, s * 0.54), s * 0.10, s * 0.10)
        p.drawLine(QPointF(s * 0.16, s * 0.54), QPointF(s * 0.36, s * 0.54))
        p.drawLine(QPointF(s * 0.36, s * 0.54), QPointF(s * 0.42, s * 0.64))
        p.drawLine(QPointF(s * 0.42, s * 0.64), QPointF(s * 0.58, s * 0.64))
        p.drawLine(QPointF(s * 0.58, s * 0.64), QPointF(s * 0.64, s * 0.54))
        p.drawLine(QPointF(s * 0.64, s * 0.54), QPointF(s * 0.84, s * 0.54))
    elif name == "clipboard":
        p.drawRoundedRect(QRectF(s * 0.24, s * 0.22, s * 0.52, s * 0.62), s * 0.08, s * 0.08)
        p.drawRoundedRect(QRectF(s * 0.38, s * 0.14, s * 0.24, s * 0.12), s * 0.05, s * 0.05)
        p.drawLine(QPointF(s * 0.36, s * 0.46), QPointF(s * 0.64, s * 0.46))
        p.drawLine(QPointF(s * 0.36, s * 0.62), QPointF(s * 0.58, s * 0.62))
    elif name == "widgets":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.18, s * 0.26, s * 0.26), s * 0.06, s * 0.06)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.18, s * 0.26, s * 0.26), s * 0.06, s * 0.06)
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.56, s * 0.26, s * 0.26), s * 0.06, s * 0.06)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.56, s * 0.26, s * 0.26), s * 0.06, s * 0.06)
    elif name == "settings":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.14, s * 0.14)
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.30, s * 0.30)
    elif name == "pin":
        p.drawLine(QPointF(s * 0.50, s * 0.54), QPointF(s * 0.50, s * 0.84))
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.20, s * 0.40, s * 0.32), s * 0.08, s * 0.08)
    elif name == "trash":
        p.drawLine(QPointF(s * 0.24, s * 0.28), QPointF(s * 0.76, s * 0.28))
        p.drawLine(QPointF(s * 0.40, s * 0.20), QPointF(s * 0.60, s * 0.20))
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.28, s * 0.40, s * 0.52), s * 0.06, s * 0.06)
    elif name == "qr":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.18, s * 0.24, s * 0.24), s * 0.04, s * 0.04)
        p.drawRoundedRect(QRectF(s * 0.58, s * 0.18, s * 0.24, s * 0.24), s * 0.04, s * 0.04)
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.58, s * 0.24, s * 0.24), s * 0.04, s * 0.04)
        p.drawLine(QPointF(s * 0.58, s * 0.58), QPointF(s * 0.80, s * 0.80))
        p.drawLine(QPointF(s * 0.80, s * 0.58), QPointF(s * 0.58, s * 0.80))
    elif name == "volume":
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.40)
        path.lineTo(s * 0.38, s * 0.40)
        path.lineTo(s * 0.56, s * 0.24)
        path.lineTo(s * 0.56, s * 0.76)
        path.lineTo(s * 0.38, s * 0.60)
        path.lineTo(s * 0.22, s * 0.60)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(s * 0.54, s * 0.34, s * 0.24, s * 0.32), -45 * 16, 90 * 16)
    elif name == "mic":
        p.drawRoundedRect(QRectF(s * 0.38, s * 0.18, s * 0.24, s * 0.40), s * 0.12, s * 0.12)
        p.drawArc(QRectF(s * 0.28, s * 0.32, s * 0.44, s * 0.36), 180 * 16, 180 * 16)
        p.drawLine(QPointF(s * 0.50, s * 0.68), QPointF(s * 0.50, s * 0.84))
    elif name == "sun":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.16, s * 0.16)
        for dx, dy in (
            (0, -1),
            (0, 1),
            (-1, 0),
            (1, 0),
            (-0.7, -0.7),
            (0.7, 0.7),
            (-0.7, 0.7),
            (0.7, -0.7),
        ):
            p.drawLine(
                QPointF(s * (0.50 + dx * 0.26), s * (0.50 + dy * 0.26)),
                QPointF(s * (0.50 + dx * 0.34), s * (0.50 + dy * 0.34)),
            )
    elif name == "copy":
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.32, s * 0.46, s * 0.48), s * 0.06, s * 0.06)
        p.drawLine(QPointF(s * 0.22, s * 0.64), QPointF(s * 0.22, s * 0.22))
        p.drawLine(QPointF(s * 0.22, s * 0.22), QPointF(s * 0.64, s * 0.22))
    elif name == "check":
        p.drawLine(QPointF(s * 0.24, s * 0.52), QPointF(s * 0.42, s * 0.70))
        p.drawLine(QPointF(s * 0.42, s * 0.70), QPointF(s * 0.76, s * 0.32))
    elif name == "drag":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        for rx in (0.36, 0.64):
            for ry in (0.28, 0.50, 0.72):
                p.drawEllipse(QPointF(s * rx, s * ry), s * 0.06, s * 0.06)
    elif name == "reset":
        p.drawArc(QRectF(s * 0.22, s * 0.22, s * 0.56, s * 0.56), 45 * 16, 270 * 16)
        p.drawLine(QPointF(s * 0.66, s * 0.20), QPointF(s * 0.76, s * 0.32))
        p.drawLine(QPointF(s * 0.62, s * 0.34), QPointF(s * 0.76, s * 0.32))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.30)
        path.lineTo(s * 0.40, s * 0.30)
        path.lineTo(s * 0.48, s * 0.38)
        path.lineTo(s * 0.84, s * 0.38)
        path.lineTo(s * 0.84, s * 0.74)
        path.lineTo(s * 0.16, s * 0.74)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "close":
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))
    elif name == "camera":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.30, s * 0.72, s * 0.48), s * 0.10, s * 0.10)
        p.drawLine(QPointF(s * 0.34, s * 0.30), QPointF(s * 0.40, s * 0.20))
        p.drawLine(QPointF(s * 0.40, s * 0.20), QPointF(s * 0.60, s * 0.20))
        p.drawLine(QPointF(s * 0.60, s * 0.20), QPointF(s * 0.66, s * 0.30))
        p.drawEllipse(QPointF(s * 0.50, s * 0.54), s * 0.13, s * 0.13)
    elif name == "popout":
        p.drawLine(QPointF(s * 0.48, s * 0.22), QPointF(s * 0.22, s * 0.22))
        p.drawLine(QPointF(s * 0.22, s * 0.22), QPointF(s * 0.22, s * 0.78))
        p.drawLine(QPointF(s * 0.22, s * 0.78), QPointF(s * 0.78, s * 0.78))
        p.drawLine(QPointF(s * 0.78, s * 0.78), QPointF(s * 0.78, s * 0.52))
        p.drawLine(QPointF(s * 0.44, s * 0.56), QPointF(s * 0.78, s * 0.22))
        p.drawLine(QPointF(s * 0.58, s * 0.22), QPointF(s * 0.78, s * 0.22))
        p.drawLine(QPointF(s * 0.78, s * 0.22), QPointF(s * 0.78, s * 0.42))
    elif name == "dock":
        p.drawLine(QPointF(s * 0.78, s * 0.22), QPointF(s * 0.44, s * 0.56))
        p.drawLine(QPointF(s * 0.44, s * 0.36), QPointF(s * 0.44, s * 0.56))
        p.drawLine(QPointF(s * 0.44, s * 0.56), QPointF(s * 0.64, s * 0.56))
        p.drawRoundedRect(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), s * 0.08, s * 0.08)

    p.end()
    pm.setDevicePixelRatio(2.0)
    return QIcon(pm)
